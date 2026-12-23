"""Queries whose fields the caller selects, and their pages."""

import datetime

import pytest

from kili.core.graphql.graphql_client import GraphQLClient
from kili.core.utils.batching import query_page_sizer
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.executor import OperationExecutor, to_variable
from kili.domain_api.graphql.generated import AssetData, AssetWhere, LabelType, ProjectWhere
from kili.domain_api.graphql.generated.custom_fields import AssetFields, LabelFields, UserFields
from kili.domain_api.graphql.generated.custom_queries import Query
from kili.domain_api.graphql.selection import build_query

WHERE = AssetWhere(project=ProjectWhere(id="project"), external_id_in=["a", "b"])


@pytest.fixture()
def graphql_client(mocker):
    client = mocker.Mock(spec=GraphQLClient)
    client.last_response_bytes = None
    return client


def assets_root():
    return Query.assets(where=WHERE, first=0, skip=0).fields(
        AssetFields.id,
        AssetFields.external_id,
        AssetFields.labels().fields(LabelFields.id, LabelFields.author().fields(UserFields.email)),
    )


def test_a_selection_becomes_a_query_on_the_selected_fields_only():
    selection = build_query(assets_root(), "assets")

    assert selection.document == (
        "query assets($where_0: AssetWhere!, $first_0: PageSize!, $skip_0: Int!) {\n"
        "  assets(where: $where_0, first: $first_0, skip: $skip_0) {\n"
        "    id\n"
        "    externalId\n"
        "    labels {\n"
        "      id\n"
        "      author {\n"
        "        email\n"
        "      }\n"
        "    }\n"
        "  }\n"
        "}"
    )
    assert selection.result_key == "assets"
    assert selection.argument_variables == {
        "where": "where_0",
        "first": "first_0",
        "skip": "skip_0",
    }


def test_the_same_selection_gives_the_same_document():
    """The page sizes are remembered per document."""
    assert build_query(assets_root(), "assets").document == (
        build_query(assets_root(), "assets").document
    )


def test_an_input_is_sent_without_the_fields_left_out_or_none():
    where = AssetWhere(
        project=ProjectWhere(id="project"), external_id_in=None, metadata={"key": None}
    )

    assert to_variable(where) == {"project": {"id": "project"}, "metadata": {"key": None}}


def test_the_nulls_an_input_names_are_sent_whatever_its_variable(graphql_client):
    graphql_client.execute.return_value = {}
    data = AssetData(priority=3).with_nulls("external_id")

    OperationExecutor(graphql_client).execute(
        "mutation M($where: AssetWhere!, $data: AssetData!, $first: Int) { m }",
        variables={"where": AssetWhere(id="a"), "data": data, "first": None},
    )

    # a variable that is None is left out; the client is told to leave the rest as it is
    assert graphql_client.execute.call_args.args[1] == {
        "where": {"id": "a"},
        "data": {"priority": 3, "externalId": None},
    }
    assert graphql_client.execute.call_args.kwargs == {"variables_as_given": True}


def test_a_selection_and_its_pages_are_sent_as_given(graphql_client):
    graphql_client.execute.return_value = {"assets": []}
    api = GraphQLApi(graphql_client)

    api.select(assets_root(), "assets")
    list(api.paginate(assets_root(), "assets"))

    assert [
        call.kwargs.get("variables_as_given") for call in graphql_client.execute.mock_calls
    ] == [
        True,
        True,
    ]


def test_enums_and_dates_are_sent_as_json_values():
    sent = to_variable({"type": LabelType.DEFAULT, "at": datetime.datetime(2026, 1, 2, 3, 4, 5)})

    assert sent == {"type": "DEFAULT", "at": "2026-01-02T03:04:05"}


def test_select_returns_what_the_api_answers_for_the_root_field(graphql_client):
    graphql_client.execute.return_value = {"assets": [{"id": "1"}]}

    result = GraphQLApi(graphql_client).select(assets_root(), "assets")

    assert result == [{"id": "1"}]
    document, variables = graphql_client.execute.call_args.args
    assert document.startswith("query assets(")
    assert variables == {
        "where_0": {"project": {"id": "project"}, "externalIdIn": ["a", "b"]},
        "first_0": 0,
        "skip_0": 0,
    }


def pages(graphql_client, *sizes):
    """Make the client answer one page of each size, and record the pages asked."""
    asked = []
    answers = iter(sizes)

    def execute(_document, variables, **kwargs):
        asked.append((variables["first_0"], variables["skip_0"], kwargs.get("page_size")))
        return {"assets": [{"id": str(index)} for index in range(next(answers))]}

    graphql_client.execute.side_effect = execute
    return asked


def test_paginate_asks_pages_until_a_short_one(graphql_client):
    asked = pages(graphql_client, 100, 100, 30)

    assets = list(GraphQLApi(graphql_client).paginate(assets_root(), "assets"))

    assert len(assets) == 230
    assert asked == [(100, 0, 100), (100, 100, 100), (100, 200, 100)]


def test_paginate_stops_at_first_and_starts_at_skip(graphql_client):
    asked = pages(graphql_client, 100, 50)

    assets = list(GraphQLApi(graphql_client).paginate(assets_root(), "assets", first=150, skip=7))

    assert len(assets) == 150
    assert asked == [(100, 7, 100), (50, 107, 50)]


def test_paginate_asks_nothing_when_the_count_is_zero(graphql_client):
    api = GraphQLApi(graphql_client)

    assert not list(api.paginate(assets_root(), "assets", count=lambda: 0, disable_tqdm=True))
    graphql_client.execute.assert_not_called()


def test_paginate_asks_no_more_than_the_count(graphql_client):
    asked = pages(graphql_client, 100, 20)

    api = GraphQLApi(graphql_client)
    assets = list(api.paginate(assets_root(), "assets", count=lambda: 120, disable_tqdm=True))

    assert len(assets) == 120
    assert asked == [(100, 0, 100), (20, 100, 20)]


def test_paginate_sizes_its_pages_on_what_the_previous_ones_weighed(graphql_client):
    """A page that weighed 10 times the budget makes the next ones 10 times smaller."""
    budget = query_page_sizer.sizer.budget_bytes
    graphql_client.last_response_bytes = budget * 10
    asked = pages(graphql_client, 100, 10, 3)

    list(GraphQLApi(graphql_client).paginate(assets_root(), "assets"))

    assert asked == [(100, 0, 100), (10, 100, 10), (10, 110, 10)]


def test_a_null_list_ends_the_pages(graphql_client):
    graphql_client.execute.return_value = {"assets": None}

    assert not list(GraphQLApi(graphql_client).paginate(assets_root(), "assets"))
