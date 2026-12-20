"""Pythonテスト分類で使う再束縛と属性の変更の検出。"""
from __future__ import annotations

import ast


def statement_bound_names(statement: ast.stmt) -> set[str]:
    names: set[str] = set()
    if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        names.add(statement.name)
    elif isinstance(statement, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
        targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
        for target in targets:
            names.update(_bound_names(target))
    elif isinstance(statement, (ast.For, ast.AsyncFor)):
        names.update(_bound_names(statement.target))
    elif isinstance(statement, (ast.With, ast.AsyncWith)):
        for item in statement.items:
            if item.optional_vars is not None:
                names.update(_bound_names(item.optional_vars))
    elif isinstance(statement, ast.Delete):
        for target in statement.targets:
            names.update(_bound_names(target))
    elif isinstance(statement, ast.Import):
        names.update(alias.asname or alias.name.split(".", 1)[0] for alias in statement.names)
    elif isinstance(statement, ast.ImportFrom):
        names.update(alias.asname or alias.name for alias in statement.names)
    return names


def _bound_names(node: ast.expr) -> set[str]:
    if isinstance(node, ast.Name):
        return {node.id}
    if isinstance(node, (ast.Tuple, ast.List)):
        names: set[str] = set()
        for element in node.elts:
            names.update(_bound_names(element))
        return names
    return set()


def mutates_unittest_attribute(
    statement: ast.stmt, unittest_names: set[str], attributes: set[str] | None = None,
) -> bool:
    targets: list[ast.expr] = []
    if isinstance(statement, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
        targets.extend(statement.targets if isinstance(statement, ast.Assign) else [statement.target])
    elif isinstance(statement, ast.Delete):
        targets.extend(statement.targets)
    return any(
        isinstance(target, ast.Attribute)
        and isinstance(target.value, ast.Name)
        and target.value.id in unittest_names
        and target.attr in (attributes if attributes is not None else {"TestCase"})
        for target in targets
    )
