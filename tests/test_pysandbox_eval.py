import json, subprocess
from unittest.mock import patch, MagicMock
import pytest
from pysandbox_eval import analyze_code, run_task, run_tasks, ensure_image, IMAGE, _parse_pytest_counts, _classify

# AST analysis
def test_ast_functions_imports_branches():
    r = analyze_code("import os\ndef f(x):\n    if x and x>0:\n        return x\n    return 0\n")
    assert r["syntax_ok"] and r["imports"]==["os"]
    assert r["functions"][0]["name"]=="f" and r["functions"][0]["args"]==["x"]
    assert r["branch_count"]>=2
def test_ast_classes_and_async():
    r = analyze_code("class A:\n    pass\nasync def g():\n    pass\n")
    assert r["classes"][0]["name"]=="A" and r["functions"][0]["name"]=="g"
def test_ast_dangerous_calls():
    r = analyze_code("import os, subprocess\neval('1')\nos.system('ls')\nsubprocess.run(['ls'])\n")
    calls={d["call"] for d in r["dangerous_calls"]}
    assert {"eval","os.system","subprocess.run"} <= calls
def test_ast_syntax_error():
    r = analyze_code("def broken(:\n")
    assert r["syntax_ok"] is False and r["syntax_error"]
def test_ast_empty_boundary():
    r = analyze_code("")
    assert r["syntax_ok"] and r["functions"]==[] and r["branch_count"]==0

# classification / counts
@pytest.mark.parametrize("out,exp",[
 ("3 passed in 0.1s",{"passed":3,"failed":0,"errors":0,"skipped":0}),
 ("1 failed, 2 passed",{"passed":2,"failed":1,"errors":0,"skipped":0}),
 ("1 error in 0.1s",{"passed":0,"failed":0,"errors":1,"skipped":0}),
 ("2 skipped, 1 passed",{"passed":1,"failed":0,"errors":0,"skipped":2})])
def test_parse_counts(out,exp): assert _parse_pytest_counts(out)==exp
def test_classify():
    assert _classify(0,"3 passed")=="passed"
    assert _classify(1,"1 failed, 2 passed")=="failed_tests"
    assert _classify(2,"1 error")=="runtime_error"

def _task(tmp_path, sol="def add(a,b):\n    return a+b\n"):
    t=tmp_path/"add"; t.mkdir(); (t/"test_solution.py").write_text("from solution import add\ndef test_add(): assert add(1,2)==3\n")
    s=tmp_path/"sol.py"; s.write_text(sol); return str(t),str(s)

def _proc(rc,out,err=""):
    m=MagicMock(); m.returncode=rc; m.stdout=out; m.stderr=err; return m

def test_missing_input(tmp_path):
    r=run_task(str(tmp_path/"nope"),str(tmp_path/"sol.py"))
    assert r["status"]=="missing_input" and r["passed"] is False

def test_syntax_error_is_runtime_error_no_docker(tmp_path):
    t,s=_task(tmp_path,"def broken(:\n")
    with patch("pysandbox_eval.subprocess.run") as run:
        r=run_task(t,s)
    assert r["status"]=="runtime_error" and run.call_count==0

def test_docker_uses_pytest_image_not_slim(tmp_path):
    """Regression: previously ran python:3.12-slim, which has no pytest."""
    t,s=_task(tmp_path)
    with patch("pysandbox_eval.subprocess.run",return_value=_proc(0,"1 passed in 0.1s")) as run:
        r=run_task(t,s,build_image=False)
    cmd=run.call_args[0][0]
    assert IMAGE in cmd and "python:3.12-slim" not in cmd
    assert "--network" in cmd and "none" in cmd
    assert r["status"]=="passed" and r["counts"]["passed"]==1 and r["ast"]["syntax_ok"]

def test_failed_tests_status(tmp_path):
    t,s=_task(tmp_path)
    with patch("pysandbox_eval.subprocess.run",return_value=_proc(1,"1 failed in 0.1s")):
        r=run_task(t,s,build_image=False)
    assert r["status"]=="failed_tests" and r["passed"] is False

def test_runtime_error_status(tmp_path):
    t,s=_task(tmp_path)
    with patch("pysandbox_eval.subprocess.run",return_value=_proc(2,"1 error in 0.1s","Traceback")):
        r=run_task(t,s,build_image=False)
    assert r["status"]=="runtime_error"

def test_timeout_status(tmp_path):
    t,s=_task(tmp_path)
    with patch("pysandbox_eval.subprocess.run",side_effect=subprocess.TimeoutExpired(cmd="docker",timeout=5)):
        r=run_task(t,s,timeout=5,build_image=False)
    assert r["status"]=="timeout" and "5s" in r["error"]

def test_ensure_image_builds_when_missing():
    with patch("pysandbox_eval.subprocess.run",side_effect=[_proc(1,""),_proc(0,"built")]) as run:
        r=ensure_image()
    assert r["built"] is True
    assert run.call_args_list[1][0][0][:3]==["docker","build","-t"]

def test_ensure_image_skips_build_when_present():
    with patch("pysandbox_eval.subprocess.run",return_value=_proc(0,"[]")) as run:
        assert ensure_image()["built"] is False and run.call_count==1

def test_report_is_json_serialisable(tmp_path):
    t,s=_task(tmp_path)
    with patch("pysandbox_eval.subprocess.run",return_value=_proc(0,"1 passed")):
        r=run_task(t,s,build_image=False)
    assert json.loads(json.dumps(r))["status"]=="passed"

def test_run_tasks_aggregate(tmp_path):
    t,s=_task(tmp_path)
    with patch("pysandbox_eval.run_task",side_effect=[
        {"task":"a","status":"passed","passed":True},
        {"task":"b","status":"timeout","passed":False},
        {"task":"c","status":"failed_tests","passed":False}]):
        r=run_tasks([(t,s)]*3)
    assert r["total"]==3 and r["passed"]==1 and r["by_status"]["timeout"]==1
