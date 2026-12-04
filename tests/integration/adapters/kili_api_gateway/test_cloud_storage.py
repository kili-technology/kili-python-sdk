from kili.adapters.http_client import HttpClient
from kili.adapters.kili_api_gateway.cloud_storage import (
    DataConnectionComputeDifferencesKiliAPIGatewayInput,
    DataIntegrationFilters,
)
from kili.adapters.kili_api_gateway.cloud_storage.mappers import add_data_connection_data_mapper
from kili.adapters.kili_api_gateway.cloud_storage.operations import (
    GQL_COUNT_DATA_INTEGRATIONS,
    get_compute_data_connection_differences_mutation,
)
from kili.adapters.kili_api_gateway.cloud_storage.types import AddDataConnectionKiliAPIGatewayInput
from kili.adapters.kili_api_gateway.helpers.queries import QueryOptions
from kili.adapters.kili_api_gateway.kili_api_gateway import KiliAPIGateway
from kili.core.graphql.graphql_client import GraphQLClient
from kili.domain.cloud_storage import DataConnectionFilters, DataConnectionId, DataIntegrationId


def test_given_gateway_when_calling_compute_diff_then_it_works(
    graphql_client: GraphQLClient, http_client: HttpClient
):
    # Given
    gateway = KiliAPIGateway(graphql_client, http_client)

    # When
    gateway.compute_data_connection_differences(
        data_connection_id=DataConnectionId("fake_data_con_id"), data=None, fields=("id",)
    )

    # Then
    gateway.graphql_client.execute.assert_called_once_with(
        get_compute_data_connection_differences_mutation(" id"),
        {"where": {"id": "fake_data_con_id"}},
    )


def test_given_gateway_when_calling_compute_diff_with_data_then_it_works(
    graphql_client: GraphQLClient, http_client: HttpClient
):
    # Given
    gateway = KiliAPIGateway(graphql_client, http_client)

    # When
    gateway.compute_data_connection_differences(
        data_connection_id=DataConnectionId("fake_data_con_id"),
        data=DataConnectionComputeDifferencesKiliAPIGatewayInput(
            blob_paths=["1.jpg", "2.jpg"],
            warnings=["warning1", "warning2"],
            content_types=["image/jpeg", "image/jpeg"],
        ),
        fields=("id",),
    )

    # Then
    gateway.graphql_client.execute.assert_called_once_with(
        get_compute_data_connection_differences_mutation(" id"),
        {
            "where": {"id": "fake_data_con_id"},
            "data": {
                "blobPaths": ["1.jpg", "2.jpg"],
                "warnings": ["warning1", "warning2"],
                "contentTypes": ["image/jpeg", "image/jpeg"],
            },
        },
    )


def test_given_gateway_when_calling_count_data_integrations_then_it_works(
    graphql_client: GraphQLClient, http_client: HttpClient
):
    # Given
    gateway = KiliAPIGateway(graphql_client, http_client)

    # When
    gateway.count_data_integrations(DataIntegrationFilters(id=DataIntegrationId("fake_id")))

    # Then
    gateway.graphql_client.execute.assert_called_once_with(
        GQL_COUNT_DATA_INTEGRATIONS,
        {
            "where": {
                "status": None,
                "id": "fake_id",
                "name": None,
                "platform": None,
            }
        },
    )


def test_add_data_connection_mapper_includes_json_processing_when_set():
    # Given
    data = AddDataConnectionKiliAPIGatewayInput(
        exclude=None,
        include=None,
        integration_id=DataIntegrationId("fake_integration_id"),
        is_json_processing_enabled=True,
        prefix=None,
        project_id="fake_proj_id",
        selected_folders=None,
    )

    # When
    result = add_data_connection_data_mapper(data)

    # Then
    assert result["isJsonProcessingEnabled"] is True


def test_add_data_connection_mapper_excludes_json_processing_when_none():
    # Given
    data = AddDataConnectionKiliAPIGatewayInput(
        exclude=None,
        include=None,
        integration_id=DataIntegrationId("fake_integration_id"),
        is_json_processing_enabled=None,
        prefix=None,
        project_id="fake_proj_id",
        selected_folders=None,
    )

    # When
    result = add_data_connection_data_mapper(data)

    # Then
    assert "isJsonProcessingEnabled" not in result


def test_given_gateway_when_listing_data_connections_then_no_integration_count_bounds_them(
    graphql_client: GraphQLClient, http_client: HttpClient
):
    # Given
    gateway = KiliAPIGateway(graphql_client, http_client)
    graphql_client.execute.side_effect = lambda query, _: (
        {"data": 0}
        if query == GQL_COUNT_DATA_INTEGRATIONS
        else {"data": [{"id": "fake_data_con_id"}]}
    )

    # When
    connections = list(
        gateway.list_data_connections(
            DataConnectionFilters(project_id=None, integration_id=DataIntegrationId("int_id")),
            ("id",),
            QueryOptions(disable_tqdm=True),
        )
    )

    # Then
    assert connections == [{"id": "fake_data_con_id"}]


def test_given_an_api_ignoring_first_and_skip_when_listing_data_connections_then_sdk_applies_them(
    graphql_client: GraphQLClient, http_client: HttpClient
):
    # Given
    gateway = KiliAPIGateway(graphql_client, http_client)
    graphql_client.execute.return_value = {
        "data": [{"id": "con_1"}, {"id": "con_2"}, {"id": "con_3"}]
    }

    # When
    connections = list(
        gateway.list_data_connections(
            DataConnectionFilters(project_id=None, integration_id=DataIntegrationId("int_id")),
            ("id",),
            QueryOptions(disable_tqdm=True, first=1, skip=1),
        )
    )

    # Then
    assert connections == [{"id": "con_2"}]
    graphql_client.execute.assert_called_once()
    assert graphql_client.execute.call_args.args[1]["first"] <= 500
