"""The synchronisation of a cloud storage connection: the files of its storage, as assets."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic, sleep
from typing import Optional, TypeVar

from kili.domain_api.common.project_info import get_project_interface
from kili.domain_api.common.storage_azure import list_azure_blobs
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.data_connection_source import (
    DataConnectionSourceDataConnection,
    DataConnectionSourceDataConnectionDataIntegration,
)
from kili.domain_api.graphql.generated.enums import DataDifferenceType, DataIntegrationPlatform
from kili.domain_api.graphql.generated.input_types import (
    AssetWhere,
    DataConnectionComputeDifferencesPayload,
    DataConnectionIdWhere,
    ProjectWhere,
    ValidateDataDifferencesWhere,
)

logger = logging.getLogger(__name__)

T = TypeVar("T")

# how long a check, then each of the two changes of the project, may take
WAIT_TIMEOUT_SECONDS = 5 * 60
# a state is read again after 1 second, then 2, then every 4
LONGEST_PAUSE_SECONDS = 4
# what Kili may take to show that a check started, then that its result is there
CHECK_STATE_DELAY_SECONDS = 1


@dataclass(frozen=True)
class ConnectionSyncResult:
    """What the synchronisation of a cloud storage connection found, and what it did.

    Attributes:
        connection_id: id of the connection.
        project_id: id of the project the connection brings assets to.
        to_add: number of files found in the storage that are not assets of the project yet.
        to_remove: number of assets of the project whose file is no longer in the storage.
        added: number of assets the call added: `to_add`, or 0 in a dry run.
        removed: number of assets the call removed: `to_remove`, or 0 in a dry run and when
            extraneous files are kept.
        number_of_assets: number of assets the connection has brought to the project, once
            the call is over.
        warnings: what the check of the storage warns about, such as the files it left aside.
    """

    connection_id: str
    project_id: str
    to_add: int
    to_remove: int
    added: int
    removed: int
    number_of_assets: int
    warnings: tuple[str, ...] = ()


def synchronize_connection(
    api: GraphQLApi, connection_id: str, *, delete_extraneous_files: bool, dry_run: bool
) -> ConnectionSyncResult:
    """Check the storage of a connection, then add and remove the assets of its project to match.

    Args:
        api: the access to the Kili API.
        connection_id: id of the connection.
        delete_extraneous_files: whether to remove the assets whose file left the storage.
        dry_run: whether to stop after the check, and change nothing in the project.

    Raises:
        ValueError: the connection is already being checked, or its storage is one the SDK
            lists itself and cannot.
        RuntimeError: Kili could not check the storage.
        TimeoutError: the check, or a change of the project, is not over after 5 minutes.
    """
    where = DataConnectionIdWhere(id=connection_id)
    logger.info("Synchronizing data connection: %s", connection_id)
    integration = _check_storage(api, connection_id)

    connection = api.operations.data_connection_differences(where).data_connection
    if connection.is_checking:
        raise ValueError(f"Data connection {connection_id} should not be checking.")
    summary = connection.data_differences_summary
    # A check that failed leaves an error, which may be empty, and no difference.
    if summary is not None and summary.error is not None:
        raise RuntimeError(
            f"Kili could not check the storage of data connection {connection_id}, whose"
            f" integration has the status {integration.status.value}:"
            f" {summary.error or 'no reason given'}"
        )
    to_add = summary.added if summary else 0
    to_remove = summary.removed if summary else 0
    total = summary.total if summary else 0
    logger.info(
        "Currently %d asset(s) imported from the data connection.", connection.number_of_assets
    )

    added = removed = 0
    if total == 0:
        logger.info("No differences found. Nothing to synchronize.")
    else:
        logger.info(
            "Found %d difference(s): %d asset(s) to add, %d asset(s) to remove.",
            total,
            to_add,
            to_remove,
        )
        if dry_run:
            logger.info("Dry run: no data will be added or removed.")
        else:
            added, removed = _apply_differences(
                api,
                connection_id,
                connection.project_id,
                to_add=to_add,
                to_remove=to_remove if delete_extraneous_files else 0,
            )
            if to_remove > removed:
                logger.info(
                    "Use delete_extraneous_files=True to remove %d extraneous file(s).", to_remove
                )

    number_of_assets = connection.number_of_assets
    if added or removed:
        after = api.operations.data_connection_differences(where).data_connection
        number_of_assets = after.number_of_assets
    return ConnectionSyncResult(
        connection_id=connection_id,
        project_id=connection.project_id,
        to_add=to_add,
        to_remove=to_remove,
        added=added,
        removed=removed,
        number_of_assets=number_of_assets,
        warnings=tuple((summary.warnings if summary else None) or ()),
    )


def _wait_for(
    read: Callable[[], T], is_awaited: Callable[[T], bool], on_timeout: Callable[[T], str]
) -> T:
    """Read a state again and again until it is the awaited one, and return it.

    Raises:
        TimeoutError: it is not the awaited one after `WAIT_TIMEOUT_SECONDS`.
    """
    deadline = monotonic() + WAIT_TIMEOUT_SECONDS
    pause = 1
    while True:
        state = read()
        if is_awaited(state):
            return state
        if monotonic() >= deadline:
            raise TimeoutError(on_timeout(state))
        sleep(pause)
        pause = min(2 * pause, LONGEST_PAUSE_SECONDS)


def _check_storage(
    api: GraphQLApi, connection_id: str
) -> DataConnectionSourceDataConnectionDataIntegration:
    """Have Kili compare the storage with the project, and wait: the integration it checked."""
    where = DataConnectionIdWhere(id=connection_id)
    source = api.operations.data_connection_source(where).data_connection
    if source.is_checking:
        raise ValueError(
            f"Cannot compute differences for data connection {connection_id}."
            " Data connection is already currently checking."
        )
    api.operations.compute_data_connection_differences(where, _files_listed_here(api, source))
    sleep(CHECK_STATE_DELAY_SECONDS)
    _wait_for(
        lambda: api.operations.data_connection_is_checking(where).data_connection.is_checking,
        lambda is_checking: not is_checking,
        lambda _: (
            f"Data connection {connection_id} is still checking after"
            f" {WAIT_TIMEOUT_SECONDS} seconds."
        ),
    )
    sleep(CHECK_STATE_DELAY_SECONDS)
    return source.data_integration


def _files_listed_here(
    api: GraphQLApi, source: DataConnectionSourceDataConnection
) -> Optional[DataConnectionComputeDifferencesPayload]:
    """The files of the storage, when the SDK lists them for Kili: None when Kili does it.

    Kili does not reach an Azure container given with a SAS token "using service credentials",
    which may be open to the caller's network only: its files are listed from here.
    """
    integration = source.data_integration
    if not (
        integration.platform == DataIntegrationPlatform.Azure
        and integration.azure_is_using_service_credentials
    ):
        return None
    if not (integration.azure_sas_token and integration.azure_connection_url):
        raise ValueError(
            f"Cannot retrieve blob paths for data connection {source.id} with data integration"
            f" {integration.id}: the integration needs a SAS token and a connection URL."
        )
    blobs = list_azure_blobs(
        integration.azure_connection_url,
        integration.azure_sas_token,
        get_project_interface(api, source.project_id).input_type,
        selected_folders=source.selected_folders,
        prefix=source.prefix,
        include=source.include,
        exclude=source.exclude,
    )
    return DataConnectionComputeDifferencesPayload(
        blob_paths=blobs.paths, warnings=blobs.warnings, content_types=blobs.content_types
    )


def _apply_differences(
    api: GraphQLApi, connection_id: str, project_id: str, *, to_add: int, to_remove: int
) -> tuple[int, int]:
    """Add, then remove, that many assets of the project: how many were added and removed."""
    if to_add > 0:
        _apply(api, connection_id, project_id, DataDifferenceType.ADD, to_add)
        logger.info("Added %d file(s).", to_add)
    if to_remove > 0:
        _apply(api, connection_id, project_id, DataDifferenceType.REMOVE, to_remove)
        logger.info("Removed %d extraneous file(s).", to_remove)
    return to_add, to_remove


def _apply(
    api: GraphQLApi,
    connection_id: str,
    project_id: str,
    difference_type: DataDifferenceType,
    number_of_assets: int,
) -> None:
    """Have Kili apply the differences of one type, and wait for the project to hold them."""
    project_assets = AssetWhere(project=ProjectWhere(id=project_id))
    before = api.operations.count_assets(project_assets).count_assets
    api.operations.validate_data_connection_differences(
        ValidateDataDifferencesWhere(connection_id=connection_id, type_=difference_type)
    )
    _wait_for(
        lambda: api.operations.count_assets(project_assets).count_assets,
        lambda after: abs(after - before) == number_of_assets,
        lambda after: (
            "Number of assets in project after validation is not correct: before:"
            f" {before} assets, after: {after} assets, dataDifferencesSummary: {number_of_assets}"
        ),
    )
