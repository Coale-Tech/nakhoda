# Copyright (c) 2026, Nakhoda and contributors
# For license information, please see license.txt
"""Shared AST helpers for the static guard tests.

Tree-shape checks: they run on a bare interpreter, no bench. A directory that does not
exist yet (`nakhoda/api/intelligence` before the domains are ported) scans as empty, so
a guard never fails for the absence of the thing it guards.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent  # .../nakhoda/nakhoda
REPO = PACKAGE.parent

#: Where ported intelligence code lives. The api half does not exist until the domains land.
INTELLIGENCE_DIRS = (PACKAGE / "intelligence", PACKAGE / "api" / "intelligence")


def python_files(*roots: Path) -> list[Path]:
	"""Every `.py` under the given roots; a missing root contributes nothing."""
	return sorted(p for root in roots if root.exists() for p in root.rglob("*.py"))


def package_files() -> list[Path]:
	"""Nakhoda's own code: tests are excluded, patches are not."""
	return [p for p in python_files(PACKAGE) if "tests" not in p.relative_to(PACKAGE).parts]


def module_name(path: Path) -> str:
	parts = list(path.relative_to(REPO).with_suffix("").parts)
	if parts[-1] == "__init__":
		parts.pop()
	return ".".join(parts)


def dotted(node: ast.AST) -> str | None:
	"""`frappe.db.sql` for the func of `frappe.db.sql(...)`; None for anything non-trivial."""
	parts = []
	while isinstance(node, ast.Attribute):
		parts.append(node.attr)
		node = node.value
	if isinstance(node, ast.Name):
		parts.append(node.id)
		return ".".join(reversed(parts))
	return None


@dataclass(frozen=True)
class Call:
	path: Path
	module: str
	qualname: str  # enclosing function/class chain, `<module>` at top level
	name: str  # dotted callee
	node: ast.Call

	@property
	def lineno(self) -> int:
		return self.node.lineno

	@property
	def where(self) -> str:
		return f"{self.module}:{self.lineno} ({self.qualname})"


def calls(path: Path) -> Iterator[Call]:
	"""Every call in `path` with its enclosing qualname, in source order."""
	return calls_in(path.read_text(encoding="utf-8"), path, module_name(path))


def calls_in(source: str, path: Path, module: str) -> Iterator[Call]:
	"""`calls` for source text, so a guard can be shown to catch a known-bad snippet."""
	tree = ast.parse(source, filename=str(path))
	found: list[Call] = []

	def visit(node: ast.AST, scope: tuple[str, ...]) -> None:
		for child in ast.iter_child_nodes(node):
			inner = scope
			if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
				inner = (*scope, child.name)
			if isinstance(child, ast.Call):
				name = dotted(child.func)
				if name:
					found.append(Call(path, module, ".".join(scope) or "<module>", name, child))
			visit(child, inner)

	visit(tree, ())
	return iter(sorted(found, key=lambda c: (c.lineno, c.node.col_offset)))


def first_string(node: ast.Call) -> str | None:
	"""The first positional argument when it is a string literal."""
	if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
		return node.args[0].value
	return None
