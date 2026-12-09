"""Read-only organizational skill catalog pilot; no tool execution."""
from dataclasses import dataclass
import hashlib
import re

@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    version: str
    tags: tuple
    instructions: str

    def markdown(self):
        return f"---\nname: {self.name}\ndescription: {self.description}\n---\n\n{self.instructions}\n"

    def manifest(self):
        return {"name": self.name, "description": self.description,
                "version": self.version, "tags": self.tags,
                "sha256": hashlib.sha256(self.markdown().encode()).hexdigest()}

CATALOG = (
    Skill("requirement-engineering", "Define requirements and acceptance criteria.", "1.0.0", ("requirement", "rtf"), "Define role, task, format, constraints and measurable acceptance criteria."),
    Skill("repository-analysis", "Analyze existing application dependencies.", "1.0.0", ("existing", "repository"), "Inspect repository instructions, dependencies and impacted files before editing."),
    Skill("sql-development", "Modify SQL safely.", "1.0.0", ("sql", "database"), "Inspect schema and business rules; preserve unrelated logic; test boundary dates and rollback."),
    Skill("dotnet-development", "Build .NET applications.", "1.0.0", ("dotnet", "csharp"), "Follow repository conventions; validate build, API contracts and unit tests."),
    Skill("python-development", "Build Python applications.", "1.0.0", ("python", "fastapi"), "Use typed interfaces, bounded timeouts and automated tests."),
    Skill("rag-development", "Build evidence-grounded retrieval.", "1.0.0", ("rag", "genai", "vector"), "Validate retrieval, citations, abstention and prompt injection resistance."),
    Skill("regression-testing", "Validate changes before delivery.", "1.0.0", ("test", "regression"), "Run authorized tests; record actual results; block delivery on failure or missing evidence."),
    Skill("security-review", "Review security and permissions.", "1.0.0", ("security", "guardrails"), "Check secrets, authorization and dependencies; never bypass execution policy."),
    Skill("engineering-learning", "Propose improvements from verified failures.", "1.0.0", ("learning", "failure"), "Record sanitized evidence and root cause; test proposed changes and obtain approval before publication."),
)

def plan(requirement):
    words = set(re.findall(r"[a-z0-9]+", requirement.lower()))
    mandatory = {"requirement-engineering", "regression-testing", "security-review"}
    return [s.manifest() for s in CATALOG if s.name in mandatory or words.intersection(s.tags)]

def export_skill(name):
    for skill in CATALOG:
        if skill.name == name:
            return skill.markdown()
    raise KeyError(name)
