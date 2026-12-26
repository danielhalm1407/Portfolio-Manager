"""The shared parts named in the project skills must exist.

``strategy-simulation`` and ``figure-conventions`` send every new piece of work to named functions,
written as ``path/file.py::name``. A rename would leave them pointing at nothing, and new work would
go back to writing its own copy, so this test names the stale reference instead.
"""

import ast
import re

import pytest

from portutils.utils.config import PROJECT_ROOT

SKILLS = PROJECT_ROOT / ".claude" / "skills"
REFERENCES = [(skill, path, name) for skill in ("strategy-simulation", "figure-conventions")
              for path, name in re.findall(r"`([\w/]+\.py)::(\w+)`",
                                           (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8"))]


@pytest.mark.parametrize("skill", ["markdown-formatting", "publish-writing-style",
                                   "learn-writing-style", "strategy-simulation", "figure-conventions"])
def test_codex_uses_shared_skill(skill):
    # Codex discovers the name and description before it opens the instructions.
    # Keep that trigger and the link to the authoritative document in sync.
    shared = SKILLS / skill / "SKILL.md"
    entry = PROJECT_ROOT / ".agents" / "skills" / skill / "SKILL.md"
    text = entry.read_text(encoding="utf8")
    assert text.split("---")[1].strip() == shared.read_text(encoding="utf8").split("---")[1].strip()
    assert (entry.parent / re.search(r"\]\(([^)]+)\)", text)[1]).resolve() == shared.resolve()


def test_the_skills_name_shared_parts():
    assert len(REFERENCES) > 15


@pytest.mark.parametrize("skill, path, name", sorted(set(REFERENCES)))
def test_reference_exists(skill, path, name):
    file = PROJECT_ROOT / path
    assert file.exists(), f"{skill}: {path} is gone"
    defined = {n.name for n in ast.parse(file.read_text(encoding="utf-8")).body
               if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    assert name in defined, f"{skill}: {path} no longer defines {name}"
