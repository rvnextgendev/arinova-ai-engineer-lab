"""Opt-in, local, versioned model-routing policies. Never routes to an unapproved provider."""
import json
import os
import re
import sqlite3
import time
from contextlib import closing
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from .model_intelligence import installed_models

MODEL_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_./:-]{0,199}")
Trigger = Literal["generation_failed", "validation_failed"]


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: str = Field(min_length=1, max_length=80)
    enabled: bool = True
    keywords: list[str] = Field(max_length=20)
    tier: Literal["instant", "medium", "high"]
    score: int = Field(ge=0, le=100)
    models: list[str] = Field(min_length=1, max_length=5)

    @field_validator("keywords")
    @classmethod
    def keywords_valid(cls, values):
        if any(not v.strip() or len(v)>100 for v in values):
            raise ValueError("Use nonempty literal keywords up to 100 characters")
        return [v.strip().casefold() for v in values]

    @field_validator("models")
    @classmethod
    def models_valid(cls, values):
        if any(not MODEL_NAME.fullmatch(v) or v == "auto" for v in values) or len(set(values)) != len(values):
            raise ValueError("Use distinct concrete local model names")
        return values


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    enabled: bool = False
    max_switches: int = Field(default=1, ge=0, le=4)
    switch_on: list[Trigger] = Field(default_factory=lambda: ["generation_failed", "validation_failed"], max_length=2)
    rules: list[Rule] = Field(min_length=1, max_length=24)

    @model_validator(mode="after")
    def check_rules(self):
        if len(set(r.name.casefold() for r in self.rules)) != len(self.rules):
            raise ValueError("Rule names must be unique")
        if not self.rules[-1].enabled or self.rules[-1].keywords or any(not r.keywords for r in self.rules[:-1]):
            raise ValueError("Last rule must be an enabled default with no keywords")
        if len(set(self.switch_on)) != len(self.switch_on):
            raise ValueError("Duplicate switch triggers")
        return self


def default_policy():
    small, coding = "llama3.2:3b", "qwen2.5-coder:7b"
    rows = [
        ("Repository and architecture", ["repository", "architecture", "modernize", "multi-file", "refactor"], "high", 85, [coding, small]),
        ("Debug and repair", ["debug", "fix", "failed", "sql procedure"], "high", 70, [coding, small]),
        ("Code generation", ["calculator", "create", "implement", "application", "generate code"], "medium", 45, [coding, small]),
        ("Text and explanation", ["explain", "translate", "correct my english", "what is"], "instant", 20, [small]),
        ("Default", [], "medium", 40, [small, coding]),
    ]
    return Policy(rules=[Rule(name=n, keywords=k, tier=t, score=s, models=m) for n,k,t,s,m in rows])


def db():
    c = sqlite3.connect(os.getenv("DISHARI_ROUTING_DB", "model-routing.db"))
    c.execute("""CREATE TABLE IF NOT EXISTS routing_versions (
        version INTEGER PRIMARY KEY, policy TEXT NOT NULL, created_at REAL NOT NULL, actor TEXT NOT NULL)""")
    return c


def current():
    with closing(db()) as c:
        row = c.execute("SELECT version,policy FROM routing_versions ORDER BY version DESC LIMIT 1").fetchone()
    return (row[0], Policy.model_validate_json(row[1])) if row else (0, default_policy())


def versions():
    with closing(db()) as c:
        return [{"version": r[0], "created_at": r[1], "actor": r[2]}
                for r in c.execute("SELECT version,created_at,actor FROM routing_versions ORDER BY version DESC LIMIT 100")]


def save(expected, policy, actor):
    with closing(db()) as c, c:
        c.execute("BEGIN IMMEDIATE")
        version = c.execute("SELECT COALESCE(MAX(version),0) FROM routing_versions").fetchone()[0]
        if version != expected:
            raise ValueError("Policy changed; reload before saving")
        c.execute("INSERT INTO routing_versions VALUES (?,?,?,?)", (version+1,policy.model_dump_json(),time.time(),actor))
    return version+1


def versioned(version):
    if version == 0:
        return default_policy()
    with closing(db()) as c:
        row = c.execute("SELECT policy FROM routing_versions WHERE version=?", (version,)).fetchone()
    if row is None:
        raise ValueError("Unknown policy version")
    return Policy.model_validate_json(row[0])


def plan(requirement, policy, available, version, fallback=True):
    """First enabled matching literal keyword wins; default is always last."""
    normalized = requirement.casefold()
    rule = next(r for r in policy.rules if r.enabled and (not r.keywords or any(
        re.search(r"(?<!\w)"+re.escape(k)+r"(?!\w)", normalized) for k in r.keywords)))
    eligible = [model for model in rule.models if model in available]
    if not eligible:
        raise ValueError("No installed model matches policy rule: "+rule.name)
    # The complete immutable candidate list is authorized with the draft.
    eligible = eligible[:1+policy.max_switches] if fallback and policy.switch_on else eligible[:1]
    return {"policy_version": version, "rule": rule.name, "tier": rule.tier, "score": rule.score,
            "configured_models": rule.models, "eligible_models": eligible, "selected_model": eligible[0],
            "switch_on": policy.switch_on if fallback else [],
            "max_switches": min(policy.max_switches,len(eligible)-1), "classifier": "ordered_literal_keywords"}


def resolve(requirement, preferred, fallback):
    """Only explicit auto requests invoke policy, disabled keeps old routing."""
    from .model_intelligence import choose_model
    version, policy = current()
    available = installed_models()
    if not policy.enabled:
        return choose_model(preferred, available), None
    route = plan(requirement, policy, available, version, fallback)
    return route["selected_model"], route


def next_model(route, active, used, reason, available):
    if not route or reason not in route["switch_on"] or used >= route["max_switches"]:
        return None
    candidates = route["eligible_models"]
    if active not in candidates:
        return None
    return next((m for m in candidates[candidates.index(active)+1:] if m in available), None)
