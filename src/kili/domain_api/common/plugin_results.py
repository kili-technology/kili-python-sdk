"""What the plugins namespace reads: a plugin by its name, a build status, log lines."""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.enums import LogType
from kili.domain_api.graphql.generated.fragments import Plugin
from kili.domain_api.graphql.generated.input_types import (
    GetPluginBuildErrorsData,
    GetPluginLogsData,
)
from kili.domain_api.graphql.partial import OpenEnum
from kili.exceptions import NotFound


class PluginStatus(OpenEnum):
    """Where the build of a plugin is.

    A member compares equal to its name: `status == "ACTIVE"`.

    Attributes:
        ACTIVE: the plugin is built: it runs on the projects it is activated on.
        DEPLOYING: the plugin is being built.
        FAILED: the build failed: `kili.plugins.build_errors` says why.
        UNKNOWN: no build was ever started: a webhook, or a plugin whose upload did not end.
    """

    ACTIVE = "ACTIVE"
    DEPLOYING = "DEPLOYING"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class PluginLog:
    """A line a plugin logged while it ran on a project.

    Attributes:
        content: the text of the line.
        log_type: its level.
        created_at: when it was logged.
        plugin_name: name of the plugin.
        project_id: id of the project the plugin ran on.
        run_id: id of the run: the lines of one call of the plugin share it.
        asset_id: id of the asset the plugin ran on, when the run is about one.
        label_id: id of the label the plugin ran on, when the run is about one.
    """

    content: str
    log_type: LogType
    created_at: datetime
    plugin_name: str
    project_id: str
    run_id: str
    asset_id: Optional[str]
    label_id: Optional[str]


@dataclass(frozen=True)
class PluginBuildError:
    """A line the build of a plugin logged when it failed.

    Attributes:
        content: the text of the line.
        log_type: its level.
        created_at: when it was logged.
        plugin_name: name of the plugin.
    """

    content: str
    log_type: LogType
    created_at: datetime
    plugin_name: str


def _as_utc(date: Optional[datetime]) -> Optional[datetime]:
    """A date in UTC, a naive datetime being read as UTC."""
    if date is None:
        return None
    if date.tzinfo is None:
        return date.replace(tzinfo=timezone.utc)
    return date.astimezone(timezone.utc)


def get_plugin(api: GraphQLApi, plugin_name: str) -> Plugin:
    """The plugin, or the webhook, of that name in the user's organization.

    Raises:
        NotFound: the organization has no plugin of that name.
    """
    for plugin in api.operations.organization_plugins().list_plugins:
        if plugin.name == plugin_name:
            return Plugin.model_validate(plugin, from_attributes=True)
    raise NotFound(f"plugin of name {plugin_name}")


def get_plugin_status(api: GraphQLApi, plugin_name: str) -> PluginStatus:
    """Where the build of a plugin is."""
    return PluginStatus(api.operations.plugin_runner_status(plugin_name).get_plugin_runner_status)


def get_plugin_logs(
    api: GraphQLApi,
    project_id: str,
    plugin_name: str,
    *,
    start_date: Optional[datetime],
    limit: int,
    skip: int,
) -> list[PluginLog]:
    """One page of the lines a plugin logged on a project."""
    logs = api.operations.plugin_logs(
        GetPluginLogsData(
            project_id=project_id,
            plugin_name=plugin_name,
            created_at=_as_utc(start_date),
            limit=limit,
            skip=skip,
        )
    ).get_plugin_logs
    return [
        PluginLog(
            content=log.content,
            log_type=log.log_type,
            created_at=log.created_at,
            plugin_name=log.plugin_name,
            project_id=log.project_id,
            run_id=log.run_id,
            asset_id=log.metadata.asset_id,
            label_id=log.metadata.label_id,
        )
        for log in logs
    ]


def get_plugin_build_errors(
    api: GraphQLApi, plugin_name: str, *, start_date: Optional[datetime], limit: int, skip: int
) -> list[PluginBuildError]:
    """One page of the lines the builds of a plugin logged when they failed."""
    errors = api.operations.plugin_build_errors(
        GetPluginBuildErrorsData(
            plugin_name=plugin_name, created_at=_as_utc(start_date), limit=limit, skip=skip
        )
    ).get_plugin_build_errors
    return [
        PluginBuildError(
            content=error.content,
            log_type=error.log_type,
            created_at=error.created_at,
            plugin_name=error.plugin_name,
        )
        for error in errors
    ]
