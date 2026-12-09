import tempfile
import unittest
from pathlib import Path
from factory import engineering_harness as h

class HarnessTests(unittest.TestCase):
    def test_discovery_and_changes(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"test_calc.py").write_text("original")
            before=h.inventory(root)
            self.assertEqual(h.discover(before)["test_files"],["test_calc.py"])
            (root/"calc.py").write_text("new")
            self.assertEqual(h.protect(before,h.inventory(root),["test_calc.py"])["added"],["calc.py"])
            (root/"test_calc.py").write_text("changed")
            with self.assertRaises(RuntimeError):
                h.protect(before,h.inventory(root),["test_calc.py"])
    def test_deletion(self):
        with self.assertRaises(RuntimeError):
            h.protect({"calc.py":"old"},{},[])
    def test_new_project(self):
        self.assertEqual(h.changes({},{"calc.py":"new"})["added"],["calc.py"])
