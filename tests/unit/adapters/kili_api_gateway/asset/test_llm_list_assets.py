from kili.adapters.kili_api_gateway.helpers.queries import QueryOptions
from kili.adapters.kili_api_gateway.kili_api_gateway import KiliAPIGateway
from kili.domain.asset import AssetFilters
from kili.domain.project import ProjectId

PROJECT_INFO = {"inputType": "LLM_STATIC", "jsonInterface": {"jobs": {}}}


def list_llm_assets(mocker, graphql_client, http_client, fields):
    gateway = KiliAPIGateway(graphql_client=graphql_client, http_client=http_client)
    mocker.patch.object(gateway, "count_assets_annotations", return_value=0)
    query = mocker.patch(
        "kili.adapters.kili_api_gateway.asset.operations_mixin.PaginatedGraphQLQuery"
    )
    query.return_value.execute_query_from_paginated_call.return_value = iter(
        [
            {
                "id": "asset",
                "labels": [{"id": "label", "jsonResponse": "{}", "annotations": []}],
                "latestLabel": {"id": "label", "jsonResponse": "{}", "annotations": []},
                "latestLabels": [{"id": "label", "jsonResponse": "{}", "annotations": []}],
            }
        ]
    )
    return list(
        gateway.llm_list_assets_without_json_response_from_bucket(
            AssetFilters(project_id=ProjectId("project")),
            fields,
            QueryOptions(disable_tqdm=True),
            PROJECT_INFO,
        )
    )


def test_given_llm_labels_when_listing_their_json_response_and_annotations_then_both_are_returned(
    mocker, graphql_client, http_client
):
    # When
    [asset] = list_llm_assets(
        mocker, graphql_client, http_client, ["labels.jsonResponse", "labels.annotations.id"]
    )

    # Then
    assert asset["labels"][0]["annotations"] == []
    assert asset["labels"][0]["jsonResponse"] == {}


def test_given_llm_labels_when_listing_their_json_response_only_then_annotations_are_dropped(
    mocker, graphql_client, http_client
):
    # When
    [asset] = list_llm_assets(mocker, graphql_client, http_client, ["labels.jsonResponse"])

    # Then
    assert "annotations" not in asset["labels"][0]
    assert asset["labels"][0]["jsonResponse"] == {}


def test_given_annotations_asked_on_labels_only_when_listing_then_the_latest_label_drops_them(
    mocker, graphql_client, http_client
):
    # When
    [asset] = list_llm_assets(
        mocker,
        graphql_client,
        http_client,
        [
            "labels.jsonResponse",
            "labels.annotations.id",
            "latestLabel.jsonResponse",
            "latestLabels.jsonResponse",
        ],
    )

    # Then
    assert asset["labels"][0]["annotations"] == []
    assert "annotations" not in asset["latestLabel"]
    assert asset["latestLabel"]["jsonResponse"] == {}
    assert "annotations" not in asset["latestLabels"][0]
    assert asset["latestLabels"][0]["jsonResponse"] == {}
