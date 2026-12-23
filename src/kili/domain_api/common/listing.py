"""What the `list` methods share: the fields to fetch, and the objects read from the answer."""

from collections.abc import Iterable, Iterator, Sequence
from typing import Any, Optional, TypeVar, Union, cast, overload

from kili.domain_api.graphql.generated.base_operation import GraphQLField
from kili.domain_api.graphql.partial import PartialModel
from kili.domain_api.graphql.selection import check_selection
from kili.domain_api.graphql.views import View, selection_of, to_view

ModelT = TypeVar("ModelT", bound=PartialModel)
ViewT = TypeVar("ViewT", bound=View)
SelectorT = TypeVar("SelectorT", bound=GraphQLField)


def resolve_selection(
    fields: Optional[Sequence[SelectorT]],
    view: Optional[type[View]],
    default_fields: Sequence[SelectorT],
) -> tuple[SelectorT, ...]:
    """The fields to fetch: the view's, else the ones asked for, else the default ones.

    Raises:
        ValueError: `fields` and `view` are both given, `fields` or the view is empty, a field
            is given an alias, or an object is selected without any of its fields.
    """
    if fields is not None and view is not None:
        raise ValueError(
            "`fields` and `view` both given: a view already lists the fields to fetch."
        )
    if view is not None:
        # built from the selectors of the view's object, which the types cannot tell
        selection = cast("tuple[SelectorT, ...]", tuple(selection_of(view)))
        if not selection:
            raise ValueError(f"The view `{view.__name__}` has no field: give it at least one.")
    elif fields is None:
        return tuple(default_fields)
    elif len(fields) == 0:
        raise ValueError("`fields` is empty: select at least one field.")
    else:
        selection = tuple(fields)
    check_selection(selection)
    return selection


@overload
def read_objects(
    rows: Iterable[dict[str, Any]], model: type[ModelT], view: None = None
) -> Iterator[ModelT]:
    ...


@overload
def read_objects(
    rows: Iterable[dict[str, Any]], model: type[PartialModel], view: type[ViewT]
) -> Iterator[ViewT]:
    ...


def read_objects(
    rows: Iterable[dict[str, Any]], model: type[ModelT], view: Optional[type[ViewT]] = None
) -> Union[Iterator[ModelT], Iterator[ViewT]]:
    """Read each object the API returned as its model, or as the view when one is given."""
    if view is None:
        return (model.model_validate(row) for row in rows)
    return (to_view(view, model.model_validate(row)) for row in rows)


@overload
def list_objects(
    rows: Iterable[dict[str, Any]], model: type[ModelT], view: None = None
) -> list[ModelT]:
    ...


@overload
def list_objects(
    rows: Iterable[dict[str, Any]], model: type[PartialModel], view: type[ViewT]
) -> list[ViewT]:
    ...


def list_objects(
    rows: Iterable[dict[str, Any]], model: type[ModelT], view: Optional[type[ViewT]] = None
) -> Union[list[ModelT], list[ViewT]]:
    """The list of the objects the API returned, as their model or as the view."""
    if view is None:
        return [model.model_validate(row) for row in rows]
    return [to_view(view, model.model_validate(row)) for row in rows]
