"""Kili Python SDK client, organized in namespaces."""

import logging
import os
import warnings
from datetime import datetime, timedelta, timezone
from functools import cached_property
from typing import TYPE_CHECKING, Optional, Union

from kili.adapters.authentification import is_api_key_valid
from kili.adapters.http_client import HttpClient
from kili.adapters.pypi import warn_if_sdk_version_is_outdated
from kili.core.client_config import resolve_client_config
from kili.core.graphql.clientnames import GraphQLClientName
from kili.core.graphql.graphql_client import GraphQLClient
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.input_types import ApiKeyWhere
from kili.exceptions import AuthenticationFailed

if TYPE_CHECKING:
    from kili.domain_api import (
        AssetsNamespace,
        ExportNamespace,
        IssuesNamespace,
        LabelsNamespace,
        OrganizationsNamespace,
        PluginsNamespace,
        ProjectsNamespace,
        QuestionsNamespace,
        StoragesNamespace,
        TagsNamespace,
        UsersNamespace,
    )

warnings.filterwarnings("default", module="kili", category=DeprecationWarning)

API_KEY_EXPIRY_WARNING_DAYS = 30


class FilterPoolFullWarning(logging.Filter):
    """Filter out the specific urllib3 warning related to the connection pool."""

    def filter(self, record) -> bool:
        """urllib3.connectionpool:Connection pool is full, discarding connection: ..."""
        return "Connection pool is full, discarding connection" not in record.getMessage()


logging.getLogger("urllib3.connectionpool").addFilter(FilterPoolFullWarning())


class Kili:  # pylint: disable=too-many-instance-attributes
    """Kili Client (domain mode)."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        api_endpoint: Optional[str] = None,
        verify: Optional[Union[bool, str]] = None,
        disable_tqdm: Optional[bool] = None,
        disable_request_compression: Optional[bool] = None,
    ) -> None:
        """Initialize Kili client (domain mode).

        This client provides access to domain-based namespaces.
        For the legacy API with methods, use `from kili.client import Kili` instead.

        Args:
            api_key: User API key generated
                from https://cloud.kili-technology.com/label/my-account/api-key.
                Default to `KILI_API_KEY` environment variable.
                If not passed, requires the `KILI_API_KEY` environment variable to be set.
            api_endpoint: Recipient of the HTTP operation.
                Default to `KILI_API_ENDPOINT` environment variable.
                If not passed, default to Kili SaaS:
                'https://cloud.kili-technology.com/api/label/v2/graphql'
            verify: similar to `requests`' verify.
                Either a boolean, in which case it controls whether we verify
                the server's TLS certificate, or a string, in which case it must be a path
                to a CA bundle to use. Defaults to ``True``. When set to
                ``False``, requests will accept any TLS certificate presented by
                the server, and will ignore hostname mismatches and/or expired
                certificates, which will make your application vulnerable to
                man-in-the-middle (MitM) attacks. Setting verify to ``False``
                may be useful during local development or testing.
            disable_tqdm: Global setting to disable progress bars (tqdm) for all operations.
                Can be overridden by individual function calls.
                Default to `KILI_DISABLE_TQDM` environment variable.
                If not passed, default to `disable_tqdm` in config file or False.
            disable_request_compression: Send request bodies uncompressed. By default, bodies
                over 1 MB are gzipped, which the Kili API accepts. When a proxy between you and
                Kili refuses a compressed request, it is sent again uncompressed and compression
                is turned off; disabling it skips that refused first attempt.
                Default to `KILI_DISABLE_REQUEST_COMPRESSION` environment variable.
                If not passed, default to `disable_request_compression` in config file or False.

        Returns:
            Instance of the Kili client.

        Examples:
            ```python
            from kili.client_domain import Kili

            # Domain API with namespaces
            kili = Kili()
            kili.assets  # domain namespace (clean name)
            kili.projects.list()  # domain methods
            ```

            Disable progress bars globally:
            ```python
            kili = Kili(disable_tqdm=True)
            ```
        """
        warnings.warn(
            "Client domain api is still a work in progress. Method names and return type will evolve.",
            stacklevel=1,
        )
        config = resolve_client_config(
            api_key, api_endpoint, verify, disable_tqdm, disable_request_compression
        )
        self.api_key = config.api_key
        self.api_endpoint = config.api_endpoint
        self.verify = config.verify
        self.disable_tqdm = config.disable_tqdm
        self.disable_request_compression = config.disable_request_compression
        self.client_name = GraphQLClientName.SDK_DOMAIN
        self.http_client = HttpClient(
            kili_endpoint=self.api_endpoint, verify=self.verify, api_key=self.api_key
        )
        skip_checks = os.getenv("KILI_SDK_SKIP_CHECKS") is not None
        if not skip_checks and not is_api_key_valid(
            self.http_client, self.api_key, self.api_endpoint, self.client_name
        ):
            raise AuthenticationFailed(
                api_key=self.api_key,
                api_endpoint=self.api_endpoint,
                error_msg="Api key does not seem to be valid.",
            )

        # the operations are generated ahead: the schema of the API is never read
        self.graphql_client = GraphQLClient(
            endpoint=self.api_endpoint,
            api_key=self.api_key,
            client_name=self.client_name,
            verify=self.verify,
            http_client=self.http_client,
            disable_request_compression=self.disable_request_compression,
            fetch_schema=False,
        )
        self.graphql = GraphQLApi(self.graphql_client)

        if not skip_checks:
            self._warn_if_api_key_expires_soon()
            warn_if_sdk_version_is_outdated(self.http_client, self.api_endpoint)

    def _warn_if_api_key_expires_soon(self) -> None:
        keys = self.graphql.operations.api_key_expiry(ApiKeyWhere(key=self.api_key)).api_keys
        if not keys:
            return
        expiry = keys[0].expiry_date
        if expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        if expiry - datetime.now(timezone.utc) < timedelta(days=API_KEY_EXPIRY_WARNING_DAYS):
            warnings.warn(
                f"""
                Your api key will be deprecated on {expiry:%Y-%m-%d}.
                You should generate a new one on My account > API KEY.""",
                UserWarning,
                stacklevel=3,
            )

    # Domain API Namespaces - Lazy loaded properties
    @cached_property
    def assets(self) -> "AssetsNamespace":
        """Get the assets domain namespace.

        Returns:
            AssetsNamespace: Assets domain namespace with lazy loading

        Examples:
            ```python
            kili = Kili()
            # Namespace is instantiated on first access
            assets = kili.assets
            ```
        """
        from kili.domain_api import AssetsNamespace  # pylint: disable=import-outside-toplevel

        return AssetsNamespace(self)

    @cached_property
    def labels(self) -> "LabelsNamespace":
        """Get the labels domain namespace.

        Returns:
            LabelsNamespace: Labels domain namespace with lazy loading

        Examples:
            ```python
            kili = Kili()
            # Namespace is instantiated on first access
            labels = kili.labels
            ```
        """
        from kili.domain_api import LabelsNamespace  # pylint: disable=import-outside-toplevel

        return LabelsNamespace(self)

    @cached_property
    def projects(self) -> "ProjectsNamespace":
        """Get the projects domain namespace.

        Returns:
            ProjectsNamespace: Projects domain namespace with lazy loading

        Examples:
            ```python
            kili = Kili()
            # Namespace is instantiated on first access
            projects = kili.projects
            ```
        """
        from kili.domain_api import ProjectsNamespace  # pylint: disable=import-outside-toplevel

        return ProjectsNamespace(self)

    @cached_property
    def users(self) -> "UsersNamespace":
        """Get the users domain namespace.

        Returns:
            UsersNamespace: Users domain namespace with lazy loading

        Examples:
            ```python
            kili = Kili()
            # Namespace is instantiated on first access
            users = kili.users
            ```
        """
        from kili.domain_api import UsersNamespace  # pylint: disable=import-outside-toplevel

        return UsersNamespace(self)

    @cached_property
    def organizations(self) -> "OrganizationsNamespace":
        """Get the organizations domain namespace.

        Returns:
            OrganizationsNamespace: Organizations domain namespace with lazy loading

        Examples:
            ```python
            kili = Kili()
            # Namespace is instantiated on first access
            organizations = kili.organizations
            ```
        """
        from kili.domain_api import (  # pylint: disable=import-outside-toplevel
            OrganizationsNamespace,
        )

        return OrganizationsNamespace(self)

    @cached_property
    def issues(self) -> "IssuesNamespace":
        """Get the issues domain namespace.

        Returns:
            IssuesNamespace: Issues domain namespace with lazy loading

        Examples:
            ```python
            kili = Kili()
            # Namespace is instantiated on first access
            issues = kili.issues
            ```
        """
        from kili.domain_api import IssuesNamespace  # pylint: disable=import-outside-toplevel

        return IssuesNamespace(self)

    @cached_property
    def questions(self) -> "QuestionsNamespace":
        """Get the questions domain namespace.

        Returns:
            QuestionsNamespace: Questions domain namespace with lazy loading

        Examples:
            ```python
            kili = Kili()
            # Namespace is instantiated on first access
            questions = kili.questions
            ```
        """
        from kili.domain_api import QuestionsNamespace  # pylint: disable=import-outside-toplevel

        return QuestionsNamespace(self)

    @cached_property
    def tags(self) -> "TagsNamespace":
        """Get the tags domain namespace.

        Returns:
            TagsNamespace: Tags domain namespace with lazy loading

        Examples:
            ```python
            kili = Kili()
            # Namespace is instantiated on first access
            tags = kili.tags
            ```
        """
        from kili.domain_api import TagsNamespace  # pylint: disable=import-outside-toplevel

        return TagsNamespace(self)

    @cached_property
    def storages(self) -> "StoragesNamespace":
        """Get the storages domain namespace.

        Returns:
            StoragesNamespace: Storages domain namespace with lazy loading

        Examples:
            ```python
            kili = Kili()
            # Namespace is instantiated on first access
            storages = kili.storages
            # Access nested namespaces
            integrations = kili.storages.integrations
            connections = kili.storages.connections
            ```
        """
        from kili.domain_api import StoragesNamespace  # pylint: disable=import-outside-toplevel

        return StoragesNamespace(self)

    @cached_property
    def exports(self) -> "ExportNamespace":
        """Get the exports domain namespace.

        Returns:
            ExportNamespace: Exports domain namespace with lazy loading

        Examples:
            ```python
            kili = Kili()
            # Namespace is instantiated on first access
            exports = kili.exports
            ```
        """
        from kili.domain_api import ExportNamespace  # pylint: disable=import-outside-toplevel

        return ExportNamespace(self)

    @cached_property
    def plugins(self) -> "PluginsNamespace":
        """Get the plugins domain namespace.

        Returns:
            PluginsNamespace: Plugins domain namespace with lazy loading

        Examples:
            ```python
            kili = Kili()
            # Namespace is instantiated on first access
            plugins = kili.plugins
            ```
        """
        from kili.domain_api import PluginsNamespace  # pylint: disable=import-outside-toplevel

        return PluginsNamespace(self)
