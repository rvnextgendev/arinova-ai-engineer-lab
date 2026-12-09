"""Read-only skill catalog and advisory routing; never executes tools."""
import re
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/skills", tags=["skills"])

class Skill(BaseModel):
    id: str
    version: str = "1.0.0"
    description: str
    instructions: tuple[str, ...]
    validation: tuple[str, ...]
    keywords: tuple[str, ...] = ()

def skill(id, description, keywords, instructions, validation):
    return Skill(id=id, description=description, keywords=tuple(keywords),
                 instructions=tuple(instructions), validation=tuple(validation))

CATALOG = (
    skill("rtf", "Structure requirements", [], ["Preserve explicit constraints", "Identify ambiguities"], ["Review requirements"]),
    skill("python", "Python development", ["python", "fastapi", "django", "playwright"], ["Follow project conventions", "Validate inputs"], ["Run Python tests"]),
    skill("dotnet", ".NET development", [".net", "asp.net", "c#", "dotnet"], ["Preserve architecture", "Use dependency injection"], ["Build and run .NET tests"]),
    skill("angular", "Angular frontend", ["angular"], ["Reuse components", "Validate forms"], ["Build and test UI"]),
    skill("rag", "Retrieval augmented generation", ["rag", "chatbot", "semantic search", "pgvector", "embedding"], ["Retrieve evidence", "Cite sources and abstain when needed"], ["Evaluate retrieval and grounding"]),
    skill("database", "Database development", ["postgresql", "sqlite", "sql server", "database", "pgvector"], ["Use parameterized queries", "Plan migrations"], ["Test migrations and queries"]),
    skill("modernization", "Legacy modernization", ["legacy", "upgrade", "modernize", "migration"], ["Inspect existing behavior", "Plan incremental changes"], ["Run regression tests"]),
    skill("testing", "Testing", [], ["Cover success and failure paths"], ["Run applicable tests"]),
    skill("security", "Security review", [], ["Review trust boundaries and secrets"], ["Enforce backend authorization"]),
    skill("documentation", "Documentation", [], ["Document setup and limitations"], ["Review accuracy"]),
    skill("delivery", "Delivery planning", [], ["Resolve destination through authorized policy only"], ["Require approval and passing gates"]),
)

class RouteRequest(BaseModel):
    requirement: str = Field(min_length=1, max_length=4000)

def route(requirement: str):
    if not requirement.strip():
        raise ValueError("Enter a requirement")
    selected = []
    for item in CATALOG:
        matches = [k for k in item.keywords if re.search(r"(?<!\w)" + re.escape(k) + r"(?!\w)", requirement, re.I)]
        if not item.keywords or matches:
            selected.append({"skill": item.model_dump(), "reason": "Matched: " + ", ".join(matches) if matches else "Baseline engineering guidance"})
    return {"mode": "rule_based_advisory", "selected": selected,
            "needs_review": True, "technology_unspecified": not any(x["skill"]["keywords"] for x in selected),
            "execution_enabled": False}

@router.get("/catalog")
def catalog():
    return list(CATALOG)

@router.post("/route")
def route_endpoint(request: RouteRequest):
    try:
        return route(request.requirement)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
