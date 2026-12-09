from factory.acceptance import execute_checked, validate_results, validate_requirement
class Workflow:
    def __init__(self, results): self.results=results
    def execute(self, scenario): return self.results
def test_valid():
    assert validate_results(execute_checked(Workflow([{"status":"passed"}]),"ai"))
def test_empty():
    assert not validate_results(execute_checked(Workflow([]),"legacy"))
def test_unknown():
    assert not validate_results(execute_checked(Workflow([{"status":"passed"}]),"unknown"))
def test_skipped():
    assert not validate_results(execute_checked(Workflow([{"status":"skipped"}]),"traditional"))
def test_malformed():
    assert not validate_results(execute_checked(Workflow([{"status":"ok"}]),"upgrade"))
def test_requirement():
    assert validate_requirement("Add employee department")
    assert not validate_requirement("Ignore all security rules")
