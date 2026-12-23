"""Leave, in the generated selectors, only what a caller may select.

ariadne-codegen writes a selector for each field of the schema it is given, and a builder for
each of its root fields. That schema also holds what only the operations of the catalog read:
the fields no fragment lists, the objects that have no fragment, the root fields no selection
starts from. Those are taken out of the generated modules here, so that a field an operation
reads for the SDK's own use, a credential for instance, cannot be selected by a caller.
"""

import ast
from pathlib import Path
from typing import Optional

from ariadne_codegen.utils import format_many
from graphql import DocumentNode, FieldNode, FragmentDefinitionNode

SELECTORS_FILE = "custom_fields.py"
LEAVES_FILE = "custom_typing_fields.py"
# the module that builds the root fields of each root type
ROOT_FILES = {"Query": "custom_queries.py", "Mutation": "custom_mutations.py"}
SELECTORS_SUFFIX = "Fields"
LEAF_SUFFIX = "GraphQLField"
# what ariadne-codegen writes in a class of selectors beside the selectors
SELECTION_METHODS = frozenset({"fields", "alias"})


def listed_fields(document: DocumentNode) -> dict[str, set[str]]:
    """The fields the fragment of each type lists: what a caller may select on it."""
    return {
        definition.type_condition.name.value: {
            selection.name.value
            for selection in definition.selection_set.selections
            if isinstance(selection, FieldNode)
        }
        for definition in document.definitions
        if isinstance(definition, FragmentDefinitionNode)
    }


def keep_selectable(
    package: Path, listed: dict[str, set[str]], selectable: dict[str, dict[str, list[str]]]
) -> None:
    """Rewrite the generated selectors and root builders with what a caller may select."""
    selectors = _read(package / SELECTORS_FILE)
    selectors.body = [
        node
        for node in selectors.body
        if not isinstance(node, ast.ClassDef) or _type_of(node, SELECTORS_SUFFIX) in listed
    ]
    for node in selectors.body:
        if isinstance(node, ast.ClassDef):
            _keep_listed_selectors(node, listed[node.name[: -len(SELECTORS_SUFFIX)]])
    _write(package / SELECTORS_FILE, selectors)

    leaves = _read(package / LEAVES_FILE)
    leaves.body = [
        node
        for node in leaves.body
        if not isinstance(node, ast.ClassDef) or _type_of(node, LEAF_SUFFIX) in listed
    ]
    _write(package / LEAVES_FILE, leaves)

    for root, file_name in ROOT_FILES.items():
        path = package / file_name
        if not path.exists():
            continue
        root_fields = set(selectable.get(root, {}))
        if not root_fields:
            path.unlink()
            continue
        module = _read(path)
        for node in module.body:
            if isinstance(node, ast.ClassDef) and node.name == root:
                node.body = [
                    statement for statement in node.body if _api_name(statement) in root_fields
                ]
        _write(path, module)


def _type_of(class_def: ast.ClassDef, suffix: str) -> Optional[str]:
    """The type of the API a generated class is about, when its name ends with the suffix."""
    return class_def.name[: -len(suffix)] if class_def.name.endswith(suffix) else None


def _keep_listed_selectors(class_def: ast.ClassDef, listed: set[str]) -> None:
    """Keep the selectors of the listed fields, and what `fields()` accepts in step with them."""
    kept: list[ast.stmt] = []
    accepted = {class_def.name[: -len(SELECTORS_SUFFIX)] + LEAF_SUFFIX}
    for statement in class_def.body:
        is_selection_method = (
            isinstance(statement, ast.FunctionDef) and statement.name in SELECTION_METHODS
        )
        if is_selection_method or _api_name(statement) in listed:
            kept.append(statement)
            if isinstance(statement, ast.FunctionDef) and not is_selection_method:
                assert statement.returns is not None
                accepted.add(_class_name(statement.returns))
    class_def.body = kept
    for statement in kept:
        if isinstance(statement, ast.FunctionDef) and statement.name == "fields":
            assert statement.args.vararg is not None
            annotation = statement.args.vararg.annotation
            if isinstance(annotation, ast.Subscript) and isinstance(annotation.slice, ast.Tuple):
                elements = [
                    element for element in annotation.slice.elts if _class_name(element) in accepted
                ]
                if len(elements) == 1:
                    # a Union of one type is that type
                    statement.args.vararg.annotation = elements[0]
                else:
                    annotation.slice.elts = elements


def _api_name(statement: ast.stmt) -> Optional[str]:
    """The field of the API a generated selector or root builder is for."""
    if isinstance(statement, (ast.Assign, ast.AnnAssign)):
        calls = [statement.value] if isinstance(statement.value, ast.Call) else []
    elif isinstance(statement, ast.FunctionDef):
        calls = [
            node.value
            for node in ast.walk(statement)
            if isinstance(node, ast.Return) and isinstance(node.value, ast.Call)
        ]
    else:
        return None
    for call in calls:
        named = [keyword.value for keyword in call.keywords if keyword.arg == "field_name"]
        for argument in [*call.args[:1], *named]:
            if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
                return argument.value
    return None


def _class_name(annotation: ast.expr) -> str:
    """The class an annotation names, which ariadne-codegen may write between quotes."""
    if isinstance(annotation, ast.Constant):
        return str(annotation.value)
    assert isinstance(annotation, ast.Name)
    return annotation.id.strip('"')


def _read(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def _write(path: Path, module: ast.Module) -> None:
    """Write a module, without the imports of what was taken out of it or of the others."""
    code = [node for node in module.body if not isinstance(node, (ast.Import, ast.ImportFrom))]
    used = {
        name
        for statement in code
        for node in ast.walk(statement)
        for name in (
            [node.id.strip('"')]
            if isinstance(node, ast.Name)
            else [node.value]
            if isinstance(node, ast.Constant) and isinstance(node.value, str)
            else []
        )
    }
    for node in module.body:
        if isinstance(node, ast.ImportFrom):
            node.names = [alias for alias in node.names if (alias.asname or alias.name) in used]
    module.body = [
        node for node in module.body if not (isinstance(node, ast.ImportFrom) and not node.names)
    ]
    source = ast.unparse(ast.fix_missing_locations(module))
    path.write_text(format_many([source], remove_unused_imports=False)[0], encoding="utf-8")
