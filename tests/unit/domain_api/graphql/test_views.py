"""A view says what to fetch and types the result."""

from typing import Optional

import pytest

from kili.domain_api.graphql.generated import Asset, Status
from kili.domain_api.graphql.generated.base_operation import GraphQLField
from kili.domain_api.graphql.generated.views import AssetView, LabelView, UserView
from kili.domain_api.graphql.selection import build_query
from kili.domain_api.graphql.views import View, selection_of, to_view


class Author(UserView):
    email: str


class MyLabel(LabelView):
    id: str
    json_response: dict
    author: Author


class MyAsset(AssetView):
    id: str
    external_id: Optional[str]
    status: Status
    latest_label: Optional[MyLabel]
    labels: list[MyLabel]


def test_a_view_selects_its_fields_and_nothing_else():
    root = GraphQLField("assets")
    root._subfields.extend(selection_of(MyAsset))  # pylint: disable=protected-access

    label = "id\n      jsonResponse\n      author {\n        email\n      }\n"
    assert build_query(root, "assets").document == (
        "query assets {\n  assets {\n    id\n    externalId\n    status\n"
        f"    latestLabel {{\n      {label}    }}\n"
        f"    labels {{\n      {label}    }}\n"
        "  }\n}"
    )


def test_an_object_is_read_as_its_view():
    label = {"id": "l1", "jsonResponse": '{"JOB": {}}', "author": {"email": "a@b.c"}}
    asset = Asset.model_validate(
        {"id": "a1", "externalId": None, "status": "TODO", "latestLabel": None, "labels": [label]}
    )

    view = to_view(MyAsset, asset)

    assert view == MyAsset(
        id="a1",
        external_id=None,
        status=Status.TODO,
        latest_label=None,
        labels=[MyLabel(id="l1", json_response={"JOB": {}}, author=Author(email="a@b.c"))],
    )


def test_a_view_is_not_modified():
    view = Author(email="a@b.c")

    with pytest.raises(ValueError, match="frozen"):
        view.email = "x"  # pyright: ignore[reportAttributeAccessIssue]


def declare(base, **annotations):
    return type("Declared", (base,), {"__annotations__": annotations})


@pytest.mark.parametrize(
    ("base", "annotations", "message"),
    [
        (AssetView, {"nope": str}, "Asset has no field `nope`"),
        (AssetView, {"labels": list[str]}, "holds Label objects"),
        (AssetView, {"labels": list[Author]}, "subclass of LabelView"),
        (AssetView, {"id": Author}, "does not hold objects"),
        (View, {"id": str}, "subclass the view of an object"),
    ],
)
def test_a_view_the_object_cannot_fill_is_refused_when_declared(base, annotations, message):
    with pytest.raises(TypeError, match=message):
        declare(base, **annotations)
