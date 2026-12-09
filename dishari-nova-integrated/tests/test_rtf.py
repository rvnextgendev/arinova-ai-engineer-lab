import json
import pytest
from factory.rtf import normalize, generation_prompt, RTF
from factory.codegen import Requirement

def valid():
    return dict(role="Developer", task="Build HR API without deleting data",
                format=["Source code", "Tests"], clarifications=[])

def test_conversion_preserves_original():
    original = "Build HR API without deleting data"
    def complete(prompt, model):
        assert original in prompt
        assert model == "test-model"
        return json.dumps(valid())
    spec = normalize(original, "test-model", complete)
    assert spec.role == "Developer"
    assert original in generation_prompt(original, spec)

def test_retry_invalid_json():
    responses = iter(["not JSON", json.dumps(valid())])
    assert normalize("Build HR API", "test", lambda *_: next(responses)).task

def test_invalid_schema_rejected():
    with pytest.raises(ValueError):
        normalize("Build HR API", "test", lambda *_: '{"role":"Developer"}')

def test_clarification_blocks_generation():
    spec = RTF(**{**valid(), "clarifications": ["Which database?"]})
    with pytest.raises(ValueError):
        generation_prompt("Build HR API", spec)

def test_legacy_request_defaults_to_disabled():
    assert Requirement(requirements="Build HR API").normalize_rtf is False

def test_blank_requirement_rejected():
    with pytest.raises(ValueError):
        normalize("   ", "test", lambda *_: pytest.fail("Must not call LLM"))
