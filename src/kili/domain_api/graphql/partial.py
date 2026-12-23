"""Building blocks of the generated models: partial objects, inputs, open enums, JSON values."""

import json
from enum import Enum
from typing import TYPE_CHECKING, Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, PrivateAttr
from typing_extensions import Self


class FieldNotSelectedError(AttributeError):
    """A field is read on an object whose query did not select it."""


def _parse_json(value: Any) -> Any:
    """The API gives some JSON values as strings."""
    if isinstance(value, str):
        return json.loads(value) if value else {}
    return value


JsonObject = Annotated[dict[str, Any], BeforeValidator(_parse_json)]
"""A JSON object, parsed when the API gives it as a string."""

NOT_SELECTED: Any = None
"""Default of every field of a partial model, dropped once the model is built."""


def graphql_name(model: type[BaseModel], name: str) -> str:
    """The name the API gives a field of a generated model."""
    field = model.model_fields[name]
    return field.serialization_alias or field.alias or name


class OpenEnum(str, Enum):
    """An enum of the Kili API, which accepts the values this version of the SDK does not know.

    A Kili more recent than the SDK can return a new value: it is kept, as a member that is
    not listed in the enum, instead of making the whole answer unreadable.
    """

    @classmethod
    def _missing_(cls, value: object) -> Any:
        if not isinstance(value, str):
            return None
        member = str.__new__(cls, value)
        member._name_ = value
        member._value_ = value
        return member


class PartialModel(BaseModel):
    """An object of the Kili API, holding the fields its query selected.

    Reading another field raises FieldNotSelectedError instead of giving None, which would
    pass for a value the object does not have.
    """

    model_config = ConfigDict(populate_by_name=True, extra="ignore", protected_namespaces=())

    def model_post_init(self, context: Any, /) -> None:
        """Drop the defaults of the fields the API did not return."""
        for name in type(self).model_fields.keys() - self.model_fields_set:
            vars(self).pop(name, None)

    if not TYPE_CHECKING:
        # hidden from type checkers, for which a __getattr__ makes every attribute exist

        def __getattr__(self, name: str) -> Any:
            """Tell the caller which selector to add, when the field exists."""
            if name in type(self).model_fields.keys():
                owner = type(self).__name__
                raise FieldNotSelectedError(
                    f"`{name}` was not selected. Add `{owner}Fields.{name}` to the `fields` of"
                    " the call, or to the selection of the field that holds this object."
                )
            return super().__getattr__(name)


class InputModel(BaseModel):
    """An input of the Kili API.

    A field left out, or None, is not sent: the API keeps what it has. `with_nulls` gives the
    input that sends a null, where a null removes a setting.
    """

    model_config = ConfigDict(
        populate_by_name=True, validate_assignment=True, protected_namespaces=()
    )

    _nulls: frozenset[str] = PrivateAttr(default=frozenset())

    @property
    def nulls(self) -> frozenset[str]:
        """Names of the fields sent as null."""
        return self._nulls

    def with_nulls(self, *names: str) -> Self:
        """Return a copy of the input that sends null for the given fields.

        Args:
            names: the Python names of the fields. One that holds a value is refused.
        """
        for name in names:
            if name not in type(self).model_fields.keys():
                raise ValueError(f"`{type(self).__name__}` has no field `{name}`.")
            if getattr(self, name) is not None:
                raise ValueError(f"`{name}` holds a value: it cannot be sent as null.")
        copy = self.model_copy()
        copy._nulls = self._nulls | frozenset(names)  # pylint: disable=protected-access
        return copy
