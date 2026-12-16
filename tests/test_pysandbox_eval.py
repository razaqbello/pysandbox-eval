from pysandbox_eval import run_task

def test_missing_task_reports_failure(tmp_path):
    result = run_task(str(tmp_path / "nope"), str(tmp_path / "sol.py"))
    assert result["passed"] is False
