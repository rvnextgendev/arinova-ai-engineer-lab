import unittest
from factory.skill_intelligence import discover, plan, export_skill

class AngularSkillTests(unittest.TestCase):
    def test_physical_skill_discovery(self):
        skill = next(s for s in discover() if s.name == "angular-development")
        self.assertEqual(skill.version, "1.0.0")
        self.assertIn("angular", skill.tags)
        self.assertIn("WCAG", export_skill(skill.name))

    def test_new_angular_application(self):
        names = {s["name"] for s in plan("Build a new Angular 20 application")}
        self.assertTrue({"angular-development", "requirement-engineering", "regression-testing", "security-review"} <= names)

    def test_existing_angular_application(self):
        names = {s["name"] for s in plan("Modify existing Angular repository using TypeScript")}
        self.assertTrue({"angular-development", "repository-analysis"} <= names)

    def test_unrelated_python_application(self):
        self.assertNotIn("angular-development", {s["name"] for s in plan("Build a Python calculator")})
