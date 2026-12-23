"""Regenerate the domain API's GraphQL layer from a Kili backend.

    python -m codegen            rewrite src/kili/domain_api/graphql/generated
    python -m codegen --check    fail when the committed code is not what the backend gives

The schema is read by introspection, never from a file:

    KILI_CODEGEN_ENDPOINT   the GraphQL endpoint to introspect (default: pyproject.toml's)
    KILI_CODEGEN_API_KEY    an API key allowed to introspect it
"""

import argparse
import ast
import copy
import filecmp
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import toml
from ariadne_codegen.config import get_config_dict
from ariadne_codegen.main import client
from ariadne_codegen.utils import format_many
from graphql import parse

from codegen.naming import name_as_python_does
from codegen.plugin import CONFIG_FILE, load_catalog_document
from codegen.selectable import SELECTORS_FILE, keep_selectable, listed_fields

MODELS_FILE = "fragments.py"
VIEWS_FILE = "views.py"
# the modules given an `__all__`: the SDK re-exports the first four whole, as
# kili.domain_api.models, .fields, .views and .enums; the inputs stay internal
PUBLIC_FILES = (MODELS_FILE, SELECTORS_FILE, VIEWS_FILE, "enums.py", "input_types.py")
INTROSPECTION_TIMEOUT_SECONDS = 120


def main() -> int:
    """Generate the package, or compare it with the committed one."""
    parser = argparse.ArgumentParser(
        description="Regenerate the domain API's GraphQL layer from a Kili backend."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="do not write: exit 1 when the committed code differs from the generated one",
    )
    arguments = parser.parse_args()

    config = get_config_dict()
    section = config["tool"]["ariadne-codegen"]
    endpoint = os.environ.get("KILI_CODEGEN_ENDPOINT")
    if endpoint:
        section["remote_schema_url"] = endpoint
    api_key = os.environ.get("KILI_CODEGEN_API_KEY")
    if api_key:
        section["remote_schema_headers"] = {"Authorization": f"X-API-Key: {api_key}"}
    section["remote_schema_timeout"] = INTROSPECTION_TIMEOUT_SECONDS

    committed = Path(section["target_package_path"]) / section["target_package_name"]
    # generated beside the package, which is replaced only once the generation succeeded
    with tempfile.TemporaryDirectory(dir=committed.parent, prefix=".generating-") as directory:
        section["target_package_path"] = directory
        fresh = Path(directory) / section["target_package_name"]
        generate(config, fresh)
        if not arguments.check:
            if committed.exists():
                os.replace(committed, Path(directory) / "replaced")
            os.replace(fresh, committed)
            return 0
        differences = compare(committed, fresh)
    if differences:
        sys.stdout.write(
            "The generated code is not current. Run `python -m codegen` and commit the result.\n"
            + "".join(f"  {difference}\n" for difference in differences)
        )
        return 1
    sys.stdout.write("The generated code is current.\n")
    return 0


def generate(config: dict, package: Path) -> None:
    """Write the generated package in a directory that does not hold it yet."""
    package.mkdir(parents=True)
    name_as_python_does()
    client(config)
    catalog = Path(config["tool"]["ariadne-codegen"]["queries_path"])
    keep_selectable(
        package,
        listed_fields(parse(load_catalog_document(catalog))),
        toml.load(catalog.parent / CONFIG_FILE).get("selectable", {}),
    )
    add_selector_types(package / SELECTORS_FILE)
    write_views(package)
    for file_name in PUBLIC_FILES:
        declare_public_names(package / file_name)
    check_importable(package)


_IMPORT_EVERY_MODULE = """
import importlib
import importlib.util
import pathlib
import sys

directory = pathlib.Path(sys.argv[1])
spec = importlib.util.spec_from_file_location(
    "generated_candidate", directory / "__init__.py", submodule_search_locations=[str(directory)]
)
package = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = package
spec.loader.exec_module(package)
for path in sorted(directory.glob("*.py")):
    if path.stem != "__init__":
        importlib.import_module(f"generated_candidate.{path.stem}")
"""


def check_importable(package: Path) -> None:
    """Import every module of the generated package, in an interpreter of its own.

    Raises:
        RuntimeError: a module does not import: the package must not replace the committed one.
    """
    result = subprocess.run(
        [sys.executable, "-c", _IMPORT_EVERY_MODULE, str(package)],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"The generated package does not import:\n{result.stderr}")


def add_selector_types(path: Path) -> None:
    """Name, for each type, what its selection accepts: `AssetSelector`, `LabelSelector`...

    It is the annotation ariadne-codegen gives the `fields()` method of the type's selectors,
    which the SDK's own signatures need too.
    """
    module = ast.parse(path.read_text(encoding="utf-8"))
    aliases: list[ast.stmt] = []
    for node in module.body:
        if not isinstance(node, ast.ClassDef) or not node.name.endswith("Fields"):
            continue
        for statement in node.body:
            if isinstance(statement, ast.FunctionDef) and statement.name == "fields":
                assert statement.args.vararg is not None
                assert statement.args.vararg.annotation is not None
                aliases.append(
                    ast.Assign(
                        targets=[ast.Name(id=f"{node.name[: -len('Fields')]}Selector")],
                        value=_ForwardReferences().visit(
                            copy.deepcopy(statement.args.vararg.annotation)
                        ),
                        lineno=0,
                    )
                )
    module.body.extend(aliases)
    code = ast.unparse(ast.fix_missing_locations(module))
    path.write_text(format_many([code], remove_unused_imports=False)[0], encoding="utf-8")


def write_views(package: Path) -> None:
    """Write the base view of each object of the catalog: `AssetView`, `LabelView`..."""
    fragments = ast.parse((package / MODELS_FILE).read_text(encoding="utf-8"))
    names = sorted(node.name for node in fragments.body if isinstance(node, ast.ClassDef))
    lines = [
        "from kili.domain_api.graphql.views import View",
        f"from .{Path(MODELS_FILE).stem} import {', '.join(names)}",
    ]
    for name in names:
        lines += [
            f"class {name}View(View):",
            f'    """Base of the views of {name}: subclass it, and list the fields to fetch."""',
            f"    __entity__ = {name}",
        ]
    code = format_many(["\n".join(lines) + "\n"], remove_unused_imports=False)[0]
    (package / VIEWS_FILE).write_text(code, encoding="utf-8")


def declare_public_names(path: Path) -> None:
    """Give the module an `__all__` of what it defines, for the modules that re-export it."""
    module = ast.parse(path.read_text(encoding="utf-8"))
    names = sorted(
        name
        for node in module.body
        for name in (
            [node.name]
            if isinstance(node, ast.ClassDef)
            else [target.id for target in node.targets if isinstance(target, ast.Name)]
            if isinstance(node, ast.Assign)
            else []
        )
        if not name.startswith("_")
    )
    code = path.read_text(encoding="utf-8") + f"\n__all__ = {names!r}\n"
    path.write_text(format_many([code], remove_unused_imports=False)[0], encoding="utf-8")


class _ForwardReferences(ast.NodeTransformer):
    """Turn the quoted class names of an annotation into the classes, defined by then."""

    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        """A forward reference, written as a string."""
        if isinstance(node.value, str):
            return ast.copy_location(ast.Name(id=node.value, ctx=ast.Load()), node)
        return node

    def visit_Name(self, node: ast.Name) -> ast.AST:  # pylint: disable=invalid-name
        """Ariadne-codegen writes a forward reference as a name holding the quotes."""
        return ast.copy_location(ast.Name(id=node.id.strip('"'), ctx=ast.Load()), node)


def compare(committed: Path, fresh: Path) -> list[str]:
    """The files that differ between the two packages, one line each."""
    comparison = filecmp.dircmp(committed, fresh, ignore=["__pycache__"])
    return [
        *(f"{name}: no longer generated" for name in comparison.left_only),
        *(f"{name}: missing" for name in comparison.right_only),
        *(f"{name}: differs" for name in comparison.diff_files),
    ]


if __name__ == "__main__":
    sys.exit(main())
