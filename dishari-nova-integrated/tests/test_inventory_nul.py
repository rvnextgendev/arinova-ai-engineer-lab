import subprocess
from factory.intelligence import inventory, impact

def test_tracked_inventory_multiple_files(tmp_path):
    subprocess.run(["git","init",str(tmp_path)],check=True,capture_output=True)
    (tmp_path/"calculator.py").write_text("def add(a,b): return a+b\n",encoding="utf-8")
    (tmp_path/"test calculator.py").write_text("from calculator import add\n",encoding="utf-8")
    (tmp_path/"untracked.py").write_text("pass\n",encoding="utf-8")
    subprocess.run(["git","-C",str(tmp_path),"add","calculator.py","test calculator.py"],check=True)
    report=inventory(tmp_path)
    assert {f["path"] for f in report["files"]}=={"calculator.py","test calculator.py"}
    assert impact(report,"calculator.py")["potential_dependents"]==["test calculator.py"]
