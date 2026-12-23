"""Storages domain namespace for the Kili Python SDK."""
# pylint: disable=too-many-lines

from collections.abc import Iterator, Sequence
from functools import cached_property
from typing import Any, List, Optional, TypedDict, TypeVar, Union, overload

from typeguard import typechecked

from kili.domain_api.base import DomainNamespace
from kili.domain_api.common.arguments import one_or_several
from kili.domain_api.common.caller_warning import warn_caller
from kili.domain_api.common.listing import list_objects, read_objects, resolve_selection
from kili.domain_api.common.storage_sync import ConnectionSyncResult, synchronize_connection
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.custom_fields import (
    DataConnectionFields,
    DataConnectionSelector,
    DataIntegrationFields,
    DataIntegrationSelector,
)
from kili.domain_api.graphql.generated.custom_queries import Query
from kili.domain_api.graphql.generated.enums import DataIntegrationPlatform, DataIntegrationStatus
from kili.domain_api.graphql.generated.fragments import DataConnection, DataIntegration
from kili.domain_api.graphql.generated.input_types import (
    DataConnectionIdWhere,
    DataConnectionInput,
    DataConnectionsWhere,
    DataIntegrationData,
    DataIntegrationWhere,
)
from kili.domain_api.graphql.generated.views import DataConnectionView, DataIntegrationView
from kili.exceptions import NotFound

__all__ = [
    "ConnectionFilter",
    "ConnectionSyncResult",
    "ConnectionsNamespace",
    "DEFAULT_CONNECTION_FIELDS",
    "DEFAULT_INTEGRATION_FIELDS",
    "IntegrationFilter",
    "IntegrationsNamespace",
    "StoragesNamespace",
]

IntegrationViewT = TypeVar("IntegrationViewT", bound=DataIntegrationView)
ConnectionViewT = TypeVar("ConnectionViewT", bound=DataConnectionView)

DEFAULT_INTEGRATION_FIELDS: tuple[DataIntegrationSelector, ...] = (
    DataIntegrationFields.name,
    DataIntegrationFields.id,
    DataIntegrationFields.platform,
    DataIntegrationFields.status,
)

DEFAULT_CONNECTION_FIELDS: tuple[DataConnectionSelector, ...] = (
    DataConnectionFields.id,
    DataConnectionFields.last_check,
    DataConnectionFields.number_of_assets,
    DataConnectionFields.selected_folders,
    DataConnectionFields.project_id,
)

# The API returns every connection of a project or of an integration in one answer, whatever
# the page asked for: one request is sent, which asks for the largest page the API accepts.
CONNECTIONS_PER_REQUEST = 500


class IntegrationFilter(TypedDict, total=False):
    """The cloud storage integrations to keep.

    Attributes:
        integration_id: id of the integration. Kili answers the id of no integration with an
            error, a `GraphQLError`, and not with an empty list.
        name: name of the integration.
        platform: the platform of the storage.
        status: whether Kili reaches the storage.
    """

    integration_id: Optional[str]
    name: Optional[str]
    platform: Optional[DataIntegrationPlatform]
    status: Optional[DataIntegrationStatus]


class ConnectionFilter(TypedDict, total=False):
    """The cloud storage connections to keep: at least one of the ids is given.

    Attributes:
        connection_id: id of the connection. It names one connection: exclusive with the
            other ids.
        integration_id: id of the cloud storage integration the connections use.
        project_id: id of the project the connections bring assets to.
    """

    connection_id: Optional[str]
    integration_id: Optional[str]
    project_id: Optional[str]


def _integration_where(options: Optional[IntegrationFilter]) -> DataIntegrationWhere:
    options = options or {}
    return DataIntegrationWhere(
        id=options.get("integration_id"),
        name=options.get("name"),
        platform=options.get("platform"),
        status=options.get("status"),
    )


def _connections_query(
    options: Optional[ConnectionFilter], selection: Sequence[DataConnectionSelector]
) -> tuple[DataConnectionFields, str]:
    """The root field that reads the connections of a filter, one or a list, and its name."""
    options = options or {}
    connection_id = options.get("connection_id")
    integration_id = options.get("integration_id")
    project_id = options.get("project_id")
    if connection_id is None and integration_id is None and project_id is None:
        raise ValueError(
            "At least one of connection_id, integration_id or project_id must be given in `filter`."
        )
    if connection_id is None:
        where = DataConnectionsWhere(project_id=project_id, integration_id=integration_id)
        root = Query.data_connections(where=where, first=CONNECTIONS_PER_REQUEST, skip=0)
        return root.fields(*selection), "dataConnections"
    if integration_id is not None or project_id is not None:
        raise ValueError(
            "`connection_id` names one connection: give it without `integration_id` and"
            " `project_id`."
        )
    root = Query.data_connection(where=DataConnectionIdWhere(id=connection_id))
    return root.fields(*selection), "dataConnection"


def _connection_rows(
    api: GraphQLApi, query: tuple[DataConnectionFields, str], first: Optional[int], skip: int
) -> Iterator[dict[str, Any]]:
    """Fetch the connections of a query, once they are iterated over."""
    answer = api.select(*query)
    connections = answer if isinstance(answer, list) else [answer]
    yield from connections[skip : None if first is None else skip + first]


def _not_blank(value: str, name: str) -> None:
    if not value.strip():
        raise ValueError(f"{name} cannot be empty or None")


class IntegrationsNamespace(DomainNamespace):
    """The cloud storage integrations of your organization: the buckets Kili may read.

    An integration says where a storage is and how Kili reaches it. A project reads its files
    through a connection: see `kili.storages.connections`.

    Examples:
        >>> kili = Kili()
        >>> integrations = kili.storages.integrations.list()
        >>> integration = kili.storages.integrations.create_gcp(
        ...     bucket_name="my-bucket", name="My GCP bucket"
        ... )
        >>> kili.storages.integrations.update(integration.id, name="Production bucket")
        >>> kili.storages.integrations.delete(integration.id)
    """

    def __init__(self, client) -> None:
        """Initialize the integrations namespace.

        Args:
            client: The Kili client instance
        """
        super().__init__(client, "storages.integrations")

    @overload
    def list(
        self,
        *,
        fields: Optional[Sequence[DataIntegrationSelector]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[IntegrationFilter] = None,
    ) -> list[DataIntegration]:
        ...

    @overload
    def list(
        self,
        *,
        view: type[IntegrationViewT],
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[IntegrationFilter] = None,
    ) -> List[IntegrationViewT]:
        ...

    @typechecked
    def list(
        self,
        *,
        fields: Optional[Sequence[DataIntegrationSelector]] = None,
        view: Optional[type[IntegrationViewT]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[IntegrationFilter] = None,
    ) -> Union[List[DataIntegration], List[IntegrationViewT]]:
        """Get the cloud storage integrations of your organization that match a set of criteria.

        Args:
            fields: The fields to fetch, among `DataIntegrationFields`. By default: the name,
                the id, the platform and the status.
            view: A view of the integrations, which lists the fields to fetch: the
                integrations are returned as instances of it. Exclusive with `fields`.
            first: Maximum number of integrations to return.
            skip: Number of integrations to skip.
            disable_tqdm: If `True`, the progress bar will be disabled.
            filter: The integrations to keep. See `IntegrationFilter`.

        Returns:
            The integrations, with the fields asked for. Reading another field raises
            `FieldNotSelectedError`.

        Examples:
            >>> integrations = kili.storages.integrations.list()

            >>> # The AWS integrations, with the paths each one is restricted to
            >>> integrations = kili.storages.integrations.list(
            ...     filter={"platform": DataIntegrationPlatform.AWS},
            ...     fields=[
            ...         DataIntegrationFields.id,
            ...         DataIntegrationFields.name,
            ...         DataIntegrationFields.allowed_paths,
            ...     ],
            ... )
            >>> integrations[0].allowed_paths

            >>> # One integration, as a view
            >>> class Bucket(DataIntegrationView):
            ...     name: str
            ...     status: DataIntegrationStatus
            >>> buckets = kili.storages.integrations.list(
            ...     filter={"integration_id": "integration_123"}, view=Bucket
            ... )
        """
        where = _integration_where(filter)
        selection = resolve_selection(fields, view, DEFAULT_INTEGRATION_FIELDS)
        rows = self._api.paginate(
            Query.data_integrations(where=where, first=0, skip=0).fields(*selection),
            "dataIntegrations",
            first=first,
            skip=skip,
            count=lambda: self._api.operations.count_data_integrations(
                where
            ).count_data_integrations,
            disable_tqdm=self._disable_tqdm(disable_tqdm),
            description="Retrieving data integrations",
        )
        return list_objects(rows, DataIntegration, view)

    @overload
    def list_as_generator(
        self,
        *,
        fields: Optional[Sequence[DataIntegrationSelector]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[IntegrationFilter] = None,
    ) -> Iterator[DataIntegration]:
        ...

    @overload
    def list_as_generator(
        self,
        *,
        view: type[IntegrationViewT],
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[IntegrationFilter] = None,
    ) -> Iterator[IntegrationViewT]:
        ...

    @typechecked
    def list_as_generator(
        self,
        *,
        fields: Optional[Sequence[DataIntegrationSelector]] = None,
        view: Optional[type[IntegrationViewT]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[IntegrationFilter] = None,
    ) -> Union[Iterator[DataIntegration], Iterator[IntegrationViewT]]:
        """Iterate over the cloud storage integrations that match a set of criteria.

        The integrations are fetched page after page, as the iteration goes: nothing is
        requested before the first one is read.

        Args:
            fields: The fields to fetch, among `DataIntegrationFields`. By default: the name,
                the id, the platform and the status.
            view: A view of the integrations, which lists the fields to fetch: the
                integrations are returned as instances of it. Exclusive with `fields`.
            first: Maximum number of integrations to return.
            skip: Number of integrations to skip.
            filter: The integrations to keep. See `IntegrationFilter`.

        Returns:
            An iterator over the integrations, with the fields asked for.

        Examples:
            >>> for integration in kili.storages.integrations.list_as_generator():
            ...     print(integration.name)
        """
        where = _integration_where(filter)
        selection = resolve_selection(fields, view, DEFAULT_INTEGRATION_FIELDS)
        rows = self._api.paginate(
            Query.data_integrations(where=where, first=0, skip=0).fields(*selection),
            "dataIntegrations",
            first=first,
            skip=skip,
        )
        return read_objects(rows, DataIntegration, view)

    @typechecked
    def count(self, filter: Optional[IntegrationFilter] = None) -> int:
        """Count the cloud storage integrations that match a set of criteria.

        Args:
            filter: The integrations to count. See `IntegrationFilter`.

        Returns:
            The number of integrations that match.

        Examples:
            >>> kili.storages.integrations.count()
            >>> kili.storages.integrations.count(
            ...     filter={"status": DataIntegrationStatus.CONNECTED}
            ... )
        """
        where = _integration_where(filter)
        return self._api.operations.count_data_integrations(where).count_data_integrations

    @typechecked
    def create_aws(
        self,
        bucket_name: str,
        region: str,
        name: str,
        *,
        access_key: Optional[str] = None,
        secret_key: Optional[str] = None,
        session_token: Optional[str] = None,
        access_point_arn: Optional[str] = None,
        role_arn: Optional[str] = None,
        role_external_id: Optional[str] = None,
        allowed_path: Optional[str] = None,
        allowed_paths: Optional[List[str]] = None,
        allowed_project: Optional[str] = None,
        allowed_projects: Optional[List[str]] = None,
        include_root_files: Optional[bool] = None,
        internal_processing_authorized: Optional[bool] = None,
    ) -> DataIntegration:
        """Create a cloud storage integration of an AWS S3 bucket.

        Kili reads the bucket through an access point, with an IAM role it assumes: it refuses
        an integration given without `access_point_arn`, `role_arn` and `role_external_id`, as
        an invalid payload. It then checks that it reaches the bucket: the integration is
        created with the status `CHECKING`, which becomes `CONNECTED` or `DISCONNECTED`.

        Args:
            bucket_name: Name of the S3 bucket.
            region: AWS region of the bucket (e.g., 'us-east-1', 'eu-west-1').
            name: Name of the integration.
            access_key: AWS access key.
            secret_key: AWS secret key.
            session_token: AWS session token, for temporary credentials.
            access_point_arn: ARN of the access point of the bucket.
            role_arn: ARN of the IAM role Kili assumes to read the bucket.
            role_external_id: External id Kili gives when it assumes the role.
            allowed_path: The path of the bucket the integration is restricted to.
            allowed_paths: The paths of the bucket the integration is restricted to.
            allowed_project: Id of the project allowed to use the integration.
            allowed_projects: Ids of the projects allowed to use the integration.
            include_root_files: Whether the files at the root of the bucket are included.
                Kili creates the integration with them included, whatever is given: change
                it with `update`.
            internal_processing_authorized: Whether Kili may process the files of the bucket
                on its servers.

        Returns:
            The created integration, with its `id`, its `name`, its `platform`, its `status`,
            its `allowed_paths`, its `allowed_projects`, its `include_root_files` and its
            `internal_processing_authorized`. The location of the storage is read with `list`.

        Raises:
            ValueError: `bucket_name`, `region` or `name` is empty, or an allowed path or project is
                given with its plural.
            GraphQLError: Kili refuses the integration.

        Examples:
            >>> integration = kili.storages.integrations.create_aws(
            ...     bucket_name="my-bucket",
            ...     region="us-west-2",
            ...     name="Production bucket",
            ...     access_point_arn="arn:aws:s3:us-west-2:123456789012:accesspoint/kili",
            ...     role_arn="arn:aws:iam::123456789012:role/KiliS3Access",
            ...     role_external_id="unique-external-id",
            ...     allowed_paths=["datasets/", "models/"],
            ... )
            >>> integration.id
        """
        _not_blank(name, "name")
        _not_blank(bucket_name, "bucket_name")
        _not_blank(region, "region")
        return self._create(
            DataIntegrationData(
                platform=DataIntegrationPlatform.AWS,
                name=name,
                s3_bucket_name=bucket_name,
                s3_region=region,
                s3_access_key=access_key,
                s3_secret_key=secret_key,
                s3_session_token=session_token,
                aws_access_point_arn=access_point_arn,
                aws_role_arn=role_arn,
                aws_role_external_id=role_external_id,
                allowed_paths=one_or_several(
                    allowed_path, allowed_paths, "allowed_path", "allowed_paths"
                ),
                allowed_projects=one_or_several(
                    allowed_project, allowed_projects, "allowed_project", "allowed_projects"
                ),
                include_root_files=include_root_files,
                internal_processing_authorized=internal_processing_authorized,
            )
        )

    @typechecked
    def create_azure(
        self,
        connection_url: str,
        name: str,
        *,
        sas_token: Optional[str] = None,
        is_using_service_credentials: Optional[bool] = None,
        tenant_id: Optional[str] = None,
        allowed_path: Optional[str] = None,
        allowed_paths: Optional[List[str]] = None,
        allowed_project: Optional[str] = None,
        allowed_projects: Optional[List[str]] = None,
        include_root_files: Optional[bool] = None,
        internal_processing_authorized: Optional[bool] = None,
    ) -> DataIntegration:
        """Create a cloud storage integration of an Azure Blob Storage container.

        Kili refuses an integration given without `is_using_service_credentials`, or with
        neither `sas_token` nor `tenant_id`, as an invalid payload. It then checks that it
        reaches the container, unless a SAS token is given: the integration is created with
        the status `CHECKING`, which becomes `CONNECTED` or `DISCONNECTED`.

        Args:
            connection_url: URL of the container:
                `https://<storage account>.blob.core.windows.net/<container>`.
            name: Name of the integration.
            sas_token: Shared access signature token that gives access to the container.
            is_using_service_credentials: Whether the container is read with `sas_token` from
                where the SDK or the browser runs, and not from Kili: the files of a
                connection are then listed by `kili.storages.connections.sync` itself.
            tenant_id: Id of the Azure tenant of the storage account.
            allowed_path: The path of the container the integration is restricted to.
            allowed_paths: The paths of the container the integration is restricted to.
            allowed_project: Id of the project allowed to use the integration.
            allowed_projects: Ids of the projects allowed to use the integration.
            include_root_files: Whether the files at the root of the container are included.
                Kili creates the integration with them included, whatever is given: change
                it with `update`.
            internal_processing_authorized: Whether Kili may process the files of the
                container on its servers.

        Returns:
            The created integration, with its `id`, its `name`, its `platform`, its `status`,
            its `allowed_paths`, its `allowed_projects`, its `include_root_files` and its
            `internal_processing_authorized`. The location of the storage is read with `list`.

        Raises:
            ValueError: `connection_url` or `name` is empty, or an allowed path or project is given
                with its plural.
            GraphQLError: Kili refuses the integration.

        Examples:
            >>> integration = kili.storages.integrations.create_azure(
            ...     connection_url="https://myaccount.blob.core.windows.net/mycontainer",
            ...     name="Azure container",
            ...     sas_token="sv=2020-08-04&ss=bfqt&srt=sco&sp=rwdlacupx&se=...",
            ...     is_using_service_credentials=True,
            ... )
            >>> integration.id
        """
        _not_blank(name, "name")
        _not_blank(connection_url, "connection_url")
        return self._create(
            DataIntegrationData(
                platform=DataIntegrationPlatform.Azure,
                name=name,
                azure_connection_url=connection_url,
                azure_is_using_service_credentials=is_using_service_credentials,
                azure_sas_token=sas_token,
                azure_tenant_id=tenant_id,
                allowed_paths=one_or_several(
                    allowed_path, allowed_paths, "allowed_path", "allowed_paths"
                ),
                allowed_projects=one_or_several(
                    allowed_project, allowed_projects, "allowed_project", "allowed_projects"
                ),
                include_root_files=include_root_files,
                internal_processing_authorized=internal_processing_authorized,
            )
        )

    @typechecked
    def create_gcp(
        self,
        bucket_name: str,
        name: str,
        *,
        allowed_path: Optional[str] = None,
        allowed_paths: Optional[List[str]] = None,
        allowed_project: Optional[str] = None,
        allowed_projects: Optional[List[str]] = None,
        include_root_files: Optional[bool] = None,
        internal_processing_authorized: Optional[bool] = None,
    ) -> DataIntegration:
        """Create a cloud storage integration of a Google Cloud Storage bucket.

        Kili then checks that it reaches the bucket: the integration is created with the
        status `CHECKING`, which becomes `CONNECTED` or `DISCONNECTED`.

        Args:
            bucket_name: Name of the bucket.
            name: Name of the integration.
            allowed_path: The path of the bucket the integration is restricted to.
            allowed_paths: The paths of the bucket the integration is restricted to.
            allowed_project: Id of the project allowed to use the integration.
            allowed_projects: Ids of the projects allowed to use the integration.
            include_root_files: Whether the files at the root of the bucket are included.
                Kili creates the integration with them included, whatever is given: change
                it with `update`.
            internal_processing_authorized: Whether Kili may process the files of the bucket
                on its servers.

        Returns:
            The created integration, with its `id`, its `name`, its `platform`, its `status`,
            its `allowed_paths`, its `allowed_projects`, its `include_root_files` and its
            `internal_processing_authorized`. The location of the storage is read with `list`.

        Raises:
            ValueError: `bucket_name` or `name` is empty, or an allowed path or project is given
                with its plural.
            GraphQLError: Kili refuses the integration.

        Examples:
            >>> integration = kili.storages.integrations.create_gcp(
            ...     bucket_name="my-gcs-bucket", name="GCS bucket", allowed_path="datasets/"
            ... )
            >>> integration.id
        """
        _not_blank(name, "name")
        _not_blank(bucket_name, "bucket_name")
        return self._create(
            DataIntegrationData(
                platform=DataIntegrationPlatform.GCP,
                name=name,
                gcp_bucket_name=bucket_name,
                allowed_paths=one_or_several(
                    allowed_path, allowed_paths, "allowed_path", "allowed_paths"
                ),
                allowed_projects=one_or_several(
                    allowed_project, allowed_projects, "allowed_project", "allowed_projects"
                ),
                include_root_files=include_root_files,
                internal_processing_authorized=internal_processing_authorized,
            )
        )

    @typechecked
    def create_s3(
        self,
        endpoint: str,
        bucket_name: str,
        name: str,
        *,
        access_key: Optional[str] = None,
        secret_key: Optional[str] = None,
        session_token: Optional[str] = None,
        region: Optional[str] = None,
        allowed_path: Optional[str] = None,
        allowed_paths: Optional[List[str]] = None,
        allowed_project: Optional[str] = None,
        allowed_projects: Optional[List[str]] = None,
        include_root_files: Optional[bool] = None,
        internal_processing_authorized: Optional[bool] = None,
    ) -> DataIntegration:
        """Create a cloud storage integration of an S3-compatible bucket: MinIO, Wasabi...

        Kili refuses an integration given without `access_key`, `secret_key` and `region`, as
        an invalid payload. It then checks that it reaches the bucket: the integration is
        created with the status `CHECKING`, which becomes `CONNECTED` or `DISCONNECTED`.

        Args:
            endpoint: URL of the S3-compatible service.
            bucket_name: Name of the bucket.
            name: Name of the integration.
            access_key: Access key of the service.
            secret_key: Secret key of the service.
            session_token: Session token, for temporary credentials.
            region: Region of the bucket.
            allowed_path: The path of the bucket the integration is restricted to.
            allowed_paths: The paths of the bucket the integration is restricted to.
            allowed_project: Id of the project allowed to use the integration.
            allowed_projects: Ids of the projects allowed to use the integration.
            include_root_files: Whether the files at the root of the bucket are included.
                Kili creates the integration with them included, whatever is given: change
                it with `update`.
            internal_processing_authorized: Whether Kili may process the files of the bucket
                on its servers.

        Returns:
            The created integration, with its `id`, its `name`, its `platform`, its `status`,
            its `allowed_paths`, its `allowed_projects`, its `include_root_files` and its
            `internal_processing_authorized`. The location of the storage is read with `list`.

        Raises:
            ValueError: `endpoint`, `bucket_name` or `name` is empty, or an allowed path or project
                is given with its plural.
            GraphQLError: Kili refuses the integration.

        Examples:
            >>> integration = kili.storages.integrations.create_s3(
            ...     endpoint="https://minio.example.com",
            ...     bucket_name="my-minio-bucket",
            ...     name="MinIO bucket",
            ...     access_key="minioadmin",
            ...     secret_key="minioadmin",
            ...     region="us-east-1",
            ... )
            >>> integration.id
        """
        _not_blank(name, "name")
        _not_blank(endpoint, "endpoint")
        _not_blank(bucket_name, "bucket_name")
        return self._create(
            DataIntegrationData(
                platform=DataIntegrationPlatform.CustomS3,
                name=name,
                s3_endpoint=endpoint,
                s3_bucket_name=bucket_name,
                s3_region=region,
                s3_access_key=access_key,
                s3_secret_key=secret_key,
                s3_session_token=session_token,
                allowed_paths=one_or_several(
                    allowed_path, allowed_paths, "allowed_path", "allowed_paths"
                ),
                allowed_projects=one_or_several(
                    allowed_project, allowed_projects, "allowed_project", "allowed_projects"
                ),
                include_root_files=include_root_files,
                internal_processing_authorized=internal_processing_authorized,
            )
        )

    def _create(self, data: DataIntegrationData) -> DataIntegration:
        # Kili checks the access to the storage once the integration exists, and then gives
        # it the status CONNECTED or DISCONNECTED.
        data.status = DataIntegrationStatus.CHECKING
        result = self._api.operations.create_data_integration(data)
        return DataIntegration.model_validate(result.create_data_integration, from_attributes=True)

    @typechecked
    def update(
        self,
        integration_id: str,
        *,
        allowed_path: Optional[str] = None,
        allowed_paths: Optional[List[str]] = None,
        allowed_project: Optional[str] = None,
        allowed_projects: Optional[List[str]] = None,
        aws_access_point_arn: Optional[str] = None,
        aws_role_arn: Optional[str] = None,
        aws_role_external_id: Optional[str] = None,
        azure_connection_url: Optional[str] = None,
        azure_is_using_service_credentials: Optional[bool] = None,
        azure_sas_token: Optional[str] = None,
        azure_tenant_id: Optional[str] = None,
        gcp_bucket_name: Optional[str] = None,
        include_root_files: Optional[bool] = None,
        internal_processing_authorized: Optional[bool] = None,
        name: Optional[str] = None,
        platform: Optional[DataIntegrationPlatform] = None,
        status: Optional[DataIntegrationStatus] = None,
        s3_access_key: Optional[str] = None,
        s3_bucket_name: Optional[str] = None,
        s3_endpoint: Optional[str] = None,
        s3_region: Optional[str] = None,
        s3_secret_key: Optional[str] = None,
        s3_session_token: Optional[str] = None,
    ) -> DataIntegration:
        """Update a cloud storage integration.

        Only the properties given are changed.

        Args:
            integration_id: Id of the integration to update.
            allowed_path: The path of the storage the integration is restricted to.
            allowed_paths: The paths of the storage the integration is restricted to.
            allowed_project: Id of the project allowed to use the integration.
            allowed_projects: Ids of the projects allowed to use the integration.
            aws_access_point_arn: ARN of the access point of an AWS bucket.
            aws_role_arn: ARN of the IAM role Kili assumes to read an AWS bucket.
            aws_role_external_id: External id Kili gives when it assumes the role.
            azure_connection_url: URL of an Azure container.
            azure_is_using_service_credentials: Whether an Azure container is read with its
                SAS token from where the SDK or the browser runs, and not from Kili.
            azure_sas_token: Shared access signature token of an Azure container.
            azure_tenant_id: Id of the Azure tenant of the storage account.
            gcp_bucket_name: Name of a Google Cloud Storage bucket.
            include_root_files: Whether the files at the root of the storage are included.
            internal_processing_authorized: Whether Kili may process the files of the storage
                on its servers.
            name: Name of the integration.
            platform: Platform of the storage.
            status: Status of the integration.
            s3_access_key: Access key of an S3 bucket.
            s3_bucket_name: Name of an S3 bucket.
            s3_endpoint: URL of an S3-compatible service.
            s3_region: Region of an S3 bucket.
            s3_secret_key: Secret key of an S3 bucket.
            s3_session_token: Session token of an S3 bucket, for temporary credentials.

        Returns:
            The integration, with its `id`, its `name`, its `platform`, its `status` and what
            it holds of the storage, the keys and the tokens aside.

        Raises:
            ValueError: `integration_id` is empty, no property is given, or an allowed path or
                project is given with its plural.
            GraphQLError: Kili refuses the update, or the integration is not found.

        Examples:
            >>> integration = kili.storages.integrations.update(
            ...     "integration_123", name="Updated integration name"
            ... )
            >>> integration.name

            >>> # Restrict the integration to two folders and two projects
            >>> kili.storages.integrations.update(
            ...     "integration_123",
            ...     allowed_paths=["datasets/training/", "datasets/validation/"],
            ...     allowed_projects=["project_456", "project_789"],
            ... )

            >>> # Change the keys of an S3 bucket
            >>> kili.storages.integrations.update(
            ...     "integration_123", s3_access_key="NEW_ACCESS_KEY", s3_secret_key="NEW_SECRET"
            ... )
        """
        _not_blank(integration_id, "integration_id")
        data = DataIntegrationData(
            allowed_paths=one_or_several(
                allowed_path, allowed_paths, "allowed_path", "allowed_paths"
            ),
            allowed_projects=one_or_several(
                allowed_project, allowed_projects, "allowed_project", "allowed_projects"
            ),
            aws_access_point_arn=aws_access_point_arn,
            aws_role_arn=aws_role_arn,
            aws_role_external_id=aws_role_external_id,
            azure_connection_url=azure_connection_url,
            azure_is_using_service_credentials=azure_is_using_service_credentials,
            azure_sas_token=azure_sas_token,
            azure_tenant_id=azure_tenant_id,
            gcp_bucket_name=gcp_bucket_name,
            include_root_files=include_root_files,
            internal_processing_authorized=internal_processing_authorized,
            name=name,
            platform=platform,
            status=status,
            s3_access_key=s3_access_key,
            s3_bucket_name=s3_bucket_name,
            s3_endpoint=s3_endpoint,
            s3_region=s3_region,
            s3_secret_key=s3_secret_key,
            s3_session_token=s3_session_token,
        )
        if not data.model_dump(exclude_none=True):
            raise ValueError("Give at least one property of the integration to update.")
        result = self._api.operations.update_data_integration(
            data, DataIntegrationWhere(id=integration_id)
        )
        return DataIntegration.model_validate(
            result.update_properties_in_data_integration, from_attributes=True
        )

    @typechecked
    def delete(self, integration_id: str) -> str:
        """Delete a cloud storage integration.

        Args:
            integration_id: Id of the integration to delete.

        Returns:
            The id of the deleted integration.

        Raises:
            ValueError: `integration_id` is empty.
            GraphQLError: Kili refuses the deletion, or the integration is not found.

        Examples:
            >>> kili.storages.integrations.delete("integration_123")
        """
        _not_blank(integration_id, "integration_id")
        where = DataIntegrationWhere(id=integration_id)
        return self._api.operations.delete_data_integration(where).delete_data_integration


class ConnectionsNamespace(DomainNamespace):
    """The cloud storage connections: what gives a project the files of an integration.

    Examples:
        >>> kili = Kili()
        >>> connection = kili.storages.connections.create(
        ...     project_id="project_123",
        ...     cloud_storage_integration_id="integration_456",
        ...     prefix="datasets/training/",
        ... )
        >>> kili.storages.connections.sync(connection.id)
        >>> kili.storages.connections.list(filter={"project_id": "project_123"})
    """

    def __init__(self, client) -> None:
        """Initialize the connections namespace.

        Args:
            client: The Kili client instance
        """
        super().__init__(client, "storages.connections")

    @overload
    def list(
        self,
        *,
        fields: Optional[Sequence[DataConnectionSelector]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[ConnectionFilter] = None,
    ) -> list[DataConnection]:
        ...

    @overload
    def list(
        self,
        *,
        view: type[ConnectionViewT],
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[ConnectionFilter] = None,
    ) -> List[ConnectionViewT]:
        ...

    @typechecked
    def list(
        self,
        *,
        fields: Optional[Sequence[DataConnectionSelector]] = None,
        view: Optional[type[ConnectionViewT]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[ConnectionFilter] = None,
    ) -> Union[List[DataConnection], List[ConnectionViewT]]:
        """Get the cloud storage connections of a project, or of an integration, or one of them.

        Args:
            fields: The fields to fetch, among `DataConnectionFields`. By default: the id, the
                date of the last check, the number of assets, the selected folders and the
                project id.
            view: A view of the connections, which lists the fields to fetch: the connections
                are returned as instances of it. Exclusive with `fields`.
            first: Maximum number of connections to return.
            skip: Number of connections to skip.
            filter: The connections to keep: at least one of its ids is given. See
                `ConnectionFilter`.

        Returns:
            The connections, with the fields asked for. Reading another field raises
            `FieldNotSelectedError`.

        Raises:
            ValueError: the filter holds no id, or `connection_id` with another id.
            GraphQLError: Kili finds no connection, no integration or no project of the id
                given.

        Examples:
            >>> connections = kili.storages.connections.list(filter={"project_id": "project_123"})

            >>> # The connections that use an integration, with the differences of their last check
            >>> connections = kili.storages.connections.list(
            ...     filter={"integration_id": "integration_456"},
            ...     fields=[
            ...         DataConnectionFields.id,
            ...         DataConnectionFields.project_id,
            ...         DataConnectionFields.data_differences_summary().fields(
            ...             DataDifferencesSummaryFields.added,
            ...             DataDifferencesSummaryFields.removed,
            ...         ),
            ...     ],
            ... )
            >>> connections[0].data_differences_summary.added

            >>> # One connection
            >>> connection = kili.storages.connections.list(
            ...     filter={"connection_id": "connection_789"}
            ... )[0]
        """
        selection = resolve_selection(fields, view, DEFAULT_CONNECTION_FIELDS)
        rows = _connection_rows(self._api, _connections_query(filter, selection), first, skip)
        return list_objects(rows, DataConnection, view)

    @overload
    def list_as_generator(
        self,
        *,
        fields: Optional[Sequence[DataConnectionSelector]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[ConnectionFilter] = None,
    ) -> Iterator[DataConnection]:
        ...

    @overload
    def list_as_generator(
        self,
        *,
        view: type[ConnectionViewT],
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[ConnectionFilter] = None,
    ) -> Iterator[ConnectionViewT]:
        ...

    @typechecked
    def list_as_generator(
        self,
        *,
        fields: Optional[Sequence[DataConnectionSelector]] = None,
        view: Optional[type[ConnectionViewT]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[ConnectionFilter] = None,
    ) -> Union[Iterator[DataConnection], Iterator[ConnectionViewT]]:
        """Iterate over the cloud storage connections of a project, or of an integration.

        Nothing is requested before the first connection is read. The API then gives the
        connections in one answer.

        Args:
            fields: The fields to fetch, among `DataConnectionFields`. By default: the id, the
                date of the last check, the number of assets, the selected folders and the
                project id.
            view: A view of the connections, which lists the fields to fetch: the connections
                are returned as instances of it. Exclusive with `fields`.
            first: Maximum number of connections to return.
            skip: Number of connections to skip.
            filter: The connections to keep: at least one of its ids is given. See
                `ConnectionFilter`.

        Returns:
            An iterator over the connections, with the fields asked for.

        Raises:
            ValueError: the filter holds no id, or `connection_id` with another id.

        Examples:
            >>> for connection in kili.storages.connections.list_as_generator(
            ...     filter={"project_id": "project_123"}
            ... ):
            ...     print(connection.id)
        """
        selection = resolve_selection(fields, view, DEFAULT_CONNECTION_FIELDS)
        rows = _connection_rows(self._api, _connections_query(filter, selection), first, skip)
        return read_objects(rows, DataConnection, view)

    @typechecked
    def create(
        self,
        project_id: str,
        cloud_storage_integration_id: str,
        *,
        selected_folder: Optional[str] = None,
        selected_folders: Optional[List[str]] = None,
        prefix: Optional[str] = None,
        include: Optional[List[str]] = None,
        exclude: Optional[List[str]] = None,
    ) -> DataConnection:
        """Connect a cloud storage integration to a project.

        The connection brings no asset on its own: `kili.storages.connections.sync` does.

        Args:
            project_id: Id of the project.
            cloud_storage_integration_id: Id of the cloud storage integration.
            selected_folder: The folder of the storage to connect. Deprecated: use `prefix`,
                `include` and `exclude`.
            selected_folders: The folders of the storage to connect. Deprecated: use
                `prefix`, `include` and `exclude`.
            prefix: What the path of a file starts with, for the connection to keep it.
            include: Patterns of the paths of the files to keep.
            exclude: Patterns of the paths of the files to leave aside.

        Returns:
            The created connection, with its `id`, its `project_id`, its
            `data_integration_id` and its filters.

        Raises:
            ValueError: `project_id` or `cloud_storage_integration_id` is empty.
            NotFound: Kili counts no integration of that id.
            GraphQLError: Kili refuses the connection, or finds no integration or no project
                of these ids.

        Examples:
            >>> connection = kili.storages.connections.create(
            ...     project_id="project_123", cloud_storage_integration_id="integration_456"
            ... )
            >>> connection.id

            >>> # The images of a folder, thumbnails aside
            >>> connection = kili.storages.connections.create(
            ...     project_id="project_123",
            ...     cloud_storage_integration_id="integration_456",
            ...     prefix="data/images/",
            ...     include=["*.jpg", "*.png"],
            ...     exclude=["*/thumbnails/*"],
            ... )
        """
        selected_folders = one_or_several(
            selected_folder,
            selected_folders,
            "selected_folder",
            "selected_folders",
        )
        _not_blank(project_id, "project_id")
        _not_blank(cloud_storage_integration_id, "cloud_storage_integration_id")
        if selected_folders is not None:
            warn_caller(
                "The selected_folders argument is deprecated and will be removed in the future.",
                DeprecationWarning,
            )
        integration = DataIntegrationWhere(id=cloud_storage_integration_id)
        if self._api.operations.count_data_integrations(integration).count_data_integrations == 0:
            raise NotFound(
                f"cloud storage integration ID: {cloud_storage_integration_id}. The integration"
                " does not exist or you do not have access to it."
            )
        result = self._api.operations.add_data_connection(
            DataConnectionInput(
                integration_id=cloud_storage_integration_id,
                project_id=project_id,
                selected_folders=selected_folders,
                prefix=prefix,
                include=include,
                exclude=exclude,
            )
        )
        return DataConnection.model_validate(result.add_data_connection, from_attributes=True)

    @typechecked
    def sync(
        self,
        connection_id: str,
        *,
        delete_extraneous_files: bool = False,
        dry_run: bool = False,
    ) -> ConnectionSyncResult:
        """Synchronize a cloud storage connection: bring the files of its storage to its project.

        Kili first checks the storage: it lists the files the connection keeps and compares
        them with the assets of the project. The files that are not assets yet are then
        added, and, with `delete_extraneous_files`, the assets whose file left the storage
        are removed. The call returns once the project holds the changes.

        The files of an Azure container read "using service credentials" are listed by the
        SDK itself, which needs the `azure-storage-blob` package: `pip install kili[azure]`.

        Args:
            connection_id: Id of the connection to synchronize.
            delete_extraneous_files: If `True`, the assets of the project whose file is no
                longer in the storage are removed.
            dry_run: If `True`, the storage is checked and nothing is added to the project
                nor removed from it: the result says what a synchronization would do. The
                check itself is not simulated, since it is the only way to know the
                differences: the connection keeps its date and its result, as after a check
                made in the application.

        Returns:
            What the check found, and what was added and removed.

        Raises:
            ValueError: `connection_id` is empty, or the connection is already being checked.
            RuntimeError: Kili could not check the storage, for instance because the
                integration of the connection does not have the status `CONNECTED`.
            TimeoutError: the check, the additions or the removals are not over after 5
                minutes. They go on in Kili.
            GraphQLError: Kili refuses the check or the changes, or the connection is not
                found.

        Examples:
            >>> # What a synchronization would do
            >>> preview = kili.storages.connections.sync("connection_789", dry_run=True)
            >>> preview.to_add, preview.to_remove

            >>> # Add the new files, and remove the assets whose file is gone
            >>> result = kili.storages.connections.sync(
            ...     "connection_789", delete_extraneous_files=True
            ... )
            >>> result.added, result.removed, result.number_of_assets
        """
        _not_blank(connection_id, "connection_id")
        return synchronize_connection(
            self._api,
            connection_id,
            delete_extraneous_files=delete_extraneous_files,
            dry_run=dry_run,
        )


class StoragesNamespace(DomainNamespace):
    """The cloud storages your projects read their files from.

    It holds two namespaces:

    - `integrations`: where a storage is, and how Kili reaches it (AWS, Azure, GCP, or an
      S3-compatible service);
    - `connections`: what gives a project the files of an integration.

    Examples:
        >>> kili = Kili()
        >>> integrations = kili.storages.integrations.list()
        >>> connection = kili.storages.connections.create(
        ...     project_id="project_123",
        ...     cloud_storage_integration_id=integrations[0].id,
        ...     prefix="data/images/",
        ...     include=["*.jpg", "*.png"],
        ... )
        >>> result = kili.storages.connections.sync(connection.id)
        >>> connections = kili.storages.connections.list(filter={"project_id": "project_123"})
    """

    def __init__(self, client) -> None:
        """Initialize the storages namespace.

        Args:
            client: The Kili client instance
        """
        super().__init__(client, "storages")

    @cached_property
    def integrations(self) -> IntegrationsNamespace:
        """The cloud storage integrations of your organization."""
        return IntegrationsNamespace(self._client)

    @cached_property
    def connections(self) -> ConnectionsNamespace:
        """The connections between cloud storage integrations and projects."""
        return ConnectionsNamespace(self._client)
