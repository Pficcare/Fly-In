PY3 := python3
VENV := venv
PYTHON := $(VENV)/bin/python
PIP := $(VENV)/bin/pip
FLAKE8 := $(VENV)/bin/flake8
ACTIVEV := $(VENV)/bin/activate
MYPY := $(VENV)/bin/mypy
MYPY_FLAGS := --warn-return-any --warn-unused-ignores \
              --ignore-missing-imports --disallow-untyped-defs \
              --check-untyped-defs

CONFIG := maps/hard/01_maze_nightmare.txt
.PHONY: help install run debug clean lint lint-strict test
.DELETE_ON_ERROR:

help:
	@echo "make install      create venv/ and install dependencies"
	@echo "make run          run the drone simulation on $(CONFIG)"
	@echo "                  other map: make run CONFIG=maps/<level>/<map>.txt"
	@echo "make debug        same, under the pdb debugger"
	@echo "make lint         flake8 + mypy with the required flags"
	@echo "make lint-strict  flake8 + mypy --strict"
	@echo "make test         run the tests (pytest)"
	@echo "make clean        remove caches"

$(ACTIVEV): requirements.txt
	$(PY3) -m venv $(VENV)
	$(PIP) install -r requirements.txt

run: $(ACTIVEV)
	$(PYTHON) fly_in.py $(CONFIG)

install: $(ACTIVEV)
	@echo "Venv ready"

debug: $(ACTIVEV)
	$(PYTHON) -m pdb fly_in.py $(CONFIG)

clean:
	find . -type d -name __pycache__ -exec rm -fr {} +
	rm -fr .mypy_cache .pytest_cache
	rm -f .coverage

lint: $(ACTIVEV)
	$(FLAKE8) .
	$(MYPY) . $(MYPY_FLAGS)

lint-strict: $(ACTIVEV)
	$(FLAKE8) .
	$(MYPY) . --strict

# "python -m pytest" puts the project root on sys.path: tests import fly_in's modules
test: $(ACTIVEV)
	$(PYTHON) -m pytest tests/

