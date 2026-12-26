"""What the methods that change assets share: the actions on many assets, and their updates."""

import json
from collections.abc import Callable, Sequence
from typing import Any, Optional, TypedDict

from kili.core.helpers import is_empty_list_with_warning
from kili.core.utils.pagination import batcher
from kili.domain_api.common.assets import (
    EXTERNAL_IDS_PER_QUERY,
    asset_ids_by_external_id,
    resolve_asset_ids,
)
from kili.domain_api.common.batching import mutation_batches, refused_at
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.custom_fields import AssetFields
from kili.domain_api.graphql.generated.custom_queries import Query
from kili.domain_api.graphql.generated.fragments import (
    Asset,
    AssetActionOutput,
    AssetFailure,
    AssetRef,
)
from kili.domain_api.graphql.generated.input_types import AssetData, AssetWhere, ProjectWhere
from kili.exceptions import (
    GraphQLError,
    IncompatibleArgumentsError,
    MissingArgumentError,
    MutationOutcomeUnknownError,
    NotFound,
)
from kili.utils.tqdm import tqdm

OCR_METADATA = "ocrMetadata"
PROCESSING_PARAMETERS = "processingParameters"
# the metadata Kili reads to show or process an asset: replacing the metadata keeps them
METADATA_KEYS_KEPT_BY_SET = ("text", "imageUrl", "url", PROCESSING_PARAMETERS)
# more ids in one filter make the query heavy
ASSET_IDS_PER_QUERY = EXTERNAL_IDS_PER_QUERY

# what an action returns for a batch of assets: an object with the three lists of the outcome
AssetAction = Callable[[AssetWhere], object]


class AssetProcessingParameters(TypedDict, total=False):
    """How Kili processes and plays the video of an asset.

    Attributes:
        codec: codec of the video.
        delay_due_to_min_pts: delay of the first frame of the video, in seconds.
        frames_played_per_second: number of frames played per second.
        number_of_frames: number of frames of the video.
        should_keep_native_frame_rate: whether the video keeps its own frame rate instead of
            `frames_played_per_second`.
        should_use_native_video: whether the video is played as a video, instead of being cut
            into frames.
        start_time: time the video starts at, in seconds.
    """

    codec: str
    delay_due_to_min_pts: float
    frames_played_per_second: float
    number_of_frames: int
    should_keep_native_frame_rate: bool
    should_use_native_video: bool
    start_time: float


_PROCESSING_PARAMETER_NAMES = {
    "codec": "codec",
    "delay_due_to_min_pts": "delayDueToMinPts",
    "frames_played_per_second": "framesPlayedPerSecond",
    "number_of_frames": "numberOfFrames",
    "should_keep_native_frame_rate": "shouldKeepNativeFrameRate",
    "should_use_native_video": "shouldUseNativeVideo",
    "start_time": "startTime",
}


def processing_parameters_metadata(parameters: AssetProcessingParameters) -> dict[str, Any]:
    """The metadata that gives an asset processing parameters, as the API names them."""
    return {
        PROCESSING_PARAMETERS: {
            _PROCESSING_PARAMETER_NAMES[name]: value for name, value in parameters.items()
        }
    }


def empty_action_outcome() -> AssetActionOutput:
    """The outcome of an action that was applied to no asset."""
    return AssetActionOutput(succeeded=[], declined=[], failed=[])


def action_target_ids(
    api: GraphQLApi,
    method: str,
    asset_ids: Optional[Sequence[str]],
    external_ids: Optional[Sequence[str]],
    project_id: Optional[str],
) -> Optional[list[str]]:
    """The ids of the assets a method is given, or None, with a warning, when it is given none.

    Raises:
        IncompatibleArgumentsError: ids and external ids are both given.
        MissingArgumentError: neither ids, nor external ids with a project, are given.
        NotFound: an external id is the one of no asset of the project.
    """
    if is_empty_list_with_warning(method, "asset_ids", asset_ids) or is_empty_list_with_warning(
        method, "external_ids", external_ids
    ):
        return None
    return resolve_asset_ids(api, asset_ids, external_ids, project_id)


class _Outcome:
    """The outcome of an action, batch after batch."""

    def __init__(self) -> None:
        self.succeeded: list[AssetRef] = []
        self.declined: list[AssetRef] = []
        self.failed: list[AssetFailure] = []

    def add(self, result: object) -> None:
        """Add what the API answered for a batch."""
        outcome = AssetActionOutput.model_validate(result, from_attributes=True)
        self.succeeded.extend(outcome.succeeded)
        self.declined.extend(outcome.declined)
        self.failed.extend(outcome.failed)

    def whole(self) -> AssetActionOutput:
        """The outcome of all the batches."""
        return AssetActionOutput(
            succeeded=self.succeeded, declined=self.declined, failed=self.failed
        )


def _apply_action(
    action: AssetAction,
    asset_ids: Sequence[str],
    positions: Sequence[int],
    outcome: _Outcome,
    progress: Any,
) -> None:
    """Apply an action to assets, in batches.

    `positions` locates each in the caller's list.
    """
    sent = 0
    for batch in mutation_batches(asset_ids):
        try:
            result = action(AssetWhere(id_in=batch))
        except MutationOutcomeUnknownError as err:
            raise err.at_index(positions[sent]) from err.cause
        except GraphQLError as err:
            raise refused_at(err, positions[sent]) from err
        outcome.add(result)
        sent += len(batch)
        progress.update(len(batch))


def run_asset_action(
    action: AssetAction,
    asset_ids: Sequence[str],
    *,
    disable_tqdm: Optional[bool],
    description: str,
) -> AssetActionOutput:
    """Apply an action to assets, in batches, and tell what became of each asset.

    An error stops at the batch it happened on: the batches before it were applied.

    Raises:
        GraphQLError: the API refused a batch. Its message gives the position of the first
            asset of that batch.
        MutationOutcomeUnknownError: a batch failed without telling whether it was applied.
            Its `index` is the position of the first asset of that batch.
    """
    outcome = _Outcome()
    with tqdm(total=len(asset_ids), desc=description, disable=disable_tqdm) as progress:
        _apply_action(action, asset_ids, range(len(asset_ids)), outcome, progress)
    return outcome.whole()


def assign_assets(
    api: GraphQLApi,
    asset_ids: Sequence[str],
    to_be_labeled_by_array: Sequence[Sequence[str]],
    *,
    disable_tqdm: Optional[bool],
) -> AssetActionOutput:
    """Assign each asset to its users, the assets given the same users together.

    Raises:
        ValueError: there are not as many lists of users as assets.
        GraphQLError: the API refused a batch. Its message gives the position, among the
            assets, of the first asset of that batch.
        MutationOutcomeUnknownError: a batch failed without telling whether it was applied.
            Its `index` is the position, among the assets, of the first asset of that batch.
    """
    if len(asset_ids) != len(to_be_labeled_by_array):
        raise ValueError("There must be as many assets as there are lists of labelers.")
    positions_by_users: dict[tuple[str, ...], list[int]] = {}
    for position, user_ids in enumerate(to_be_labeled_by_array):
        positions_by_users.setdefault(tuple(user_ids), []).append(position)
    outcome = _Outcome()
    with tqdm(total=len(asset_ids), desc="Assigning assets", disable=disable_tqdm) as progress:
        for user_ids, positions in positions_by_users.items():
            _apply_action(
                lambda where, user_ids=user_ids: api.operations.assign_assets(
                    where, list(user_ids)
                ).assign_assets,
                [asset_ids[position] for position in positions],
                positions,
                outcome,
                progress,
            )
    return outcome.whole()


def update_assets(
    api: GraphQLApi,
    asset_ids: Sequence[str],
    data: Sequence[AssetData],
    *,
    disable_tqdm: Optional[bool],
    description: str,
) -> list[Asset]:
    """Change properties of assets, in batches, and return the assets with their id.

    Raises:
        ValueError: there are not as many changes as assets.
        GraphQLError: the API refused a batch. Its message gives the position of the first
            asset of that batch: the assets before it were changed.
        MutationOutcomeUnknownError: a batch failed without telling whether it was applied.
            Its `index` is the position of the first asset of that batch.
    """
    if len(asset_ids) != len(data):
        raise ValueError(
            f"{len(data)} value(s) given for {len(asset_ids)} asset(s): give one per asset, in"
            " the same order."
        )
    updated: list[Asset] = []
    sent = 0
    with tqdm(total=len(asset_ids), desc=description, disable=disable_tqdm) as progress:
        for batch in mutation_batches(list(zip(asset_ids, data, strict=False))):
            where = [AssetWhere(id=asset_id) for asset_id, _ in batch]
            try:
                result = api.operations.update_assets(where, [change for _, change in batch])
            except MutationOutcomeUnknownError as err:
                raise err.at_index(sent) from err.cause
            except GraphQLError as err:
                raise refused_at(err, sent) from err
            updated.extend(
                Asset.model_validate(asset, from_attributes=True)
                for asset in result.update_properties_in_assets
            )
            sent += len(batch)
            progress.update(len(batch))
    return updated


def _stored_metadata(
    api: GraphQLApi, project_id: Optional[str], asset_ids: Sequence[str]
) -> dict[str, dict[str, Any]]:
    """The metadata of assets, by asset id. An asset that is not found is left out.

    The OCR of an asset is not metadata: a stored `ocrMetadata` key is left out.
    """
    project = ProjectWhere(id=project_id) if project_id else None
    metadata_by_id: dict[str, dict[str, Any]] = {}
    for batch in batcher(list(asset_ids), ASSET_IDS_PER_QUERY):
        root = Query.assets(where=AssetWhere(project=project, id_in=batch), first=0, skip=0).fields(
            AssetFields.id, AssetFields.json_metadata
        )
        for asset in api.paginate(root, "assets"):
            try:
                metadata = json.loads(asset.get("jsonMetadata") or "{}")
            except json.JSONDecodeError:
                metadata = {}
            if not isinstance(metadata, dict):  # a stored `null`
                metadata = {}
            metadata_by_id[asset["id"]] = {
                key: value for key, value in metadata.items() if key != OCR_METADATA
            }
    return metadata_by_id


def metadata_targets(
    api: GraphQLApi,
    project_id: Optional[str],
    asset_ids: Optional[Sequence[str]],
    external_ids: Optional[Sequence[str]],
    value_count: Optional[int] = None,
    values_name: str = "json_metadata",
    value_name: str = "metadata dictionary",
) -> tuple[list[str], dict[str, dict[str, Any]]]:
    """The assets whose metadata a method changes: their ids, as given, and their metadata.

    Args:
        api: the access to the Kili API.
        project_id: the project of the assets. The assets given by id may do without.
        asset_ids: the ids of the assets. Exclusive with `external_ids`.
        external_ids: the external ids of the assets, matched exactly.
        value_count: the number of values the method is given, one per asset.
        values_name: the argument of the method that holds these values.
        value_name: what one of these values is.

    Raises:
        MissingArgumentError: neither ids nor external ids are given, or both, or external ids
            without a project.
        IncompatibleArgumentsError: there are not as many values as assets.
        NotFound: an id or an external id is the one of no asset of the project, or an
            external id the one of several.
    """
    if (asset_ids is None) == (external_ids is None):
        raise MissingArgumentError("Please provide either `asset_ids` or `external_ids`.")
    given_ids: Sequence[str] = asset_ids if asset_ids is not None else external_ids or ()
    ids_name = "asset_ids" if asset_ids is not None else "external_ids"
    if value_count is not None and value_count != len(given_ids):
        raise IncompatibleArgumentsError(
            f"`{values_name}` has {value_count} item(s) and `{ids_name}` {len(given_ids)}:"
            f" give one {value_name} per asset, in the same order."
        )
    if not given_ids:
        return [], {}
    if asset_ids is not None:
        ids = list(asset_ids)
    else:
        if not project_id:
            raise MissingArgumentError(
                "Either provide asset IDs or project ID with asset external IDs."
            )
        ids_by_external_id = asset_ids_by_external_id(
            api, project_id, given_ids, refuse_duplicates=True
        )
        ids = [ids_by_external_id[external_id] for external_id in given_ids]
    metadata_by_id = _stored_metadata(api, project_id, list(dict.fromkeys(ids)))
    not_found = [asset_id for asset_id in dict.fromkeys(ids) if asset_id not in metadata_by_id]
    if not_found:
        where = f" in the project of Id {project_id}" if project_id else ""
        raise NotFound(f"The assets whose id are: {not_found} have not been found{where}")
    return ids, metadata_by_id


def added_metadata(
    asset_ids: Sequence[str],
    json_metadata: Sequence[dict[str, Any]],
    stored: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """The metadata of each asset once the dictionary given for it is merged into what it has.

    An asset given several times gets all its dictionaries.
    """
    new_metadata: dict[str, dict[str, Any]] = {}
    for asset_id, metadata in zip(asset_ids, json_metadata, strict=False):
        new_metadata[asset_id] = {**new_metadata.get(asset_id, stored[asset_id]), **metadata}
    return new_metadata


def replaced_metadata(
    asset_ids: Sequence[str],
    json_metadata: Sequence[dict[str, Any]],
    stored: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """The metadata of each asset once the dictionary given for it replaces what it has.

    The keys Kili reads to show or process the asset are kept, unless the dictionary gives them.
    """
    new_metadata: dict[str, dict[str, Any]] = {}
    for asset_id, metadata in zip(asset_ids, json_metadata, strict=False):
        kept = {
            key: value
            for key, value in new_metadata.get(asset_id, stored[asset_id]).items()
            if key in METADATA_KEYS_KEPT_BY_SET
        }
        new_metadata[asset_id] = {**kept, **metadata}
    return new_metadata


def pruned_metadata(
    asset_ids: Sequence[str], keys: Sequence[str], stored: dict[str, dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    """The metadata of each asset without the keys."""
    return {
        asset_id: {key: value for key, value in stored[asset_id].items() if key not in keys}
        for asset_id in asset_ids
    }


def write_metadata(
    api: GraphQLApi,
    new_metadata: dict[str, dict[str, Any]],
    *,
    disable_tqdm: Optional[bool],
    description: str,
) -> list[Asset]:
    """Give each asset its whole metadata, and return the assets with their id."""
    return update_assets(
        api,
        list(new_metadata),
        [AssetData(json_metadata=json.dumps(metadata)) for metadata in new_metadata.values()],
        disable_tqdm=disable_tqdm,
        description=description,
    )
