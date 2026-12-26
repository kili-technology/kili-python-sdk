"""The storages namespace: cloud storage integrations, connections and their synchronisation."""

import copy
import logging
from types import SimpleNamespace
from typing import Optional

import pytest
from typeguard import TypeCheckError

from kili.domain_api.common import storage_azure, storage_sync
from kili.domain_api.common.storage_azure import (
    MISSING_CONTENT_TYPE,
    UNSUPPORTED_CONTENT_TYPE,
    AzureBlobs,
    list_azure_blobs,
    pattern_regex,
    split_connection_url,
)
from kili.domain_api.enums import DataIntegrationPlatform, DataIntegrationStatus, InputType
from kili.domain_api.fields import (
    DataConnectionFields,
    DataDifferencesSummaryFields,
    DataIntegrationFields,
    IssueFields,
)
from kili.domain_api.graphql.partial import FieldNotSelectedError
from kili.domain_api.models import DataConnection, DataIntegration
from kili.domain_api.storages import ConnectionSyncResult
from kili.domain_api.views import DataConnectionView, DataIntegrationView
from kili.exceptions import GraphQLError, NotFound
from kili.utils.logcontext import LogContext

SAS_TOKEN = "sv=2020-08-04&sig=secret-signature"
CONTAINER_URL = "https://myaccount.blob.core.windows.net/mycontainer"


def integration_rows(count):
    return [
        {
            "id": f"integration-{index}",
            "name": f"Bucket {index}",
            "platform": "AWS",
            "status": "CONNECTED",
        }
        for index in range(count)
    ]


def saved_integration(variables):
    """What the API answers when an integration is created or updated: what was sent, keys aside."""
    answer = {
        "id": "integration-1",
        "name": "Bucket",
        "platform": "AWS",
        "status": "CHECKING",
        "allowedPaths": None,
        "allowedProjects": None,
        "includeRootFiles": None,
        "internalProcessingAuthorized": None,
        "awsAccessPointARN": None,
        "awsRoleARN": None,
        "awsRoleExternalId": None,
        "azureConnectionURL": None,
        "azureIsUsingServiceCredentials": None,
        "azureTenantId": None,
        "gcpBucketName": None,
        "s3BucketName": None,
        "s3Endpoint": None,
        "s3Region": None,
    }
    answer.update({key: value for key, value in variables["data"].items() if key in answer})
    return answer


# ---------------------------------------------------------------------------- integrations


def test_list_returns_the_integrations_with_the_default_fields(kili, api):
    api.answer("countDataIntegrations", 1)
    api.answer_pages("dataIntegrations", integration_rows(1))

    integrations = kili.storages.integrations.list()

    assert len(integrations) == 1
    integration = integrations[0]
    assert isinstance(integration, DataIntegration)
    assert (integration.id, integration.name) == ("integration-0", "Bucket 0")
    assert integration.platform == DataIntegrationPlatform.AWS
    assert integration.status == DataIntegrationStatus.CONNECTED
    with pytest.raises(FieldNotSelectedError, match="DataIntegrationFields.allowed_paths"):
        _ = integration.allowed_paths
    assert api.documents_of("dataIntegrations") == [
        "query dataIntegrations($where_0: DataIntegrationWhere!, $first_0: PageSize!,"
        " $skip_0: Int!) {\n"
        "  dataIntegrations(where: $where_0, first: $first_0, skip: $skip_0) {\n"
        "    name\n"
        "    id\n"
        "    platform\n"
        "    status\n"
        "  }\n"
        "}"
    ]
    assert api.variables_of("dataIntegrations") == [{"where": {}, "first": 1, "skip": 0}]


def test_list_fetches_the_fields_asked_for(kili, api):
    api.answer("countDataIntegrations", 1)
    api.answer_pages(
        "dataIntegrations",
        [{"id": "integration-1", "allowedPaths": ["datasets/"], "s3BucketName": "my-bucket"}],
    )

    integrations = kili.storages.integrations.list(
        fields=[
            DataIntegrationFields.id,
            DataIntegrationFields.allowed_paths,
            DataIntegrationFields.s3_bucket_name,
        ]
    )

    assert integrations[0].allowed_paths == ["datasets/"]
    assert integrations[0].s3_bucket_name == "my-bucket"
    assert "    id\n    allowedPaths\n    s3BucketName\n" in api.documents_of("dataIntegrations")[0]


def test_list_with_a_view_fetches_its_fields_and_returns_it(kili, api):
    class Bucket(DataIntegrationView):
        name: str
        status: DataIntegrationStatus
        gcp_bucket_name: Optional[str]

    api.answer("countDataIntegrations", 1)
    api.answer_pages(
        "dataIntegrations", [{"name": "Bucket", "status": "DISCONNECTED", "gcpBucketName": None}]
    )

    buckets = kili.storages.integrations.list(view=Bucket)

    assert buckets == [
        Bucket(name="Bucket", status=DataIntegrationStatus.DISCONNECTED, gcp_bucket_name=None)
    ]
    assert "    name\n    status\n    gcpBucketName\n" in api.documents_of("dataIntegrations")[0]


def test_list_refuses_fields_with_a_view(kili):
    class OnlyId(DataIntegrationView):
        id: str

    with pytest.raises(ValueError, match="`fields` and `view` both given"):
        kili.storages.integrations.list(fields=[DataIntegrationFields.id], view=OnlyId)


def test_list_refuses_the_fields_of_another_object(kili):
    with pytest.raises(TypeCheckError):
        kili.storages.integrations.list(fields=[IssueFields.id])


def test_list_pages_through_the_integrations(kili, api):
    api.answer("countDataIntegrations", 250)
    api.answer_pages("dataIntegrations", integration_rows(250))

    integrations = kili.storages.integrations.list(skip=20, first=180)

    assert [integration.id for integration in integrations] == [
        f"integration-{index}" for index in range(20, 200)
    ]
    assert [(v["skip"], v["first"]) for v in api.variables_of("dataIntegrations")] == [
        (20, 100),
        (120, 80),
    ]


def test_the_filter_becomes_the_where_of_the_request(kili, api):
    api.answer("countDataIntegrations", 0)

    kili.storages.integrations.list(
        filter={
            "integration_id": "integration-1",
            "name": "Bucket",
            "platform": DataIntegrationPlatform.Azure,
            "status": DataIntegrationStatus.CONNECTED,
        }
    )

    assert api.variables_of("countDataIntegrations") == [
        {
            "where": {
                "id": "integration-1",
                "name": "Bucket",
                "platform": "Azure",
                "status": "CONNECTED",
            }
        }
    ]
    assert "dataIntegrations" not in api.root_fields  # nothing to fetch


def test_an_unknown_filter_is_refused(kili):
    with pytest.raises(TypeCheckError):
        kili.storages.integrations.count(filter={"organization_id": "organization-1"})


def test_the_generator_requests_nothing_before_it_is_read_and_does_not_count(kili, api):
    api.answer_pages("dataIntegrations", integration_rows(150))

    integrations = kili.storages.integrations.list_as_generator(
        filter={"platform": DataIntegrationPlatform.GCP}
    )

    assert api.requests == []
    assert next(integrations).id == "integration-0"
    assert api.root_fields == ["dataIntegrations"]
    assert len(list(integrations)) == 149
    assert api.root_fields == ["dataIntegrations", "dataIntegrations"]
    assert api.variables_of("dataIntegrations")[0]["where"] == {"platform": "GCP"}


def test_count(kili, api):
    api.answer("countDataIntegrations", 7)

    count = kili.storages.integrations.count(filter={"status": DataIntegrationStatus.CHECKING})

    assert count == 7
    assert api.variables_of("countDataIntegrations") == [{"where": {"status": "CHECKING"}}]


def test_create_aws_sends_what_is_given_and_returns_the_integration(kili, api):
    api.answer("createDataIntegration", saved_integration)

    integration = kili.storages.integrations.create_aws(
        "my-bucket",
        "eu-west-1",
        "Bucket",
        access_point_arn="arn:aws:s3:eu-west-1:123456789012:accesspoint/kili",
        role_arn="arn:aws:iam::123456789012:role/kili",
        role_external_id="external-id",
        allowed_paths=["datasets/", "models/"],
        allowed_project="project-1",
        include_root_files=False,
    )

    assert api.variables_of("createDataIntegration") == [
        {
            "data": {
                "allowedPaths": ["datasets/", "models/"],
                "allowedProjects": ["project-1"],
                "awsAccessPointARN": "arn:aws:s3:eu-west-1:123456789012:accesspoint/kili",
                "awsRoleARN": "arn:aws:iam::123456789012:role/kili",
                "awsRoleExternalId": "external-id",
                "includeRootFiles": False,
                "name": "Bucket",
                "platform": "AWS",
                "s3BucketName": "my-bucket",
                "s3Region": "eu-west-1",
                "status": "CHECKING",
            }
        }
    ]
    assert isinstance(integration, DataIntegration)
    assert (integration.id, integration.status) == ("integration-1", DataIntegrationStatus.CHECKING)
    assert integration.allowed_paths == ["datasets/", "models/"]
    assert integration.allowed_projects == ["project-1"]
    assert integration.include_root_files is False


def test_a_created_integration_holds_only_what_the_api_answers_in_clear(kili, api):
    """The API answers a creation with the location of the storage encrypted."""
    api.answer("createDataIntegration", saved_integration)

    integration = kili.storages.integrations.create_gcp("my-bucket", "Bucket")

    assert set(api.documents_of("createDataIntegration")[0].split()) >= {
        "id",
        "name",
        "platform",
        "status",
        "allowedPaths",
        "allowedProjects",
        "includeRootFiles",
        "internalProcessingAuthorized",
    }
    assert "gcpBucketName" not in api.documents_of("createDataIntegration")[0]
    with pytest.raises(FieldNotSelectedError, match="DataIntegrationFields.gcp_bucket_name"):
        _ = integration.gcp_bucket_name


def test_a_created_integration_does_not_show_the_secrets_it_was_given(kili, api):
    api.answer("createDataIntegration", saved_integration)

    integration = kili.storages.integrations.create_azure(
        CONTAINER_URL, "Container", sas_token=SAS_TOKEN, is_using_service_credentials=True
    )

    assert api.variables_of("createDataIntegration")[0]["data"]["azureSASToken"] == SAS_TOKEN
    assert "azureSASToken" not in api.documents_of("createDataIntegration")[0]
    assert "secret-signature" not in repr(integration)
    # a credential is no field of the object: nothing reads it back, nor can select it
    assert "azure_sas_token" not in type(integration).model_fields
    assert not hasattr(DataIntegrationFields, "azure_sas_token")


def test_create_azure(kili, api):
    api.answer("createDataIntegration", saved_integration)

    integration = kili.storages.integrations.create_azure(
        CONTAINER_URL,
        "Container",
        sas_token=SAS_TOKEN,
        is_using_service_credentials=False,
        tenant_id="tenant-1",
        allowed_path="datasets/",
        internal_processing_authorized=True,
    )

    assert api.variables_of("createDataIntegration") == [
        {
            "data": {
                "allowedPaths": ["datasets/"],
                "azureConnectionURL": CONTAINER_URL,
                "azureIsUsingServiceCredentials": False,
                "azureSASToken": SAS_TOKEN,
                "azureTenantId": "tenant-1",
                "internalProcessingAuthorized": True,
                "name": "Container",
                "platform": "Azure",
                "status": "CHECKING",
            }
        }
    ]
    assert (integration.id, integration.name) == ("integration-1", "Container")
    assert integration.allowed_paths == ["datasets/"]
    assert integration.internal_processing_authorized is True


def test_create_gcp(kili, api):
    api.answer("createDataIntegration", saved_integration)

    integration = kili.storages.integrations.create_gcp(
        "my-gcs-bucket", "GCS bucket", allowed_projects=["project-1", "project-2"]
    )

    assert api.variables_of("createDataIntegration") == [
        {
            "data": {
                "allowedProjects": ["project-1", "project-2"],
                "gcpBucketName": "my-gcs-bucket",
                "name": "GCS bucket",
                "platform": "GCP",
                "status": "CHECKING",
            }
        }
    ]
    assert integration.platform == DataIntegrationPlatform.GCP
    assert integration.allowed_projects == ["project-1", "project-2"]


def test_create_s3(kili, api):
    api.answer("createDataIntegration", saved_integration)

    integration = kili.storages.integrations.create_s3(
        "https://minio.kili.test",
        "my-minio-bucket",
        "MinIO bucket",
        access_key="access",
        secret_key="secret",
        session_token="session",
        region="us-east-1",
    )

    assert api.variables_of("createDataIntegration") == [
        {
            "data": {
                "name": "MinIO bucket",
                "platform": "CustomS3",
                "s3AccessKey": "access",
                "s3BucketName": "my-minio-bucket",
                "s3Endpoint": "https://minio.kili.test",
                "s3Region": "us-east-1",
                "s3SecretKey": "secret",
                "s3SessionToken": "session",
                "status": "CHECKING",
            }
        }
    ]
    assert integration.platform == DataIntegrationPlatform.CustomS3
    document = api.documents_of("createDataIntegration")[0]
    assert not {"s3AccessKey", "s3SecretKey", "s3SessionToken"} & set(document.split())


@pytest.mark.parametrize(
    ("method", "arguments", "message"),
    [
        ("create_aws", ("my-bucket", "eu-west-1", " "), "name cannot be empty or None"),
        ("create_aws", ("", "eu-west-1", "Bucket"), "bucket_name cannot be empty or None"),
        ("create_aws", ("my-bucket", "", "Bucket"), "region cannot be empty or None"),
        ("create_azure", (CONTAINER_URL, ""), "name cannot be empty or None"),
        ("create_azure", ("  ", "Container"), "connection_url cannot be empty or None"),
        ("create_gcp", ("my-bucket", ""), "name cannot be empty or None"),
        ("create_gcp", ("", "Bucket"), "bucket_name cannot be empty or None"),
        ("create_s3", ("https://minio.kili.test", "my-bucket", ""), "name cannot be empty"),
        ("create_s3", ("", "my-bucket", "Bucket"), "endpoint cannot be empty or None"),
        ("create_s3", ("https://minio.kili.test", "", "Bucket"), "bucket_name cannot be empty"),
    ],
)
def test_create_refuses_an_empty_name_or_location_before_any_request(
    kili, api, method, arguments, message
):
    with pytest.raises(ValueError, match=message):
        getattr(kili.storages.integrations, method)(*arguments)

    assert api.requests == []


def test_an_integration_the_api_refuses_raises_its_error(kili, api):
    api.raise_on("createDataIntegration", GraphQLError("Data integration payload is invalid"))

    with pytest.raises(GraphQLError, match="Data integration payload is invalid"):
        kili.storages.integrations.create_gcp("my-bucket", "Bucket")


def test_update_sends_only_what_is_given(kili, api):
    api.answer("updatePropertiesInDataIntegration", saved_integration)

    integration = kili.storages.integrations.update(
        "integration-1",
        name="Renamed",
        allowed_path="datasets/",
        status=DataIntegrationStatus.DISCONNECTED,
        s3_secret_key="new-secret",
        s3_region="eu-west-3",
        include_root_files=True,
    )

    assert api.variables_of("updatePropertiesInDataIntegration") == [
        {
            "data": {
                "allowedPaths": ["datasets/"],
                "includeRootFiles": True,
                "name": "Renamed",
                "s3Region": "eu-west-3",
                "s3SecretKey": "new-secret",
                "status": "DISCONNECTED",
            },
            "where": {"id": "integration-1"},
        }
    ]
    assert isinstance(integration, DataIntegration)
    assert (integration.name, integration.s3_region) == ("Renamed", "eu-west-3")
    assert integration.status == DataIntegrationStatus.DISCONNECTED


def test_update_needs_the_id_of_the_integration(kili, api):
    with pytest.raises(ValueError, match="integration_id cannot be empty or None"):
        kili.storages.integrations.update("", name="Renamed")

    assert api.requests == []


def test_update_needs_a_property_to_change(kili, api):
    with pytest.raises(ValueError, match="Give at least one property of the integration"):
        kili.storages.integrations.update("integration-1")

    assert api.requests == []


def test_update_can_set_a_property_to_false(kili, api):
    api.answer("updatePropertiesInDataIntegration", saved_integration)

    integration = kili.storages.integrations.update("integration-1", include_root_files=False)

    assert integration.include_root_files is False
    assert api.variables_of("updatePropertiesInDataIntegration")[0]["data"] == {
        "includeRootFiles": False
    }


def test_delete_returns_the_id_of_the_integration(kili, api):
    api.answer("deleteDataIntegration", "integration-1")

    assert kili.storages.integrations.delete("integration-1") == "integration-1"
    assert api.variables_of("deleteDataIntegration") == [{"where": {"id": "integration-1"}}]


def test_delete_needs_the_id_of_the_integration(kili, api):
    with pytest.raises(ValueError, match="integration_id cannot be empty or None"):
        kili.storages.integrations.delete(" ")

    assert api.requests == []


# ----------------------------------------------------------------------------- connections


def connection_rows(count):
    return [
        {
            "id": f"connection-{index}",
            "lastCheck": "2026-12-01T10:00:00.000Z",
            "numberOfAssets": index,
            "selectedFolders": None,
            "projectId": "project-1",
        }
        for index in range(count)
    ]


def test_the_connections_of_a_project_come_in_one_request(kili, api):
    api.answer("dataConnections", connection_rows(3))

    connections = kili.storages.connections.list(filter={"project_id": "project-1"})

    assert [connection.id for connection in connections] == [
        "connection-0",
        "connection-1",
        "connection-2",
    ]
    assert isinstance(connections[0], DataConnection)
    assert connections[2].number_of_assets == 2
    assert connections[0].last_check.year == 2026
    with pytest.raises(FieldNotSelectedError, match="DataConnectionFields.prefix"):
        _ = connections[0].prefix
    assert api.documents_of("dataConnections") == [
        "query dataConnections($where_0: DataConnectionsWhere!, $first_0: PageSize!,"
        " $skip_0: Int!) {\n"
        "  dataConnections(where: $where_0, first: $first_0, skip: $skip_0) {\n"
        "    id\n"
        "    lastCheck\n"
        "    numberOfAssets\n"
        "    selectedFolders\n"
        "    projectId\n"
        "  }\n"
        "}"
    ]
    assert api.variables_of("dataConnections") == [
        {"where": {"projectId": "project-1"}, "first": 500, "skip": 0}
    ]


def test_first_and_skip_cut_the_connections_the_api_returns_whole(kili, api):
    """The API ignores the page it is asked: it always answers every connection."""
    api.answer("dataConnections", connection_rows(5))

    connections = kili.storages.connections.list(
        filter={"integration_id": "integration-1", "project_id": "project-1"}, skip=1, first=2
    )

    assert [connection.id for connection in connections] == ["connection-1", "connection-2"]
    assert api.variables_of("dataConnections") == [
        {
            "where": {"integrationId": "integration-1", "projectId": "project-1"},
            "first": 500,
            "skip": 0,
        }
    ]


def test_one_connection_is_read_by_its_id(kili, api):
    api.answer("dataConnection", {"id": "connection-1", "dataDifferencesSummary": {"added": 4}})

    connections = kili.storages.connections.list(
        filter={"connection_id": "connection-1"},
        fields=[
            DataConnectionFields.id,
            DataConnectionFields.data_differences_summary().fields(
                DataDifferencesSummaryFields.added
            ),
        ],
    )

    assert len(connections) == 1
    assert connections[0].data_differences_summary.added == 4
    assert api.documents_of("dataConnection") == [
        "query dataConnection($where_0: DataConnectionIdWhere!) {\n"
        "  dataConnection(where: $where_0) {\n"
        "    id\n"
        "    dataDifferencesSummary {\n"
        "      added\n"
        "    }\n"
        "  }\n"
        "}"
    ]
    assert api.variables_of("dataConnection") == [{"where": {"id": "connection-1"}}]


def test_one_connection_skipped_is_none(kili, api):
    api.answer("dataConnection", connection_rows(1)[0])

    assert kili.storages.connections.list(filter={"connection_id": "connection-0"}, skip=1) == []


def test_connections_with_a_view(kili, api):
    class Integration(DataIntegrationView):
        name: str

    class Connection(DataConnectionView):
        id: str
        prefix: Optional[str]
        data_integration: Integration

    api.answer(
        "dataConnections",
        [{"id": "connection-1", "prefix": "data/", "dataIntegration": {"name": "Bucket"}}],
    )

    connections = kili.storages.connections.list(
        filter={"project_id": "project-1"}, view=Connection
    )

    assert connections == [
        Connection(id="connection-1", prefix="data/", data_integration=Integration(name="Bucket"))
    ]
    assert (
        "    id\n    prefix\n    dataIntegration {\n      name\n    }\n"
        in api.documents_of("dataConnections")[0]
    )


@pytest.mark.parametrize(
    ("options", "message"),
    [
        (None, "At least one of connection_id, integration_id or project_id"),
        ({}, "At least one of connection_id, integration_id or project_id"),
        ({"project_id": None}, "At least one of connection_id, integration_id or project_id"),
        (
            {"connection_id": "connection-1", "project_id": "project-1"},
            "`connection_id` names one connection",
        ),
        (
            {"connection_id": "connection-1", "integration_id": "integration-1"},
            "`connection_id` names one connection",
        ),
    ],
)
@pytest.mark.parametrize("method", ["list", "list_as_generator"])
def test_the_connections_to_read_must_be_named(kili, api, method, options, message):
    with pytest.raises(ValueError, match=message):
        getattr(kili.storages.connections, method)(filter=options)

    assert api.requests == []


def test_the_connections_generator_requests_nothing_before_it_is_read(kili, api):
    api.answer("dataConnections", connection_rows(3))

    connections = kili.storages.connections.list_as_generator(
        filter={"project_id": "project-1"}, first=2
    )

    assert api.requests == []
    assert [connection.id for connection in connections] == ["connection-0", "connection-1"]
    assert api.root_fields == ["dataConnections"]


def test_create_connects_an_integration_to_a_project(kili, api):
    api.answer("countDataIntegrations", 1)
    api.answer(
        "addDataConnection",
        {
            "id": "connection-1",
            "projectId": "project-1",
            "dataIntegrationId": "integration-1",
            "selectedFolders": None,
            "prefix": "data/images/",
            "include": ["*.jpg"],
            "exclude": ["*/thumbnails/*"],
        },
    )

    connection = kili.storages.connections.create(
        "project-1",
        "integration-1",
        prefix="data/images/",
        include=["*.jpg"],
        exclude=["*/thumbnails/*"],
    )

    assert isinstance(connection, DataConnection)
    assert (connection.id, connection.project_id) == ("connection-1", "project-1")
    assert (connection.data_integration_id, connection.prefix) == ("integration-1", "data/images/")
    assert api.variables_of("countDataIntegrations") == [{"where": {"id": "integration-1"}}]
    assert api.variables_of("addDataConnection") == [
        {
            "data": {
                "exclude": ["*/thumbnails/*"],
                "include": ["*.jpg"],
                "integrationId": "integration-1",
                "prefix": "data/images/",
                "projectId": "project-1",
            }
        }
    ]


def test_create_warns_that_selected_folders_are_deprecated(kili, api):
    api.answer("countDataIntegrations", 1)
    api.answer(
        "addDataConnection",
        {
            "id": "connection-1",
            "projectId": "project-1",
            "dataIntegrationId": "integration-1",
            "selectedFolders": ["folder/"],
            "prefix": None,
            "include": None,
            "exclude": None,
        },
    )

    with pytest.warns(
        DeprecationWarning, match="selected_folders argument is deprecated"
    ) as warned:
        connection = kili.storages.connections.create(
            "project-1", "integration-1", selected_folder="folder/"
        )

    # reported in the caller's file: Python hides a deprecation reported in the SDK's
    assert [warning.filename for warning in warned] == [__file__]
    assert connection.selected_folders == ["folder/"]
    assert api.variables_of("addDataConnection")[0]["data"]["selectedFolders"] == ["folder/"]


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (
            {"allowed_path": "datasets/", "allowed_paths": ["models/"]},
            "Give `allowed_path` or `allowed_paths`: not both.",
        ),
        (
            {"allowed_project": "project-1", "allowed_projects": ["project-2"]},
            "Give `allowed_project` or `allowed_projects`: not both.",
        ),
    ],
)
@pytest.mark.parametrize(
    "call",
    [
        lambda integrations, pair: integrations.create_aws("bucket", "eu-west-1", "Name", **pair),
        lambda integrations, pair: integrations.create_azure(CONTAINER_URL, "Name", **pair),
        lambda integrations, pair: integrations.create_gcp("bucket", "Name", **pair),
        lambda integrations, pair: integrations.create_s3(
            "https://minio.kili.test", "bucket", "Name", **pair
        ),
        lambda integrations, pair: integrations.update("integration-1", **pair),
    ],
    ids=["create_aws", "create_azure", "create_gcp", "create_s3", "update"],
)
def test_an_integration_refuses_one_path_or_project_given_with_several(
    kili, api, call, arguments, message
):
    with pytest.raises(ValueError, match=message):
        call(kili.storages.integrations, arguments)

    assert api.requests == []


def test_create_refuses_an_integration_that_is_not_found(kili, api):
    api.answer("countDataIntegrations", 0)

    with pytest.raises(NotFound, match="integration-9"):
        kili.storages.connections.create("project-1", "integration-9")

    assert "addDataConnection" not in api.root_fields


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (("", "integration-1"), "project_id cannot be empty or None"),
        (("project-1", " "), "cloud_storage_integration_id cannot be empty or None"),
    ],
)
def test_create_needs_a_project_and_an_integration(kili, api, arguments, message):
    with pytest.raises(ValueError, match=message):
        kili.storages.connections.create(*arguments)

    assert api.requests == []


# ------------------------------------------------------------------------- synchronisation


class Clock:
    """Time that only passes when the synchronisation waits."""

    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture()
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(storage_sync, "sleep", clock.sleep)
    monkeypatch.setattr(storage_sync, "monotonic", lambda: clock.now)
    return clock


class FakeStorage:
    """Kili's side of a synchronisation: a check finds differences, which are then applied."""

    def __init__(self, api, *, added=0, removed=0, assets=10, error=None, warnings=None) -> None:
        self.assets = assets
        self.connection = {
            "id": "connection-1",
            "projectId": "project-1",
            "isChecking": False,
            "numberOfAssets": assets,
            "selectedFolders": None,
            "prefix": "data/",
            "include": ["*.jpg"],
            "exclude": None,
            "dataIntegration": {
                "id": "integration-1",
                "platform": "AWS",
                "status": "CONNECTED",
                "azureIsUsingServiceCredentials": None,
                "azureSASToken": None,
                "azureConnectionURL": None,
            },
            "dataDifferencesSummary": None,
        }
        self.found = {
            "added": added,
            "removed": removed,
            "total": added + removed,
            "warnings": warnings,
            "error": error,
        }
        # how many times the check is seen running after it started
        self.checking_reads = 0
        # whether Kili applies the differences it is asked to
        self.applies = True
        self._running = 0
        api.answer("dataConnection", self._read)
        api.answer("computeDifferences", self._check)
        api.answer("validateDataDifferences", self._apply)
        api.answer("countAssets", lambda _: self.assets)

    def _read(self, _):
        row = copy.deepcopy(self.connection)
        row["isChecking"] = row["isChecking"] or self._running > 0
        self._running = max(0, self._running - 1)
        return row

    def _check(self, _):
        self._running = self.checking_reads
        self.connection["dataDifferencesSummary"] = dict(self.found)
        return {"id": "connection-1"}

    def _apply(self, variables):
        if self.applies:
            summary = self.connection["dataDifferencesSummary"]
            if variables["where"]["type"] == "ADD":
                change, summary["added"] = summary["added"], 0
            else:
                change, summary["added"], summary["removed"] = -summary["removed"], 0, 0
            self.assets += change
            self.connection["numberOfAssets"] += change
        return {"id": "connection-1"}


def test_sync_adds_the_new_files_and_removes_the_extraneous_ones(kili, api, clock):
    storage = FakeStorage(api, added=5, removed=2, warnings=["2 files were ignored"])

    result = kili.storages.connections.sync("connection-1", delete_extraneous_files=True)

    assert result == ConnectionSyncResult(
        connection_id="connection-1",
        project_id="project-1",
        to_add=5,
        to_remove=2,
        added=5,
        removed=2,
        number_of_assets=13,
        warnings=("2 files were ignored",),
    )
    assert storage.assets == 13
    assert api.root_fields == [
        "dataConnection",  # is it checking already? where are its files?
        "computeDifferences",
        "dataConnection",  # is the check over?
        "dataConnection",  # what did it find?
        "countAssets",
        "validateDataDifferences",
        "countAssets",
        "countAssets",
        "validateDataDifferences",
        "countAssets",
        "dataConnection",  # the assets it holds now
    ]
    assert api.variables_of("computeDifferences") == [{"where": {"id": "connection-1"}}]
    assert api.variables_of("validateDataDifferences") == [
        {"where": {"connectionId": "connection-1", "type": "ADD"}},
        {"where": {"connectionId": "connection-1", "type": "REMOVE"}},
    ]
    assert api.variables_of("countAssets")[0] == {"where": {"project": {"id": "project-1"}}}


def test_sync_keeps_the_extraneous_files_unless_told_to_delete_them(kili, api, clock, caplog):
    FakeStorage(api, added=5, removed=2)

    with caplog.at_level(logging.INFO, logger=storage_sync.logger.name):
        result = kili.storages.connections.sync("connection-1")

    assert (result.to_add, result.to_remove) == (5, 2)
    assert (result.added, result.removed, result.number_of_assets) == (5, 0, 15)
    assert api.variables_of("validateDataDifferences") == [
        {"where": {"connectionId": "connection-1", "type": "ADD"}}
    ]
    assert "Use delete_extraneous_files=True to remove 2 extraneous file(s)." in caplog.messages


def test_a_dry_run_checks_the_storage_and_changes_nothing_in_the_project(kili, api, clock, caplog):
    storage = FakeStorage(api, added=5, removed=2)

    with caplog.at_level(logging.INFO, logger=storage_sync.logger.name):
        result = kili.storages.connections.sync(
            "connection-1", delete_extraneous_files=True, dry_run=True
        )

    assert (result.to_add, result.to_remove) == (5, 2)
    assert (result.added, result.removed, result.number_of_assets) == (0, 0, 10)
    assert storage.assets == 10
    assert api.root_fields == [
        "dataConnection",
        "computeDifferences",
        "dataConnection",
        "dataConnection",
    ]
    assert "Dry run: no data will be added or removed." in caplog.messages
    assert not [message for message in caplog.messages if message.startswith(("Added", "Removed"))]


def test_sync_with_nothing_to_do(kili, api, clock, caplog):
    FakeStorage(api)

    with caplog.at_level(logging.INFO, logger=storage_sync.logger.name):
        result = kili.storages.connections.sync("connection-1", delete_extraneous_files=True)

    assert result == ConnectionSyncResult(
        connection_id="connection-1",
        project_id="project-1",
        to_add=0,
        to_remove=0,
        added=0,
        removed=0,
        number_of_assets=10,
    )
    assert "validateDataDifferences" not in api.root_fields
    assert "No differences found. Nothing to synchronize." in caplog.messages


def test_sync_waits_for_the_check_with_longer_and_longer_pauses(kili, api, clock):
    storage = FakeStorage(api, added=1)
    storage.checking_reads = 4

    kili.storages.connections.sync("connection-1", dry_run=True)

    # a second for the check to show, the pauses of the wait, a second for its result to show
    assert clock.sleeps == [1, 1, 2, 4, 4, 1]


def test_sync_refuses_a_connection_that_is_already_being_checked(kili, api, clock):
    storage = FakeStorage(api)
    storage.connection["isChecking"] = True

    with pytest.raises(ValueError, match="Data connection is already currently checking"):
        kili.storages.connections.sync("connection-1")

    assert api.root_fields == ["dataConnection"]


def test_sync_gives_up_on_a_check_that_does_not_end(kili, api, clock):
    storage = FakeStorage(api, added=1)
    storage.checking_reads = 10_000

    with pytest.raises(TimeoutError, match="connection-1 is still checking after 300 seconds"):
        kili.storages.connections.sync("connection-1")

    assert 300 <= clock.now < 310
    assert "validateDataDifferences" not in api.root_fields


def test_sync_raises_the_error_of_a_check_that_failed(kili, api, clock):
    """A check that fails reports no difference: it is not a storage that is up to date."""
    FakeStorage(api, error="Access denied to the bucket")

    with pytest.raises(RuntimeError, match="status CONNECTED: Access denied to the bucket"):
        kili.storages.connections.sync("connection-1")

    assert "validateDataDifferences" not in api.root_fields


def test_sync_raises_the_error_of_a_check_that_failed_without_a_reason(kili, api, clock):
    """The check of a storage whose integration is not connected fails with an empty error."""
    storage = FakeStorage(api, error="")
    storage.connection["dataIntegration"]["status"] = "DISCONNECTED"

    with pytest.raises(
        RuntimeError, match="connection-1, whose integration has the status DISCONNECTED: no reason"
    ):
        kili.storages.connections.sync("connection-1", dry_run=True)


def test_sync_gives_up_on_differences_the_project_never_holds(kili, api, clock):
    storage = FakeStorage(api, added=5)
    storage.applies = False

    with pytest.raises(TimeoutError, match="before: 10 assets, after: 10 assets"):
        kili.storages.connections.sync("connection-1")

    assert api.root_fields.count("validateDataDifferences") == 1


def test_sync_needs_the_id_of_the_connection(kili, api):
    with pytest.raises(ValueError, match="connection_id cannot be empty or None"):
        kili.storages.connections.sync("")

    assert api.requests == []


def azure_storage(api, **integration):
    storage = FakeStorage(api, added=1)
    storage.connection["dataIntegration"] = {
        "id": "integration-1",
        "platform": "Azure",
        "status": "CONNECTED",
        "azureIsUsingServiceCredentials": True,
        "azureSASToken": SAS_TOKEN,
        "azureConnectionURL": CONTAINER_URL,
        **integration,
    }
    return storage


def test_sync_lists_itself_the_files_of_an_azure_container_kili_cannot_reach(
    kili, api, clock, monkeypatch
):
    azure_storage(api)
    api.answer("projects", [{"id": "project-1", "inputType": "IMAGE", "jsonInterface": "{}"}])
    listed = []

    def list_blobs(connection_url, sas_token, input_type, **filters):
        listed.append((connection_url, sas_token, input_type, filters))
        return AzureBlobs(
            paths=["data/a.jpg", "data/b.jpg"],
            content_types=["image/jpeg", "image/jpeg"],
            warnings=[MISSING_CONTENT_TYPE],
        )

    monkeypatch.setattr(storage_sync, "list_azure_blobs", list_blobs)

    result = kili.storages.connections.sync("connection-1", dry_run=True)

    assert result.to_add == 1
    assert listed == [
        (
            CONTAINER_URL,
            SAS_TOKEN,
            InputType.IMAGE,
            {"selected_folders": None, "prefix": "data/", "include": ["*.jpg"], "exclude": None},
        )
    ]
    assert api.variables_of("computeDifferences") == [
        {
            "where": {"id": "connection-1"},
            "data": {
                "blobPaths": ["data/a.jpg", "data/b.jpg"],
                "contentTypes": ["image/jpeg", "image/jpeg"],
                "warnings": [MISSING_CONTENT_TYPE],
            },
        }
    ]


def test_sync_leaves_to_kili_the_files_of_an_azure_container_it_reaches(kili, api, clock):
    azure_storage(api, azureIsUsingServiceCredentials=False)

    kili.storages.connections.sync("connection-1", dry_run=True)

    assert api.variables_of("computeDifferences") == [{"where": {"id": "connection-1"}}]
    assert "projects" not in api.root_fields


def test_sync_does_not_show_the_token_of_an_azure_container_it_cannot_list(kili, api, clock):
    azure_storage(api, azureConnectionURL=None)

    with pytest.raises(ValueError, match="needs a SAS token and a connection URL") as raised:
        kili.storages.connections.sync("connection-1")

    assert "connection-1" in str(raised.value)
    assert "secret-signature" not in str(raised.value)
    assert "computeDifferences" not in api.root_fields


def test_a_call_is_named_in_the_headers_of_its_requests(kili, api, clock):
    api.answer("countDataIntegrations", 0)
    FakeStorage(api)

    kili.storages.integrations.count()
    assert LogContext()["kili-client-method-name"] == "storages.integrations.count"

    kili.storages.connections.sync("connection-1")
    assert LogContext()["kili-client-method-name"] == "storages.connections.sync"


def test_the_namespaces_of_storages_are_built_once(kili):
    assert kili.storages.integrations is kili.storages.integrations
    assert kili.storages.connections is kili.storages.connections


def test_calling_a_namespace_lists_its_methods(kili):
    with pytest.raises(TypeError, match=r"kili\.storages\.integrations\.list\(\)"):
        kili.storages.integrations()


# ------------------------------------------------------------------- the files of a container


def blob(name, content_type="image/jpeg"):
    return SimpleNamespace(name=name, content_settings=SimpleNamespace(content_type=content_type))


class FakeContainer:
    """An Azure container: lists its blobs, as the Azure SDK does."""

    def __init__(self, blobs) -> None:
        self.blobs = blobs
        self.prefixes: list[Optional[str]] = []

    def list_blobs(self, name_starts_with=None):
        self.prefixes.append(name_starts_with)
        return [
            blob
            for blob in self.blobs
            if name_starts_with is None or str(blob.name).startswith(name_starts_with)
        ]


@pytest.fixture()
def container(monkeypatch):
    def with_blobs(*blobs):
        fake = FakeContainer(list(blobs))
        monkeypatch.setattr(storage_azure, "_container_client", lambda url, token: fake)
        return fake

    return with_blobs


def test_the_files_of_a_container_a_project_takes(container):
    container(
        blob("images/a.jpg"),
        blob("images/b.png", "image/png"),
        blob("images/notes.txt", "text/plain"),
        blob("images/unknown", None),
        blob(None),
    )

    blobs = list_azure_blobs(CONTAINER_URL, SAS_TOKEN, InputType.IMAGE)

    assert blobs.paths == ["images/a.jpg", "images/b.png"]
    assert blobs.content_types == ["image/jpeg", "image/png"]
    assert blobs.warnings == [UNSUPPORTED_CONTENT_TYPE, MISSING_CONTENT_TYPE]


def test_a_prefix_is_given_to_azure_and_replaces_the_selected_folders(container):
    fake = container(blob("train/a.jpg"), blob("test/b.jpg"), blob("other/c.jpg"))

    with_prefix = list_azure_blobs(
        CONTAINER_URL, SAS_TOKEN, InputType.IMAGE, prefix="train/", selected_folders=["test/"]
    )
    with_folders = list_azure_blobs(
        CONTAINER_URL, SAS_TOKEN, InputType.IMAGE, selected_folders=["test/", "other/"]
    )

    assert with_prefix.paths == ["train/a.jpg"]
    assert with_folders.paths == ["test/b.jpg", "other/c.jpg"]
    assert fake.prefixes == ["train/", None]


def test_the_patterns_to_include_and_to_exclude(container):
    container(
        blob("data/a.jpg"),
        blob("data/b.png", "image/png"),
        blob("data/thumbnails/a.jpg"),
        blob("archive/c.jpg"),
    )

    blobs = list_azure_blobs(
        CONTAINER_URL,
        SAS_TOKEN,
        InputType.IMAGE,
        include=["data/", "*.png"],
        exclude=["*/thumbnails/*"],
    )

    assert blobs.paths == ["data/a.jpg", "data/b.png"]
    assert blobs.warnings == []


@pytest.mark.parametrize(
    ("pattern", "regex"),
    [
        ("data/", "^data/"),
        ("*.jpg", r"^.+\.jpg$"),
        ("data/*/images/*", "^data/.+/images/.+$"),
        ("a+b", r"^a\+b"),
    ],
)
def test_a_pattern_as_a_regular_expression(pattern, regex):
    assert pattern_regex(pattern) == regex


@pytest.mark.parametrize(
    ("input_type", "content_type", "kept"),
    [
        (InputType.IMAGE, "image/tiff", True),
        (InputType.IMAGE, "video/mp4", False),
        (InputType.VIDEO, "video/mp4", True),
        (InputType.PDF, "application/pdf", True),
        (InputType.PDF, "application/json", False),
        (InputType.TEXT, "text/plain; charset=utf-8", True),
        (InputType.TEXT, "application/json", True),
        (InputType.TEXT, "text/markdown", False),
    ],
)
def test_the_content_types_each_type_of_project_takes(container, input_type, content_type, kept):
    container(blob("file", content_type))

    blobs = list_azure_blobs(CONTAINER_URL, SAS_TOKEN, input_type)

    assert blobs.paths == (["file"] if kept else [])
    assert blobs.warnings == ([] if kept else [UNSUPPORTED_CONTENT_TYPE])


def test_a_type_of_project_that_takes_no_file_of_a_storage(container):
    container(blob("sound.mp3", "audio/mpeg"))

    with pytest.raises(ValueError, match="Unknown project input type: AUDIO"):
        list_azure_blobs(CONTAINER_URL, SAS_TOKEN, InputType.AUDIO)


def test_the_account_and_the_container_of_a_connection_url():
    assert split_connection_url(CONTAINER_URL) == ("myaccount", "mycontainer")
    assert split_connection_url("https://myaccount.blob.core.windows.net/a/b") == (
        "myaccount",
        "a/b",
    )


@pytest.mark.parametrize(
    "url",
    ["https://myaccount.blob.core.windows.net", "https://example.com/mycontainer", "nonsense"],
)
def test_a_url_that_is_not_the_one_of_a_container_is_refused(url):
    with pytest.raises(ValueError, match="is not the URL of an Azure container"):
        split_connection_url(url)


def test_the_container_is_reached_with_the_sas_token():
    pytest.importorskip("azure.storage.blob")

    client = storage_azure._container_client(CONTAINER_URL, SAS_TOKEN)

    assert (client.account_name, client.container_name) == ("myaccount", "mycontainer")
    assert client.url.startswith("https://myaccount.blob.core.windows.net/mycontainer")
