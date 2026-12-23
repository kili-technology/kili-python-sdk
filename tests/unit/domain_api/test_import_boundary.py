"""The domain API stands on its own: it reaches the legacy client by no import."""

import ast
import subprocess
import sys
from pathlib import Path

import pytest

SOURCES = Path(__file__).parents[3] / "src"

# the legacy client, and the layers that only it uses
LEGACY = (
    "kili.client",
    "kili.presentation",
    "kili.entrypoints",
    "kili.use_cases",
    "kili.adapters.kili_api_gateway",
    "kili.services",
)
# the parts of the legacy layers that call nothing: types, and the reading of a label's content
STANDALONE = ("kili.services.types", "kili.services.label_data_parsing")

ENTRY_POINTS = ("kili.client_domain", "kili.domain_api")


def _is_under(module: str, packages: tuple[str, ...]) -> bool:
    return any(module == package or module.startswith(package + ".") for package in packages)


def _file_of(module: str):
    path = SOURCES.joinpath(*module.split("."))
    if path.with_suffix(".py").is_file():
        return path.with_suffix(".py")
    if (path / "__init__.py").is_file():
        return path / "__init__.py"
    return None


def _imports_of(module: str) -> set[str]:
    """The modules of the SDK a module imports, wherever in its code, its packages included."""
    file = _file_of(module)
    assert file is not None, module
    package = module if file.name == "__init__.py" else module.rpartition(".")[0]
    imported: set[str] = set()
    for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parent = package.split(".")[: len(package.split(".")) - node.level + 1]
                base = ".".join([*parent, base] if base else parent)
            imported.add(base)
            # `from package import name` imports the module `package.name` when it is one
            imported.update(f"{base}.{alias.name}" for alias in node.names)
    modules = set()
    for name in imported:
        if not _is_under(name, ("kili",)) or _file_of(name) is None:
            continue
        parts = name.split(".")
        # importing a module runs the `__init__` of each package it is in
        packages = (".".join(parts[:end]) for end in range(1, len(parts) + 1))
        modules.update(package for package in packages if _file_of(package) is not None)
    modules.discard(module)
    return modules


def _reachable() -> dict[str, str]:
    """Each module of the SDK the domain API imports, with the module that imports it."""
    importer: dict[str, str] = {entry: "" for entry in ENTRY_POINTS}
    to_visit = list(ENTRY_POINTS)
    while to_visit:
        module = to_visit.pop()
        for imported in _imports_of(module):
            if imported not in importer:
                importer[imported] = module
                to_visit.append(imported)
    return importer


def _chain(module: str, importer: dict[str, str]) -> str:
    chain = [module]
    while importer[chain[-1]]:
        chain.append(importer[chain[-1]])
    return " <- ".join(chain)


def test_the_domain_api_imports_nothing_of_the_legacy_client():
    importer = _reachable()

    legacy = sorted(
        module
        for module in importer
        if _is_under(module, LEGACY)
        and not _is_under(module, STANDALONE)
        and module != "kili.services"  # the package of the standalone parts: see the next test
    )

    assert not legacy, "the domain API imports the legacy client:\n" + "\n".join(
        _chain(module, importer) for module in legacy
    )


def test_the_package_of_the_standalone_services_imports_nothing():
    assert _imports_of("kili.services") == set()


@pytest.mark.parametrize("entry_point", ENTRY_POINTS)
def test_importing_the_domain_api_loads_nothing_of_the_legacy_client(entry_point):
    script = (
        "import sys, warnings\n"
        "warnings.simplefilter('ignore')\n"
        f"import {entry_point}\n"
        f"legacy = {LEGACY!r}\n"
        f"standalone = {STANDALONE!r} + ('kili.services',)\n"
        "under = lambda m, ps: any(m == p or m.startswith(p + '.') for p in ps)\n"
        "print('\\n'.join(sorted(m for m in sys.modules"
        " if under(m, legacy) and not (m == 'kili.services' or under(m, standalone[:2])))))\n"
    )

    loaded = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, check=True
    ).stdout.split()

    assert loaded == []
