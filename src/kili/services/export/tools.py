"""Set of common functions used by different export formats."""

import warnings
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Optional

from kili_formats.layout import keep_labels_of_version

from kili.adapters.http_client import HttpClient
from kili.adapters.kili_api_gateway.helpers.queries import QueryOptions
from kili.core.constants import QUERY_BATCH_SIZE
from kili.core.helpers import (
    get_response_json,
    log_raise_for_status,
    validate_category_search_query,
)
from kili.core.utils.pagination import batcher
from kili.domain.asset import AssetFilters, AssetId
from kili.domain.project import ProjectId
from kili.services.export.types import ExportType
from kili.use_cases.asset.media_downloader import get_download_assets_function

COMMON_FIELDS = [
    "id",
    "externalId",
    "content",
    "jsonContent",
    "jsonMetadata",
    "status",
    "pageResolutions.pageNumber",
    "pageResolutions.height",
    "pageResolutions.width",
    "pageResolutions.rotation",
    "resolution.height",
    "resolution.width",
]

DEFAULT_FIELDS = [
    *COMMON_FIELDS,
    "labels.jsonResponse",
    "labels.author.id",
    "labels.author.email",
    "labels.author.firstname",
    "labels.author.lastname",
    "labels.createdAt",
    "labels.isLastForStep",
    "labels.isLatestLabelForUser",
    "labels.isSentBackToQueue",
    "labels.labelType",
    "labels.modelName",
]
LATEST_LABEL_FIELDS = [
    *COMMON_FIELDS,
    "latestLabel.jsonResponse",
    "latestLabel.author.id",
    "latestLabel.author.email",
    "latestLabel.author.firstname",
    "latestLabel.author.lastname",
    "latestLabel.createdAt",
    "latestLabel.isLatestLabelForUser",
    "latestLabel.isSentBackToQueue",
    "latestLabel.labelType",
    "latestLabel.modelName",
]
LATEST_LABELS_FIELDS = [
    *COMMON_FIELDS,
    "latestLabels.jsonResponse",
    "latestLabels.jsonResponseUrl",
    "latestLabels.author.id",
    "latestLabels.author.email",
    "latestLabels.author.firstname",
    "latestLabels.author.lastname",
    "latestLabels.createdAt",
    "latestLabels.isLastForStep",
    "latestLabels.isLatestLabelForUser",
    "latestLabels.isSentBackToQueue",
    "latestLabels.labelType",
    "latestLabels.modelName",
]


def attach_name_to_assets_labels_author(assets: list[dict], export_type: ExportType):
    """Adds `name` field for author, by concatenating his/her first and last name."""
    for asset in assets:
        if export_type == "latest":
            latest_label = asset.get("latestLabel")
            if latest_label:
                firstname = latest_label["author"]["firstname"]
                lastname = latest_label["author"]["lastname"]
                latest_label["author"]["name"] = f"{firstname} {lastname}"
            continue
        if export_type == "latest_from_last_step":
            latest_labels = asset.get("latestLabels", [])
            for label in latest_labels:
                if label:
                    firstname = label["author"]["firstname"]
                    lastname = label["author"]["lastname"]
                    label["author"]["name"] = f"{firstname} {lastname}"
            continue
        for label in asset.get("labels", []):
            firstname = label["author"]["firstname"]
            lastname = label["author"]["lastname"]
            label["author"]["name"] = f"{firstname} {lastname}"


def _made_with_ontology_version(
    assets: Iterable[dict], ontology_version: Optional[int]
) -> Iterable[dict]:
    """The assets with a label made with this ontology version, their other labels left out."""
    if ontology_version is None:
        return assets
    return (asset for asset in assets if keep_labels_of_version(asset, ontology_version))


def _each_once(assets: Iterable[dict]) -> Iterator[dict]:
    """The assets, each once.

    A later page returns an asset again once another one entered the query meanwhile, labelled,
    and an export would write it twice, named apart from itself.
    """
    seen: set[str] = set()
    for asset in assets:
        if asset["id"] not in seen:
            seen.add(asset["id"])
            yield asset


THRESHOLD_WARN_MANY_ASSETS = 1000


# pylint: disable=too-many-arguments, too-many-locals, too-many-branches, missing-type-doc
def fetch_assets(
    kili,
    project_id: str,
    asset_ids: Optional[list[AssetId]],
    export_type: ExportType,
    label_type_in: Optional[list[str]],
    disable_tqdm: Optional[bool],
    download_media: bool,
    local_media_dir: Optional[str],
    asset_filter_kwargs: Optional[dict[str, object]],
    additional_fields: Optional[list[str]] = None,
    ontology_version: Optional[int] = None,
    images_by_asset_dir: Optional[Path] = None,
) -> list[dict]:
    """Fetches assets.

    Fetches assets where ID are in asset_ids if the list has more than one element,
    else all the assets of the project. If download media is passed, the media are
    downloaded into the `$HOME/.cache` folder.

    Args:
        kili: Kili instance
        project_id: project id
        asset_ids: list of asset IDs
        export_type: type of export (latest label or all labels)
        label_type_in: types of label to fetch (default, reviewed, ...)
        disable_tqdm: tell to disable tqdm
        download_media: tell to download the media in the cache folder.
        local_media_dir: Directory where the media are downloaded if `download_media` is True.
        asset_filter_kwargs: Optional dictionary of arguments to filter the assets to export.
        additional_fields: Optional extra asset fields to fetch on top of the format defaults.
        ontology_version: Keep the labels made with this ontology version only, and the assets
            that hold one: the media of the others are not downloaded.
        images_by_asset_dir: Where an image asset's media is downloaded when given, in a folder
            named after the asset's id, for the export to name it apart from the others'.

    Returns:
        List of fetched assets.
    """
    if export_type == "latest":
        warnings.warn(
            "Export type 'latest' is deprecated and will be removed in a future version."
            " Please use 'latest_from_last_step' instead.",
            DeprecationWarning,
            stacklevel=2,
        )
    fields = get_fields_to_fetch(export_type)
    if additional_fields:
        fields = [*fields, *additional_fields]
    asset_filter_kwargs = asset_filter_kwargs or {}
    asset_where_params = {
        "project_id": project_id,
        "label_type_in": label_type_in,
        "consensus_mark_gte": asset_filter_kwargs.pop("consensus_mark_gte", None),
        "consensus_mark_lte": asset_filter_kwargs.pop("consensus_mark_lte", None),
        "external_id_strictly_in": asset_filter_kwargs.pop("external_id_strictly_in", None),
        "external_id_in": asset_filter_kwargs.pop("external_id_in", None),
        "honeypot_mark_gte": asset_filter_kwargs.pop("honeypot_mark_gte", None),
        "honeypot_mark_lte": asset_filter_kwargs.pop("honeypot_mark_lte", None),
        "label_author_in": asset_filter_kwargs.pop("label_author_in", None),
        "label_labeler_in": asset_filter_kwargs.pop("label_labeler_in", None),
        "label_labeler_not_in": asset_filter_kwargs.pop("label_labeler_not_in", None),
        "label_reviewer_in": asset_filter_kwargs.pop("label_reviewer_in", None),
        "label_reviewer_not_in": asset_filter_kwargs.pop("label_reviewer_not_in", None),
        "assignee_in": asset_filter_kwargs.pop("assignee_in", None),
        "assignee_not_in": asset_filter_kwargs.pop("assignee_not_in", None),
        "skipped": asset_filter_kwargs.pop("skipped", None),
        "status_in": asset_filter_kwargs.pop("status_in", None),
        "label_category_search": asset_filter_kwargs.pop("label_category_search", None),
        "created_at_gte": asset_filter_kwargs.pop("created_at_gte", None),
        "created_at_lte": asset_filter_kwargs.pop("created_at_lte", None),
        "issue_type": asset_filter_kwargs.pop("issue_type", None),
        "issue_status": asset_filter_kwargs.pop("issue_status", None),
        "inference_mark_gte": asset_filter_kwargs.pop("inference_mark_gte", None),
        "inference_mark_lte": asset_filter_kwargs.pop("inference_mark_lte", None),
        "metadata_where": asset_filter_kwargs.pop("metadata_where", None),
        "step_id_in": asset_filter_kwargs.pop("step_id_in", None),
        "step_status_in": asset_filter_kwargs.pop("step_status_in", None),
        "group_name_in": asset_filter_kwargs.pop("group_name_in", None),
        "group_name_not_in": asset_filter_kwargs.pop("group_name_not_in", None),
    }

    if asset_filter_kwargs:
        raise NameError(f"Unknown asset filter arguments: {list(asset_filter_kwargs.keys())}")

    if asset_where_params.get("label_category_search"):
        validate_category_search_query(asset_where_params["label_category_search"])  # type: ignore

    if asset_ids is not None and len(asset_ids) > 0:
        asset_where_params["asset_id_in"] = asset_ids

    filters = AssetFilters(**asset_where_params)

    if download_media:
        count = kili.kili_api_gateway.count_assets(filters)
        if count > THRESHOLD_WARN_MANY_ASSETS:
            warnings.warn(
                f"Downloading many assets ({count}). This might take a while. Consider"
                " disabling assets download in the options.",
                stacklevel=3,
            )

    options = QueryOptions(disable_tqdm=disable_tqdm)
    download_media_function, fields = get_download_assets_function(
        kili.kili_api_gateway,
        download_media,
        fields,
        ProjectId(project_id),
        local_media_dir,
        images_by_asset_dir,
    )
    assets_gen = _each_once(kili.kili_api_gateway.list_assets(filters, fields, options))

    if (label_type_in is not None) and (len(label_type_in) > 0):
        if export_type == "latest":
            assets_gen = filter(lambda asset: asset.get("latestLabel") is not None, assets_gen)
            assets_gen = filter(
                lambda asset: asset["latestLabel"].get("labelType") in label_type_in, assets_gen
            )
        elif export_type == "latest_from_last_step":
            assets_gen = filter(lambda asset: asset.get("latestLabels") is not None, assets_gen)
            assets_gen = filter(
                lambda asset: any(
                    label and label.get("labelType") in label_type_in
                    for label in asset.get("latestLabels", [])
                ),
                assets_gen,
            )
            assets_gen = (
                {
                    **asset,
                    "latestLabels": [
                        label
                        for label in asset.get("latestLabels", [])
                        if label and label.get("labelType") in label_type_in
                    ],
                }
                for asset in assets_gen
            )
        elif export_type == "latest_from_all_steps":
            assets_gen = filter(lambda asset: asset.get("labels") is not None, assets_gen)
            assets_gen = filter(
                lambda asset: any(
                    label.get("labelType") in label_type_in and label.get("isLastForStep")
                    for label in asset["labels"]
                ),
                assets_gen,
            )
            assets_gen = (
                {
                    **asset,
                    "labels": [
                        label
                        for label in asset["labels"]
                        if label.get("labelType") in label_type_in and label.get("isLastForStep")
                    ],
                }
                for asset in assets_gen
            )
        else:
            assets_gen = filter(lambda asset: asset.get("labels") is not None, assets_gen)
            assets_gen = filter(
                lambda asset: any(
                    label.get("labelType") in label_type_in for label in asset["labels"]
                ),
                assets_gen,
            )
            assets_gen = (
                {
                    **asset,
                    "labels": [
                        label
                        for label in asset["labels"]
                        if label.get("labelType") in label_type_in
                    ],
                }
                for asset in assets_gen
            )
    else:
        # Filter by isLastForStep for latest_from_all_steps even when label_type_in is not provided
        if export_type == "latest_from_all_steps":
            assets_gen = (
                {
                    **asset,
                    "labels": [
                        label for label in asset.get("labels", []) if label.get("isLastForStep")
                    ],
                }
                for asset in assets_gen
            )

    assets_gen = _made_with_ontology_version(assets_gen, ontology_version)

    with warnings.catch_warnings():
        if export_type == "latest":
            warnings.filterwarnings(
                "ignore",
                category=UserWarning,
                message=r"\[Kili SDK\] Deprecated GraphQL field",
            )
        if download_media_function is not None:
            assets: list[dict] = []
            # TODO: modify download_media function so it can take a generator of assets
            for assets_batch in batcher(assets_gen, QUERY_BATCH_SIZE):
                assets.extend(download_media_function(assets_batch))
        else:
            assets = list(assets_gen)
    attach_name_to_assets_labels_author(assets, export_type)
    return assets


def get_fields_to_fetch(export_type: ExportType):
    """Return the fields to fetch depending on the export type."""
    if export_type == "latest":
        return LATEST_LABEL_FIELDS
    if export_type == "latest_from_last_step":
        return LATEST_LABELS_FIELDS
    if export_type == "latest_from_all_steps":
        return DEFAULT_FIELDS
    return DEFAULT_FIELDS


def is_geotiff_asset_with_lat_lon_coords(asset: dict, http_client: HttpClient) -> bool:
    """Check if asset is a geotiff with lat/lon coordinates."""
    if "jsonContent" not in asset:
        return False

    if isinstance(asset["jsonContent"], str) and asset["jsonContent"].startswith("http"):
        response = http_client.get(asset["jsonContent"], timeout=30)
        log_raise_for_status(response)
        json_content = get_response_json(response)

    else:
        json_content = asset["jsonContent"]

    return (
        isinstance(json_content, list)
        and len(json_content) > 0
        and isinstance(json_content[0], dict)
        and json_content[0].get("useClassicCoordinates") is False
        and "epsg" in json_content[0]
        and json_content[0]["epsg"] != "TiledImage"
    )
