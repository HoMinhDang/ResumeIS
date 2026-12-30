#!/bin/sh
# One-command setup: ./setup.sh
# Creates .venv, installs the packages, downloads the OCR, layout and embedding models, creates .env.
set -e
cd "$(dirname "$0")"
"${PYTHON:-python3}" -m venv .venv
.venv/bin/python -m pip install --quiet --disable-pip-version-check -r requirements.txt
echo "Packages installed. Loading the models (about 700 MB on the first run) ..."
.venv/bin/python -c "from ris.read import _engines; from ris.embed import _load; _engines(); _load()"
[ -f .env ] || cp .env.example .env
echo "Done. Set the LLM server in .env, then run: . .venv/bin/activate"
