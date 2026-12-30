"""How long each job lasted and how much experience a candidate has, from the dates as written.

Dates count in months. A length is the end minus the start, so Jun 2013 to Jun 2017 is 4 years.
A date without a month counts as the middle of its year, and the result is then marked "about".
"""
import re

MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
PRESENT = re.compile(r"\b(present|current|currently|now|today|ongoing|date)\b", re.IGNORECASE)


def parse(text, today):
    """(months since year 0, has a month) or None. `today` is a (year, month) and stands for "Present"."""
    if not text:
        return None
    if PRESENT.search(text):
        return today[0] * 12 + today[1] - 1, True
    year = re.search(r"(?<!\d)(?:19|20)\d\d(?!\d)", text)
    if not year:
        return None
    month = next((MONTHS.index(w[:3].lower()) for w in re.findall(r"[^\W\d_]{3,}", text) if w[:3].lower() in MONTHS), None)
    if month is None:
        # 2021-11, 11/2023, 2021-11-30, 30.11.2023
        numbers = re.findall(r"\d+", text[year.end():])[:1] or re.findall(r"\d+", text[: year.start()])[-1:]
        month = int(numbers[0]) - 1 if numbers and 1 <= int(numbers[0]) <= 12 else None
    return int(year.group()) * 12 + (6 if month is None else month), month is not None


def length(months, exact=True):
    """27 -> '2 years 3 months'."""
    years, rest = divmod(months, 12)
    parts = [f"{n} {unit}{'s' if n > 1 else ''}" for n, unit in ((years, "year"), (rest, "month")) if n]
    return ("" if exact else "about ") + (" ".join(parts) or "less than a month")


def career(jobs, today):
    """Summary of `jobs`, each with a start_date and an end_date. Jobs at the same time count once.

    `jobs` in the result has (months, exact) or None for each job. `first`, `latest` and `current`
    are positions in `jobs`; `latest` holds the ongoing jobs or, without any, the last one to end.
    """
    spans = []
    for job in jobs:
        start, end = parse(job["start_date"], today), parse(job["end_date"], today)
        spans.append((start, end) if start and end and start[0] <= end[0] else None)
    dated = [n for n, span in enumerate(spans) if span]
    total, reached = 0, 0
    for start, end in sorted((spans[n][0][0], spans[n][1][0]) for n in dated):
        total += max(0, end - max(start, reached))
        reached = max(reached, end)
    current = [n for n, job in enumerate(jobs) if PRESENT.search(job["end_date"] or "")]
    last = max((spans[n][1][0] for n in dated), default=None)
    return {
        "jobs": [span and (span[1][0] - span[0][0], span[0][1] and span[1][1]) for span in spans],
        "months": total if dated else None,
        "exact": all(spans[n][0][1] and spans[n][1][1] for n in dated),
        "first": min(dated, key=lambda n: spans[n][0][0], default=None),
        "started": min((spans[n][0][0] for n in dated), default=None),
        "current": current,
        "latest": current or [n for n in dated if spans[n][1][0] == last],
    }
