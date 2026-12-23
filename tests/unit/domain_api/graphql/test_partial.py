from enum import Enum
from typing import Optional

import pytest
from pydantic import Field, ValidationError

from kili.domain_api.graphql.executor import to_variable
from kili.domain_api.graphql.partial import (
    NOT_SELECTED,
    FieldNotSelectedError,
    InputModel,
    JsonObject,
    OpenEnum,
    PartialModel,
)


class Color(OpenEnum):
    RED = "RED"


class Pet(PartialModel):
    id: str = NOT_SELECTED
    pet_name: Optional[str] = Field(alias="petName", default=NOT_SELECTED)
    json_tags: JsonObject = Field(alias="jsonTags", default=NOT_SELECTED)
    color: Color = NOT_SELECTED


def test_a_partial_model_holds_what_the_api_returned():
    pet = Pet.model_validate({"id": "1", "petName": None})

    assert pet.id == "1"
    assert pet.pet_name is None
    assert pet.model_dump() == {"id": "1", "pet_name": None}
    assert pet.model_dump(by_alias=True) == {"id": "1", "petName": None}
    assert repr(pet) == "Pet(id='1', pet_name=None)"
    assert pet == Pet.model_validate({"id": "1", "petName": None})


def test_reading_a_field_that_was_not_selected_names_the_selector_to_add():
    pet = Pet.model_validate({"id": "1"})

    with pytest.raises(FieldNotSelectedError, match="Add `PetFields.pet_name`"):
        _ = pet.pet_name
    assert not hasattr(pet, "pet_name")


def test_reading_an_attribute_the_model_does_not_have_is_an_attribute_error():
    pet = Pet.model_validate({"id": "1"})

    with pytest.raises(AttributeError, match="no attribute 'weight'") as error:
        _ = pet.weight  # pyright: ignore[reportAttributeAccessIssue]
    assert not isinstance(error.value, FieldNotSelectedError)


def test_a_field_the_api_adds_later_is_ignored():
    assert Pet.model_validate({"id": "1", "chip": "x"}).model_dump() == {"id": "1"}


@pytest.mark.parametrize(
    ("given", "expected"),
    [('{"a": [1, null]}', {"a": [1, None]}), ("", {}), ({"a": 1}, {"a": 1})],
)
def test_a_json_field_is_parsed_when_the_api_gives_a_string(given, expected):
    assert Pet.model_validate({"jsonTags": given}).json_tags == expected


def test_a_json_field_that_is_not_json_is_refused():
    with pytest.raises(ValueError, match="json_tags|jsonTags"):
        Pet.model_validate({"jsonTags": "{not json"})


def test_an_open_enum_keeps_a_value_it_does_not_know():
    pet = Pet.model_validate({"color": "TEAL"})

    assert pet.color == "TEAL"
    assert pet.color.value == "TEAL"
    assert isinstance(pet.color, Color)
    assert pet.model_dump(mode="json") == {"color": "TEAL"}
    assert list(Color) == [Color.RED]
    assert Pet.model_validate({"color": "RED"}).color is Color.RED
    assert issubclass(Color, Enum)


def test_an_open_enum_refuses_what_is_not_text():
    with pytest.raises(ValidationError):
        Pet.model_validate({"color": 3})


class _StepUpdate(InputModel):
    id: str
    consensus_coverage: Optional[int] = Field(
        validation_alias="consensusCoverage", serialization_alias="consensusCoverage", default=None
    )


def test_an_input_sends_null_for_the_fields_named_as_nulls_only():
    update = _StepUpdate(id="step")

    assert to_variable(update) == {"id": "step"}
    assert to_variable(update.with_nulls("consensus_coverage")) == {
        "id": "step",
        "consensusCoverage": None,
    }


def test_an_input_keeps_its_nulls_inside_a_list():
    updates = [_StepUpdate(id="a").with_nulls("consensus_coverage"), _StepUpdate(id="b")]

    assert to_variable({"updates": updates}) == {
        "updates": [{"id": "a", "consensusCoverage": None}, {"id": "b"}]
    }


def test_an_input_refuses_as_null_a_field_it_does_not_have_or_that_holds_a_value():
    with pytest.raises(ValueError, match="has no field `coverage`"):
        _StepUpdate(id="step").with_nulls("coverage")
    with pytest.raises(ValueError, match="`consensus_coverage` holds a value"):
        _StepUpdate(id="step", consensus_coverage=50).with_nulls("consensus_coverage")
