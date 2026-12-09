"""Shared fail-closed validation for supported local workflow scenarios."""
from factory.governance import inspect_text
def validate_results(results):
    return bool(results) and all(isinstance(r,dict) and r.get("status")=="passed" for r in results)
def validate_requirement(text):
    return bool(text.strip()) and inspect_text(text)["allowed"]
def execute_checked(workflow, scenario):
    if scenario not in {"traditional","legacy","ai","upgrade"}:
        return [{"stage":"scenario validation","status":"failed"}]
    results=workflow.execute(scenario)
    if not isinstance(results,list) or not results:
        return [{"stage":"execution evidence","status":"failed"}]
    if any(not isinstance(r,dict) or r.get("status") not in {"passed","failed","skipped"} for r in results):
        return [{"stage":"execution evidence","status":"failed"}]
    if not inspect_text(str(results),"output")["allowed"]:
        return [{"stage":"output guardrail","status":"failed"}]
    return results
