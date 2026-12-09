import tempfile, unittest
from pathlib import Path
from factory.learning_v06 import Store
from factory.skill_intelligence import export_skill
class LearningTests(unittest.TestCase):
    def test_lifecycle(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/"db")
            v=s.propose("sql")
            self.assertIn("Compare unaffected SQL",s.compare(v))
            with self.assertRaises(ValueError): s.publish(v,"reviewer")
            self.assertTrue(s.validate(v))
            s.publish(v,"reviewer")
            self.assertNotEqual(s.resolve("sql-development"),export_skill("sql-development"))
            s.rollback("sql-development")
            self.assertEqual(s.resolve("sql-development"),export_skill("sql-development"))
    def test_stale(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/"db")
            a,b=s.propose("sql"),s.propose("sql")
            s.validate(a); s.validate(b); s.publish(a,"reviewer")
            with self.assertRaises(ValueError): s.publish(b,"reviewer")
    def test_unknown(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError): Store(Path(d)/"db").propose("unknown")
