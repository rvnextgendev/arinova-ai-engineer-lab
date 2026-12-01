"""Trusted, in-process provider plugins; no automatic third-party loading."""
import os
from typing import Protocol
import pluggy

class Model(Protocol):
    def answer(self, question: str, context: str) -> str: ...
class Retrieval(Protocol):
    def __call__(self, question: str, rows: list) -> list: ...
class Workflow(Protocol):
    def execute(self, scenario: str) -> list[dict]: ...

hookspec = pluggy.HookspecMarker("dishari")
hookimpl = pluggy.HookimplMarker("dishari")

class Specs:
    @hookspec
    def providers(self):
        """Return mapping of (category, name) to callable provider."""

class Registry:
    def __init__(self):
        self.manager = pluggy.PluginManager("dishari")
        self.manager.add_hookspecs(Specs)
    def register(self, plugin):
        self.manager.register(plugin)
    def catalog(self):
        result = {}
        for group in self.manager.hook.providers():
            for key, value in group.items():
                if key in result or not callable(value):
                    raise ValueError(f"Invalid or duplicate provider: {key}")
                result[key] = value
        return result
    def enabled(self, category, name):
        disabled = set(os.getenv("DISHARI_DISABLED_PROVIDERS", "").split(","))
        return f"{category}:{name}" not in disabled
    def names(self, category):
        return sorted(n for c,n in self.catalog() if c == category and self.enabled(c,n))
    def resolve(self, category, name):
        if not self.enabled(category,name):
            raise KeyError(name)
        return self.catalog()[(category,name)]

registry = Registry()

class Builtins:
    @hookimpl
    def providers(self):
        from factory.app import Extractive, Ollama, lexical
        from factory.engine import LocalWorkflow, DryRunWorkflow, rank
        return {("llm","extractive"):Extractive, ("llm","ollama"):Ollama,
                ("retrieval","lexical"):lexical, ("retrieval","local_hybrid"):rank,
                ("workflow","local"):LocalWorkflow, ("workflow","dry_run"):DryRunWorkflow}

registry.register(Builtins())
