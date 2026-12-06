PYTHON ?= python3
PY = .venv/bin/python
ifeq ($(OS),Windows_NT)
PY = .venv/Scripts/python
endif

.PHONY: setup test lint ingest export serve refresh
setup:
	$(PYTHON) -m venv .venv
	$(PY) -m pip install -r requirements.txt
	$(PY) -c "from pdnav.config import create_unknown_profile; create_unknown_profile()"
test:
	$(PY) -m pytest -q
lint:
	$(PY) -m ruff check pdnav tests scripts
ingest:
	$(PY) -m pdnav ingest
export:
	$(PY) -m pdnav export
serve:
	$(PY) -m pdnav serve
refresh:
	$(PY) -m pdnav refresh
