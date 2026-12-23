"""What an export reads from the API: the project, its ontology versions and its assets."""

import json
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Optional

from kili_formats.layout import keep_labels_of_version
from pydantic import BaseModel

from kili.adapters.http_client import HttpClient
from kili.core.constants import QUERY_BATCH_SIZE
from kili.core.utils.batching import query_page_sizer
from kili.domain_api.common.export_options import ExportType
from kili.domain_api.common.label_json import JSON_RESPONSE_URL, LabelJsonReader
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.base_operation import GraphQLField
from kili.domain_api.graphql.generated.custom_fields import AssetFields, LabelFields
from kili.domain_api.graphql.generated.custom_queries import Query
from kili.domain_api.graphql.generated.enums import LabelType
from kili.domain_api.graphql.generated.input_types import AssetWhere, ProjectWhere
from kili.exceptions import GraphQLError, NotFound
from kili.utils.tqdm import tqdm

# how the API refuses a field its version does not have
_UNKNOWN_FIELD = "Cannot query field"

LATEST_LABEL = "latestLabel"
LATEST_LABELS = "latestLabels"
LABELS = "labels"

# the field of an asset that holds the labels an export type takes
_LABELS_FIELDS: dict[str, str] = {
    "latest": LATEST_LABEL,
    "latest_from_last_step": LATEST_LABELS,
    "latest_from_all_steps": LABELS,
    "normal": LABELS,
}


@dataclass(frozen=True)
class ProjectToExport:
    """The project of an export.

    Attributes:
        id: its id.
        input_type: the type of its assets, as the API names it.
        json_interface: its ontology.
        row: the project as the API returns it, its ontology parsed, which the formats read.
        has_data_connection: whether its assets are in a cloud storage connected to Kili.
    """

    id: str
    input_type: str
    json_interface: dict[str, Any]
    row: dict[str, Any]
    has_data_connection: bool

    @property
    def jobs(self) -> dict[str, Any]:
        """The jobs of its ontology, by name."""
        return self.json_interface.get("jobs") or {}

    @property
    def labels_in_pixels(self) -> bool:
        """Whether its assets are labeled in the pixel grid of their image."""
        settings = self.row.get("geospatialSettings") or {}
        return settings.get("labelingCRSCode") == "PIXEL"


def read_project(api: GraphQLApi, project_id: str) -> ProjectToExport:
    """Read what an export needs of its project.

    Raises:
        NotFound: the API returns no project for this id.
    """
    projects = api.operations.export_project(ProjectWhere(id=project_id)).projects
    if not projects:
        raise NotFound(
            f"project ID: {project_id}. The project does not exist or you do not have access to it."
        )
    project = projects[0]
    json_interface = json.loads(project.json_interface) if project.json_interface else {}
    input_type = project.input_type.value
    return ProjectToExport(
        id=project.id,
        input_type=input_type,
        json_interface=json_interface,
        row={
            "id": project.id,
            "title": project.title,
            "description": project.description,
            "inputType": input_type,
            "jsonInterface": json_interface,
            "geospatialSettings": project.geospatial_settings,
        },
        has_data_connection=bool(project.data_connections),
    )


def read_current_ontology_version(api: GraphQLApi, project_id: str) -> Optional[int]:
    """The current version of the ontology of a project.

    None when the ontology of the project is not versioned, or when this version of Kili does
    not give the versions: the export is then written without them.
    """
    try:
        projects = api.operations.export_project_ontology_version(
            ProjectWhere(id=project_id)
        ).projects
        number = projects[0].ontology_version_number if projects else None
        if not isinstance(number, int):
            return None
        # a Kili may know the version of a project without giving the ontology of each version
        api.operations.export_ontology_version_snapshots(project_id, [])
    except GraphQLError as error:
        if _UNKNOWN_FIELD in str(error):
            return None
        raise
    return number


def read_ontology_versions(
    api: GraphQLApi, project_id: str, numbers: Sequence[int]
) -> dict[int, Any]:
    """The ontology of a project at each of the versions asked, by version."""
    snapshots = api.operations.export_ontology_version_snapshots(
        project_id, list(numbers)
    ).ontology_version_snapshots
    return {snapshot.number: snapshot.json_interface for snapshot in snapshots}


def read_annotation_file_url(api: GraphQLApi, project_id: str, asset_id: str, file_id: str) -> str:
    """A link, valid for a short time, to the file a label answers a file job with."""
    return api.operations.export_annotation_file_url(
        project_id, asset_id, file_id
    ).annotation_file_url


def _as_returned(value: Any) -> Any:
    """A value read from a result of the API, as the API wrote it."""
    if isinstance(value, dict):
        return {key: _as_returned(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_as_returned(item) for item in value]
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return value.isoformat(timespec="milliseconds").replace("+00:00", "Z")
    return value


def _parsed_metadata(json_metadata: Optional[str]) -> Any:
    try:
        return json.loads(json_metadata or "{}")
    except json.JSONDecodeError:
        return {}


PageReader = Callable[[AssetWhere, int, int], Sequence[BaseModel]]


def _page_reader(
    api: GraphQLApi,
    labels_field: str,
    *,
    with_ontology_version: bool,
    with_geospatial: bool,
    from_annotations: bool,
) -> tuple[str, PageReader]:
    """The operation that reads a page of assets with the labels of a field, and its name.

    `from_annotations` reads the annotations of the labels in place of the URL of their
    jsonResponse: see `LabelJsonReader.from_annotations`.
    """
    operations = api.operations
    if labels_field == LATEST_LABELS:
        operation = (
            operations.export_assets_latest_labels_with_ontology_version
            if with_ontology_version
            else operations.export_assets_latest_labels
        )
    elif labels_field == LATEST_LABEL:
        operation = (
            operations.export_assets_latest_label_with_ontology_version
            if with_ontology_version
            else operations.export_assets_latest_label
        )
    else:
        operation = (
            operations.export_assets_labels_with_ontology_version
            if with_ontology_version
            else operations.export_assets_labels
        )

    def read_page(where: AssetWhere, first: int, skip: int) -> Sequence[BaseModel]:
        # the pages are measured under the name of the operation: a page that is too heavy
        # is recorded under it too
        return operation(
            where, first, skip, with_geospatial, from_annotations, page_key=operation.__name__
        ).assets

    return operation.__name__, read_page


def _pages(
    api: GraphQLApi, where: AssetWhere, page: tuple[str, PageReader], max_page_size: int
) -> Iterator[list[dict[str, Any]]]:
    """The assets matching a filter, page after page, as the API returns them.

    The size of a page follows what the previous ones weighed, as `GraphQLApi.paginate` sizes
    the pages of a query.
    """
    name, read_page = page
    skip = 0
    while True:
        page_size = query_page_sizer.page_size(name, max_page_size)
        assets = read_page(where, page_size, skip)
        response_bytes = api.graphql_client.last_response_bytes
        if isinstance(response_bytes, int):  # not measured behind a test double
            query_page_sizer.record_page(name, response_bytes, len(assets))
        yield [
            _as_returned(asset.model_dump(by_alias=True, exclude_unset=True)) for asset in assets
        ]
        skip += len(assets)
        if len(assets) < page_size:
            return


def _with_progress(
    pages: Iterable[list[dict[str, Any]]], total: Optional[int], disable_tqdm: Optional[bool]
) -> Iterator[dict[str, Any]]:
    """The assets of the pages, a bar showing how many of the total are read."""
    with tqdm(
        total=total, disable=True if total is None else disable_tqdm, desc="Retrieving assets"
    ) as progress:
        for page in pages:
            yield from page
            progress.update(len(page))


def _each_once(assets: Iterable[dict[str, Any]]) -> Iterator[dict[str, Any]]:
    """The assets, each once.

    A later page returns an asset again once another one entered the filter meanwhile, and an
    export would write it twice, named apart from itself.
    """
    seen: set[str] = set()
    for asset in assets:
        if asset["id"] not in seen:
            seen.add(asset["id"])
            yield asset


def _labels_root(where: AssetWhere, labels_field: str) -> GraphQLField:
    """A query of the labels of a field with their jsonResponse.

    It tells the reader of the label JSON where the labels of a page are. It is not sent.
    """
    labels = {
        LATEST_LABEL: AssetFields.latest_label,
        LATEST_LABELS: AssetFields.latest_labels,
        LABELS: AssetFields.labels,
    }[labels_field]
    return Query.assets(where=where, first=0, skip=0).fields(
        labels().fields(LabelFields.json_response)
    )


def labels_of_field(asset: dict[str, Any], labels_field: str) -> list[dict[str, Any]]:
    """The labels an asset holds in a field, the missing ones left out."""
    labels = asset.get(labels_field)
    if labels is None:
        return []
    return [label for label in (labels if isinstance(labels, list) else [labels]) if label]


def _with_wanted_labels(
    asset: dict[str, Any], export_type: ExportType, label_types: frozenset[str]
) -> Optional[dict[str, Any]]:
    """The asset with the labels the export takes, or None when it has none of them."""
    labels_field = _LABELS_FIELDS[export_type]
    if labels_field == LATEST_LABEL:
        label = asset.get(LATEST_LABEL)
        return asset if label is not None and label.get("labelType") in label_types else None
    wanted = [
        label
        for label in labels_of_field(asset, labels_field)
        if label.get("labelType") in label_types
        and (export_type != "latest_from_all_steps" or label.get("isLastForStep"))
    ]
    return {**asset, labels_field: wanted} if wanted else None


def _finished(asset: dict[str, Any], labels_field: str) -> dict[str, Any]:
    """The asset as an export writes it.

    Its metadata parsed, its labels with the name of their author and without what was only
    read to get their jsonResponse.
    """
    asset["jsonMetadata"] = _parsed_metadata(asset.get("jsonMetadata"))
    for label in labels_of_field(asset, labels_field):
        label.pop("id", None)
        label.pop(JSON_RESPONSE_URL, None)
        author = label.get("author")
        if author:
            author["name"] = f"{author['firstname']} {author['lastname']}"
    return asset


# one argument per option of an export that selects its assets and labels
# pylint: disable-next=too-many-arguments
def fetch_assets(
    api: GraphQLApi,
    http_client: HttpClient,
    project: ProjectToExport,
    where: AssetWhere,
    export_type: ExportType,
    label_types: Sequence[LabelType],
    *,
    with_ontology_version: bool,
    only_ontology_version: Optional[int],
    total: Optional[int],
    disable_tqdm: Optional[bool],
) -> Iterator[dict[str, Any]]:
    """Fetch the assets of an export, each with the labels the export takes.

    They are given as the API returns them, the jsonResponse of their labels and their metadata
    parsed. An asset without a label to export is left out.

    Args:
        api: the access to the Kili API.
        http_client: downloads the jsonResponse of the labels.
        project: the project.
        where: the assets to export.
        export_type: the labels of an asset to export.
        label_types: the types of the labels to export.
        with_ontology_version: whether the labels are read with the ontology version they were
            made with.
        only_ontology_version: when given, the labels made with another version are left out.
        total: the number of assets matching the filter, for the progress bar.
        disable_tqdm: whether to hide the progress bar.

    Raises:
        JsonResponseDownloadError: the jsonResponse of a label could not be downloaded.
    """
    labels_field = _LABELS_FIELDS[export_type]
    reader = LabelJsonReader(api, http_client, project.id, _labels_root(where, labels_field))
    pages = _pages(
        api,
        where,
        _page_reader(
            api,
            labels_field,
            with_ontology_version=with_ontology_version,
            with_geospatial=project.input_type == "GEOSPATIAL",
            from_annotations=reader.from_annotations,
        ),
        reader.assets_per_page(QUERY_BATCH_SIZE),
    )
    rows = _with_progress(pages, total, disable_tqdm)
    wanted_types = frozenset(label_type.value for label_type in label_types)
    for row in reader.read(_each_once(rows)):
        asset = _with_wanted_labels(row, export_type, wanted_types)
        if asset is None:
            continue
        if only_ontology_version is not None and not keep_labels_of_version(
            asset, only_ontology_version
        ):
            continue
        yield _finished(asset, labels_field)
