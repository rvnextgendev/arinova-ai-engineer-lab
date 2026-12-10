import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import HTTPException
from factory import failure_intelligence as f

class FallbackApprovalTests(unittest.TestCase):
    def test_new_skill_requires_approval_and_write_flag(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with patch.object(f,"ROOT",root/"skills"), patch.object(f,"root",return_value=root), patch.dict("os.environ",{"DISHARI_LEARNING_CAPTURE":"1","DISHARI_LEARNING_V06":"1","DISHARI_SKILL_FILE_WRITE":"0"}):
                ident=f.capture("unknown","codegen")
                proposal=f.fallback_propose(ident,f.Mapping(category="lifecycle",skill="worker-lifecycle-test",new_skill=True,lesson="Close worker handles before cleanup.",tags=["worker"],description="Worker lifecycle"))
                self.assertEqual(proposal["fallback"]["state"],"pending_approval")
                with self.assertRaises(HTTPException): f.fallback_apply(ident)
                f.fallback_decision(ident,f.Decision(reviewer="QA",approve=True))
                with self.assertRaises(HTTPException): f.fallback_apply(ident)
                with patch.dict("os.environ",{"DISHARI_SKILL_FILE_WRITE":"1"}):
                    result=f.fallback_apply(ident)
                self.assertEqual(result["fallback"]["state"],"applied")
                self.assertIn("version: 1.0.0",(root/"skills"/"worker-lifecycle-test"/"SKILL.md").read_text())
