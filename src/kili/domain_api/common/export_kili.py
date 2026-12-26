"""The export in the Kili format: each asset with its labels, as the API gives them."""

import json
import logging
from collections.abc import Sequence
from pathlib import Path, PurePosixPath
from typing import Any, ClassVar, Optional, cast

from kili_formats import clean_json_response, convert_to_pixel_coords
from kili_formats.exceptions import MissingAssetSizeError
from kili_formats.layout import left_out_note, safe_path, size_not_stored
from kili_formats.media.video import cut_video
from kili_formats.types import ProjectDict

from kili.domain_api.common.export_base import Exporter
from kili.domain_api.common.export_fetch import (
    LABELS,
    LATEST_LABEL,
    LATEST_LABELS,
    read_annotation_file_url,
)
from kili.domain_api.common.export_media import download_annotation_file

logger = logging.getLogger(__name__)

# why an asset whose labels could not be converted is left out, and what the user can do, worded
# as the export of the Kili app words it
NOT_CONVERTED = (
    "as Kili could not convert their labels to this format",
    "Contact Kili support with the name of this project and these assets.",
)

# the input types whose labels are written in pixels beside their normalized coordinates
_INPUT_TYPES_IN_PIXELS = ("IMAGE", "PDF", "VIDEO")


def _first_layer_size(asset: dict[str, Any]) -> Optional[tuple[int, int]]:
    """The width and the height of the layer the labels of the asset are normalized against.

    The first layer, never a later one: an asset may hold a reference image of another size.
    """
    layers: list[dict[str, Any]] = asset.get("geospatialExportMetadata") or []
    if not layers:
        return None
    width, height = layers[0].get("width"), layers[0].get("height")
    if not width or not height:
        return None
    return int(width), int(height)


def _in_pixels(vertex: dict[str, Any], width: int, height: int) -> dict[str, Any]:
    return {**vertex, "x": vertex["x"] * width, "y": vertex["y"] * height}


def _ring_in_pixels(ring: dict[str, Any], width: int, height: int) -> dict[str, Any]:
    return {
        **ring,
        "vertices": [_in_pixels(vertex, width, height) for vertex in ring["normalizedVertices"]],
    }


def _add_pixels(annotation: dict[str, Any], width: int, height: int) -> None:
    """Add to an annotation, in place, its coordinates in pixels beside the normalized ones."""
    bounding_poly = annotation.get("boundingPoly")
    if bounding_poly is not None:
        # a semantic annotation holds every part of an object: a list of groups of rings, where
        # a box or a polygon holds a list of rings
        annotation["boundingPoly"] = [
            [_ring_in_pixels(ring, width, height) for ring in group]
            if isinstance(group, list)
            else _ring_in_pixels(group, width, height)
            for group in bounding_poly
        ]
    point = annotation.get("point")
    if point is not None:
        annotation["pointPixels"] = _in_pixels(point, width, height)
    polyline = annotation.get("polyline")
    if polyline is not None:
        annotation["polylinePixels"] = [_in_pixels(vertex, width, height) for vertex in polyline]


def _labels(asset: dict[str, Any]) -> list[dict[str, Any]]:
    """Every label of an asset, whichever field holds them."""
    labels = [asset[LATEST_LABEL]] if asset.get(LATEST_LABEL) else []
    labels.extend(asset.get(LABELS) or [])
    labels.extend(label for label in asset.get(LATEST_LABELS) or [] if label)
    return labels


def add_pixel_grid_coordinates(asset: dict[str, Any]) -> dict[str, Any]:
    """Add the coordinates in pixels of the labels of an asset labeled in a pixel grid.

    The asset of a geospatial project labeled in the pixel grid of its image: the coordinates
    in that grid are added beside the normalized ones.
    """
    size = _first_layer_size(asset)
    if size is None:
        logger.warning(
            "Asset %s has no recorded image dimensions: its labels carry no pixel coordinates",
            asset.get("externalId") or asset.get("id"),
        )
        return asset
    for label in _labels(asset):
        for job_response in (label.get("jsonResponse") or {}).values():
            if isinstance(job_response, dict):
                for annotation in job_response.get("annotations", []):
                    _add_pixels(annotation, *size)
    return asset


def file_answers(asset: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Every answer of the labels of an asset to a file job, with the name of the job."""
    answers = []
    for label in _labels(asset):
        json_response = label.get("jsonResponse") or {}
        # a file has no frame: on a video, the answer to a file job is under `assetLevel`
        asset_level = json_response.get("assetLevel")
        jobs = asset_level if isinstance(asset_level, dict) else json_response
        answers.extend(
            (job_name, answer)
            for job_name, answer in jobs.items()
            if isinstance(answer, dict) and "fileId" in answer
        )
    return answers


class KiliExporter(Exporter):
    """The export in the Kili format.

    The archive holds a JSON file per asset, `labels/<external id>.json`, or `data.json` for
    all of them, the files the labels answer file jobs with in `labels/<external id>/`, and
    the media in `assets/`.
    """

    media_folder: ClassVar[str] = "assets"

    def check_project(self) -> None:
        """Every project can be exported in the Kili format."""

    def write(self, assets: list[dict[str, Any]]) -> Sequence[str]:
        """Write the JSON files of the assets, and the files their labels point to."""
        assets = self.preprocess_assets(assets)
        notes: list[str] = []
        normalized_only = self.options.normalized_coordinates is True
        if self.project.labels_in_pixels:
            for asset in assets:
                if not normalized_only:
                    add_pixel_grid_coordinates(asset)
                clean_json_response(asset)
        elif self.project.input_type in _INPUT_TYPES_IN_PIXELS:
            assets, notes = self._convert_coordinates(assets, normalized_only)
        # once the assets the conversion leaves out are gone: the labels written are counted
        assets = self.count_ontology_versions(assets)

        if self.options.with_assets:
            if self.project.input_type == "VIDEO":
                self._cut_videos(assets)
            self._name_media_as_archived(assets)
        # before the JSON is written: each answer holds the path of the file beside it
        labels_folder = self.base_folder / "labels"
        self._download_annotation_files(assets, labels_folder)

        if self.options.single_file:
            self.base_folder.mkdir(parents=True, exist_ok=True)
            (self.base_folder / "data.json").write_bytes(
                json.dumps(assets, sort_keys=True, indent=4).encode("utf-8")
            )
        else:
            labels_folder.mkdir(parents=True, exist_ok=True)
            for asset in assets:
                # an external id is chosen by whoever added the asset: its file stays in the folder
                external_id = safe_path(asset["externalId"]).replace(" ", "_")
                file = labels_folder / f"{external_id}.json"
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(json.dumps(asset, sort_keys=True, indent=4).encode("utf-8"))
        return notes

    def _convert_coordinates(
        self, assets: list[dict[str, Any]], normalized_only: bool
    ) -> tuple[list[dict[str, Any]], list[str]]:
        """The assets, their labels in pixels beside the normalized coordinates.

        Or in the normalized coordinates alone, which need no asset size.

        An asset whose conversion fails is left out, with a warning: in pixels, one that does
        not hold the size its labels need (the pages of a PDF, the resolution of an image or of
        a video). The notes returned with the assets, for the README, list it and say what to
        do.
        """
        # the conversion reads the input type and the ontology of the project
        project = cast(ProjectDict, self.project.row)
        converted = []
        left_out: dict[tuple[str, str], list[str]] = {}
        left_out_media: set[Path] = set()
        for asset in assets:
            try:
                convert_to_pixel_coords(asset, project, normalized_coordinates=normalized_only)
            except Exception as error:  # pylint: disable=broad-exception-caught
                logger.warning("Asset %s left out of the export: %s", asset["externalId"], error)
                reason = (
                    size_not_stored(error)
                    if isinstance(error, MissingAssetSizeError)
                    else NOT_CONVERTED
                )
                left_out.setdefault(reason, []).append(asset["externalId"])
                left_out_media |= self._downloaded_media(asset)
                continue
            clean_json_response(asset)
            converted.append(asset)
        # assets that share an external id share their downloaded media: an exported one keeps it
        for path in left_out_media.difference(*map(self._downloaded_media, converted)):
            path.unlink()
        notes = [
            note
            for (reason, advice), external_ids in left_out.items()
            for note in left_out_note(external_ids, reason, advice)
        ]
        return converted, notes

    def _downloaded_media(self, asset: dict[str, Any]) -> set[Path]:
        """The media the export downloaded for an asset, in its folder."""
        if not self.options.with_assets:
            return set()
        media_folder = self.images_folder.resolve()
        json_content = asset.get("jsonContent")
        return {
            Path(path).resolve()
            for path in [
                asset.get("content"),
                *(json_content if isinstance(json_content, list) else []),
            ]
            if isinstance(path, str)
            and Path(path).is_file()
            and Path(path).resolve().is_relative_to(media_folder)
        }

    def _cut_videos(self, assets: list[dict[str, Any]]) -> None:
        """Cut into frames the downloaded videos that were not imported as frames."""
        for asset in assets:
            if asset["jsonContent"] == "" and Path(asset["content"]).is_file():
                label = asset.get(LATEST_LABEL) or next(
                    (label for label in asset.get(LATEST_LABELS, []) if label), None
                )
                frame_count = len((label or {}).get("jsonResponse", {}))
                if frame_count == 0:
                    continue
                try:
                    asset["jsonContent"] = cut_video(
                        video_path=asset["content"],
                        asset=asset,
                        leading_zeros=len(str(frame_count)),
                        output_dir=self.images_folder,
                    )
                except ImportError as error:
                    raise ImportError(
                        "Install with `pip install kili[video]` to use this feature."
                    ) from error

    def _name_media_as_archived(self, assets: list[dict[str, Any]]) -> None:
        """Make each asset give the path of its media in the archive."""
        for asset in assets:
            if Path(asset["content"]).is_file():
                asset["content"] = self._archived(asset["content"])
            json_content = asset["jsonContent"]
            if isinstance(json_content, list) and not any(
                isinstance(path, dict) for path in json_content
            ):
                asset["jsonContent"] = [
                    self._archived(path) for path in json_content if Path(path).is_file()
                ]
            elif isinstance(json_content, str) and self._is_downloaded(json_content):
                # the file of a rich text
                asset["jsonContent"] = self._archived(json_content)

    def _archived(self, path: str) -> str:
        """The path of a downloaded media from the root of the archive, its folders kept.

        It is written with `/` on every platform, as the archive names its members.
        """
        media_folder = self.images_folder.resolve()
        file = Path(path).resolve()
        inside = file.relative_to(media_folder) if file.is_relative_to(media_folder) else file.name
        return (Path(self.media_folder) / inside).as_posix()

    def _is_downloaded(self, path: str) -> bool:
        """Whether a path is the one of a file the export downloaded."""
        return bool(path) and Path(path).is_absolute() and Path(path).is_file()

    def _download_annotation_files(self, assets: list[dict[str, Any]], labels_folder: Path) -> None:
        """Put the files the labels answer file jobs with in a folder per asset.

        The folder is `labels/<external id>/`, beside the `labels/<external id>.json` of the
        asset.

        A file is named after its job, as two jobs may answer with files of the same name. Its
        answer gains a `filePath`, from the root of the archive.
        """
        for asset in assets:
            external_id = safe_path(asset.get("externalId", asset["id"])).replace(" ", "_")
            for job_name, answer in file_answers(asset):
                # the name of a file cannot climb out of the folder of its asset
                name = safe_path(answer.get("fileName", answer["fileId"])) or answer["fileId"]
                file_name = f"{job_name}_{name}"
                url = read_annotation_file_url(
                    self.api, self.project.id, asset["id"], answer["fileId"]
                )
                download_annotation_file(
                    self.http_client,
                    url,
                    asset["id"],
                    answer["fileId"],
                    labels_folder / external_id / file_name,
                )
                # with `/`, whatever the system: it names a file of the archive
                answer["filePath"] = str(PurePosixPath("labels") / external_id / file_name)
