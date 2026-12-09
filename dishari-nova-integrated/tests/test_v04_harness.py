import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from factory import v04_harness as h

class V04Tests(unittest.TestCase):
    def test_noop(self):
        self.assertTrue(h.change_gate({"added":[],"modified":[]}))
    def test_missing_feature_test(self):
        self.assertTrue(h.change_gate({"added":[],"modified":["calculator.py"]}))
    def test_feature_change(self):
        self.assertEqual(h.change_gate({"added":["test_percentage.py"],"modified":["calculator.py"]}),"")
    def test_existing_fallback(self):
        self.assertEqual(h.alternatives("openhands","existing"),["aider"])
    def test_demo_contract(self):
        self.assertIn("percentage",h.acceptance("calculator-demo","Add percentage")[0])
    def test_missing_contract(self):
        with patch.dict("os.environ",{"DISHARI_ACCEPTANCE_DIR":""}):
            self.assertIsNone(h.acceptance("other","enhance")[0])
    def test_repository_context(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/"app.py").write_text("import json")
            (p/"README.md").write_text("demo")
            result=h.repository_context(p,["app.py","README.md"])
            self.assertEqual(result["imports"]["app.py"],["json"])
            self.assertEqual(result["instructions"]["README.md"],"demo")
