"""Base class for all formatters and other utility classes."""

import csv
import logging
import os
import shutil
import unicodedata
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, Optional, Union

from kili_formats.layout import (
    README_FILE,
    RECORDED_ONTOLOGY_VERSION_FIELD,
    REMOTE_ASSETS_FILE,
    REMOTE_ASSETS_HEADER,
    VIDEO_METADATA_FILE,
    ExportNames,
    OntologyVersions,
    asset_label_files,
    one_asset_per_label,
    ontology_files,
    readme,
    safe_path,
    write_ontology_versions,
)
from kili_formats.layout import video_metadata as layout_video_metadata
from kili_formats.types import Job

from kili.domain.asset import AssetId
from kili.domain.project import ProjectId
from kili.exceptions import GraphQLError
from kili.services.export.exceptions import (
    NotCompatibleOptions,
)
from kili.services.export.repository import AbstractContentRepository
from kili.services.export.tools import (
    fetch_assets,
    is_geotiff_asset_with_lat_lon_coords,
)
from kili.services.export.types import (
    CocoAnnotationModifier,
    ExportType,
    LabelFormat,
    OntologyVersionFilter,
    SplitOption,
    YoloBoundingBoxes,
)
from kili.utils.tempfile import TemporaryDirectory

if TYPE_CHECKING:
    from kili.client import Kili


# The asset field holding the labels an export type fetches, when it is not `labels`
_LABELS_FIELDS = {"latest": "latestLabel", "latest_from_last_step": "latestLabels"}
# How the API refuses a field its version does not have
_UNKNOWN_FIELD = "Cannot query field"


class ExportParams(NamedTuple):
    """Contains all parameters that change the result of the export."""

    assets_ids: Optional[list[AssetId]]
    export_type: ExportType
    project_id: ProjectId
    label_format: LabelFormat
    split_option: SplitOption
    single_file: bool
    output_file: Optional[Path]
    with_assets: bool
    annotation_modifier: Optional[CocoAnnotationModifier]
    asset_filter_kwargs: Optional[dict[str, object]]
    normalized_coordinates: Optional[bool]
    label_type_in: Optional[list[str]]
    include_sent_back_labels: Optional[bool]
    bbox_as: YoloBoundingBoxes = "box"
    ontology_version: OntologyVersionFilter = "all"


def downloaded_name(media: Path, external_id: str) -> str:
    """The name the media of the asset `external_id` was downloaded under, from its path.

    The name `image_filename` gives it, in the subfolders its external id holds.
    """
    return "/".join(media.parts[-len(safe_path(external_id).split("/")) :])


def moved(media: Path, path: Path) -> Path:
    """`media` moved to `path`, its folder created."""
    if media.resolve() != path.resolve():
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(media, path)
    return path


def image_named_apart(asset: dict, images_folder: Path, names: ExportNames) -> dict:
    """An image asset, its image named apart from the other assets' (`names`) in `images_folder`.

    Downloaded, the image is moved to that name; left at its URL, it is named after its external
    id. An image renamed, or left at its URL, gives its name as the asset's external id, which its
    label files name and are named after.
    """
    external_id = asset["externalId"]
    content = Path(str(asset["content"]))
    if not content.is_file():
        name = Path(names.take(str(images_folder / safe_path(external_id)), external_id))
        return {**asset, "externalId": name.relative_to(images_folder).as_posix()}
    plain = images_folder / downloaded_name(content, external_id)
    content = moved(content, Path(names.take(str(plain), external_id)))
    # Windows paths compare case aside: a folder respelt is a rename too
    if str(content) == str(plain):
        return {**asset, "content": str(content)}
    return {
        **asset,
        "content": str(content),
        "externalId": content.relative_to(images_folder).as_posix(),
    }


class ArchiveNames(ExportNames):
    """An `ExportNames` that spells each folder as the first path taken in it spells it.

    macOS and Windows write `a/photo_2.jpg` into a folder `A/` already there: spelt once, a folder
    holds the same files whatever the system, and labels.json and the XMLs name them as archived. A
    file named like a folder held or taken is numbered.
    """

    def __init__(self) -> None:
        super().__init__()
        # Each folder of the paths held or taken, by its key, as first spelt
        self._folders: dict[str, str] = {}

    def hold_folders(self, paths: Iterable[str]) -> None:
        """Takes the folders of `paths` ahead of any file, which is then named apart from them."""
        for path in paths:
            self._folder(os.path.dirname(path))

    def holds_folder(self, path: str) -> bool:
        """Whether `path` is a folder of a path held or taken."""
        return _key(path) in self._folders

    def take(
        self, path: str, external_id: str, exists: Optional[Callable[[str], bool]] = None
    ) -> str:
        """`ExportNames.take`, `path` in the folders as first spelt."""
        folder, name = os.path.split(path)
        return super().take(
            os.path.join(self._folder(folder), name),
            external_id,
            lambda taken: _key(taken) in self._folders or (exists is not None and exists(taken)),
        )

    def _folder(self, folder: str) -> str:
        parent, name = os.path.split(folder)
        if not name:
            return folder
        spelt = os.path.join(self._folder(parent), name)
        return self._folders.setdefault(_key(spelt), spelt)


def _key(path: str) -> str:
    """`path` as macOS and Windows tell files apart: case aside, in one Unicode form."""
    return unicodedata.normalize("NFC", os.path.normpath(path)).casefold()


def keep_only_images(images_folder: Path, images: set[Path]) -> None:
    """Remove the downloaded media no label file describes: a frame without a shape, a native
    video once cut, the image of an asset without a label.
    """
    kept = {image.resolve() for image in images}
    for file in list(images_folder.rglob("*")):
        if file.is_file() and file.resolve() not in kept and file.name != REMOTE_ASSETS_FILE:
            file.unlink()


def reverse_rotation_vertices(normalized_vertices, rotation_angle) -> list[dict]:
    """Allows to retrieve vertices without rotation."""
    vertices_before_rotate = []
    for vertice in normalized_vertices:
        new_x = vertice["x"]
        new_y = vertice["y"]
        if rotation_angle == 90:
            new_x = vertice["y"]
            new_y = 1 - vertice["x"]
        elif rotation_angle == 180:
            new_x = 1 - vertice["x"]
            new_y = 1 - vertice["y"]
        elif rotation_angle == 270:
            new_x = 1 - vertice["y"]
            new_y = vertice["x"]
        vertices_before_rotate.append({"x": new_x, "y": new_y})
    return vertices_before_rotate


class AbstractExporter(ABC):  # pylint: disable=too-many-instance-attributes
    """Abstract class defining the interface for all exporters."""

    # The project's current ontology version, once an export has read it: None without ontology
    # versioning, and the export then writes no ontology version
    current_ontology_version: Optional[int] = None
    # Whether the format names each image asset's files apart from the other assets' (`names`):
    # their media are then downloaded apart, each asset's in a folder of its own
    names_files_apart = False

    # pylint: disable=too-many-arguments
    def __init__(
        self,
        export_params: ExportParams,
        kili: "Kili",
        logger: logging.Logger,
        disable_tqdm: Optional[bool],
        content_repository: AbstractContentRepository,
    ) -> None:
        """Initialize the exporter."""
        self.project_id: ProjectId = export_params.project_id
        self.assets_ids: Optional[list[AssetId]] = export_params.assets_ids
        self.export_type: ExportType = export_params.export_type
        self.label_format: LabelFormat = export_params.label_format
        self.single_file: bool = export_params.single_file
        self.split_option: SplitOption = export_params.split_option
        self.bbox_as: YoloBoundingBoxes = export_params.bbox_as
        self.disable_tqdm: Optional[bool] = disable_tqdm
        self.kili = kili
        self.logger: logging.Logger = logger
        self.content_repository: AbstractContentRepository = content_repository
        self.output_file = export_params.output_file
        self.with_assets: bool = export_params.with_assets
        self.export_root_folder: Path = Path()
        self.annotation_modifier = export_params.annotation_modifier
        self.asset_filter_kwargs = export_params.asset_filter_kwargs
        self.normalized_coordinates = export_params.normalized_coordinates
        self.label_type_in = export_params.label_type_in or ["DEFAULT", "REVIEW"]
        self.include_sent_back_labels = export_params.include_sent_back_labels
        self.ontology_version: OntologyVersionFilter = export_params.ontology_version
        self.ontology_versions = OntologyVersions()
        # The names of the files the export gave, taken in the assets' order once downloaded
        self.names = ArchiveNames()

        self.project = kili.kili_api_gateway.get_project(
            self.project_id,
            ["jsonInterface", "inputType", "title", "description", "id", "geospatialSettings"],
        )

    @abstractmethod
    def _check_arguments_compatibility(self) -> None:
        """Checks if the export label format is compatible with the export options."""

    @abstractmethod
    def _check_project_compatibility(self) -> None:
        """Checks if the export label format is compatible with the project."""

    @abstractmethod
    def _is_job_compatible(self, job: Job) -> bool:
        """Check if the export label format is compatible with the job."""

    @property
    def compatible_jobs(self) -> tuple[str, ...]:
        """Get all job names compatible with the export format."""
        return tuple(
            job_name
            for job_name, job in self.project["jsonInterface"]["jobs"].items()
            if self._is_job_compatible(job)
        )

    @abstractmethod
    def process_and_save(self, assets: list[dict], output_filename: Path) -> None:
        """Converts the asset and save them into an archive file."""

    def process(self, assets: list[dict]) -> list[dict[str, Union[list[str], str]]]:
        """Converts the asset."""
        raise ValueError("Output file is required for this export format.")

    def _fetch_current_ontology_version(self) -> Optional[int]:
        # The project's current ontology version, with which the export writes its ontology
        # versions. None when ontology versioning is off for the project, or on a Kili
        # version that does not export them: the export is then written without them.
        gateway = self.kili.kili_api_gateway
        try:
            number = gateway.get_project(self.project_id, ["ontologyVersionNumber"]).get(
                "ontologyVersionNumber"
            )
            if not isinstance(number, int):
                return None
            # A Kili version may know the project's version without exporting the versions: this
            # query came with the label field the export fetches
            gateway.list_ontology_version_snapshots(self.project_id, [])
        except GraphQLError as error:
            if _UNKNOWN_FIELD in str(error):
                return None
            raise
        return number

    def _count_ontology_versions(
        self, assets: list[dict], job_ids: Optional[Sequence[str]] = None
    ) -> list[dict]:
        # Counts the versions of the labels the export is about to write, and names each label's
        # as the Kili format writes it. `job_ids` are those of a format of label files, YOLO or
        # Pascal VOC: a video's label holding no shape of them writes no file, and is not counted.
        if self.current_ontology_version is not None:
            for asset in assets:
                self.ontology_versions.add(
                    asset if job_ids is None else self._labels_with_a_file(asset, job_ids)
                )
                write_ontology_versions(asset)
        return assets

    def _labels_with_a_file(self, asset: dict, job_ids: Sequence[str]) -> dict:
        return {
            "labels": [
                copy["latestLabel"]
                for copy in one_asset_per_label(asset)
                if asset_label_files(copy, self.project["inputType"], job_ids)
            ]
        }

    def _write_ontology_versions_files(self, path_folder: Path) -> None:
        # The ontology of each version the exported labels were made with, and their manifest.
        if self.current_ontology_version is None:
            return
        numbers = self.ontology_versions.numbers
        snapshots = (
            {
                snapshot["number"]: snapshot["jsonInterface"]
                for snapshot in self.kili.kili_api_gateway.list_ontology_version_snapshots(
                    self.project_id, numbers
                )
            }
            if numbers
            else {}
        )
        contents = ontology_files(
            self.ontology_versions, snapshots, self.current_ontology_version, self.ontology_version
        )
        for name, content in contents.items():
            file = path_folder / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content, encoding="utf8", newline="")

    def make_archive(self, root_folder: Path, output_filename: Path) -> Path:
        """Make the export archive."""
        path_folder = root_folder / self.project_id
        self._write_ontology_versions_files(path_folder)
        path_archive = shutil.make_archive(str(path_folder), "zip", path_folder)
        output_filename.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(path_archive, output_filename)
        return output_filename

    def create_readme_kili_file(self, root_folder: Path, notes: Sequence[str] = ()) -> None:
        """Create a README.kili.txt file to give information about exported labels."""
        readme_file_name = root_folder / self.project_id / README_FILE
        readme_file_name.parent.mkdir(parents=True, exist_ok=True)
        readme_file_name.write_text(
            readme(self.project, self.label_format, self.export_type, notes=notes),  # type: ignore
            encoding="utf8",
            newline="",
        )

    @staticmethod
    def write_video_metadata_file(video_metadata: dict, base_folder: Path) -> None:
        """Write video metadata file."""
        (base_folder / VIDEO_METADATA_FILE).write_text(
            layout_video_metadata(video_metadata), encoding="utf-8", newline=""
        )

    @staticmethod
    def write_remote_content_file(remote_content: list[list[str]], images_folder: Path) -> None:
        """Write remote content file."""
        # newline="" to disable universal newlines translation (bug fix for windows)
        with (images_folder / REMOTE_ASSETS_FILE).open("w", newline="", encoding="utf8") as file:
            writer = csv.writer(file)
            writer.writerow(REMOTE_ASSETS_HEADER)
            writer.writerows(remote_content)

    def export_project(
        self,
    ) -> Optional[list[dict[str, Union[list[str], str]]]]:
        """Export a project to a json.

        Return the name of the exported archive file.
        """
        self._check_arguments_compatibility()
        self._check_project_compatibility()
        self._check_and_ensure_asset_access()
        self.current_ontology_version = self._fetch_current_ontology_version()
        if self.ontology_version == "current" and self.current_ontology_version is None:
            raise NotCompatibleOptions(
                'ontology_version="current" needs ontology versioning, which is not activated for'
                " your organization: export without it."
            )

        self.logger.info("Fetching assets...")

        with TemporaryDirectory() as export_root_folder:
            self.export_root_folder = export_root_folder
            # Geospatial export metadata is only available on GEOSPATIAL projects. Fetch it so
            # that it can be carried in the Kili/raw asset dump and injected into the GeoJson
            # features (see the GeoJson exporter).
            additional_fields = (
                ["geospatialExportMetadata"]
                if self.project.get("inputType") == "GEOSPATIAL"
                else []
            )
            if self.current_ontology_version is not None:
                labels = _LABELS_FIELDS.get(self.export_type, "labels")
                additional_fields.append(f"{labels}.{RECORDED_ONTOLOGY_VERSION_FIELD}")
            assets = fetch_assets(
                self.kili,
                project_id=self.project_id,
                asset_ids=self.assets_ids,
                export_type=self.export_type,
                label_type_in=self.label_type_in,
                disable_tqdm=self.disable_tqdm,
                download_media=self.with_assets,
                local_media_dir=str(self.images_folder),
                asset_filter_kwargs=self.asset_filter_kwargs,
                additional_fields=additional_fields,
                ontology_version=(
                    self.current_ontology_version if self.ontology_version == "current" else None
                ),
                images_by_asset_dir=(
                    self.export_root_folder / "downloads" if self.names_files_apart else None
                ),
            )

            self._check_geotiff_export_compatibility(assets)

            if self.output_file is None:
                return self.process(assets)

            return self.process_and_save(assets, self.output_file)

    def _check_and_ensure_asset_access(self) -> None:
        """Check asset access.

        If there is a data connection, and that the format requires a data access, or that
        with assets is passed, then output an error.

        If not, if the format requires a data access, ensure that the assets are requested.
        """
        if self._has_data_connection() and self.with_assets:
            raise NotCompatibleOptions(
                "Export with download of assets is not allowed on projects with data connections."
                " Please disable the download of assets by setting `with_assets=False`."
            )

    def _has_data_connection(self) -> bool:
        project = self.kili.kili_api_gateway.get_project(self.project_id, ["dataConnections.id"])
        return bool(project["dataConnections"])

    def _check_geotiff_export_compatibility(self, assets: list[dict]) -> None:
        # pylint: disable=line-too-long
        """Check if one of the assets is a geotiff asset, and if the export params are compatible.

        If one of the assets is a geotiff asset, then:

        - we can only allow the export for Kili or geojson formats, since geotiff normalizedVertices are lat/lon coordinates
        - we cannot allow normalized_coordinates != None, for the same reason
        """
        if (
            self.label_format not in ("raw", "kili", "geojson")
            or self.normalized_coordinates is not None
        ):
            has_geotiff_asset = any(
                is_geotiff_asset_with_lat_lon_coords(asset, self.kili.http_client)
                for asset in assets
            )

            if self.label_format not in ("raw", "kili", "geojson") and has_geotiff_asset:
                raise NotCompatibleOptions(
                    "Cannot export geotiff assets with geospatial coordinates in"
                    f" {self.label_format} format. Please use 'kili', 'raw' or 'geojson' formats"
                    " instead."
                )

            if self.normalized_coordinates is not None and has_geotiff_asset:
                raise NotCompatibleOptions(
                    "Cannot export geotiff assets with geospatial latitude and longitude"
                    f" coordinates with normalized_coordinates={self.normalized_coordinates}."
                    " Please use `normalized_coordinates=None` instead."
                )

    @property
    def base_folder(self) -> Path:
        """Export base folder."""
        return self.export_root_folder / self.project_id

    @property
    def images_folder(self) -> Path:
        """Export images folder."""
        return self.base_folder / "images"

    @staticmethod
    def _filter_out_autosave_labels(assets: list[dict]) -> list[dict]:
        """Removes AUTOSAVE labels from exports."""
        clean_assets = []
        for asset in assets:
            labels = asset.get("labels", [])
            clean_labels = list(filter(lambda label: label["labelType"] != "AUTOSAVE", labels))
            if clean_labels:
                asset["labels"] = clean_labels
            clean_assets.append(asset)
        return clean_assets

    @staticmethod
    def _format_json_response(label: dict) -> dict:
        """Format the label JSON response in the requested format."""
        formatted_json_response = label["jsonResponse"]
        json_response = {}
        for key, value in formatted_json_response.items():
            if key.isdigit():
                json_response[int(key)] = value
                continue
            json_response[key] = value
        label["jsonResponse"] = json_response
        return label

    def preprocess_assets(self, assets: list[dict]) -> list[dict]:
        """Format labels in the requested format, and filter out autosave labels."""
        include_sent_back_labels = self.include_sent_back_labels
        assets_in_format = []
        for asset in assets:
            if "labels" in asset:
                labels_of_asset = []
                for label in asset["labels"]:
                    clean_label = AbstractExporter._format_json_response(label)
                    labels_of_asset.append(clean_label)
                    if not include_sent_back_labels:
                        labels_of_asset = list(
                            filter(
                                lambda label: label["isSentBackToQueue"] is False, labels_of_asset
                            )
                        )
                if len(labels_of_asset) > 0:
                    asset["labels"] = labels_of_asset
                    assets_in_format.append(asset)
            if "latestLabel" in asset:
                label = asset["latestLabel"]
                if label is not None:
                    clean_label = AbstractExporter._format_json_response(label)
                    asset["latestLabel"] = clean_label
                if include_sent_back_labels or asset["latestLabel"]["isSentBackToQueue"] is False:
                    assets_in_format.append(asset)
            if "latestLabels" in asset:
                latest_labels = asset.get("latestLabels", [])
                if latest_labels:
                    clean_labels = [
                        AbstractExporter._format_json_response(label)
                        for label in latest_labels
                        if label is not None
                    ]
                    asset["latestLabels"] = clean_labels
                    if include_sent_back_labels:
                        assets_in_format.append(asset)
                    elif any(
                        label and label.get("isSentBackToQueue") is False for label in clean_labels
                    ):
                        # Filter out sent back labels if needed
                        asset["latestLabels"] = [
                            label
                            for label in clean_labels
                            if label and label.get("isSentBackToQueue") is False
                        ]
                        assets_in_format.append(asset)

        self._hold_folders(assets_in_format)
        return AbstractExporter._filter_out_autosave_labels(assets_in_format)

    def _hold_folders(self, assets: list[dict]) -> None:
        # The folders of the images the export writes, held before any image is named: none takes
        # a folder's name
        if self.names_files_apart and self.project["inputType"] == "IMAGE":
            self.names.hold_folders(
                str(self.images_folder / safe_path(asset["externalId"]))
                for asset in assets
                if Path(str(asset["content"])).is_file()
            )
