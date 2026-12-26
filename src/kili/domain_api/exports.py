"""Exports domain namespace for the Kili Python SDK."""

import warnings
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Optional, Union

from kili_formats.exceptions import (
    NoCompatibleJobError,
    NotCompatibleInputType,
    NotCompatibleOptions,
    NotExportableAssetError,
)
from typeguard import typechecked
from typing_extensions import deprecated

from kili.domain_api.base import DomainNamespace
from kili.domain_api.common.asset_files import AssetFileDownloadError
from kili.domain_api.common.asset_filters import AssetFilter, asset_where
from kili.domain_api.common.export_dataframe import (
    DEFAULT_DATAFRAME_ASSET_FIELDS,
    DEFAULT_DATAFRAME_LABEL_FIELDS,
    labels_dataframe,
)
from kili.domain_api.common.export_options import (
    DEPRECATED_YOLO_FORMATS,
    CocoAnnotationModifier,
    ExportOptions,
    ExportType,
    LabelFormat,
    OntologyVersionFilter,
    SplitOption,
    YoloBoundingBoxes,
    export_filter,
    export_label_types,
)
from kili.domain_api.common.export_run import export_labels
from kili.domain_api.graphql.generated.custom_fields import AssetSelector, LabelSelector
from kili.domain_api.graphql.generated.enums import LabelType

if TYPE_CHECKING:
    import pandas as pd

__all__ = [
    "DEFAULT_DATAFRAME_ASSET_FIELDS",
    "DEFAULT_DATAFRAME_LABEL_FIELDS",
    "AssetFileDownloadError",
    "AssetFilter",
    "CocoAnnotationModifier",
    "ExportNamespace",
    "ExportType",
    "NoCompatibleJobError",
    "NotCompatibleInputType",
    "NotCompatibleOptions",
    "NotExportableAssetError",
    "OntologyVersionFilter",
    "SplitOption",
    "YoloBoundingBoxes",
]

# from a function a method of the namespace calls, the line that called the method
_CALLER_STACK_LEVEL = 4


def _warn_of_deprecations(label_format: LabelFormat, export_type: ExportType) -> None:
    if label_format in DEPRECATED_YOLO_FORMATS:
        warnings.warn(
            f'The "{label_format}" format is deprecated and will be removed in a future release:'
            ' export in the "yolo" format instead (kili.exports.yolo(), fmt="yolo" or'
            " --output-format yolo), the YOLO dataset the Kili app exports.",
            DeprecationWarning,
            stacklevel=_CALLER_STACK_LEVEL,
        )
    if export_type == "latest":
        warnings.warn(
            "Export type 'latest' is deprecated and will be removed in a future version."
            " Please use 'latest_from_last_step' instead.",
            DeprecationWarning,
            stacklevel=_CALLER_STACK_LEVEL,
        )


class ExportNamespace(DomainNamespace):
    """The exports of the labels of a project, in the Kili format or in a format of the trade.

    An export writes a zip archive, and returns its path. The archive holds a `README.kili.txt`
    that says what was exported, the label files in the layout of the format, and, when asked
    for, the media of the assets.

    The labels exported are the ones of the types `DEFAULT` and `REVIEW`, unless
    `label_type_in` says otherwise, and by default the latest ones of the last step of the
    workflow, which `export_type` changes:

    - `"latest_from_last_step"`: the latest label of each labeler, in the last step an asset
      went through.
    - `"latest_from_all_steps"`: the latest label of each labeler, in each step of the workflow.
    - `"normal"`: all the labels.
    - `"latest"`: the latest label of each asset. Deprecated: use `"latest_from_last_step"`.

    Examples:
        >>> kili = Kili()
        >>> archive = kili.exports.kili(project_id="my_project", output_path="export.zip")
        >>> kili.exports.yolo(
        ...     project_id="my_project", output_path="yolo.zip", layout="merged", with_assets=False
        ... )
        >>> dataframe = kili.exports.dataframe(project_id="my_project")
    """

    def __init__(self, client) -> None:
        """Initialize the exports namespace.

        Args:
            client: The Kili client instance
        """
        super().__init__(client, "exports")

    @typechecked
    def kili(
        self,
        project_id: str,
        output_path: Union[str, Path],
        *,
        with_assets: bool = False,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[AssetFilter] = None,
        include_sent_back_labels: bool = True,
        label_type_in: Optional[Sequence[LabelType]] = None,
        single_file: bool = False,
        export_type: ExportType = "latest_from_last_step",
        ontology_version: OntologyVersionFilter = "all",
        normalized_coordinates: Optional[bool] = None,
    ) -> Path:
        """Export the labels of a project in the Kili format.

        The archive holds a JSON file per asset, `labels/<external id>.json`: the asset with
        its labels, as Kili stores them. The files the labels answer file jobs with are
        beside it, in `labels/<external id>/`.

        The labels of an image, of a PDF and of a video hold their coordinates in pixels
        beside the normalized ones. They need the size of the asset: an asset that does not
        hold it is left out, and the README lists it and says what to do. The assets of a
        geospatial project labeled in the pixel grid of its images get them too.

        Args:
            project_id: Id of the project.
            output_path: Path of the zip archive to write.
            with_assets: Whether to download the media of the assets into the archive, in
                `assets/`.
            disable_tqdm: If `True`, the progress bars will be disabled.
            filter: The assets to export. See `AssetFilter`. The types of the labels are
                given by `label_type_in`.
            include_sent_back_labels: Whether to export the labels that were sent back to
                the queue.
            label_type_in: Types of the labels to export. By default `DEFAULT` and `REVIEW`.
            single_file: Whether to write all the assets in one file, `data.json`.
            export_type: The labels of an asset to export: see the namespace.
            ontology_version: With ontology versioning activated for the project, `"all"`
                exports the labels of every version of the ontology and `"current"` the ones
                of the current version. The archive then holds, in `ontologies/`, the ontology
                of each version used and a manifest of the labels written.
            normalized_coordinates: If `True`, the labels keep their normalized coordinates
                alone, and no asset is left out for its size. Only `None` exports an image
                project whose assets are GeoTIFFs labeled in latitudes and longitudes.

        Returns:
            The path of the archive.

        Raises:
            NotFound: the API returns no project for this id.
            GraphQLError: the API refuses the request, as it does for a project that does not
                exist, or that you do not have access to.
            ValueError: the filter is not valid.
            NotCompatibleOptions: the options do not go with the project: the media of a
                project connected to a cloud storage, `ontology_version="current"` without
                ontology versioning, `normalized_coordinates` with GeoTIFF assets.
            JsonResponseDownloadError: the `json_response` of a label could not be downloaded.
            AssetFileDownloadError: a file of an asset could not be downloaded.

        Examples:
            >>> archive = kili.exports.kili(project_id="my_project", output_path="export.zip")

            >>> # The reviewed labels of two assets, with their media, in one file
            >>> kili.exports.kili(
            ...     project_id="my_project",
            ...     output_path="export.zip",
            ...     with_assets=True,
            ...     single_file=True,
            ...     label_type_in=[LabelType.REVIEW],
            ...     filter={"external_id_strictly_in": ["image_1", "image_2"]},
            ... )
        """
        _warn_of_deprecations("kili", export_type)
        label_types = export_label_types(label_type_in)
        where = asset_where(self._api, project_id, export_filter(filter, label_types))
        return self._export(
            ExportOptions(
                project_id=project_id,
                where=where,
                label_format="kili",
                export_type=export_type,
                label_types=label_types,
                output_file=Path(output_path),
                with_assets=with_assets,
                include_sent_back_labels=include_sent_back_labels,
                single_file=single_file,
                normalized_coordinates=normalized_coordinates,
                ontology_version=ontology_version,
            ),
            disable_tqdm,
        )

    # `kili.exports.raw()` is `kili.exports.kili()`
    raw = kili

    @typechecked
    def coco(
        self,
        project_id: str,
        output_path: Union[str, Path],
        *,
        annotation_modifier: Optional[CocoAnnotationModifier] = None,
        with_assets: bool = True,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[AssetFilter] = None,
        include_sent_back_labels: bool = True,
        label_type_in: Optional[Sequence[LabelType]] = None,
        layout: SplitOption = "split",
        export_type: ExportType = "latest_from_last_step",
        ontology_version: OntologyVersionFilter = "all",
    ) -> Path:
        """Export the labels of a project in the COCO format.

        The bounding boxes, the polygons and the semantic segmentations of the images and of
        the videos are exported, in pixels. The archive holds a `labels.json` file, or one per
        job, and the media in `data/`.

        Args:
            project_id: Id of the project.
            output_path: Path of the zip archive to write.
            annotation_modifier: Function called with each COCO annotation, the COCO image
                it is on and the Kili annotation it comes from, which returns the COCO
                annotation to write.
            with_assets: Whether to download the media of the assets into the archive. The
                size of an image that Kili does not hold is read from its file.
            disable_tqdm: If `True`, the progress bars will be disabled.
            filter: The assets to export. See `AssetFilter`. The types of the labels are
                given by `label_type_in`.
            include_sent_back_labels: Whether to export the labels that were sent back to
                the queue.
            label_type_in: Types of the labels to export. By default `DEFAULT` and `REVIEW`.
            layout: `"split"` writes a `labels.json` per job, in a folder named after the
                job; `"merged"` writes a single one for all the jobs.
            export_type: The labels of an asset to export: see the namespace.
            ontology_version: With ontology versioning activated for the project, `"all"`
                exports the labels of every version of the ontology and `"current"` the ones
                of the current version. The archive then holds, in `ontologies/`, the ontology
                of each version used and a manifest of the labels written.

        Returns:
            The path of the archive.

        Raises:
            NotFound: the API returns no project for this id.
            GraphQLError: the API refuses the request, as it does for a project that does not
                exist, or that you do not have access to.
            ValueError: the filter is not valid.
            NotCompatibleInputType: the project has neither images nor videos.
            NoCompatibleJobError: the project has no job with bounding boxes or segmentations.
            NotCompatibleOptions: the options do not go with the project: the media of a
                project connected to a cloud storage, `ontology_version="current"` without
                ontology versioning, GeoTIFF assets labeled in latitudes and longitudes.
            NotExportableAssetError: Kili does not hold the size of an asset, and the export
                is made without the media.
            JsonResponseDownloadError: the `json_response` of a label could not be downloaded.
            AssetFileDownloadError: a file of an asset could not be downloaded.

        Examples:
            >>> archive = kili.exports.coco(project_id="my_project", output_path="coco.zip")

            >>> # One labels.json for all the jobs, each annotation with the id of its object
            >>> def with_mid(coco_annotation, coco_image, kili_annotation):
            ...     return {**coco_annotation, "mid": kili_annotation["mid"]}
            >>> kili.exports.coco(
            ...     project_id="my_project",
            ...     output_path="coco.zip",
            ...     layout="merged",
            ...     annotation_modifier=with_mid,
            ... )
        """
        _warn_of_deprecations("coco", export_type)
        label_types = export_label_types(label_type_in)
        where = asset_where(self._api, project_id, export_filter(filter, label_types))
        return self._export(
            ExportOptions(
                project_id=project_id,
                where=where,
                label_format="coco",
                export_type=export_type,
                label_types=label_types,
                output_file=Path(output_path),
                with_assets=with_assets,
                include_sent_back_labels=include_sent_back_labels,
                split_option=layout,
                annotation_modifier=annotation_modifier,
                ontology_version=ontology_version,
            ),
            disable_tqdm,
        )

    @typechecked
    def yolo(
        self,
        project_id: str,
        output_path: Union[str, Path],
        *,
        layout: SplitOption = "split",
        with_assets: bool = True,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[AssetFilter] = None,
        include_sent_back_labels: bool = True,
        label_type_in: Optional[Sequence[LabelType]] = None,
        export_type: ExportType = "latest_from_last_step",
        bbox_as: YoloBoundingBoxes = "box",
        ontology_version: OntologyVersionFilter = "all",
    ) -> Path:
        """Export the labels of a project in the YOLO format, the one the Kili app exports.

        The labels of the images and of the videos are exported with normalized coordinates,
        as the Ultralytics dataset every YOLO version from v5 on reads: a `data.yaml` file and
        a `.txt` file per image. A dataset is written per task the jobs of the project give:

        - The task of the bounding boxes, when the project has a bounding box job, chosen by
          `bbox_as`: Detect, the upright box around each; OBB, their four corners, so that a
          rotated box keeps its angle; or Segment, their four corners beside the polygons.
        - Segment, a polygon per polygon and per part of a semantic segmentation, when the
          project has a polygon or semantic job.

        With `layout="split"`, the folder of each job is written for its own task: Segment for
        a job with a polygon or semantic tool, its bounding boxes as polygons; the task of the
        bounding boxes otherwise. With `layout="merged"` and two tasks, each dataset goes in a
        folder of its own, `detect/` or `obb/`, and `segment/`, beside the shared `images/`;
        with one task, at the root of the archive. Points, lines, poses and classifications are
        not exported.

        Args:
            project_id: Id of the project.
            output_path: Path of the zip archive to write.
            layout: `"split"` writes a folder per job, `"merged"` a dataset for all the jobs.
            with_assets: Whether to download the images into the archive, in `images/`.
                Without them, `images/remote_assets.csv` lists the URL of each image.
            disable_tqdm: If `True`, the progress bars will be disabled.
            filter: The assets to export. See `AssetFilter`. The types of the labels are
                given by `label_type_in`.
            include_sent_back_labels: Whether to export the labels that were sent back to
                the queue.
            label_type_in: Types of the labels to export. By default `DEFAULT` and `REVIEW`.
            export_type: The labels of an asset to export: see the namespace.
            bbox_as: How the bounding boxes are written: `"box"`, the upright box around
                each, for Detect; `"obb"`, their four corners, for OBB; `"polygon"`, their four
                corners, in Segment.
            ontology_version: With ontology versioning activated for the project, `"all"`
                exports the labels of every version of the ontology and `"current"` the ones
                of the current version. The archive then holds, in `ontologies/`, the ontology
                of each version used and a manifest of the labels written.

        Returns:
            The path of the archive.

        Raises:
            NotFound: the API returns no project for this id.
            GraphQLError: the API refuses the request, as it does for a project that does not
                exist, or that you do not have access to.
            ValueError: the filter is not valid.
            NotCompatibleInputType: the project has neither images nor videos.
            NoCompatibleJobError: the project has no job the format exports.
            NotCompatibleOptions: the options do not go with the project: the media of a
                project connected to a cloud storage, `ontology_version="current"` without
                ontology versioning, GeoTIFF assets labeled in latitudes and longitudes.
            JsonResponseDownloadError: the `json_response` of a label could not be downloaded.
            AssetFileDownloadError: a file of an asset could not be downloaded.

        Examples:
            >>> archive = kili.exports.yolo(project_id="my_project", output_path="yolo.zip")

            >>> # One dataset for all the jobs, the rotated boxes keeping their angle
            >>> kili.exports.yolo(
            ...     project_id="my_project", output_path="yolo.zip", layout="merged", bbox_as="obb"
            ... )
        """
        _warn_of_deprecations("yolo", export_type)
        label_types = export_label_types(label_type_in)
        where = asset_where(self._api, project_id, export_filter(filter, label_types))
        return self._export(
            ExportOptions(
                project_id=project_id,
                where=where,
                label_format="yolo",
                export_type=export_type,
                label_types=label_types,
                output_file=Path(output_path),
                with_assets=with_assets,
                include_sent_back_labels=include_sent_back_labels,
                split_option=layout,
                bbox_as=bbox_as,
                ontology_version=ontology_version,
            ),
            disable_tqdm,
        )

    @deprecated(
        "kili.exports.yolo_v4() is deprecated: use kili.exports.yolo(), the YOLO format the"
        " Kili app exports.",
        category=None,
    )
    @typechecked
    def yolo_v4(
        self,
        project_id: str,
        output_path: Union[str, Path],
        *,
        layout: SplitOption = "split",
        with_assets: bool = True,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[AssetFilter] = None,
        include_sent_back_labels: bool = True,
        label_type_in: Optional[Sequence[LabelType]] = None,
        export_type: ExportType = "latest_from_last_step",
    ) -> Path:
        """Export the labels of a project in the YOLO v4 format.

        Deprecated: use `yolo`, the YOLO format the Kili app exports. A call warns of it.

        The bounding boxes of the images and of the videos are exported with normalized
        coordinates: a `classes.txt` file and a `.txt` file per image.

        Args:
            project_id: Id of the project.
            output_path: Path of the zip archive to write.
            layout: `"split"` writes a folder per job, `"merged"` a dataset for all the jobs.
            with_assets: Whether to download the images into the archive, in `images/`.
                Without them, `images/remote_assets.csv` lists the URL of each image.
            disable_tqdm: If `True`, the progress bars will be disabled.
            filter: The assets to export. See `AssetFilter`. The types of the labels are
                given by `label_type_in`.
            include_sent_back_labels: Whether to export the labels that were sent back to
                the queue.
            label_type_in: Types of the labels to export. By default `DEFAULT` and `REVIEW`.
            export_type: The labels of an asset to export: see the namespace.

        Returns:
            The path of the archive.

        Raises:
            NotFound: the API returns no project for this id.
            GraphQLError: the API refuses the request, as it does for a project that does not
                exist, or that you do not have access to.
            ValueError: the filter is not valid.
            NotCompatibleInputType: the project has neither images nor videos.
            NoCompatibleJobError: the project has no bounding box job.
            NotCompatibleOptions: the options do not go with the project: the media of a
                project connected to a cloud storage, GeoTIFF assets labeled in latitudes and
                longitudes.
            JsonResponseDownloadError: the `json_response` of a label could not be downloaded.
            AssetFileDownloadError: a file of an asset could not be downloaded.

        Examples:
            >>> archive = kili.exports.yolo_v4(project_id="my_project", output_path="yolo.zip")
        """
        _warn_of_deprecations("yolo_v4", export_type)
        label_types = export_label_types(label_type_in)
        where = asset_where(self._api, project_id, export_filter(filter, label_types))
        return self._export(
            ExportOptions(
                project_id=project_id,
                where=where,
                label_format="yolo_v4",
                export_type=export_type,
                label_types=label_types,
                output_file=Path(output_path),
                with_assets=with_assets,
                include_sent_back_labels=include_sent_back_labels,
                split_option=layout,
            ),
            disable_tqdm,
        )

    @deprecated(
        "kili.exports.yolo_v5() is deprecated: use kili.exports.yolo(), the YOLO format the"
        " Kili app exports.",
        category=None,
    )
    @typechecked
    def yolo_v5(
        self,
        project_id: str,
        output_path: Union[str, Path],
        *,
        layout: SplitOption = "split",
        with_assets: bool = True,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[AssetFilter] = None,
        include_sent_back_labels: bool = True,
        label_type_in: Optional[Sequence[LabelType]] = None,
        export_type: ExportType = "latest_from_last_step",
        bbox_as: YoloBoundingBoxes = "box",
    ) -> Path:
        """Export the labels of a project in the YOLO v5 format.

        Deprecated: use `yolo`, the YOLO format the Kili app exports. A call warns of it.

        The files are the ones of `yolo`, with the classes of `data.yaml` written as YOLO v5
        reads them.

        Args:
            project_id: Id of the project.
            output_path: Path of the zip archive to write.
            layout: `"split"` writes a folder per job, `"merged"` a dataset for all the jobs.
            with_assets: Whether to download the images into the archive, in `images/`.
                Without them, `images/remote_assets.csv` lists the URL of each image.
            disable_tqdm: If `True`, the progress bars will be disabled.
            filter: The assets to export. See `AssetFilter`. The types of the labels are
                given by `label_type_in`.
            include_sent_back_labels: Whether to export the labels that were sent back to
                the queue.
            label_type_in: Types of the labels to export. By default `DEFAULT` and `REVIEW`.
            export_type: The labels of an asset to export: see the namespace.
            bbox_as: How the bounding boxes are written: `"box"`, the upright box around
                each, for Detect; `"obb"`, their four corners, for OBB; `"polygon"`, their four
                corners, in Segment.

        Returns:
            The path of the archive.

        Raises:
            NotFound: the API returns no project for this id.
            GraphQLError: the API refuses the request, as it does for a project that does not
                exist, or that you do not have access to.
            ValueError: the filter is not valid.
            NotCompatibleInputType: the project has neither images nor videos.
            NoCompatibleJobError: the project has no job the format exports.
            NotCompatibleOptions: the options do not go with the project: the media of a
                project connected to a cloud storage, GeoTIFF assets labeled in latitudes and
                longitudes.
            JsonResponseDownloadError: the `json_response` of a label could not be downloaded.
            AssetFileDownloadError: a file of an asset could not be downloaded.

        Examples:
            >>> archive = kili.exports.yolo_v5(project_id="my_project", output_path="yolo.zip")
        """
        _warn_of_deprecations("yolo_v5", export_type)
        label_types = export_label_types(label_type_in)
        where = asset_where(self._api, project_id, export_filter(filter, label_types))
        return self._export(
            ExportOptions(
                project_id=project_id,
                where=where,
                label_format="yolo_v5",
                export_type=export_type,
                label_types=label_types,
                output_file=Path(output_path),
                with_assets=with_assets,
                include_sent_back_labels=include_sent_back_labels,
                split_option=layout,
                bbox_as=bbox_as,
            ),
            disable_tqdm,
        )

    @deprecated(
        "kili.exports.yolo_v7() is deprecated: use kili.exports.yolo(), the YOLO format the"
        " Kili app exports.",
        category=None,
    )
    @typechecked
    def yolo_v7(
        self,
        project_id: str,
        output_path: Union[str, Path],
        *,
        layout: SplitOption = "split",
        with_assets: bool = True,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[AssetFilter] = None,
        include_sent_back_labels: bool = True,
        label_type_in: Optional[Sequence[LabelType]] = None,
        export_type: ExportType = "latest_from_last_step",
        bbox_as: YoloBoundingBoxes = "box",
    ) -> Path:
        """Export the labels of a project in the YOLO v7 format.

        Deprecated: use `yolo`, the YOLO format the Kili app exports, which writes the same
        files. A call warns of it.

        Args:
            project_id: Id of the project.
            output_path: Path of the zip archive to write.
            layout: `"split"` writes a folder per job, `"merged"` a dataset for all the jobs.
            with_assets: Whether to download the images into the archive, in `images/`.
                Without them, `images/remote_assets.csv` lists the URL of each image.
            disable_tqdm: If `True`, the progress bars will be disabled.
            filter: The assets to export. See `AssetFilter`. The types of the labels are
                given by `label_type_in`.
            include_sent_back_labels: Whether to export the labels that were sent back to
                the queue.
            label_type_in: Types of the labels to export. By default `DEFAULT` and `REVIEW`.
            export_type: The labels of an asset to export: see the namespace.
            bbox_as: How the bounding boxes are written: `"box"`, the upright box around
                each, for Detect; `"obb"`, their four corners, for OBB; `"polygon"`, their four
                corners, in Segment.

        Returns:
            The path of the archive.

        Raises:
            NotFound: the API returns no project for this id.
            GraphQLError: the API refuses the request, as it does for a project that does not
                exist, or that you do not have access to.
            ValueError: the filter is not valid.
            NotCompatibleInputType: the project has neither images nor videos.
            NoCompatibleJobError: the project has no job the format exports.
            NotCompatibleOptions: the options do not go with the project: the media of a
                project connected to a cloud storage, GeoTIFF assets labeled in latitudes and
                longitudes.
            JsonResponseDownloadError: the `json_response` of a label could not be downloaded.
            AssetFileDownloadError: a file of an asset could not be downloaded.

        Examples:
            >>> archive = kili.exports.yolo_v7(project_id="my_project", output_path="yolo.zip")
        """
        _warn_of_deprecations("yolo_v7", export_type)
        label_types = export_label_types(label_type_in)
        where = asset_where(self._api, project_id, export_filter(filter, label_types))
        return self._export(
            ExportOptions(
                project_id=project_id,
                where=where,
                label_format="yolo_v7",
                export_type=export_type,
                label_types=label_types,
                output_file=Path(output_path),
                with_assets=with_assets,
                include_sent_back_labels=include_sent_back_labels,
                split_option=layout,
                bbox_as=bbox_as,
            ),
            disable_tqdm,
        )

    @deprecated(
        "kili.exports.yolo_v8() is deprecated: use kili.exports.yolo(), the YOLO format the"
        " Kili app exports.",
        category=None,
    )
    @typechecked
    def yolo_v8(
        self,
        project_id: str,
        output_path: Union[str, Path],
        *,
        layout: SplitOption = "split",
        with_assets: bool = True,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[AssetFilter] = None,
        include_sent_back_labels: bool = True,
        label_type_in: Optional[Sequence[LabelType]] = None,
        export_type: ExportType = "latest_from_last_step",
        bbox_as: YoloBoundingBoxes = "box",
    ) -> Path:
        """Export the labels of a project in the YOLO v8 format.

        Deprecated: use `yolo`, the YOLO format the Kili app exports, which writes the same
        files. A call warns of it.

        Args:
            project_id: Id of the project.
            output_path: Path of the zip archive to write.
            layout: `"split"` writes a folder per job, `"merged"` a dataset for all the jobs.
            with_assets: Whether to download the images into the archive, in `images/`.
                Without them, `images/remote_assets.csv` lists the URL of each image.
            disable_tqdm: If `True`, the progress bars will be disabled.
            filter: The assets to export. See `AssetFilter`. The types of the labels are
                given by `label_type_in`.
            include_sent_back_labels: Whether to export the labels that were sent back to
                the queue.
            label_type_in: Types of the labels to export. By default `DEFAULT` and `REVIEW`.
            export_type: The labels of an asset to export: see the namespace.
            bbox_as: How the bounding boxes are written: `"box"`, the upright box around
                each, for Detect; `"obb"`, their four corners, for OBB; `"polygon"`, their four
                corners, in Segment.

        Returns:
            The path of the archive.

        Raises:
            NotFound: the API returns no project for this id.
            GraphQLError: the API refuses the request, as it does for a project that does not
                exist, or that you do not have access to.
            ValueError: the filter is not valid.
            NotCompatibleInputType: the project has neither images nor videos.
            NoCompatibleJobError: the project has no job the format exports.
            NotCompatibleOptions: the options do not go with the project: the media of a
                project connected to a cloud storage, GeoTIFF assets labeled in latitudes and
                longitudes.
            JsonResponseDownloadError: the `json_response` of a label could not be downloaded.
            AssetFileDownloadError: a file of an asset could not be downloaded.

        Examples:
            >>> archive = kili.exports.yolo_v8(project_id="my_project", output_path="yolo.zip")
        """
        _warn_of_deprecations("yolo_v8", export_type)
        label_types = export_label_types(label_type_in)
        where = asset_where(self._api, project_id, export_filter(filter, label_types))
        return self._export(
            ExportOptions(
                project_id=project_id,
                where=where,
                label_format="yolo_v8",
                export_type=export_type,
                label_types=label_types,
                output_file=Path(output_path),
                with_assets=with_assets,
                include_sent_back_labels=include_sent_back_labels,
                split_option=layout,
                bbox_as=bbox_as,
            ),
            disable_tqdm,
        )

    @typechecked
    def pascal_voc(
        self,
        project_id: str,
        output_path: Union[str, Path],
        *,
        with_assets: bool = True,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[AssetFilter] = None,
        include_sent_back_labels: bool = True,
        label_type_in: Optional[Sequence[LabelType]] = None,
        export_type: ExportType = "latest_from_last_step",
        ontology_version: OntologyVersionFilter = "all",
    ) -> Path:
        """Export the labels of a project in the Pascal VOC format.

        The bounding boxes of the images and of the videos are exported, in pixels: an XML
        file per label of an image and per labeled frame of a video, in `labels/`.

        The size of an image that Kili does not hold is read from its file: export with the
        media, or open the assets in Kili first.

        Args:
            project_id: Id of the project.
            output_path: Path of the zip archive to write.
            with_assets: Whether to download the media of the assets into the archive, in
                `images/`.
            disable_tqdm: If `True`, the progress bars will be disabled.
            filter: The assets to export. See `AssetFilter`. The types of the labels are
                given by `label_type_in`.
            include_sent_back_labels: Whether to export the labels that were sent back to
                the queue.
            label_type_in: Types of the labels to export. By default `DEFAULT` and `REVIEW`.
            export_type: The labels of an asset to export: see the namespace.
            ontology_version: With ontology versioning activated for the project, `"all"`
                exports the labels of every version of the ontology and `"current"` the ones
                of the current version. The archive then holds, in `ontologies/`, the ontology
                of each version used and a manifest of the labels written.

        Returns:
            The path of the archive.

        Raises:
            NotFound: the API returns no project for this id.
            GraphQLError: the API refuses the request, as it does for a project that does not
                exist, or that you do not have access to.
            ValueError: the filter is not valid.
            NotCompatibleInputType: the project has neither images nor videos.
            NoCompatibleJobError: the project has no bounding box job.
            NotCompatibleOptions: the options do not go with the project: the media of a
                project connected to a cloud storage, `ontology_version="current"` without
                ontology versioning, GeoTIFF assets labeled in latitudes and longitudes.
            NotExportableAssetError: Kili does not hold the size of an asset, and the export
                is made without the media.
            JsonResponseDownloadError: the `json_response` of a label could not be downloaded.
            AssetFileDownloadError: a file of an asset could not be downloaded.

        Examples:
            >>> archive = kili.exports.pascal_voc(project_id="my_project", output_path="voc.zip")
        """
        _warn_of_deprecations("pascal_voc", export_type)
        label_types = export_label_types(label_type_in)
        where = asset_where(self._api, project_id, export_filter(filter, label_types))
        return self._export(
            ExportOptions(
                project_id=project_id,
                where=where,
                label_format="pascal_voc",
                export_type=export_type,
                label_types=label_types,
                output_file=Path(output_path),
                with_assets=with_assets,
                include_sent_back_labels=include_sent_back_labels,
                split_option="merged",
                ontology_version=ontology_version,
            ),
            disable_tqdm,
        )

    @typechecked
    def geojson(
        self,
        project_id: str,
        output_path: Union[str, Path],
        *,
        with_assets: bool = True,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[AssetFilter] = None,
        label_type_in: Optional[Sequence[LabelType]] = None,
        export_type: Literal["latest_from_last_step", "latest"] = "latest_from_last_step",
        ontology_version: OntologyVersionFilter = "all",
    ) -> Path:
        """Export the labels of a project in the GeoJSON format.

        The points, the lines, the bounding boxes, the polygons and the semantic segmentations
        of the assets that have geographic coordinates are exported: the assets of a
        geospatial project, and the GeoTIFFs of an image project. The archive holds a file per
        label, `labels/<external id>.geojson`, whose properties give the id of the asset, the
        email of the author of the label and the date of the export.

        The latest labels are the ones exported, sent back to the queue or not.

        Args:
            project_id: Id of the project.
            output_path: Path of the zip archive to write.
            with_assets: Whether to download the media of the assets into the archive, in
                `images/`. The layers of the assets of a geospatial project are not downloaded.
            disable_tqdm: If `True`, the progress bars will be disabled.
            filter: The assets to export. See `AssetFilter`. The types of the labels are
                given by `label_type_in`.
            label_type_in: Types of the labels to export. By default `DEFAULT` and `REVIEW`.
            export_type: The labels of an asset to export: `"latest_from_last_step"`, the
                latest label of each labeler in the last step the asset went through, or
                `"latest"`, deprecated, the latest label of the asset.
            ontology_version: With ontology versioning activated for the project, `"all"`
                exports the labels of every version of the ontology and `"current"` the ones
                of the current version. The archive then holds, in `ontologies/`, the ontology
                of each version used and a manifest of the labels written.

        Returns:
            The path of the archive.

        Raises:
            NotFound: the API returns no project for this id.
            GraphQLError: the API refuses the request, as it does for a project that does not
                exist, or that you do not have access to.
            ValueError: the filter is not valid.
            NotCompatibleInputType: the project is neither an image nor a geospatial project,
                or it is labeled in the pixel grid of its images.
            NotCompatibleOptions: the options do not go with the project: the media of a
                project connected to a cloud storage, `ontology_version="current"` without
                ontology versioning.
            JsonResponseDownloadError: the `json_response` of a label could not be downloaded.
            AssetFileDownloadError: a file of an asset could not be downloaded.

        Examples:
            >>> archive = kili.exports.geojson(
            ...     project_id="my_project", output_path="geojson.zip", with_assets=False
            ... )
        """
        _warn_of_deprecations("geojson", export_type)
        label_types = export_label_types(label_type_in)
        where = asset_where(self._api, project_id, export_filter(filter, label_types))
        return self._export(
            ExportOptions(
                project_id=project_id,
                where=where,
                label_format="geojson",
                export_type=export_type,
                label_types=label_types,
                output_file=Path(output_path),
                with_assets=with_assets,
                split_option="merged",
                ontology_version=ontology_version,
            ),
            disable_tqdm,
        )

    @typechecked
    def dataframe(
        self,
        project_id: str,
        *,
        label_fields: Optional[Sequence[LabelSelector]] = None,
        asset_fields: Optional[Sequence[AssetSelector]] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> "pd.DataFrame":
        """Get the labels of a project as a pandas DataFrame, one label per row.

        A column is named after a field of the label, or after a field of its asset with the
        `asset_` prefix: `label_type`, `asset_external_id`. A field that holds an object, such
        as `author`, is a dict of its fields.

        Args:
            project_id: Id of the project.
            label_fields: The fields of the labels to fetch, among `LabelFields`. By default:
                the email and the id of the author, the date of creation, the id and the type.
            asset_fields: The fields of the assets to fetch, among `AssetFields`. By default:
                the external id.
            disable_tqdm: If `True`, the progress bar will be disabled.

        Returns:
            The DataFrame of the labels, with the fields asked for.

        Raises:
            ImportError: pandas is not installed: install `kili[pandas]`.
            ValueError: `label_fields` is empty, or `asset_fields` selects the labels.
            GraphQLError: the API refuses the request, as it does for a project that does not
                exist, or that you do not have access to.
            JsonResponseDownloadError: the `json_response` of a label could not be downloaded.

        Examples:
            >>> dataframe = kili.exports.dataframe(project_id="my_project")
            >>> dataframe.groupby("label_type").size()

            >>> # The content of the labels, with the id of their asset
            >>> dataframe = kili.exports.dataframe(
            ...     project_id="my_project",
            ...     label_fields=[LabelFields.id, LabelFields.json_response],
            ...     asset_fields=[AssetFields.id, AssetFields.external_id],
            ... )
            >>> dataframe[dataframe["asset_external_id"] == "image_1"]
        """
        return labels_dataframe(
            self._api,
            self._client.http_client,
            project_id,
            label_fields,
            asset_fields,
            self._disable_tqdm(disable_tqdm),
        )

    def _export(self, options: ExportOptions, disable_tqdm: Optional[bool]) -> Path:
        return export_labels(
            self._api,
            self._client.http_client,
            self._client.api_endpoint,
            options,
            self._disable_tqdm(disable_tqdm),
        )
