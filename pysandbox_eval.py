"""Evaluate LLM-generated Python against pytest suites in Docker.

Pipeline: AST static analysis -> build/reuse a pytest image -> run the
task's pytest suite in a network-isolated container -> structured JSON
report distinguishing passed / failed tests / runtime errors / timeouts.
"""
import argparse, ast, json, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path

IMAGE = "pysandbox-eval:latest"  # built from ./Dockerfile; contains pytest
BASE_DIR = Path(__file__).resolve().parent
DANGEROUS_CALLS = {"eval","exec","compile","__import__","os.system","os.popen",
 "subprocess.run","subprocess.Popen","subprocess.call","shutil.rmtree","os.remove","os.unlink"}

def analyze_code(source: str) -> dict:
    """AST-based static analysis of a candidate solution."""
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        return {"syntax_ok": False, "syntax_error": f"{e.msg} (line {e.lineno})",
                "functions": [], "classes": [], "imports": [], "dangerous_calls": [],
                "branch_count": 0, "lines": source.count("\n")+1}
    functions, classes, imports, dangerous, branches = [], [], [], [], 0
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append({"name": node.name, "line": node.lineno,
                              "args": [a.arg for a in node.args.args]})
        elif isinstance(node, ast.ClassDef):
            classes.append({"name": node.name, "line": node.lineno})
        elif isinstance(node, ast.Import):
            imports += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            imports.append(node.module or "")
        elif isinstance(node, (ast.If, ast.For, ast.While, ast.Try, ast.BoolOp, ast.IfExp)):
            branches += 1
        elif isinstance(node, ast.Call):
            name = ""
            if isinstance(node.func, ast.Name): name = node.func.id
            elif isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
                name = f"{node.func.value.id}.{node.func.attr}"
            if name in DANGEROUS_CALLS:
                dangerous.append({"call": name, "line": node.lineno})
    return {"syntax_ok": True, "syntax_error": None, "functions": functions,
            "classes": classes, "imports": sorted(set(imports)),
            "dangerous_calls": dangerous, "branch_count": branches,
            "lines": source.count("\n")+1}

def ensure_image(image: str = IMAGE, dockerfile_dir: Path = BASE_DIR) -> dict:
    """Build the pytest image if absent. Never falls back to a bare python
    image (python:3.12-slim has no pytest installed)."""
    check = subprocess.run(["docker","image","inspect",image], capture_output=True, text=True)
    if check.returncode == 0: return {"image": image, "built": False}
    build = subprocess.run(["docker","build","-t",image,str(dockerfile_dir)],
                           capture_output=True, text=True)
    if build.returncode != 0:
        raise RuntimeError(f"docker build failed: {build.stderr[-1000:]}")
    return {"image": image, "built": True}

def _parse_pytest_counts(output: str) -> dict:
    counts = {"passed":0,"failed":0,"errors":0,"skipped":0}
    for key in counts:
        m = re.search(rf"(\d+) {key}", output)
        if m: counts[key] = int(m.group(1))
    # pytest reports "1 error" singular
    m = re.search(r"(\d+) error\b", output)
    if m and not counts["errors"]: counts["errors"] = int(m.group(1))
    return counts

def _classify(returncode: int, output: str) -> str:
    if returncode == 0: return "passed"
    if _parse_pytest_counts(output)["failed"]: return "failed_tests"
    return "runtime_error"

def run_task(task_dir: str, solution: str, timeout: int = 60,
             image: str = IMAGE, build_image: bool = True) -> dict:
    task, sol = Path(task_dir), Path(solution)
    base = {"task": task.name, "image": image}
    if not task.exists() or not sol.exists():
        return {**base, "status":"missing_input", "passed":False,
                "error":"task or solution not found"}
    analysis = analyze_code(sol.read_text(encoding="utf-8", errors="replace"))
    if not analysis["syntax_ok"]:
        return {**base, "status":"runtime_error", "passed":False,
                "error":f"SyntaxError: {analysis['syntax_error']}", "ast":analysis,
                "counts":{"passed":0,"failed":0,"errors":1,"skipped":0}}
    if build_image: ensure_image(image)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        work = Path(tmp)
        shutil.copytree(task, work, dirs_exist_ok=True)
        shutil.copy(sol, work/"solution.py")
        cmd = ["docker","run","--rm","--network","none","--memory","512m","--cpus","1","-e","PYTHONDONTWRITEBYTECODE=1",
               "-v",f"{work}:/work","-w","/work", image,
               "python","-m","pytest", "-p", "no:cacheprovider","-q","--tb=short"]
        start = time.monotonic()
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired as e:
            out = e.stdout if isinstance(e.stdout, str) else ""
            return {**base,"status":"timeout","passed":False,
                    "error":f"timed out after {timeout}s","ast":analysis,
                    "duration_s":round(time.monotonic()-start,3),"stdout":out[-4000:]}
        output = proc.stdout + proc.stderr
        status = _classify(proc.returncode, output)
        return {**base,"status":status,"passed":status=="passed",
                "returncode":proc.returncode,"counts":_parse_pytest_counts(output),
                "ast":analysis,"duration_s":round(time.monotonic()-start,3),
                "stdout":proc.stdout[-4000:],"stderr":proc.stderr[-2000:]}

def run_tasks(tasks: list, timeout: int = 60) -> dict:
    results = [run_task(t,s,timeout=timeout) for t,s in tasks]
    by_status = {}
    for r in results: by_status[r["status"]] = by_status.get(r["status"],0)+1
    passed = sum(1 for r in results if r["passed"])
    return {"total":len(results),"passed":passed,
            "pass_rate":round(passed/len(results),3) if results else 0,
            "by_status":by_status,"results":results}

def main(argv=None):
    p = argparse.ArgumentParser(prog="pysandbox_eval")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run"); r.add_argument("--task",required=True)
    r.add_argument("--solution",required=True); r.add_argument("--timeout",type=int,default=60)
    r.add_argument("--out",help="also write JSON report to this path")
    a = sub.add_parser("analyze"); a.add_argument("solution")
    args = p.parse_args(argv)
    if args.cmd == "analyze":
        result = analyze_code(Path(args.solution).read_text())
    else:
        result = run_task(args.task, args.solution, timeout=args.timeout)
        if args.out: Path(args.out).write_text(json.dumps(result,indent=2))
    print(json.dumps(result,indent=2))
    return 0 if result.get("passed", True) else 1

if __name__ == "__main__":
    sys.exit(main())
