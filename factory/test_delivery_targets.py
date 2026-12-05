import unittest,sqlite3,tempfile
from pathlib import Path
import delivery_targets as d

class Registry:
    def __init__(self,path):self.path=path
    def connect(self):
        c=sqlite3.connect(self.path);c.row_factory=sqlite3.Row;return c
    def event(self,*args):pass
    def get(self,project):return {"stage":"registered"}

class TargetsTest(unittest.TestCase):
    def test_scope_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            reg=Registry(Path(tmp)/"db.sqlite")
            args=("customer-a","customer","github","org/repo","feature/api","pull-request")
            d.save(reg,"a",*args)
            self.assertIsNone(d.read(reg,"b"))
            self.assertEqual(d.read(reg,"a")["repository"],"org/repo")
            with self.assertRaises(ValueError):d.save(reg,"a","customer-b",*args[1:])
            with self.assertRaises(ValueError):d.save(reg,"a",*args[:4],"main",args[-1])
            with self.assertRaises(ValueError):d.save(reg,"a",*args[:3],"https://evil.test/repo",*args[4:])
            self.assertFalse(d.preview(reg,"a","api")["remote_write_enabled"])

if __name__=="__main__":unittest.main()
