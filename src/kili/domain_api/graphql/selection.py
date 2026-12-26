"""Builds the GraphQL document of a selection made with the generated selectors."""

from collections.abc import Iterable
from typing import Any, NamedTuple, Optional

from graphql import (
    DocumentNode,
    NameNode,
    OperationDefinitionNode,
    OperationType,
    SelectionSetNode,
    VariableDefinitionNode,
    VariableNode,
    parse_type,
    print_ast,
)

from kili.domain_api.graphql.generated.base_operation import GraphQLField


class Selection(NamedTuple):
    """A query on one root field, ready to send."""

    document: str
    variables: dict[str, Any]
    # key of the root field in the response
    result_key: str
    # name of the variable holding each argument of the root field
    argument_variables: dict[str, str]


def build_query(root: GraphQLField, operation_name: str) -> Selection:
    """Build the query selecting `root`, a root field with its arguments and its subfields."""
    field = root.to_ast(0)
    formatted = root.get_formatted_variables()
    definitions = tuple(
        VariableDefinitionNode(
            variable=VariableNode(name=NameNode(value=variable)),
            type=parse_type(argument["type"]),
        )
        for variable, argument in formatted.items()
    )
    document = DocumentNode(
        definitions=(
            OperationDefinitionNode(
                operation=OperationType.QUERY,
                name=NameNode(value=operation_name),
                variable_definitions=definitions,
                selection_set=SelectionSetNode(selections=(field,)),
            ),
        )
    )
    return Selection(
        document=print_ast(document),
        variables={variable: argument["value"] for variable, argument in formatted.items()},
        result_key=field.alias.value if field.alias else field.name.value,
        argument_variables={
            argument["name"]: variable for variable, argument in root.formatted_variables.items()
        },
    )


# The selectors are generated code, which keeps its tree private: read and edited here only.
# pylint: disable=protected-access


def response_key(field: GraphQLField) -> str:
    """The key a selected field has in the response."""
    return field._alias or field._field_name


def check_selection(selection: Iterable[GraphQLField]) -> None:
    """Refuse a selection the objects of the SDK cannot be read from.

    Raises:
        ValueError: a field is given an alias, or an object is selected without any of its
            fields.
    """
    for field in selection:
        name = field._field_name
        if field._alias:
            raise ValueError(
                f"`{name}` is given the alias `{field._alias}`: the objects returned name their"
                " fields as the SDK does, select it without alias."
            )
        if hasattr(field, "fields"):
            if not field._subfields:
                raise ValueError(
                    f"`{name}` is selected without any of its fields: give them with `.fields()`."
                )
            check_selection(field._subfields)


def subfields(field: GraphQLField) -> list[GraphQLField]:
    """The fields selected under a field: the list itself, which can be edited."""
    return field._subfields


def find_subfield(field: GraphQLField, name: str) -> Optional[GraphQLField]:
    """The subfield of that GraphQL name selected under a field, if it is."""
    return next((sub for sub in field._subfields if sub._field_name == name), None)


def remove_subfield(field: GraphQLField, name: str) -> bool:
    """Take the subfield of that GraphQL name out of a field's selection.

    True when it was there.
    """
    kept = [sub for sub in field._subfields if sub._field_name != name]
    removed = len(kept) != len(field._subfields)
    field._subfields[:] = kept
    return removed
