"""Client for any OpenAI-compatible server: JSON replies, retries, cache and usage counts."""
import hashlib
import json
import re
import sys
import time
from collections import Counter

import requests
from jsonschema import Draft202012Validator

from .config import CACHE, env

MAX_TOKENS = 8000
RETRY_WAITS = (2, 5, 15)  # seconds before each new attempt after a timeout, 429 or 5xx
REPEAT_PENALTY = 0.5  # frequency_penalty of the second attempt after a reply that did not end
MAX_UNREACHABLE = 5  # consecutive calls without a connection before giving up

STATS = Counter()  # calls, cache_hits, cache_misses, prompt_tokens, completion_tokens, seconds


class LLMError(Exception):
    """This call failed; other calls may still work."""


class LLMSetupError(Exception):
    """Wrong key, model or address: no call can work. The message says what to fix."""


class _State:
    connected = False  # True after the first answer from the server
    unreachable = 0  # consecutive calls that could not connect
    extras = True  # send the options that not every server accepts


def is_down():
    return _State.unreachable >= MAX_UNREACHABLE


def ask_json(messages, schema, use_cache=True):
    """Return a reply that is valid against `schema`. An invalid reply is sent back once.

    Only valid replies are cached, so a failed call is tried again on the next run.
    """
    model = env("LLM_MODEL")
    key = json.dumps([model, messages, schema, MAX_TOKENS], ensure_ascii=False, sort_keys=True)
    cached = CACHE / "llm" / f"{hashlib.sha256(key.encode()).hexdigest()}.json"
    if use_cache and cached.exists():
        STATS["cache_hits"] += 1
        return json.loads(cached.read_text(encoding="utf-8"))["reply"]
    STATS["cache_misses"] += 1

    text, served_model = _chat(messages, schema)
    reply, error = _parse(text, schema)
    if error:
        messages = messages + [
            {"role": "assistant", "content": text},
            {"role": "user", "content": f"That reply is invalid: {error}\nSend the corrected JSON only."},
        ]
        text, served_model = _chat(messages, schema)
        reply, error = _parse(text, schema)
        if error:
            raise LLMError(f"invalid JSON twice: {error}")
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_text(json.dumps({"model": served_model, "reply": reply}, ensure_ascii=False), encoding="utf-8")
    return reply


def _parse(text, schema):
    """Return (reply, None) or (None, error)."""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    try:
        reply = json.loads(text[text.find("{") : text.rfind("}") + 1])
    except json.JSONDecodeError as e:
        return None, f"not JSON ({e})"
    errors = [f"{e.json_path}: {e.message[:200]}" for e in Draft202012Validator(schema).iter_errors(reply)]
    return (None, "; ".join(errors[:5])) if errors else (reply, None)


def _chat(messages, schema, penalty=0):
    """Return (text, model name reported by the server).

    At temperature 0 a model can repeat the same words until the token limit. Such a reply is asked for once more
    with a penalty on repeated words.
    """
    if is_down():
        raise LLMError("the LLM server is unreachable")
    body = {"model": env("LLM_MODEL"), "messages": messages, "temperature": 0, "max_tokens": MAX_TOKENS}
    if penalty:
        body["frequency_penalty"] = penalty
    start = time.monotonic()
    data = _post(body, schema)
    STATS["seconds"] += time.monotonic() - start
    STATS["calls"] += 1
    try:
        choice = data["choices"][0]
        text = choice["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        raise LLMError(f"unexpected reply: {str(data)[:200]}") from None
    usage = data.get("usage") or {}
    STATS["prompt_tokens"] += usage.get("prompt_tokens", 0)
    STATS["completion_tokens"] += usage.get("completion_tokens", 0)
    # English has 4-5 characters per token; far fewer tokens means the server dropped part of the prompt
    if 0 < usage.get("prompt_tokens", 0) < sum(len(m["content"]) for m in messages) / 8:
        print("warning: the LLM server seems to cut the prompt; raise its context length", file=sys.stderr)
    if choice.get("finish_reason") == "length":
        if not penalty:
            return _chat(messages, schema, REPEAT_PENALTY)
        raise LLMError("the reply was cut at the token limit")
    return text, data.get("model")


def _post(body, schema):
    url = env("LLM_BASE_URL", "http://localhost:11434/v1").rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {env('LLM_API_KEY', 'none')}"}
    timeout = (10, float(env("LLM_TIMEOUT", "300")))
    waits = list(RETRY_WAITS)
    while True:
        extras = {}
        if _State.extras:
            extras = {
                "response_format": {"type": "json_schema", "json_schema": {"name": "reply", "schema": schema}},
                "chat_template_kwargs": {"enable_thinking": False},
            }
        connect_error = False
        try:
            response = requests.post(url, headers=headers, json=body | extras, timeout=timeout)
        except requests.ConnectionError as e:
            if not _State.connected:
                raise LLMSetupError(f"Cannot connect to {url}. Start the server or fix LLM_BASE_URL in .env.") from e
            connect_error, problem = True, "cannot connect"
        except requests.Timeout:
            problem = f"no reply after {timeout[1]:.0f} s (LLM_TIMEOUT)"
        except (requests.exceptions.InvalidURL, requests.exceptions.MissingSchema, requests.exceptions.InvalidSchema):
            raise LLMSetupError(f"LLM_BASE_URL in .env is not a valid address: {url}") from None
        else:
            _State.connected, _State.unreachable = True, 0
            status = response.status_code
            if status == 200:
                try:
                    return response.json()
                except ValueError:
                    raise LLMError("the server did not reply with JSON; check LLM_BASE_URL") from None
            problem = f"HTTP {status}: {response.text[:200]}"
            if status in (401, 403):
                raise LLMSetupError(f"The LLM server refused the key. Fix LLM_API_KEY in .env. ({problem})")
            if status == 404:
                raise LLMSetupError(f"Fix LLM_MODEL ({body['model']!r}) or LLM_BASE_URL in .env. ({problem})")
            if status in (400, 422) and _State.extras:
                _State.extras = False  # perhaps the server does not know the extra options
                continue
            if status != 429 and status < 500:
                raise LLMError(problem)
        if not waits:
            _State.unreachable += connect_error
            raise LLMError(problem)
        time.sleep(waits.pop(0))
