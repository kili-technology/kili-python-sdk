"""What every format of an export shares.

The assets it fetches, the names it gives the files, the files beside the labels, and the
archive.
"""

import csv
import os
import shutil
import unicodedata
import warnings
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any, ClassVar, Optional

from kili_formats.exceptions import NotCompatibleOptions
from kili_formats.layout import (
    README_FILE,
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
    video_metadata,
    write_ontology_versions,
)

from kili.adapters.http_client import HttpClient
from kili.domain_api.common.export_fetch import (
    LABELS,
    LATEST_LABEL,
    LATEST_LABELS,
    ProjectToExport,
    fetch_assets,
    read_current_ontology_version,
    read_ontology_versions,
)
from kili.domain_api.common.export_media import (
    ExportMediaDownloader,
    is_geotiff_with_geographic_coordinates,
)
from kili.domain_api.common.export_options import ExportOptions
from kili.domain_api.graphql.api import GraphQLApi
from kili.utils.tempfile import TemporaryDirectory

# above this number of assets, an export that downloads their media says it will be long
MANY_ASSETS = 1000

# from the reading of the assets, the line that called the method of the namespace
_CALLER_STACK_LEVEL = 7

# the formats that write the labels of a GeoTIFF as they are, in latitudes and longitudes
_GEOGRAPHIC_FORMATS = ("kili", "geojson")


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


def image_named_apart(
    asset: dict[str, Any], images_folder: Path, names: ExportNames
) -> dict[str, Any]:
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


def _key(path: str) -> str:
    """`path` as macOS and Windows tell files apart: case aside, in one Unicode form."""
    return unicodedata.normalize("NFC", os.path.normpath(path)).casefold()


class ArchiveNames(ExportNames):
    """An `ExportNames` that spells each folder as the first path taken in it spells it.

    macOS and Windows write `a/photo_2.jpg` into a folder `A/` already there: spelt once, a folder
    holds the same files whatever the system, and labels.json and the XMLs name them as archived. A
    file named like a folder held or taken is numbered.
    """

    def __init__(self) -> None:
        """Start with no name taken."""
        super().__init__()
        # each folder of the paths held or taken, by its key, as first spelt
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


def keep_only_images(images_folder: Path, images: set[Path]) -> None:
    """Remove the downloaded media no label file describes.

    A frame without a shape, a native video once cut, the image of an asset without a label.
    """
    kept = {image.resolve() for image in images}
    for file in list(images_folder.rglob("*")):
        if file.is_file() and file.resolve() not in kept and file.name != REMOTE_ASSETS_FILE:
            file.unlink()


def _with_keys_of_frames(label: dict[str, Any]) -> dict[str, Any]:
    """The label, the keys of its jsonResponse that number the frames of a video as numbers."""
    label["jsonResponse"] = {
        int(key) if key.isdigit() else key: value for key, value in label["jsonResponse"].items()
    }
    return label


class Exporter(ABC):  # pylint: disable=too-many-instance-attributes
    """An export of the labels of a project in a format: what it checks, fetches and writes."""

    # whether the format names the files of each image asset apart from the other assets': their
    # images are then downloaded apart, each in a folder of its own
    names_files_apart: ClassVar[bool] = False
    # the folder of the archive the media are in
    media_folder: ClassVar[str] = "images"

    # one argument per option of an export
    # pylint: disable-next=too-many-arguments
    def __init__(
        self,
        api: GraphQLApi,
        http_client: HttpClient,
        api_endpoint: str,
        options: ExportOptions,
        project: ProjectToExport,
        disable_tqdm: Optional[bool],
    ) -> None:
        """Prepare the export.

        Args:
            api: the access to the Kili API.
            http_client: downloads the files.
            api_endpoint: the URL of the Kili API.
            options: the export to make.
            project: the project to export.
            disable_tqdm: whether to hide the progress bars.
        """
        self.api = api
        self.http_client = http_client
        self.api_endpoint = api_endpoint
        self.options = options
        self.project = project
        self.disable_tqdm = disable_tqdm
        self.root_folder = Path()
        # the current version of the ontology of the project, once read: None when the ontology
        # is not versioned, and the export then writes no ontology version
        self.current_ontology_version: Optional[int] = None
        self.ontology_versions = OntologyVersions()
        # the names of the files the export gave, taken in the order of the assets
        self.names = ArchiveNames()

    @abstractmethod
    def check_project(self) -> None:
        """Check that the format can export the project.

        Raises:
            NotCompatibleInputType: the format does not export the assets of the project.
            NoCompatibleJobError: the format exports none of the jobs of the project.
        """

    @abstractmethod
    def write(self, assets: list[dict[str, Any]]) -> Sequence[str]:
        """Write the files of the assets in the folder of the export.

        Returns:
            The notes of the README.
        """

    @property
    def base_folder(self) -> Path:
        """The folder whose content is the archive."""
        return self.root_folder / self.project.id

    @property
    def images_folder(self) -> Path:
        """The folder of the media."""
        return self.base_folder / self.media_folder

    def export(self) -> Path:
        """Make the export, and give the path of the archive written.

        Raises:
            NotCompatibleInputType: the format does not export the assets of the project.
            NoCompatibleJobError: the format exports none of the jobs of the project.
            NotCompatibleOptions: the options do not go with the project or its assets.
        """
        options = self.options
        self.check_project()
        if self.project.has_data_connection and options.with_assets:
            raise NotCompatibleOptions(
                "Export with download of assets is not allowed on projects with data connections."
                " Please disable the download of assets by setting `with_assets=False`."
            )
        self.current_ontology_version = read_current_ontology_version(self.api, self.project.id)
        if options.ontology_version == "current" and self.current_ontology_version is None:
            raise NotCompatibleOptions(
                'ontology_version="current" needs ontology versioning, which is not activated for'
                " your organization: export without it."
            )
        with TemporaryDirectory() as root_folder:
            self.root_folder = root_folder
            assets = self._fetch_assets()
            self._check_geotiffs(assets)
            notes = self.write(assets)
            self._write_readme(notes)
            return self._write_archive()

    def _fetch_assets(self) -> list[dict[str, Any]]:
        options = self.options
        total = None
        if options.with_assets or not self.disable_tqdm:
            total = self.api.operations.count_assets(options.where).count_assets
        if options.with_assets and total is not None and total > MANY_ASSETS:
            warnings.warn(
                f"Downloading many assets ({total}). This might take a while. Consider"
                " disabling assets download in the options.",
                stacklevel=_CALLER_STACK_LEVEL,
            )
        assets = fetch_assets(
            self.api,
            self.http_client,
            self.project,
            options.where,
            options.export_type,
            options.label_types,
            with_ontology_version=self.current_ontology_version is not None,
            only_ontology_version=(
                self.current_ontology_version if options.ontology_version == "current" else None
            ),
            total=total,
            disable_tqdm=self.disable_tqdm,
        )
        if options.with_assets:
            assets = ExportMediaDownloader(
                self.http_client,
                self.project.input_type,
                self.images_folder,
                self.root_folder / "downloads" if self.names_files_apart else None,
            ).download(assets)
        with warnings.catch_warnings():
            if options.export_type == "latest":
                # the field this export type reads is deprecated, which its own warning says
                warnings.filterwarnings(
                    "ignore", category=UserWarning, message=r"\[Kili SDK\] Deprecated GraphQL field"
                )
            return list(assets)

    def _check_geotiffs(self, assets: list[dict[str, Any]]) -> None:
        """Refuse what would move the labels of a GeoTIFF, which are latitudes and longitudes."""
        options = self.options
        geographic_format = options.label_format in _GEOGRAPHIC_FORMATS
        if geographic_format and options.normalized_coordinates is None:
            return
        if not any(
            is_geotiff_with_geographic_coordinates(asset, self.http_client) for asset in assets
        ):
            return
        if not geographic_format:
            raise NotCompatibleOptions(
                "Cannot export geotiff assets with geospatial coordinates in"
                f" {options.label_format} format. Please use 'kili', 'raw' or 'geojson' formats"
                " instead."
            )
        raise NotCompatibleOptions(
            "Cannot export geotiff assets with geospatial latitude and longitude"
            f" coordinates with normalized_coordinates={options.normalized_coordinates}."
            " Please use `normalized_coordinates=None` instead."
        )

    def preprocess_assets(self, assets: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """The assets with the labels to write.

        The labels sent back to the queue are left out unless asked for, the autosaved ones when
        the asset has others.
        """
        with_sent_back = self.options.include_sent_back_labels
        kept = []
        for asset in assets:
            if LATEST_LABEL in asset:
                label = _with_keys_of_frames(asset[LATEST_LABEL])
                if with_sent_back or label["isSentBackToQueue"] is False:
                    kept.append(asset)
                continue
            field = LABELS if LABELS in asset else LATEST_LABELS
            labels = [
                _with_keys_of_frames(label)
                for label in asset[field]
                if with_sent_back or label["isSentBackToQueue"] is False
            ]
            if labels:
                asset[field] = labels
                kept.append(asset)
        if self.names_files_apart and self.project.input_type == "IMAGE":
            # the folders of the images the export writes, held before any image is named: none
            # takes the name of a folder
            self.names.hold_folders(
                str(self.images_folder / safe_path(asset["externalId"]))
                for asset in kept
                if Path(str(asset["content"])).is_file()
            )
        for asset in kept:
            saved = [label for label in asset.get(LABELS, []) if label["labelType"] != "AUTOSAVE"]
            if saved:
                asset[LABELS] = saved
        return kept

    def count_ontology_versions(
        self, assets: list[dict[str, Any]], job_ids: Optional[Sequence[str]] = None
    ) -> list[dict[str, Any]]:
        """Count the ontology versions of the labels the export is about to write.

        The version of each label is named as the Kili format writes it.

        Args:
            assets: the assets to write.
            job_ids: the jobs of a format that writes a file per label, YOLO or Pascal VOC: the
                label of a video that holds no shape of them writes no file, and is not counted.
        """
        if self.current_ontology_version is not None:
            for asset in assets:
                self.ontology_versions.add(
                    asset if job_ids is None else self._labels_with_a_file(asset, job_ids)
                )
                write_ontology_versions(asset)
        return assets

    def _labels_with_a_file(self, asset: dict[str, Any], job_ids: Sequence[str]) -> dict[str, Any]:
        return {
            LABELS: [
                copy[LATEST_LABEL]
                for copy in one_asset_per_label(asset)
                if asset_label_files(copy, self.project.input_type, job_ids)
            ]
        }

    def write_video_metadata_file(
        self, frames_by_asset: dict[str, list[str]], folder: Path
    ) -> None:
        """Write the file that lists the frames of each video."""
        (folder / VIDEO_METADATA_FILE).write_text(
            video_metadata(frames_by_asset), encoding="utf-8", newline=""
        )

    def write_remote_content_file(self, rows: Iterable[Sequence[str]]) -> None:
        """Write the file that lists the images left at their URL."""
        self.images_folder.mkdir(parents=True, exist_ok=True)
        # newline="": the csv module writes the ends of line itself
        with (self.images_folder / REMOTE_ASSETS_FILE).open(
            "w", newline="", encoding="utf8"
        ) as file:
            writer = csv.writer(file)
            writer.writerow(REMOTE_ASSETS_HEADER)
            writer.writerows(rows)

    def _write_readme(self, notes: Sequence[str]) -> None:
        file = self.base_folder / README_FILE
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(
            readme(
                self.project.row, self.options.label_format, self.options.export_type, notes=notes
            ),
            encoding="utf8",
            newline="",
        )

    def _write_ontology_versions(self) -> None:
        """Write the ontology of each version of the exported labels, and their manifest."""
        if self.current_ontology_version is None:
            return
        numbers = self.ontology_versions.numbers
        snapshots = read_ontology_versions(self.api, self.project.id, numbers) if numbers else {}
        contents = ontology_files(
            self.ontology_versions,
            snapshots,
            self.current_ontology_version,
            self.options.ontology_version,
        )
        for name, content in contents.items():
            file = self.base_folder / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content, encoding="utf8", newline="")

    def _write_archive(self) -> Path:
        self._write_ontology_versions()
        archive = shutil.make_archive(str(self.base_folder), "zip", self.base_folder)
        output_file = self.options.output_file
        output_file.parent.mkdir(parents=True, exist_ok=True)
        # the file written: inside `output_file` when it is a folder that exists
        return Path(shutil.copy(archive, output_file))
