"""ariadne-codegen plugin: generate the domain API's GraphQL layer from the catalog only."""

import ast
from pathlib import Path
from typing import Any

import toml
from ariadne_codegen.plugins.base import Plugin
from graphql import FragmentDefinitionNode, GraphQLEnumType, GraphQLSchema, parse

from codegen.curation import (
    add_selectable,
    check_added_fields,
    check_catalog,
    collect_usage,
    curate_schema,
)

CONFIG_FILE = "catalog.toml"
RUNTIME_MODULE = "kili.domain_api.graphql.partial"
PARTIAL_MODEL = "PartialModel"
INPUT_MODEL = "InputModel"
JSON_TYPE = "JsonObject"
NOT_SELECTED = "NOT_SELECTED"
OPEN_ENUM = "OpenEnum"


def load_catalog_document(catalog_path: Path) -> str:
    """The catalog's GraphQL documents, in one string."""
    return "\n".join(
        path.read_text(encoding="utf-8") for path in sorted(catalog_path.rglob("*.graphql"))
    )


class CatalogPlugin(Plugin):
    """Curates the schema to the catalog, and makes the fragment models partial."""

    def __init__(self, schema: GraphQLSchema, config_dict: dict) -> None:
        super().__init__(schema, config_dict)
        catalog_path = Path(config_dict["tool"]["ariadne-codegen"]["queries_path"])
        self.document = parse(load_catalog_document(catalog_path))
        config = toml.load(catalog_path.parent / CONFIG_FILE)
        self.input_fields: dict[str, list[str]] = config.get("inputs", {})
        self.json_fields: dict[str, list[str]] = config.get("json_fields", {})
        self.selectable: dict[str, dict[str, list[str]]] = config.get("selectable", {})
        self.added_fields: dict[str, list[str]] = config.get("added_fields", {})
        self.fragment_names = {
            definition.name.value
            for definition in self.document.definitions
            if isinstance(definition, FragmentDefinitionNode)
        }

    def process_schema(self, schema: GraphQLSchema) -> GraphQLSchema:
        """Keep of the schema what the catalog uses."""
        check_catalog(schema, self.document)
        check_added_fields(schema, self.added_fields)
        usage = collect_usage(schema, self.document)
        add_selectable(schema, usage, self.selectable, self.fragment_names)
        return curate_schema(schema, usage, self.input_fields)

    def generate_fragments_module(
        self, module: ast.Module, fragments_definitions: dict[str, FragmentDefinitionNode]
    ) -> ast.Module:
        """Turn the fragment classes into the partial models of the catalog's types."""
        nested = _nested_classes(module, set(fragments_definitions))
        module.body = [
            node
            for node in module.body
            if not (isinstance(node, ast.ClassDef) and node.name in nested)
            and not _is_rebuild_of(node, nested)
            and not _is_its_own_subclass(node)
        ]
        _RenameReferences(nested).visit(module)
        _define_before_use(module)
        for node in module.body:
            if isinstance(node, ast.ClassDef):
                _make_partial(node, self.json_fields.get(node.name, []))
        _PythonNamesInConstructors().visit(module)
        module.body.insert(
            0,
            ast.ImportFrom(
                module=RUNTIME_MODULE,
                names=[
                    ast.alias(name=NOT_SELECTED),
                    ast.alias(name=JSON_TYPE),
                    ast.alias(name=PARTIAL_MODEL),
                ],
                level=0,
            ),
        )
        return ast.fix_missing_locations(module)

    def generate_inputs_module(self, module: ast.Module) -> ast.Module:
        """Make the input models take their fields by their Python names, and plain lists.

        They get the base of the inputs, which can name the fields to send as null.
        """
        _PythonNamesInConstructors().visit(module)
        _ListsWithoutNullItems().visit(module)
        for node in module.body:
            if isinstance(node, ast.ClassDef):
                _replace_base(node, INPUT_MODEL)
        module.body = [
            ast.ImportFrom(module=RUNTIME_MODULE, names=[ast.alias(name=INPUT_MODEL)], level=0)
            if isinstance(node, ast.ImportFrom) and node.module == "base_model"
            else node
            for node in module.body
        ]
        return ast.fix_missing_locations(module)

    def generate_enum(self, class_def: ast.ClassDef, enum_type: GraphQLEnumType) -> ast.ClassDef:
        """Make the enum accept the values a more recent Kili may return."""
        class_def.bases = [ast.Name(id=OPEN_ENUM, ctx=ast.Load())]
        return class_def

    def generate_enums_module(self, module: ast.Module) -> ast.Module:
        """Import the base of the enums."""
        if any(isinstance(node, ast.ClassDef) for node in module.body):
            module.body.insert(
                0, ast.ImportFrom(module=RUNTIME_MODULE, names=[ast.alias(name=OPEN_ENUM)], level=0)
            )
        return ast.fix_missing_locations(module)

    def generate_init_import(self, import_: ast.ImportFrom) -> ast.ImportFrom:
        """Leave out of the package's exports the nested classes the fragments module dropped."""
        if import_.module == "fragments":
            import_.names = [name for name in import_.names if name.name in self.fragment_names]
        return import_


def _nested_classes(module: ast.Module, fragments: set[str]) -> dict[str, str]:
    """Map the empty subclass ariadne writes for a field typed by a fragment to that fragment.

    `labels { ...Label }` in the fragment Asset gives `class AssetLabels(Label): pass`: the
    field is typed with Label itself instead.
    """
    nested: dict[str, str] = {}
    for node in module.body:
        if (  # pylint: disable=too-many-boolean-expressions
            isinstance(node, ast.ClassDef)
            and node.name not in fragments
            and len(node.bases) == 1
            and isinstance(node.bases[0], ast.Name)
            and node.bases[0].id in fragments
            and all(isinstance(statement, ast.Pass) for statement in node.body)
        ):
            nested[node.name] = node.bases[0].id
    return nested


def _is_its_own_subclass(node: ast.stmt) -> bool:
    """Whether the statement is `class X(X): pass`.

    ariadne names the class of a field after its parent and the field: `edition { ...BookEdition }`
    in the fragment Book gives a second `BookEdition`, derived from the fragment of that name.
    The field is already typed with the fragment.
    """
    return (
        isinstance(node, ast.ClassDef)
        and len(node.bases) == 1
        and isinstance(node.bases[0], ast.Name)
        and node.bases[0].id == node.name
    )


def _is_rebuild_of(node: ast.stmt, class_names: dict[str, str]) -> bool:
    """Whether the statement is `<Class>.model_rebuild()` for one of the classes."""
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Call)
        and isinstance(node.value.func, ast.Attribute)
        and isinstance(node.value.func.value, ast.Name)
        and node.value.func.value.id in class_names
    )


class _RenameReferences(ast.NodeTransformer):
    """Point the annotations naming a dropped class at the fragment it stood for."""

    def __init__(self, names: dict[str, str]) -> None:
        self.names = names

    def visit_Constant(self, node: ast.Constant) -> Any:
        """A forward reference, written as a string."""
        if isinstance(node.value, str) and node.value in self.names:
            return ast.copy_location(ast.Constant(value=self.names[node.value]), node)
        return node

    def visit_Name(self, node: ast.Name) -> Any:  # pylint: disable=invalid-name
        """A reference: ariadne-codegen writes a forward one as a name holding its quotes."""
        name = node.id.strip('"')
        if name in self.names:
            return ast.copy_location(ast.Name(id=f'"{self.names[name]}"', ctx=ast.Load()), node)
        return node


def _define_before_use(module: ast.Module) -> None:
    """Order the classes so that each one follows those its fields name, and name them plainly.

    A forward reference inside `list[...]` stays a string at run time, which hides from the
    views the model a field holds.
    """
    classes = {node.name: node for node in module.body if isinstance(node, ast.ClassDef)}
    references = {
        name: [
            reference
            for node in ast.walk(class_def)
            if isinstance(node, ast.Name)
            and (reference := node.id.strip('"')) in classes
            and reference != name
        ]
        for name, class_def in classes.items()
    }
    ordered: list[str] = []

    def place(name: str, pending: tuple[str, ...] = ()) -> None:
        if name in ordered:
            return
        if name in pending:
            raise ValueError(f"the fragments of {', '.join(pending)} name each other in a cycle")
        for reference in references[name]:
            place(reference, (*pending, name))
        ordered.append(name)

    for name in classes:
        place(name)
    for class_def in classes.values():
        for node in ast.walk(class_def):
            if isinstance(node, ast.Name):
                node.id = node.id.strip('"')
    first = next(i for i, node in enumerate(module.body) if isinstance(node, ast.ClassDef))
    others = [node for node in module.body if not isinstance(node, ast.ClassDef)]
    module.body = [*others[:first], *(classes[name] for name in ordered), *others[first:]]


def _replace_base(class_def: ast.ClassDef, base_name: str) -> None:
    """Derive the class from `base_name` where ariadne derives it from its own base model."""
    class_def.bases = [
        ast.Name(id=base_name, ctx=ast.Load())
        if isinstance(base, ast.Name) and base.id == "BaseModel"
        else base
        for base in class_def.bases
    ]


def _make_partial(class_def: ast.ClassDef, json_fields: list[str]) -> None:
    """Give every field a default and the partial base, and type the JSON fields."""
    _replace_base(class_def, PARTIAL_MODEL)
    for statement in class_def.body:
        if not isinstance(statement, ast.AnnAssign) or not isinstance(statement.target, ast.Name):
            continue
        if _graphql_name(statement) in json_fields:
            statement.annotation = _ReplaceStr().visit(statement.annotation)
        # a default typed Any: a type checker refuses `id: str = None`
        default = ast.Name(id=NOT_SELECTED, ctx=ast.Load())
        if isinstance(statement.value, ast.Call):
            if not any(keyword.arg == "default" for keyword in statement.value.keywords):
                statement.value.keywords.append(ast.keyword(arg="default", value=default))
        else:
            statement.value = default


def _graphql_name(statement: ast.AnnAssign) -> str:
    """The GraphQL name of a model field: its alias, else its own name."""
    if isinstance(statement.value, ast.Call):
        for keyword in statement.value.keywords:
            if keyword.arg == "alias" and isinstance(keyword.value, ast.Constant):
                return str(keyword.value.value)
    assert isinstance(statement.target, ast.Name)
    return statement.target.id


class _PythonNamesInConstructors(ast.NodeTransformer):
    """Declare the GraphQL name of a field as its two aliases, in place of `alias`.

    A type checker gives the constructor of a model the `alias` of a field as its parameter:
    `Label(assetId=...)`. With the validation and serialization aliases, which it does not
    read, the parameter is the Python name, and the model still reads and writes GraphQL names.
    """

    def visit_Call(self, node: ast.Call) -> ast.Call:  # pylint: disable=invalid-name
        """Rewrite `Field(alias="assetId")`."""
        self.generic_visit(node)
        if not (isinstance(node.func, ast.Name) and node.func.id == "Field"):
            return node
        keywords: list[ast.keyword] = []
        for keyword in node.keywords:
            if keyword.arg == "alias":
                keywords.append(ast.keyword(arg="validation_alias", value=keyword.value))
                keywords.append(ast.keyword(arg="serialization_alias", value=keyword.value))
            else:
                keywords.append(keyword)
        node.keywords = keywords
        return node


class _ListsWithoutNullItems(ast.NodeTransformer):
    """Type `[String]` as `list[str]`, not `list[Optional[str]]`, in the input models.

    The SDK sends no null inside a list, and a `list[str]` is not a `list[Optional[str]]` for
    a type checker.
    """

    def visit_Subscript(self, node: ast.Subscript) -> ast.Subscript:  # pylint: disable=invalid-name
        """Rewrite `list[Optional[X]]`."""
        self.generic_visit(node)
        item = node.slice
        if (
            isinstance(node.value, ast.Name)
            and node.value.id == "list"
            and isinstance(item, ast.Subscript)
            and isinstance(item.value, ast.Name)
            and item.value.id == "Optional"
        ):
            node.slice = item.slice
        return node


class _ReplaceStr(ast.NodeTransformer):
    """In an annotation, the type of a JSON value in place of str."""

    def visit_Name(self, node: ast.Name) -> Any:  # pylint: disable=invalid-name
        """`str` becomes the JSON type."""
        if node.id == "str":
            return ast.copy_location(ast.Name(id=JSON_TYPE, ctx=ast.Load()), node)
        return node
