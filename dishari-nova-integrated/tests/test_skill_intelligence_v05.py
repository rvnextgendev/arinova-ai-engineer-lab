import unittest
from factory.skill_intelligence import CATALOG, plan, export_skill

class SkillTests(unittest.TestCase):
    def test_unique_names(self):
        self.assertEqual(len(CATALOG), len({s.name for s in CATALOG}))

    def test_sql_routing(self):
        names = {s["name"] for s in plan("Modify existing SQL procedure")}
        self.assertTrue({"sql-development", "repository-analysis", "regression-testing", "security-review"} <= names)

    def test_rag_routing(self):
        self.assertIn("rag-development", {s["name"] for s in plan("Build RAG")})

    def test_unknown_requirement(self):
        self.assertEqual(len(plan("unrecognized")), 3)

    def test_portable_export(self):
        for s in CATALOG:
            self.assertTrue(export_skill(s.name).startswith("---\nname: "))
            self.assertEqual(len(s.manifest()["sha256"]), 64)

    def test_unknown_skill(self):
        with self.assertRaises(KeyError):
            export_skill("missing")

if __name__ == "__main__":
    unittest.main()
