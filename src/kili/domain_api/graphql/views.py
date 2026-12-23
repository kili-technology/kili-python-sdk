"""Views: a caller's own model of an object, which says what to fetch and types the result."""

import types
from typing import Annotated, Any, ClassVar, Optional, TypeVar, Union, get_args, get_origin

from pydantic import BaseModel, ConfigDict

from kili.domain_api.graphql.generated import custom_fields, custom_typing_fields
from kili.domain_api.graphql.generated.base_operation import GraphQLField
from kili.domain_api.graphql.partial import PartialModel, graphql_name

ViewT = TypeVar("ViewT", bound="View")


class View(BaseModel):
    """Base of the views. Subclass the view of an object: `AssetView`, `LabelView`...

    A view lists the fields to fetch, as typed attributes. Each one bears the name of a field
    of the object; a field that holds other objects is typed with a view of them.

        class MyLabel(LabelView):
            id: str
            json_response: dict

        class MyAsset(AssetView):
            external_id: Optional[str]
            labels: list[MyLabel]

        assets = kili.assets.list(project_id, view=MyAsset)  # list[MyAsset]

    A class that names a field the object does not have is refused when it is defined.
    """

    model_config = ConfigDict(frozen=True, protected_namespaces=())

    # the generated model of the object the view is one of; set by `AssetView`, `LabelView`...
    __entity__: ClassVar[type[PartialModel]]

    @classmethod
    def __pydantic_init_subclass__(cls, **kwargs: Any) -> None:
        super().__pydantic_init_subclass__(**kwargs)
        entity = getattr(cls, "__entity__", None)
        if entity is None:
            if len(cls.model_fields) > 0:
                raise TypeError(
                    f"{cls.__name__}: subclass the view of an object (AssetView, LabelView...),"
                    " not View itself."
                )
            return
        for name, field in cls.model_fields.items():
            if name not in entity.model_fields:
                raise TypeError(
                    f"{cls.__name__}.{name}: {entity.__name__} has no field `{name}`. Its fields:"
                    f" {', '.join(entity.model_fields)}."
                )
            nested_entity = _find_class(entity.model_fields[name].annotation, PartialModel)
            nested_view = _find_class(field.annotation, View)
            if nested_entity is None and nested_view is not None:
                raise TypeError(
                    f"{cls.__name__}.{name}: `{name}` does not hold objects, a view cannot type it."
                )
            if nested_entity is not None and (
                nested_view is None or getattr(nested_view, "__entity__", None) is not nested_entity
            ):
                raise TypeError(
                    f"{cls.__name__}.{name}: `{name}` holds {nested_entity.__name__} objects. Type"
                    f" it with a subclass of {nested_entity.__name__}View, defined before"
                    f" {cls.__name__}."
                )


def _find_class(annotation: Any, base: type) -> Optional[type]:
    """The subclass of `base` an annotation holds, through Optional, list and Annotated."""
    if isinstance(annotation, type) and issubclass(annotation, base):
        return annotation
    if get_origin(annotation) in (Union, types.UnionType, list, Annotated):
        for argument in get_args(annotation):
            found = _find_class(argument, base)
            if found is not None:
                return found
    return None


def selection_of(view: type[View]) -> list[GraphQLField]:
    """The selection that fetches the fields of a view, and nothing else."""
    entity = view.__entity__
    leaf = getattr(custom_typing_fields, f"{entity.__name__}GraphQLField")
    selection: list[GraphQLField] = []
    for name, field in view.model_fields.items():
        api_name = graphql_name(entity, name)
        nested_view = _find_class(field.annotation, View)
        if nested_view is None:
            selection.append(leaf(api_name))
            continue
        selectors = getattr(custom_fields, f"{nested_view.__entity__.__name__}Fields")
        selection.append(selectors(api_name).fields(*selection_of(nested_view)))
    return selection


def to_view(view: type[ViewT], entity: PartialModel) -> ViewT:
    """Read an object fetched with the view's selection as the view."""
    return view.model_validate(entity, from_attributes=True)
