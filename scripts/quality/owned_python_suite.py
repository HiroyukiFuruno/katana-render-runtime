"""分割したunittestの同一ディレクトリ内の継承と入口を静的に照合する。"""
from __future__ import annotations

import ast
from pathlib import PurePosixPath

from owned_python_bindings import mutates_unittest_attribute, statement_bound_names

DEBUG_OBJECT_ENTRY = "scripts/build/cargo_capacity_guard_debug_object_ownership_test.py"
GROUPS = {
    "scripts/build/cargo_capacity_guard_state_integration_test.py": "capacity_state_cases_",
    "scripts/release/runtime_script_tool_fingerprint_inputs_test.py": "fingerprint_cases_",
    "scripts/release/local_macos_evidence_test.py": "mac_cases_",
    "scripts/release/local_macos_workflow_contract_test.py": "mac_workflow_cases_",
    "scripts/release/local_html_performance_evidence_test.py": "local_html_proof_cases_",
    "scripts/hooks/run_parallel_checks_test.py": "run_parallel_cases_",
    "scripts/hooks/local_review_test.py": "local_review_cases_",
    "scripts/release/release_workflow_contract_test.py": "release_workflow_cases_",
    "scripts/release/verify_ci_quality_evidence_test.py": "ci_quality_cases_",
    "scripts/release/verify_completed_release_context_test.py": "completed_release_cases_",
    "scripts/mermaid/native_cli_build_producer_test.py": "native_build_cases_",
    "scripts/build/cargo_capacity_guard_library_alias_ownership_test.py": "cargo_capacity_guard_library_alias_ownership_test_",
    DEBUG_OBJECT_ENTRY: "debug_object_cases_",
    "scripts/release/verify_dependency_freshness_test.py": "freshness_cases_",
    "scripts/release/produce_html_performance_evidence_test.py": "producer_",
    "scripts/release/verify_html_performance_evidence_test.py": "proof_",
    "scripts/release/html_performance_source_reuse_test.py": "source_reuse_cases_",
}

SUPPORT_MODULES = {
    "freshness_cases_": {"freshness_svg_case", "freshness_catalog_case"},
    "mac_cases_": {"mac_fixture_base"},
    "local_html_proof_cases_": {"local_html_proof_fixture"},
}

Ref = tuple[str, str]

DEBUG_OBJECT_LLVM_CLASS = "ActualLLVMFiniteTransactionTests"
DEBUG_OBJECT_DECORATOR = ast.parse(
    'unittest.skipUnless(sys.platform == "darwin" and shutil.which("cargo-sweep") and '
    'shutil.which("xcrun"), "actual LLVM finite transaction requires macOS developer tools")',
    mode="eval",
).body


def posix_condition(node: ast.expr) -> bool:
    if not isinstance(node, ast.Call) or len(node.args) != 2 or node.keywords:
        return False
    return (ast.unparse(node.func), ast.unparse(node.args[0])) in {
        ("unittest.skipIf", "os.name == 'nt'"),
        ("unittest.skipUnless", "os.name == 'posix'"),
    }


class Suite:
    def __init__(self, modules: dict[str, ast.Module], entry: str) -> None:
        self.modules = modules
        self.entry = entry
        self.reached: set[Ref] = set()
        self.active: set[Ref] = set()

    def binding(self, module: str, name: str) -> ast.stmt:
        body = self.modules[module].body
        matches = [stmt for stmt in body if name in statement_bound_names(stmt)]
        if len(matches) != 1 or any(mutates_unittest_attribute(stmt, {name}) for stmt in body):
            raise ValueError(name)
        return matches[0]

    def resolve(self, module: str, base: ast.expr) -> Ref:
        if isinstance(base, ast.Name):
            statement = self.binding(module, base.id)
            if isinstance(statement, ast.ClassDef):
                return module, base.id
            if isinstance(statement, ast.ImportFrom) and statement.module and not statement.level:
                return statement.module, next(a.name for a in statement.names if (a.asname or a.name) == base.id)
        if isinstance(base, ast.Attribute) and isinstance(base.value, ast.Name):
            alias = base.value.id
            statement = self.binding(module, alias)
            if isinstance(statement, ast.Import):
                return next(a.name for a in statement.names if (a.asname or a.name) == alias), base.attr
        raise ValueError(ast.unparse(base))

    def decorators_valid(self, ref: Ref, cls: ast.ClassDef) -> bool:
        if self.entry != PurePosixPath(DEBUG_OBJECT_ENTRY).stem:
            return all(posix_condition(node) for node in cls.decorator_list)
        if ref == (self.entry, DEBUG_OBJECT_LLVM_CLASS):
            return len(cls.decorator_list) == 1 and ast.dump(
                cls.decorator_list[0], include_attributes=False
            ) == ast.dump(DEBUG_OBJECT_DECORATOR, include_attributes=False)
        return not cls.decorator_list

    def visit(self, ref: Ref) -> None:
        if ref == ("unittest", "TestCase") or ref in self.reached:
            return
        if ref in self.active:
            raise ValueError(ref)
        self.active.add(ref)
        cls = self.binding(*ref)
        if not isinstance(cls, ast.ClassDef) or not cls.bases or cls.keywords:
            raise ValueError(ref)
        if not self.decorators_valid(ref, cls):
            raise ValueError(ref)
        for base in cls.bases:
            self.visit(self.resolve(ref[0], base))
        self.reached.add(ref)
        self.active.remove(ref)

    def check(self, prefix: str) -> set[str]:
        entry = self.entry
        for statement in self.modules[entry].body:
            if isinstance(statement, ast.ClassDef):
                self.visit((entry, statement.name))
            elif isinstance(statement, ast.ImportFrom) and (statement.module or "").startswith(prefix):
                for alias in statement.names:
                    self.binding(entry, alias.asname or alias.name)
                    if isinstance(self.binding(statement.module or "", alias.name), ast.FunctionDef):
                        continue
                    self.visit((statement.module or "", alias.name))
        if entry == PurePosixPath(DEBUG_OBJECT_ENTRY).stem:
            for name in ("DebugObjectOwnershipTests", DEBUG_OBJECT_LLVM_CLASS):
                if (entry, name) not in self.reached:
                    raise ValueError(name)
        expected = {
            (name, cls.name)
            for name, module in self.modules.items() if name.startswith(prefix)
            for cls in module.body if isinstance(cls, ast.ClassDef)
            if any(isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test")
                   for node in cls.body)
        }
        if not expected or not expected.issubset(self.reached):
            raise ValueError(expected - self.reached)
        return {module for module, _ in self.reached} | {entry}


Owner = tuple[str, frozenset[str]]


def test_owners(sources: dict[str, str]) -> tuple[dict[str, Owner], set[str]]:
    owners: dict[str, Owner] = {}
    broken: set[str] = set()
    for path, prefix in GROUPS.items():
        key = PurePosixPath(path)
        paths = {p.stem: name for name in sources if (p := PurePosixPath(name)).parent == key.parent
                 and p.suffix == ".py" and (p.stem.startswith(prefix) or name == path or
                 p.stem in SUPPORT_MODULES.get(prefix, set()))}
        if not paths:
            continue
        suite = Suite({name: ast.parse(sources[file]) for name, file in paths.items()}, key.stem)
        try:
            found = suite.check(prefix)
        except (KeyError, ValueError, StopIteration):
            broken.update(paths.values())
        else:
            for name in found:
                owners[paths[name]] = (path, frozenset(cls for mod, cls in suite.reached if name == mod))
    return owners, broken
