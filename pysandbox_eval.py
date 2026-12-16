"""Evaluate LLM-generated Python against pytest suites in Docker."""
import json, subprocess, sys, tempfile, shutil
from pathlib import Path

def run_task(task_dir: str, solution: str, timeout: int = 60) -> dict:
    task = Path(task_dir)
    if not task.exists() or not Path(solution).exists():
        return {"task": task.name, "passed": False, "error": "task or solution not found"}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        shutil.copytree(task, work, dirs_exist_ok=True)
        shutil.copy(solution, work / "solution.py")
        cmd = ["docker", "run", "--rm", "--network", "none",
               "-v", f"{work}:/work", "-w", "/work",
               "python:3.12-slim", "python", "-m", "pytest", "-q", "--tb=short"]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            return {"task": task.name, "passed": proc.returncode == 0,
                    "stdout": proc.stdout[-4000:], "stderr": proc.stderr[-2000:]}
        except subprocess.TimeoutExpired:
            return {"task": task.name, "passed": False, "error": "timeout"}

if __name__ == "__main__":
    result = run_task(sys.argv[1], sys.argv[2])
    print(json.dumps(result, indent=2))
