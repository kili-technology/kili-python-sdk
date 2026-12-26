"""Restrict a GraphQL schema to what the catalog uses.

The catalog is a set of GraphQL documents:

- one fragment per exposed type, named after it, listing the fields a caller may select;
- the operations the SDK sends.

The curated schema keeps the fields those documents select, the arguments they pass, and the
fields of input types listed in the catalog configuration. Code generated from it cannot name
anything else.

Its types, their fields and the values of its enums are ordered by name: two backends that list one
API in two orders give the same code.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import TypeVar

from graphql import (
    DirectiveDefinitionNode,
    DocumentNode,
    EnumTypeDefinitionNode,
    EnumValueDefinitionNode,
    FieldDefinitionNode,
    FieldNode,
    FragmentDefinitionNode,
    FragmentSpreadNode,
    GraphQLSchema,
    InputObjectTypeDefinitionNode,
    InputValueDefinitionNode,
    InterfaceTypeDefinitionNode,
    ListTypeNode,
    NamedTypeNode,
    NonNullTypeNode,
    NoUnusedFragmentsRule,
    ObjectTypeDefinitionNode,
    OperationDefinitionNode,
    ScalarTypeDefinitionNode,
    TypeDefinitionNode,
    TypeInfo,
    TypeInfoVisitor,
    TypeNode,
    UnionTypeDefinitionNode,
    Visitor,
    build_ast_schema,
    get_named_type,
    is_abstract_type,
    is_object_type,
    is_required_argument,
    is_union_type,
    parse,
    print_schema,
    specified_rules,
    validate,
    visit,
)

# ariadne-codegen adds this directive to the schema and reads it back from the operations
KEPT_DIRECTIVES = frozenset({"mixin"})


class CatalogError(Exception):
    """The catalog does not follow its rules, or does not match the schema."""

    def __init__(self, problems: Iterable[str]) -> None:
        self.problems = list(problems)
        super().__init__("\n".join(f"- {problem}" for problem in self.problems))


@dataclass
class Usage:
    """What the catalog documents use of a schema."""

    # type name -> names of the fields selected on it
    fields: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    # (type name, field name) -> names of the arguments passed to it
    arguments: dict[tuple[str, str], set[str]] = field(default_factory=lambda: defaultdict(set))
    # named types of the operations' variables
    variable_types: set[str] = field(default_factory=set)


def named_type(type_node: TypeNode) -> str:
    """Name of the type a type reference wraps in lists and non-nulls."""
    while isinstance(type_node, (ListTypeNode, NonNullTypeNode)):
        type_node = type_node.type
    assert isinstance(type_node, NamedTypeNode)
    return type_node.name.value


def root_type_names(schema: GraphQLSchema) -> set[str]:
    """Names of the query, mutation and subscription types."""
    roots = (schema.query_type, schema.mutation_type, schema.subscription_type)
    return {root.name for root in roots if root is not None}


def collect_usage(schema: GraphQLSchema, document: DocumentNode) -> Usage:
    """List the fields, arguments and variable types the document uses."""
    usage = Usage()
    type_info = TypeInfo(schema)

    class Collector(Visitor):
        """Records what each node of the document uses."""

        def enter_field(self, node: FieldNode, *_: object) -> None:
            """A field, and the arguments it is given."""
            parent = type_info.get_parent_type()
            if parent is None:
                return
            usage.fields[parent.name].add(node.name.value)
            for argument in node.arguments:
                usage.arguments[(parent.name, node.name.value)].add(argument.name.value)

        def enter_variable_definition(self, node, *_: object) -> None:
            """The type of a variable of an operation."""
            usage.variable_types.add(named_type(node.type))

    visit(document, TypeInfoVisitor(type_info, Collector()))
    return usage


def add_selectable(
    schema: GraphQLSchema,
    usage: Usage,
    selectable: dict[str, dict[str, list[str]]],
    listed: Iterable[str],
) -> None:
    """Add to the usage the root fields a selection may start from, with their arguments.

    `selectable` maps a root type to its fields, each with the arguments the SDK passes.
    `listed` names the types that have a fragment: the ones a selection can be made on.
    """
    listed = set(listed)
    problems: list[str] = []
    for root_name, fields in selectable.items():
        root = schema.get_type(root_name)
        if root_name not in root_type_names(schema) or not is_object_type(root):
            problems.append(f"selectable: {root_name} is not a root type of the schema")
            continue
        for field_name, argument_names in fields.items():
            root_field = root.fields.get(field_name)  # type: ignore[union-attr]
            if root_field is None:
                problems.append(f"selectable: {root_name} has no field {field_name}")
                continue
            unknown = sorted(set(argument_names) - set(root_field.args))
            if unknown:
                problems.append(
                    f"selectable: {root_name}.{field_name} has no argument {', '.join(unknown)}"
                )
            required = sorted(
                name
                for name, argument in root_field.args.items()
                if is_required_argument(argument) and name not in argument_names
            )
            if required:
                problems.append(
                    f"selectable: {root_name}.{field_name} requires {', '.join(required)}"
                )
            target = get_named_type(root_field.type)
            if is_object_type(target) and target.name not in listed:
                problems.append(
                    f"selectable: {root_name}.{field_name} returns {target.name}, which has no"
                    " fragment"
                )
            usage.fields[root_name].add(field_name)
            usage.arguments[(root_name, field_name)].update(argument_names)
    if problems:
        raise CatalogError(problems)


def check_added_fields(schema: GraphQLSchema, added: dict[str, list[str]]) -> None:
    """Raise CatalogError unless the schema has the fields the SDK adds to a selection by itself.

    `added` maps a type to those fields. They stay out of the generated code: the SDK names them,
    and no caller can select them.
    """
    problems: list[str] = []
    for type_name, field_names in added.items():
        type_ = schema.get_type(type_name)
        if not is_object_type(type_):
            problems.append(f"added_fields: {type_name} is not an object type of the schema")
            continue
        problems.extend(
            f"added_fields: {type_name} has no field {field_name}"
            for field_name in field_names
            if field_name not in type_.fields  # type: ignore[union-attr]
        )
    if problems:
        raise CatalogError(problems)


def check_catalog(schema: GraphQLSchema, document: DocumentNode) -> None:
    """Raise CatalogError unless the catalog is valid for the schema and follows its rules.

    The rules keep the selectors and the result models generated from the fragments in step:
    a field that can be selected is a field of the model, and the other way round. An operation
    reads what it needs, listed by a fragment or not.
    """
    errors = validate(
        schema, document, [rule for rule in specified_rules if rule is not NoUnusedFragmentsRule]
    )
    if errors:
        raise CatalogError(error.message for error in errors)

    problems: list[str] = []
    fragments = [d for d in document.definitions if isinstance(d, FragmentDefinitionNode)]
    operations = [d for d in document.definitions if isinstance(d, OperationDefinitionNode)]

    for fragment in fragments:
        type_name = fragment.type_condition.name.value
        if fragment.name.value != type_name:
            problems.append(
                f"fragment {fragment.name.value}: a fragment is named after its type, {type_name}"
            )
        if is_abstract_type(schema.get_type(type_name)):
            problems.append(
                f"fragment {fragment.name.value}: {type_name} is an interface or a union, which"
                " the catalog does not support"
            )
        problems.extend(_check_fragment_selections(schema, fragment))

    used = collect_usage(schema, DocumentNode(definitions=tuple(operations))).fields
    for type_name in sorted(used):
        if is_union_type(schema.get_type(type_name)):
            problems.append(f"{type_name} is a union, which the catalog does not support")

    if problems:
        raise CatalogError(problems)


def _check_fragment_selections(
    schema: GraphQLSchema, fragment: FragmentDefinitionNode
) -> list[str]:
    """A fragment lists scalar fields, and gives an object field the fragment of its type."""
    problems: list[str] = []
    type_name = fragment.type_condition.name.value
    parent = schema.get_type(type_name)
    if not is_object_type(parent):
        return problems
    for selection in fragment.selection_set.selections:
        if not isinstance(selection, FieldNode):
            problems.append(f"fragment {type_name}: only fields are listed in a fragment")
            continue
        field_name = selection.name.value
        if selection.arguments or selection.alias or selection.directives:
            problems.append(
                f"fragment {type_name}: {field_name} is listed bare, without argument, alias or"
                " directive"
            )
        target = get_named_type(parent.fields[field_name].type)  # type: ignore[union-attr]
        if selection.selection_set is None:
            continue
        nested = selection.selection_set.selections
        if (
            len(nested) != 1
            or not isinstance(nested[0], FragmentSpreadNode)
            or nested[0].name.value != target.name
        ):
            problems.append(
                f"fragment {type_name}: {field_name} selects exactly `...{target.name}`, the"
                " fragment of its type"
            )
    return problems


def curate_schema(  # pylint: disable=too-many-branches
    schema: GraphQLSchema, usage: Usage, input_fields: dict[str, list[str]]
) -> GraphQLSchema:
    """Build the schema holding only what `usage` names and the listed input fields."""
    printed = parse(print_schema(schema))
    definitions = {
        definition.name.value: definition
        for definition in printed.definitions
        if isinstance(definition, TypeDefinitionNode)
    }
    problems: list[str] = []
    kept: dict[str, TypeDefinitionNode] = {}
    reachable: set[str] = set(usage.variable_types)

    interfaces = {
        name for name in usage.fields if isinstance(definitions[name], InterfaceTypeDefinitionNode)
    }
    used = {name: set(field_names) for name, field_names in usage.fields.items()}
    for type_name, definition in definitions.items():
        # every object of a kept interface stays, so that the generated code knows its name
        if isinstance(definition, ObjectTypeDefinitionNode):
            for implemented in definition.interfaces:
                if implemented.name.value in interfaces:
                    used.setdefault(type_name, set()).update(usage.fields[implemented.name.value])

    for type_name, field_names in used.items():
        definition = definitions[type_name]
        if not isinstance(definition, (ObjectTypeDefinitionNode, InterfaceTypeDefinitionNode)):
            problems.append(f"{type_name} is not an object type")
            continue
        fields = []
        for field_definition in definition.fields:
            name = field_definition.name.value
            if name not in field_names:
                continue
            used_arguments = usage.arguments.get((type_name, name), set())
            arguments = tuple(
                a for a in field_definition.arguments if a.name.value in used_arguments
            )
            fields.append(
                type(field_definition)(
                    description=field_definition.description,
                    name=field_definition.name,
                    arguments=arguments,
                    type=field_definition.type,
                    directives=field_definition.directives,
                )
            )
            reachable.add(named_type(field_definition.type))
            reachable.update(named_type(argument.type) for argument in arguments)
        kept[type_name] = type(definition)(
            description=definition.description,
            name=definition.name,
            interfaces=tuple(
                implemented
                for implemented in definition.interfaces
                if isinstance(definition, ObjectTypeDefinitionNode)
                and implemented.name.value in interfaces
            ),
            directives=(),
            fields=_by_name(fields),
        )

    pending = sorted(reachable)
    while pending:
        type_name = pending.pop()
        definition = definitions.get(type_name)
        if isinstance(definition, UnionTypeDefinitionNode):
            problems.append(f"{type_name} is a union, which the catalog does not support")
        elif isinstance(definition, EnumTypeDefinitionNode):
            kept[type_name] = EnumTypeDefinitionNode(
                description=definition.description,
                name=definition.name,
                directives=definition.directives,
                values=_by_name(definition.values),
            )
        elif isinstance(definition, ScalarTypeDefinitionNode):
            kept[type_name] = definition
        elif isinstance(definition, InputObjectTypeDefinitionNode):
            curated, nested = _curate_input(definition, input_fields, problems)
            kept[type_name] = curated
            for name in sorted(nested - reachable):
                reachable.add(name)
                pending.append(name)

    unused_inputs = sorted(set(input_fields) - set(kept))
    if unused_inputs:
        problems.append(
            f"input types listed in the configuration but used by no operation: "
            f"{', '.join(unused_inputs)}"
        )
    if problems:
        raise CatalogError(problems)

    directives = [
        definition
        for definition in printed.definitions
        if isinstance(definition, DirectiveDefinitionNode)
        and definition.name.value in KEPT_DIRECTIVES
    ]
    ordered = [kept[name] for name in sorted(kept)]
    return build_ast_schema(DocumentNode(definitions=(*directives, *ordered)))


_Named = TypeVar("_Named", FieldDefinitionNode, InputValueDefinitionNode, EnumValueDefinitionNode)


def _by_name(definitions: Iterable[_Named]) -> tuple[_Named, ...]:
    """Order definitions by name, whatever the order the backend lists them in."""
    return tuple(sorted(definitions, key=lambda definition: definition.name.value))


def _curate_input(
    definition: InputObjectTypeDefinitionNode,
    input_fields: dict[str, list[str]],
    problems: list[str],
) -> tuple[InputObjectTypeDefinitionNode, set[str]]:
    """Keep the listed fields of an input type; return it with the types those fields name."""
    type_name = definition.name.value
    available = {f.name.value: f for f in definition.fields}
    if type_name not in input_fields:
        problems.append(
            f"input type {type_name} is used but its fields are not listed in the configuration."
            f" It has: {', '.join(available)}"
        )
        return definition, set()
    listed = input_fields[type_name]
    unknown = sorted(set(listed) - set(available))
    if unknown:
        problems.append(f"input type {type_name} has no field {', '.join(unknown)}")
    required = sorted(
        name
        for name, input_field in available.items()
        if isinstance(input_field.type, NonNullTypeNode)
        and input_field.default_value is None
        and name not in listed
    )
    if required:
        problems.append(f"input type {type_name}: {', '.join(required)} is required, list it")
    fields = _by_name(f for f in definition.fields if f.name.value in listed)
    curated = InputObjectTypeDefinitionNode(
        description=definition.description,
        name=definition.name,
        directives=(),
        fields=fields,
    )
    return curated, {named_type(f.type) for f in fields}
