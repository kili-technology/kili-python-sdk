"""Uploads a plugin: its archive to Kili's storage, then its build, waited for."""

import logging
import time

from kili.adapters.http_client import HttpClient
from kili.domain_api.common.plugin_results import PluginStatus, get_plugin_status
from kili.domain_api.common.plugin_source import PluginSource
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.input_types import (
    CreatePluginData,
    CreatePluginRunnerData,
    GenerateUpdateUrlData,
    UpdatePluginRunnerData,
)
from kili.utils.bucket import upload_data_via_rest

logger = logging.getLogger(__name__)

# A build is waited for 5 minutes: its status is read every 15 seconds, 20 times at most
BUILD_STATUS_CHECKS = 20
BUILD_STATUS_INTERVAL_SECONDS = 15


class PluginCreationError(Exception):
    """The build of a plugin did not end with an active plugin."""


class PluginStillDeployingError(PluginCreationError):
    """The build of a plugin was not over when the SDK stopped waiting for it.

    The build goes on: `kili.plugins.status` tells how it ends.
    """


def upload_plugin(
    api: GraphQLApi,
    http_client: HttpClient,
    source: PluginSource,
    plugin_name: str,
    *,
    update: bool,
) -> None:
    """Send the files of a plugin to Kili, have it built, and wait for the end of the build.

    Args:
        api: the typed access to the Kili API.
        http_client: the client the archive is uploaded with.
        source: the files of the plugin, already checked.
        plugin_name: name of the plugin.
        update: whether the plugin exists and is given new code, or is created.

    Raises:
        GraphQLError: Kili refuses the plugin: its name is taken, or it does not exist.
        requests.HTTPError: the storage refuses the archive.
        PluginCreationError: the build failed.
        PluginStillDeployingError: the build is not over after 5 minutes.
    """
    archive = source.archive()
    if update:
        upload_url = api.operations.generate_plugin_update_url(
            GenerateUpdateUrlData(plugin_name=plugin_name)
        ).generate_update_url
    else:
        upload_url = api.operations.create_plugin(
            CreatePluginData(plugin_name=plugin_name)
        ).create_plugin
    upload_data_via_rest(upload_url, archive, "application/zip", http_client)

    if update:
        api.operations.update_plugin_runner(
            UpdatePluginRunnerData(
                plugin_name=plugin_name,
                handler_types=source.handler_types,
                event_matcher=source.event_matcher,
            )
        )
    else:
        api.operations.create_plugin_runner(
            CreatePluginRunnerData(
                plugin_name=plugin_name,
                handler_types=source.handler_types,
                event_matcher=source.event_matcher,
            )
        )
    _wait_for_build(api, plugin_name, "updated" if update else "created")


def _wait_for_build(api: GraphQLApi, plugin_name: str, action: str) -> None:
    """Read the status of a plugin until its build is over, and raise unless it is active."""
    logger.info("Plugin is being %s... This should take few minutes.", action)
    status = PluginStatus.DEPLOYING
    for _ in range(BUILD_STATUS_CHECKS):
        time.sleep(BUILD_STATUS_INTERVAL_SECONDS)
        status = get_plugin_status(api, plugin_name)
        if status in (PluginStatus.ACTIVE, PluginStatus.FAILED):
            break
        logger.info("Status : %s...", status.value)

    if status == PluginStatus.ACTIVE:
        logger.info("Plugin %s successfully", action)
        return
    if status == PluginStatus.FAILED:
        raise PluginCreationError(
            "There was some error during the creation of the plugin. Please check your plugin's"
            " code and try to overwrite the plugin with a new version of the code (you can use"
            " kili.plugins.update() for that). Hint: You can get build errors using:"
            f' kili.plugins.build_errors(plugin_name="{plugin_name}")'
        )
    raise PluginStillDeployingError(
        "We could not check your plugin was deployed in time. Please check again the status of"
        f' the plugin after some minutes with the command: kili.plugins.status("{plugin_name}").'
        " If the status is different than DEPLOYING or ACTIVE, please check your plugin's code"
        " and try to overwrite the plugin with a new version of the code (you can use"
        " kili.plugins.update() for that)."
    )
