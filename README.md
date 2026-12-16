# PySandbox-Eval

A Docker-based harness for evaluating LLM-generated Python code safely and repeatably. It runs candidate solutions against unit tests and edge cases in an isolated container and returns a structured JSON report, so manual code review can focus on judgement instead of re-running snippets by hand.

## What it does
- Runs untrusted Python in a disposable Docker container with no network access
- Executes pytest suites covering normal cases, boundary values, and edge cases
- Parses results into JSON: passed, failed, errors, and runtime per task
- Summarises pass rate across a task set for comparing model outputs

## Usage
```bash
python -m pysandbox_eval run --task tasks/example --solution solution.py
```

## Stack
Python, Docker, pytest, JSON
