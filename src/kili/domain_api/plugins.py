"""Plugins domain namespace for the Kili Python SDK."""

from collections.abc import Sequence
from datetime import datetime
from functools import cached_property
from pathlib import Path
from typing import List, Optional, TypeVar, Union, overload

from typeguard import typechecked

from kili.domain_api.base import DomainNamespace
from kili.domain_api.common.arguments import one_or_several
from kili.domain_api.common.listing import list_objects, resolve_selection
from kili.domain_api.common.plugin_results import (
    PluginBuildError,
    PluginLog,
    PluginStatus,
    get_plugin,
    get_plugin_build_errors,
    get_plugin_logs,
    get_plugin_status,
)
from kili.domain_api.common.plugin_source import read_plugin_source
from kili.domain_api.common.plugin_upload import (
    PluginCreationError,
    PluginStillDeployingError,
    upload_plugin,
)
from kili.domain_api.graphql.generated.custom_fields import PluginFields, PluginSelector
from kili.domain_api.graphql.generated.custom_queries import Query
from kili.domain_api.graphql.generated.enums import PluginHandlerType
from kili.domain_api.graphql.generated.fragments import Plugin
from kili.domain_api.graphql.generated.input_types import (
    ActivateOrDeactivatePluginWhere,
    CreateWebhookData,
    DeletePluginWhere,
    UpdateWebhookData,
)
from kili.domain_api.graphql.generated.views import PluginView

__all__ = [
    "DEFAULT_PLUGIN_FIELDS",
    "PluginBuildError",
    "PluginCreationError",
    "PluginLog",
    "PluginStatus",
    "PluginStillDeployingError",
    "PluginsNamespace",
    "WebhooksNamespace",
]

PluginViewT = TypeVar("PluginViewT", bound=PluginView)

DEFAULT_PLUGIN_FIELDS: tuple[PluginSelector, ...] = (
    PluginFields.id,
    PluginFields.name,
    PluginFields.project_ids,
    PluginFields.created_at,
    PluginFields.updated_at,
)


def _not_empty(value: str, argument: str) -> None:
    if not value:
        raise ValueError(f"`{argument}` is empty.")


class WebhooksNamespace(DomainNamespace):
    """The webhooks of your organization: URLs Kili calls when something happens in a project.

    A webhook is a plugin whose code runs on your side: it is listed, activated on a project,
    deactivated and deleted with the methods of `kili.plugins`, by its name.

    Examples:
        >>> kili = Kili()
        >>> webhook = kili.plugins.webhooks.create(
        ...     webhook_url="https://my-custom-url-publicly-accessible/",
        ...     plugin_name="my webhook",
        ...     header="Bearer token123",
        ... )
        >>> kili.plugins.activate(plugin_name="my webhook", project_id="my_project")
    """

    def __init__(self, client) -> None:
        """Initialize the webhooks namespace.

        Args:
            client: The Kili client instance
        """
        super().__init__(client, "plugins.webhooks")

    @typechecked
    def create(
        self,
        webhook_url: str,
        plugin_name: str,
        *,
        header: Optional[str] = None,
        handler_type: Optional[PluginHandlerType] = None,
        handler_types: Optional[list[PluginHandlerType]] = None,
        event_pattern: Optional[str] = None,
        event_matcher: Optional[list[str]] = None,
    ) -> Plugin:
        """Create a webhook: a URL Kili sends a POST request to on the events of a project.

        The webhook is called once it is activated on a project, with
        `kili.plugins.activate`. It is called either on actions (`handler_types`) or on the
        events matching patterns (`event_matcher`), not both. The body of a request holds:

        - `eventType`: the type of the event;
        - `logPayload`: `runId`, a unique identifier of the call, and `projectId`, the project
          the event happened in;
        - `payload`: the event itself. For `onSubmit`: `label`, the label submitted, and
          `asset_id`, the asset it is on.

        Args:
            webhook_url: URL the requests are sent to.
            plugin_name: Name of the webhook, unique among the plugins and the webhooks of
                your organization.
            header: Value of the `Authorization` header of the requests. It cannot be read
                back.
            handler_type: Action the webhook is called on.
            handler_types: Actions the webhook is called on: give them or `handler_type`. By
                default, when no event is given either: `onSubmit` and `onReview`.
            event_pattern: Pattern of the events the webhook is called on, such as
                `asset.skipped` or `label.workflow.*`.
            event_matcher: Patterns of the events the webhook is called on: give them or
                `event_pattern`.

        Returns:
            The webhook, with its `id`, `name`, `project_ids`, `handler_types`,
            `event_matcher`, `organization_id`, `created_at` and `updated_at`.

        Raises:
            ValueError: `webhook_url` or `plugin_name` is empty, `handler_type` is given with
                `handler_types`, or `event_pattern` with `event_matcher`.
            GraphQLError: a plugin or a webhook of your organization already has this name,
                actions and events are both given, or a pattern is not one of an event.

        Examples:
            >>> webhook = kili.plugins.webhooks.create(
            ...     webhook_url="https://my-custom-url-publicly-accessible/",
            ...     plugin_name="my webhook",
            ...     header="Bearer token123",
            ... )
            >>> webhook.handler_types

            >>> kili.plugins.webhooks.create(
            ...     webhook_url="https://my-webhook.com/api/kili",
            ...     plugin_name="submit webhook",
            ...     handler_type=PluginHandlerType.onSubmit,
            ... )

            >>> kili.plugins.webhooks.create(
            ...     webhook_url="https://my-webhook.com/api/kili",
            ...     plugin_name="events webhook",
            ...     event_matcher=["asset.skipped", "label.workflow.*"],
            ... )
        """
        _not_empty(webhook_url, "webhook_url")
        _not_empty(plugin_name, "plugin_name")
        self._api.operations.create_webhook(
            CreateWebhookData(
                plugin_name=plugin_name,
                webhook_url=webhook_url,
                header=header,
                handler_types=one_or_several(
                    handler_type, handler_types, "handler_type", "handler_types"
                ),
                event_matcher=one_or_several(
                    event_pattern, event_matcher, "event_pattern", "event_matcher"
                ),
            )
        )
        return get_plugin(self._api, plugin_name)

    @typechecked
    def update(
        self,
        new_webhook_url: str,
        plugin_name: str,
        *,
        new_header: Optional[str] = None,
        handler_type: Optional[PluginHandlerType] = None,
        handler_types: Optional[list[PluginHandlerType]] = None,
        event_pattern: Optional[str] = None,
        event_matcher: Optional[list[str]] = None,
    ) -> Plugin:
        """Update a webhook: its URL, its header, and what it is called on.

        The URL is always replaced. What is left out keeps its value: the header, and the
        actions or the events the webhook is called on. Giving actions removes the events of
        the webhook, and giving events removes its actions.

        Args:
            new_webhook_url: URL the requests are sent to from now on.
            plugin_name: Name of the webhook to update.
            new_header: New value of the `Authorization` header of the requests. It cannot be
                read back.
            handler_type: Action the webhook is called on.
            handler_types: Actions the webhook is called on: give them or `handler_type`.
            event_pattern: Pattern of the events the webhook is called on, such as
                `asset.skipped` or `label.workflow.*`.
            event_matcher: Patterns of the events the webhook is called on: give them or
                `event_pattern`.

        Returns:
            The webhook, with its `id`, `name`, `project_ids`, `handler_types`,
            `event_matcher`, `organization_id`, `created_at` and `updated_at`.

        Raises:
            ValueError: `new_webhook_url` or `plugin_name` is empty, `handler_type` is given
                with `handler_types`, or `event_pattern` with `event_matcher`.
            GraphQLError: your organization has no webhook of this name, actions and events
                are both given, or a pattern is not one of an event.

        Examples:
            >>> kili.plugins.webhooks.update(
            ...     new_webhook_url="https://new-webhook.com/api/kili",
            ...     plugin_name="my webhook",
            ...     new_header="Bearer new_token456",
            ... )

            >>> webhook = kili.plugins.webhooks.update(
            ...     new_webhook_url="https://new-webhook.com/api/kili",
            ...     plugin_name="my webhook",
            ...     handler_types=[PluginHandlerType.onSubmit, PluginHandlerType.onReview],
            ... )
            >>> webhook.handler_types
        """
        _not_empty(new_webhook_url, "new_webhook_url")
        _not_empty(plugin_name, "plugin_name")
        self._api.operations.update_webhook(
            UpdateWebhookData(
                plugin_name=plugin_name,
                webhook_url=new_webhook_url,
                header=new_header,
                handler_types=one_or_several(
                    handler_type, handler_types, "handler_type", "handler_types"
                ),
                event_matcher=one_or_several(
                    event_pattern, event_matcher, "event_pattern", "event_matcher"
                ),
            )
        )
        return get_plugin(self._api, plugin_name)


class PluginsNamespace(DomainNamespace):
    """The plugins of your organization: code of yours Kili runs on the events of a project.

    A plugin is uploaded and built once for the organization, then activated on the projects
    it runs on. The methods name a plugin by its name. The webhooks, plugins that run on your
    side, are created in `kili.plugins.webhooks`.

    Examples:
        >>> kili = Kili()
        >>> plugin = kili.plugins.create(plugin_path="./my_plugin/", plugin_name="my_plugin")
        >>> kili.plugins.activate(plugin_name="my_plugin", project_id="my_project")
        >>> logs = kili.plugins.logs(project_id="my_project", plugin_name="my_plugin")
        >>> kili.plugins.deactivate(plugin_name="my_plugin", project_id="my_project")
        >>> kili.plugins.delete(plugin_name="my_plugin")
    """

    def __init__(self, client) -> None:
        """Initialize the plugins namespace.

        Args:
            client: The Kili client instance
        """
        super().__init__(client, "plugins")

    @cached_property
    def webhooks(self) -> WebhooksNamespace:
        """The webhooks of your organization: `kili.plugins.webhooks`."""
        return WebhooksNamespace(self._client)

    @overload
    def list(self, *, fields: Optional[Sequence[PluginSelector]] = None) -> list[Plugin]:
        ...

    @overload
    def list(self, *, view: type[PluginViewT]) -> List[PluginViewT]:
        ...

    @typechecked
    def list(
        self,
        *,
        fields: Optional[Sequence[PluginSelector]] = None,
        view: Optional[type[PluginViewT]] = None,
    ) -> Union[List[Plugin], List[PluginViewT]]:
        """Get the plugins and the webhooks of your organization.

        Args:
            fields: The fields to fetch, among `PluginFields`. By default: the id, the name,
                the ids of the projects the plugin is activated on, and the dates of creation
                and of last update.
            view: A view of the plugins, which lists the fields to fetch: the plugins are
                returned as instances of it. Exclusive with `fields`.

        Returns:
            The plugins, with the fields asked for. Reading another field raises
            `FieldNotSelectedError`.

        Examples:
            >>> plugins = kili.plugins.list()
            >>> plugins[0].name

            >>> plugins = kili.plugins.list(
            ...     fields=[PluginFields.name, PluginFields.handler_types, PluginFields.project_ids]
            ... )

            >>> class ActivatedPlugin(PluginView):
            ...     name: str
            ...     project_ids: Optional[list[str]]
            >>> plugins = kili.plugins.list(view=ActivatedPlugin)
        """
        selection = resolve_selection(fields, view, DEFAULT_PLUGIN_FIELDS)
        rows = self._api.select(Query.list_plugins().fields(*selection), "plugins")
        return list_objects(rows, Plugin, view)

    @typechecked
    def status(self, plugin_name: str) -> PluginStatus:
        """Get where the build of a plugin is.

        Args:
            plugin_name: Name of the plugin.

        Returns:
            `PluginStatus.DEPLOYING` while the plugin is being built, then
            `PluginStatus.ACTIVE`, or `PluginStatus.FAILED` when the build failed. A webhook,
            which is not built, is `PluginStatus.UNKNOWN`.

        Raises:
            GraphQLError: your organization has no plugin of this name.

        Examples:
            >>> kili.plugins.status(plugin_name="my_plugin")
            >>> if kili.plugins.status(plugin_name="my_plugin") == PluginStatus.FAILED:
            ...     errors = kili.plugins.build_errors(plugin_name="my_plugin")
        """
        return get_plugin_status(self._api, plugin_name)

    @typechecked
    def logs(
        self,
        project_id: str,
        plugin_name: str,
        *,
        start_date: Optional[datetime] = None,
        limit: int = 100,
        skip: int = 0,
    ) -> List[PluginLog]:
        """Get a page of the logs of a plugin on a project.

        Args:
            project_id: Id of the project.
            plugin_name: Name of the plugin.
            start_date: Date the logs are returned from. A naive datetime is read as UTC. By
                default: the creation of the plugin.
            limit: Maximum number of log lines to return.
            skip: Number of log lines to skip.

        Returns:
            The log lines: their `content`, `log_type`, `created_at`, `plugin_name`,
            `project_id`, `run_id`, and the `asset_id` and the `label_id` the plugin ran on.

        Examples:
            >>> logs = kili.plugins.logs(project_id="my_project", plugin_name="my_plugin")
            >>> for log in logs:
            ...     print(log.created_at, log.log_type, log.content)

            >>> from datetime import datetime
            >>> logs = kili.plugins.logs(
            ...     project_id="my_project",
            ...     plugin_name="my_plugin",
            ...     start_date=datetime(2026, 1, 1),
            ... )

            >>> # The next page
            >>> logs = kili.plugins.logs(
            ...     project_id="my_project", plugin_name="my_plugin", limit=50, skip=50
            ... )
        """
        return get_plugin_logs(
            self._api, project_id, plugin_name, start_date=start_date, limit=limit, skip=skip
        )

    @typechecked
    def build_errors(
        self,
        plugin_name: str,
        *,
        start_date: Optional[datetime] = None,
        limit: int = 100,
        skip: int = 0,
    ) -> List[PluginBuildError]:
        """Get a page of the errors of the builds of a plugin.

        Args:
            plugin_name: Name of the plugin.
            start_date: Date the errors are returned from. A naive datetime is read as UTC.
                By default: the creation of the plugin.
            limit: Maximum number of lines to return.
            skip: Number of lines to skip.

        Returns:
            The lines the builds logged: their `content`, `log_type`, `created_at` and
            `plugin_name`.

        Examples:
            >>> errors = kili.plugins.build_errors(plugin_name="my_plugin")
            >>> for error in errors:
            ...     print(error.created_at, error.content)

            >>> from datetime import datetime
            >>> errors = kili.plugins.build_errors(
            ...     plugin_name="my_plugin", start_date=datetime(2026, 1, 1), limit=50
            ... )
        """
        return get_plugin_build_errors(
            self._api, plugin_name, start_date=start_date, limit=limit, skip=skip
        )

    @typechecked
    def activate(self, plugin_name: str, project_id: str) -> None:
        """Activate a plugin, or a webhook, on a project: it then runs on its events.

        Args:
            plugin_name: Name of the plugin.
            project_id: Id of the project.

        Raises:
            GraphQLError: your organization has no plugin of this name, the project is not
                found, or the plugin is already activated on it.

        Examples:
            >>> kili.plugins.activate(plugin_name="my_plugin", project_id="my_project")
        """
        self._api.operations.activate_plugin(
            ActivateOrDeactivatePluginWhere(plugin_name=plugin_name, project_id=project_id)
        )

    @typechecked
    def deactivate(self, plugin_name: str, project_id: str) -> None:
        """Deactivate a plugin, or a webhook, on a project: it no longer runs on its events.

        Nothing happens, and nothing is raised, when the plugin is not activated on the
        project.

        Args:
            plugin_name: Name of the plugin.
            project_id: Id of the project.

        Raises:
            GraphQLError: the project is not found.

        Examples:
            >>> kili.plugins.deactivate(plugin_name="my_plugin", project_id="my_project")
        """
        self._api.operations.deactivate_plugin(
            ActivateOrDeactivatePluginWhere(plugin_name=plugin_name, project_id=project_id)
        )

    @typechecked
    def create(
        self,
        plugin_path: Union[str, Path],
        plugin_name: Optional[str] = None,
        *,
        event_pattern: Optional[str] = None,
        event_matcher: Optional[List[str]] = None,
    ) -> Plugin:
        """Upload a new plugin, and wait until Kili has built it.

        The files are checked before anything is sent: the plugin holds a `PluginHandler`
        class, which either implements `on_submit`, `on_review`, `on_custom_interface_click`
        or `on_send_back_to_queue`, or has methods decorated with `@on_kili_event`, whose
        events are read from their annotations, or overrides `on_event`, which needs
        `event_matcher`. The build is waited for 5 minutes at most.

        Args:
            plugin_path: Path of the plugin. Either:

                - a folder holding a `main.py` (mandatory), any other `.py` file and a
                  `requirements.txt` (optional);
                - a `.py` file.
            plugin_name: Name of the plugin, unique among the plugins and the webhooks of your
                organization. By default: the name of the folder, or of the file.
            event_pattern: A single `event_matcher`.
            event_matcher: Patterns of the events a plugin overriding `on_event` is called on.
                A plugin using `@on_kili_event` leaves it out: its events come from the
                annotations.

        Returns:
            The plugin, with its `id`, `name`, `project_ids`, `handler_types`,
            `event_matcher`, `organization_id`, `created_at` and `updated_at`.

        Raises:
            FileNotFoundError: `plugin_path` is neither a folder nor a file, or the folder has
                no `main.py`.
            ValueError: `plugin_path` is empty, `event_pattern` is given with `event_matcher`,
                the file is not a Python file, it has no `PluginHandler` class, the class has
                nothing Kili would call, or the way it receives events does not go with
                `event_matcher`.
            SyntaxError: a file of the plugin does not compile.
            GraphQLError: a plugin or a webhook of your organization already has this name:
                give it new code with `kili.plugins.update`.
            requests.HTTPError: the storage refused the files. The plugin exists, without
                code: send it again with `kili.plugins.update`, or delete the plugin.
            PluginCreationError: the build failed: `kili.plugins.build_errors` says why.
            PluginStillDeployingError: the build is not over after 5 minutes:
                `kili.plugins.status` tells how it ends.

        Examples:
            >>> plugin = kili.plugins.create(plugin_path="./path/to/my/folder")
            >>> plugin.name

            >>> kili.plugins.create(plugin_path="./path/to/my/file.py", plugin_name="my_plugin")

            >>> # A plugin overriding on_event
            >>> kili.plugins.create(
            ...     plugin_path="./my_plugin/",
            ...     plugin_name="my_plugin",
            ...     event_matcher=["asset.skipped", "label.workflow.*"],
            ... )
        """
        return self._upload(plugin_path, plugin_name, event_pattern, event_matcher, update=False)

    @typechecked
    def update(
        self,
        plugin_path: Union[str, Path],
        plugin_name: str,
        *,
        event_pattern: Optional[str] = None,
        event_matcher: Optional[List[str]] = None,
    ) -> Plugin:
        """Give a plugin new code, and wait until Kili has built it.

        The files are checked as `create` checks them, and the actions or the events the
        plugin is called on are read again from the new code. The plugin stays activated on
        its projects. The build is waited for 5 minutes at most.

        Args:
            plugin_path: Path of the plugin. Either:

                - a folder holding a `main.py` (mandatory), any other `.py` file and a
                  `requirements.txt` (optional);
                - a `.py` file.
            plugin_name: Name of the plugin to update.
            event_pattern: A single `event_matcher`.
            event_matcher: Patterns of the events a plugin overriding `on_event` is called on.
                A plugin using `@on_kili_event` leaves it out: its events come from the
                annotations.

        Returns:
            The plugin, with its `id`, `name`, `project_ids`, `handler_types`,
            `event_matcher`, `organization_id`, `created_at` and `updated_at`.

        Raises:
            FileNotFoundError: `plugin_path` is neither a folder nor a file, or the folder has
                no `main.py`.
            ValueError: `plugin_path` or `plugin_name` is empty, `event_pattern` is given with
                `event_matcher`, the file is not a Python file, it has no `PluginHandler`
                class, the class has nothing Kili would call, or the way it receives events
                does not go with `event_matcher`.
            SyntaxError: a file of the plugin does not compile.
            GraphQLError: your organization has no plugin of this name, or it is a webhook.
            requests.HTTPError: the storage refused the files.
            PluginCreationError: the build failed: `kili.plugins.build_errors` says why.
            PluginStillDeployingError: the build is not over after 5 minutes:
                `kili.plugins.status` tells how it ends.

        Examples:
            >>> plugin = kili.plugins.update(plugin_path="./my_plugin/", plugin_name="my_plugin")

            >>> # A plugin overriding on_event
            >>> kili.plugins.update(
            ...     plugin_path="./my_plugin.py",
            ...     plugin_name="my_plugin",
            ...     event_pattern="label.workflow.*",
            ... )
        """
        _not_empty(plugin_name, "plugin_name")
        return self._upload(plugin_path, plugin_name, event_pattern, event_matcher, update=True)

    @typechecked
    def delete(self, plugin_name: str) -> None:
        """Delete a plugin, or a webhook, of your organization.

        It is deactivated on the projects it is activated on.

        Args:
            plugin_name: Name of the plugin to delete.

        Raises:
            GraphQLError: your organization has no plugin of this name.

        Examples:
            >>> kili.plugins.delete(plugin_name="my_plugin")
        """
        self._api.operations.delete_plugin(DeletePluginWhere(plugin_name=plugin_name))

    def _upload(
        self,
        plugin_path: Union[str, Path],
        plugin_name: Optional[str],
        event_pattern: Optional[str],
        event_matcher: Optional[List[str]],
        *,
        update: bool,
    ) -> Plugin:
        # an empty path would be read as the current folder
        _not_empty(str(plugin_path), "plugin_path")
        path = Path(plugin_path)
        source = read_plugin_source(
            path,
            one_or_several(event_pattern, event_matcher, "event_pattern", "event_matcher"),
        )
        name = plugin_name or path.name or path.absolute().name
        upload_plugin(self._api, self._client.http_client, source, name, update=update)
        return get_plugin(self._api, name)
