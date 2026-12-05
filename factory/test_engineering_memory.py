import unittest,tempfile
from pathlib import Path
from central_projects import Registry
import engineering_memory as m
class MemoryTest(unittest.TestCase):
    def test_scope_approval_budget(self):
        with tempfile.TemporaryDirectory() as d:
            r=Registry(Path(d)/"db",Path(d)/"out")
            k=m.write(r,"a","project","Use PostgreSQL","dev")
            self.assertEqual(k,m.write(r,"a","project","Use PostgreSQL","dev"))
            self.assertFalse(m.build(r,"a","PostgreSQL")["memories"])
            m.change(r,"a",k,"approve")
            self.assertEqual(len(m.build(r,"a","PostgreSQL")["memories"]),1)
            self.assertFalse(m.build(r,"b","PostgreSQL")["memories"])
            self.assertLessEqual(m.build(r,"a","PostgreSQL",256)["characters"],256)
            m.change(r,"a",k,"delete")
            self.assertFalse(m.list_memory(r,"a"))
