import unittest
from factory import engine_policy as p
class PolicyTests(unittest.TestCase):
    def test_existing(self):
        self.assertEqual(p.order("auto","existing")[0],"aider")
        self.assertNotIn("direct",p.order("auto","existing"))
    def test_new(self):
        self.assertEqual(p.order("auto","new")[0],"direct")
    def test_disabled(self):
        self.assertEqual(p.order("opencode","existing",False),["opencode"])
    def test_invalid(self):
        with self.assertRaises(ValueError): p.order("direct","existing")
