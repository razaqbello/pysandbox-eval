# PySandbox-Eval

A Docker-based harness for evaluating LLM-generated Python code safely and repeatably. It statically analyses a candidate solution, runs it against a pytest suite in a network-isolated container, and returns a structured JSON report, so manual review can focus on judgement instead of re-running snippets by hand.

## Architecture
1. **AST analysis** (`analyze_code`) — parses the solution with Python's `ast` module: functions/classes, imports, branch count, syntax errors, and dangerous calls (`eval`, `exec`, `os.system`, `subprocess.*`, …) flagged with line numbers before anything executes.
2. **Docker execution** (`run_task`) — builds/reuses the `pysandbox-eval:latest` image from the included `Dockerfile` (Python 3.12 + pytest), then runs the task's pytest suite with `--network none`, a 512 MB memory cap, 1 CPU, and a timeout. It never runs pytest in a bare `python:3.12-slim` image, which does not contain pytest.
3. **Structured JSON report** — `status` distinguishes `passed`, `failed_tests`, `runtime_error`, `timeout`, and `missing_input`, with parsed pytest counts, duration, AST findings, and truncated stdout/stderr. `run_tasks` aggregates a task set into a pass rate and per-status counts.

## Installation
```bash
git clone https://github.com/razaqbello/pysandbox-eval
cd pysandbox-eval
pip install -r requirements.txt   # pytest, for local tests
docker build -t pysandbox-eval:latest .   # or let run_task build it on first use
```

## Usage
```bash
# Static analysis only
python pysandbox_eval.py analyze examples/solutions/fizzbuzz.py

# Run a task in Docker, print JSON and save the report
python pysandbox_eval.py run --task examples/tasks/add \
    --solution examples/solutions/add.py --out report.json
```

Example report (abridged):
```json
{"task": "add", "image": "pysandbox-eval:latest", "status": "passed",
 "passed": true, "counts": {"passed": 4, "failed": 0, "errors": 0, "skipped": 0},
 "ast": {"syntax_ok": true, "dangerous_calls": []}, "duration_s": 1.2}
```

## Example tasks
`examples/tasks/` contains three sample tasks (add, clamp, fizzbuzz) with boundary cases, and matching solutions in `examples/solutions/`. These are samples to demonstrate the format — this repo does not currently contain a 150-task set.

## Verified results
- Unit tests: 20 passed locally (`python -m pytest -q`), covering AST analysis, status classification, timeout and runtime-error handling, image selection (regression test for the pytest-image fix), and JSON report shape. Docker execution is mocked in unit tests.
- GitHub Actions runs the unit tests plus a Docker job that builds the image, checks pytest exists inside it, and runs the `add` example end to end (passing and failing solutions).
- Local timing check (2026-12-19, no Docker): the three example suites ran under local pytest in a mean of 0.181 s per suite over 9 runs. This measures test execution only.
- Note on the "70% faster manual review" figure used in my CV: no benchmark data for that comparison is stored in this repo, so it is not documented here as a verified result. The harness removes manual re-running; the percentage itself is unverified in this codebase.

## Stack
Python, Docker, pytest, AST, JSON, GitHub Actions
