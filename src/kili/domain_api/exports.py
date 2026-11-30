"""Tags domain namespace for the Kili Python SDK."""

from typing import TYPE_CHECKING, Any, Optional, TypedDict, Union

from typeguard import typechecked
from typing_extensions import deprecated

from kili.domain.asset.asset import AssetStatus, StatusInStep
from kili.domain.issue import IssueStatus, IssueType
from kili.domain.label import LabelType
from kili.domain.project import ProjectId
from kili.domain.types import ListOrTuple
from kili.domain_api.base import DomainNamespace
from kili.domain_api.namespace_utils import get_available_methods
from kili.services.export.types import (
    CocoAnnotationModifier,
    ExportType,
    LabelFormat,
    OntologyVersionFilter,
    SplitOption,
    YoloBoundingBoxes,
)

if TYPE_CHECKING:
    import pandas as pd


class ExportAssetFilter(TypedDict, total=False):
    """Filter options for asset export operations.

    All fields are optional and can be combined to filter assets during export.
    """

    assignee_in: Optional[ListOrTuple[str]]
    assignee_not_in: Optional[ListOrTuple[str]]
    consensus_mark_gte: Optional[float]
    consensus_mark_lte: Optional[float]
    created_at_gte: Optional[str]
    created_at_lte: Optional[str]
    external_id_in: Optional[list[str]]
    external_id_strictly_in: Optional[list[str]]
    honeypot_mark_gte: Optional[float]
    honeypot_mark_lte: Optional[float]
    inference_mark_gte: Optional[float]
    inference_mark_lte: Optional[float]
    issue_status: Optional[IssueStatus]
    issue_type: Optional[IssueType]
    label_author_in: Optional[list[str]]
    label_category_search: Optional[str]
    label_labeler_in: Optional[ListOrTuple[str]]
    label_labeler_not_in: Optional[ListOrTuple[str]]
    label_reviewer_in: Optional[ListOrTuple[str]]
    label_reviewer_not_in: Optional[ListOrTuple[str]]
    metadata_where: Optional[dict[str, Any]]
    skipped: Optional[bool]
    status_in: Optional[list[AssetStatus]]
    step_name_in: Optional[list[str]]
    step_id_in: Optional[list[str]]
    step_status_in: Optional[list[StatusInStep]]
    group_name_in: Optional[list[str]]
    group_name_not_in: Optional[list[str]]


class ExportNamespace(DomainNamespace):
    """Export domain namespace providing export-related operations."""

    def __init__(self, client, gateway):
        """Initialize the exports namespace.

        Args:
            client: The Kili client instance
            gateway: The KiliAPIGateway instance for API operations
        """
        super().__init__(client, gateway, "exports")
        self.raw = self.kili

    def _get_workflow_version(self, project_id: str) -> Optional[str]:
        """Get the workflow version for a project.

        Args:
            project_id: The project identifier

        Returns:
            The workflow version ("V1" or "V2") or None if project not found
        """
        project = self._gateway.get_project(
            project_id=ProjectId(project_id), fields=["workflowVersion"]
        )

        if not project:
            return None

        return project.get("workflowVersion")

    def _get_optimal_export_type(self, workflow_version: Optional[str]) -> ExportType:
        """Determine the optimal export type based on project workflow configuration.

        For legacy workflow projects, uses "latest"
        which queries the singular latestLabel field for better performance.

        For multi-step and multi-group workflow projects, uses "latest_from_last_step"
        which queries the plural latestLabels field to support multiple annotators.

        Args:
            workflow_version: The workflow version ("V1", "V2", "V3" or None)

        Returns:
            The optimal export type for this project
        """
        if workflow_version in ("V2", "V3"):
            return "latest_from_last_step"
        return "latest"

    def _validate_export_type_compatibility(
        self, workflow_version: Optional[str], export_type: ExportType
    ) -> None:
        """Validate that the export type is compatible with the project workflow.

        Legacy workflow projects cannot use the export types of the multi-step and multi-group workflows:
        - latest_from_last_step: Uses latestLabels field
        - latest_from_all_steps: Uses labels with isLastForStep

        Args:
            workflow_version: The workflow version ("V1", "V2", "V3" or None)
            export_type: The requested export type

        Raises:
            ValueError: If the export type is incompatible with the project workflow version
        """
        if export_type not in ("latest_from_last_step", "latest_from_all_steps"):
            return

        if workflow_version == "V1":
            raise ValueError(
                f"Export type '{export_type}' is not compatible with the legacy workflow. "
                f"Legacy workflow projects should use export_type='latest' or 'normal'. "
                f"The '{export_type}' export type is designed for the multi-step and "
                f"multi-group workflows."
            )

    @deprecated(
        "'exports' is a namespace, not a callable method. "
        "Use kili.exports.kili() or other available methods instead."
    )
    def __call__(self, *args, **kwargs):
        """Raise a helpful error when namespace is called like a method.

        This provides guidance to users migrating from the legacy API
        where exports were accessed via kili.exports(...) to the new domain API
        where they use kili.exports.kili(...) or other format-specific methods.
        """
        available_methods = get_available_methods(self)
        methods_str = ", ".join(f"kili.{self._domain_name}.{m}()" for m in available_methods)
        raise TypeError(
            f"'{self._domain_name}' is a namespace, not a callable method. "
            f"The legacy API has been replaced with the domain API.\n"
            f"Available export formats: {methods_str}\n"
            f"Example: kili.{self._domain_name}.kili(...) or kili.{self._domain_name}.coco(...)"
        )

    def kili(
        self,
        project_id: str,
        output_path: str,
        with_assets: Optional[bool] = False,
        disable_tqdm: Optional[bool] = False,
        filter: Optional[ExportAssetFilter] = None,
        include_sent_back_labels: Optional[bool] = None,
        label_type_in: Optional[list[LabelType]] = None,
        single_file: Optional[bool] = False,
        export_type: Optional[ExportType] = None,
        ontology_version: OntologyVersionFilter = "all",
    ):
        """Export project labels in Kili native format.

        Kili native format exports annotations as JSON files containing the raw label data
        with all metadata and annotation details preserved.

        Args:
            project_id: Identifier of the project.
            output_path: Relative or full path of the archive that will contain
                the exported data.
            with_assets: Download the assets in the export.
            disable_tqdm: Disable the progress bar if True.
            filter: Optional dictionary to filter assets whose labels are exported.
                See `ExportAssetFilter` for available filter options.
            include_sent_back_labels: If True, the export will include the labels that
                have been sent back.
            label_type_in: Optional list of label type. Exported assets should have a label
                whose type belongs to that list.
                By default, only `DEFAULT` and `REVIEW` labels are exported.
            single_file: If True, all labels are exported in a single JSON file.
            export_type: Type of export. If not specified, automatically selects the optimal type:
                - For legacy workflow projects: uses `"latest"` (single label per asset)
                - For multi-step or multi-group workflow projects: uses `"latest_from_last_step"`
                  (supports multiple annotators)

                Available options:
                - `"latest_from_last_step"`: exports the latest labels from the last workflow step
                  (uses `latestLabels` field, supports multiple annotators).
                - `"latest_from_all_steps"`: exports latest labels from all workflow steps
                - `"latest"`: exports the latest label for each asset
                  (deprecated, use `"latest_from_last_step"` instead).
                - `"normal"`: exports all labels for each asset.
            ontology_version: With ontology versioning activated for the organization, the labels
                exported by the ontology version they were made with: `"all"`, the labels of every
                version, or `"current"`, only those made with the project's current version. The
                export then holds, in `ontologies/`, the ontology of each version its labels use
                and a manifest. The manifest counts the labels of this export: with
                `export_type="normal"` on a multi-step project it holds, as the export does, the
                latest labels of each step, where an export from the app also holds the labels
                replaced on their step.

        Returns:
            Export information or None if export failed.
        """
        return self._export(
            project_id=project_id,
            output_path=output_path,
            with_assets=with_assets,
            disable_tqdm=disable_tqdm,
            filter=filter,
            include_sent_back_labels=include_sent_back_labels,
            label_type_in=label_type_in,
            normalized_coordinates=True,
            fmt="kili",
            single_file=bool(single_file),
            export_type=export_type,
            ontology_version=ontology_version,
        )

    def coco(
        self,
        project_id: str,
        output_path: str,
        annotation_modifier: Optional[CocoAnnotationModifier] = None,
        with_assets: Optional[bool] = True,
        disable_tqdm: Optional[bool] = False,
        filter: Optional[ExportAssetFilter] = None,
        include_sent_back_labels: Optional[bool] = None,
        label_type_in: Optional[list[LabelType]] = None,
        layout: SplitOption = "split",
        export_type: Optional[ExportType] = None,
        ontology_version: OntologyVersionFilter = "all",
    ):
        """Export project labels in COCO format.

        COCO format exports annotations in JSON format with image metadata and
        category information, suitable for object detection and segmentation tasks.

        Args:
            project_id: Identifier of the project.
            output_path: Relative or full path of the archive that will contain
                the exported data.
            annotation_modifier: Function that takes the COCO annotation, the
                COCO image, and the Kili annotation, and returns an updated COCO annotation.
            with_assets: Download the assets in the export.
            disable_tqdm: Disable the progress bar if True.
            filter: Optional dictionary to filter assets whose labels are exported.
                See `ExportAssetFilter` for available filter options.
            include_sent_back_labels: If True, the export will include the labels that
                have been sent back.
            label_type_in: Optional list of label type. Exported assets should have a label
                whose type belongs to that list.
                By default, only `DEFAULT` and `REVIEW` labels are exported.
            layout: Layout of the exported files. "split" means there is one folder
                per job, "merged" that there is one folder with every labels.
            export_type: Type of export. If not specified, automatically selects the optimal type:
                - For legacy workflow projects: uses `"latest"` (single label per asset)
                - For multi-step or multi-group workflow projects: uses `"latest_from_last_step"`
                  (supports multiple annotators)

                Available options:
                - `"latest_from_last_step"`: exports the latest labels from the last workflow step
                  (uses `latestLabels` field, supports multiple annotators).
                - `"latest_from_all_steps"`: exports latest labels from all workflow steps
                - `"latest"`: exports the latest label for each asset
                  (deprecated, use `"latest_from_last_step"` instead).
                - `"normal"`: exports all labels for each asset.
            ontology_version: With ontology versioning activated for the organization, the labels
                exported by the ontology version they were made with: `"all"`, the labels of every
                version, or `"current"`, only those made with the project's current version. The
                export then holds, in `ontologies/`, the ontology of each version its labels use
                and a manifest. The manifest counts the labels of this export: with
                `export_type="normal"` on a multi-step project it holds, as the export does, the
                latest labels of each step, where an export from the app also holds the labels
                replaced on their step.

        Returns:
            Export information or None if export failed.
        """
        return self._export(
            project_id=project_id,
            annotation_modifier=annotation_modifier,
            output_path=output_path,
            with_assets=with_assets,
            disable_tqdm=disable_tqdm,
            filter=filter,
            include_sent_back_labels=include_sent_back_labels,
            label_type_in=label_type_in,
            layout=layout,
            fmt="coco",
            export_type=export_type,
            ontology_version=ontology_version,
        )

    def yolo(
        self,
        project_id: str,
        output_path: str,
        layout: SplitOption = "split",
        with_assets: Optional[bool] = True,
        disable_tqdm: Optional[bool] = False,
        filter: Optional[ExportAssetFilter] = None,
        include_sent_back_labels: Optional[bool] = None,
        label_type_in: Optional[list[LabelType]] = None,
        export_type: Optional[ExportType] = None,
        bbox_as: YoloBoundingBoxes = "box",
        ontology_version: OntologyVersionFilter = "all",
    ):
        """Export project labels in the YOLO format, the one the Kili app exports.

        The YOLO format exports annotations with normalized coordinates, in the Ultralytics
        dataset format that every YOLO version from v5 to YOLO26 reads: a data.yaml file and a
        .txt file per image. It writes a dataset per task the project's jobs give:

        - The bounding boxes' task, when the project has a bounding box job, by `bbox_as`:
          Detect, the upright box around each; OBB, their four corners, so a rotated box keeps
          its angle; or Segment, their four corners beside the polygons.
        - Segment, a polygon per polygon and semantic segmentation part, when the project has a
          polygon or semantic job.

        With `layout="split"`, each job's folder is written for its own task: Segment for a job
        with a polygon or semantic tool, its bounding boxes as polygons; the bounding boxes' task
        otherwise. With `layout="merged"` and two tasks, each dataset goes in its own folder,
        `detect/` or `obb/`, and `segment/`, beside the shared `images/`; with one task, at the
        root of the archive. Points, lines, pose and classification are not exported.

        Args:
            project_id: Identifier of the project.
            output_path: Relative or full path of the archive that will contain
                the exported data.
            layout: Layout of the exported files. "split" means there is one folder
                per job, "merged" that there is one folder with every labels.
            bbox_as: How the bounding boxes are written: `"box"`, the upright box around each, for
                Detect; `"obb"`, their four corners, for OBB; `"polygon"`, their four corners, in
                Segment.
            with_assets: Download the assets in the export.
            disable_tqdm: Disable the progress bar if True.
            filter: Optional dictionary to filter assets whose labels are exported.
                See `ExportAssetFilter` for available filter options.
            label_type_in: Optional list of label type. Exported assets should have a label
                whose type belongs to that list.
                By default, only `DEFAULT` and `REVIEW` labels are exported.
            include_sent_back_labels: If True, the export will include the labels that
                have been sent back.
            export_type: Type of export. If not specified, automatically selects the optimal type:
                - For legacy workflow projects: uses `"latest"` (single label per asset)
                - For multi-step or multi-group workflow projects: uses `"latest_from_last_step"`
                  (supports multiple annotators)

                Available options:
                - `"latest_from_last_step"`: exports the latest labels from the last workflow step
                  (uses `latestLabels` field, supports multiple annotators).
                - `"latest_from_all_steps"`: exports latest labels from all workflow steps
                - `"latest"`: exports the latest label for each asset
                  (deprecated, use `"latest_from_last_step"` instead).
                - `"normal"`: exports all labels for each asset.
            ontology_version: With ontology versioning activated for the organization, the labels
                exported by the ontology version they were made with: `"all"`, the labels of every
                version, or `"current"`, only those made with the project's current version. The
                export then holds, in `ontologies/`, the ontology of each version its labels use
                and a manifest. The manifest counts the labels of this export: with
                `export_type="normal"` on a multi-step project it holds, as the export does, the
                latest labels of each step, where an export from the app also holds the labels
                replaced on their step.

        Returns:
            Export information or None if export failed.
        """
        return self._export(
            project_id=project_id,
            output_path=output_path,
            with_assets=with_assets,
            disable_tqdm=disable_tqdm,
            filter=filter,
            include_sent_back_labels=include_sent_back_labels,
            label_type_in=label_type_in,
            layout=layout,
            bbox_as=bbox_as,
            fmt="yolo",
            export_type=export_type,
            ontology_version=ontology_version,
        )

    @deprecated(
        "kili.exports.yolo_v4() is deprecated: use kili.exports.yolo(), the YOLO format the"
        " Kili app exports.",
        category=None,
    )
    def yolo_v4(
        self,
        project_id: str,
        output_path: str,
        layout: SplitOption = "split",
        with_assets: Optional[bool] = True,
        disable_tqdm: Optional[bool] = False,
        filter: Optional[ExportAssetFilter] = None,
        include_sent_back_labels: Optional[bool] = None,
        label_type_in: Optional[list[LabelType]] = None,
        export_type: Optional[ExportType] = None,
    ):
        """Export project labels in YOLO v4 format, deprecated: use `yolo()`.

        Deprecated: `yolo()` exports the YOLO format the Kili app exports. YOLO v4 still
        works, with a `DeprecationWarning`, until a later release removes it.

        YOLO v4 format exports annotations with normalized coordinates for the Detect task:
        a classes.txt file and a .txt file per image, a box per bounding box, the upright box
        around it. It has no other task: polygons, semantic segmentations, points, lines, pose and
        classification are not exported. For segmentation, use `yolo()`.

        Args:
            project_id: Identifier of the project.
            output_path: Relative or full path of the archive that will contain
                the exported data.
            layout: Layout of the exported files. "split" means there is one folder
                per job, "merged" that there is one folder with every labels.
            with_assets: Download the assets in the export.
            disable_tqdm: Disable the progress bar if True.
            filter: Optional dictionary to filter assets whose labels are exported.
                See `ExportAssetFilter` for available filter options.
            label_type_in: Optional list of label type. Exported assets should have a label
                whose type belongs to that list.
                By default, only `DEFAULT` and `REVIEW` labels are exported.
            include_sent_back_labels: If True, the export will include the labels that
                have been sent back.
            export_type: Type of export. If not specified, automatically selects the optimal type:
                - For legacy workflow projects: uses `"latest"` (single label per asset)
                - For multi-step or multi-group workflow projects: uses `"latest_from_last_step"`
                  (supports multiple annotators)

                Available options:
                - `"latest_from_last_step"`: exports the latest labels from the last workflow step
                  (uses `latestLabels` field, supports multiple annotators).
                - `"latest_from_all_steps"`: exports latest labels from all workflow steps
                - `"latest"`: exports the latest label for each asset
                  (deprecated, use `"latest_from_last_step"` instead).
                - `"normal"`: exports all labels for each asset.

        Returns:
            Export information or None if export failed.
        """
        return self._export(
            project_id=project_id,
            output_path=output_path,
            with_assets=with_assets,
            disable_tqdm=disable_tqdm,
            filter=filter,
            include_sent_back_labels=include_sent_back_labels,
            label_type_in=label_type_in,
            layout=layout,
            fmt="yolo_v4",
            export_type=export_type,
        )

    @deprecated(
        "kili.exports.yolo_v5() is deprecated: use kili.exports.yolo(), the YOLO format the"
        " Kili app exports.",
        category=None,
    )
    def yolo_v5(
        self,
        project_id: str,
        output_path: str,
        layout: SplitOption = "split",
        with_assets: Optional[bool] = True,
        disable_tqdm: Optional[bool] = False,
        filter: Optional[ExportAssetFilter] = None,
        include_sent_back_labels: Optional[bool] = None,
        label_type_in: Optional[list[LabelType]] = None,
        export_type: Optional[ExportType] = None,
        bbox_as: YoloBoundingBoxes = "box",
    ):
        """Export project labels in YOLO v5 format, deprecated: use `yolo()`.

        Deprecated: `yolo()` exports the YOLO format the Kili app exports. YOLO v5 still
        works, with a `DeprecationWarning`, until a later release removes it.

        YOLO v5 format exports annotations with normalized coordinates, in the Ultralytics
        dataset format that every YOLO version from v5 to YOLO26 reads: a data.yaml file and a
        .txt file per image. It writes a dataset per task the project's jobs give:

        - The bounding boxes' task, when the project has a bounding box job, by `bbox_as`:
          Detect, the upright box around each; OBB, their four corners, so a rotated box keeps
          its angle; or Segment, their four corners beside the polygons.
        - Segment, a polygon per polygon and semantic segmentation part, when the project has a
          polygon or semantic job.

        With `layout="split"`, each job's folder is written for its own task: Segment for a job
        with a polygon or semantic tool, its bounding boxes as polygons; the bounding boxes' task
        otherwise. With `layout="merged"` and two tasks, each dataset goes in its own folder,
        `detect/` or `obb/`, and `segment/`, beside the shared `images/`; with one task, at the
        root of the archive. Points, lines, pose and classification are not exported.

        Args:
            project_id: Identifier of the project.
            output_path: Relative or full path of the archive that will contain
                the exported data.
            layout: Layout of the exported files. "split" means there is one folder
                per job, "merged" that there is one folder with every labels.
            bbox_as: How the bounding boxes are written: `"box"`, the upright box around each, for
                Detect; `"obb"`, their four corners, for OBB; `"polygon"`, their four corners, in
                Segment.
            with_assets: Download the assets in the export.
            disable_tqdm: Disable the progress bar if True.
            filter: Optional dictionary to filter assets whose labels are exported.
                See `ExportAssetFilter` for available filter options.
            label_type_in: Optional list of label type. Exported assets should have a label
                whose type belongs to that list.
                By default, only `DEFAULT` and `REVIEW` labels are exported.
            include_sent_back_labels: If True, the export will include the labels that
                have been sent back.
            export_type: Type of export. If not specified, automatically selects the optimal type:
                - For legacy workflow projects: uses `"latest"` (single label per asset)
                - For multi-step or multi-group workflow projects: uses `"latest_from_last_step"`
                  (supports multiple annotators)

                Available options:
                - `"latest_from_last_step"`: exports the latest labels from the last workflow step
                  (uses `latestLabels` field, supports multiple annotators).
                - `"latest_from_all_steps"`: exports latest labels from all workflow steps
                - `"latest"`: exports the latest label for each asset
                  (deprecated, use `"latest_from_last_step"` instead).
                - `"normal"`: exports all labels for each asset.

        Returns:
            Export information or None if export failed.
        """
        return self._export(
            project_id=project_id,
            output_path=output_path,
            with_assets=with_assets,
            disable_tqdm=disable_tqdm,
            filter=filter,
            include_sent_back_labels=include_sent_back_labels,
            label_type_in=label_type_in,
            layout=layout,
            bbox_as=bbox_as,
            fmt="yolo_v5",
            export_type=export_type,
        )

    @deprecated(
        "kili.exports.yolo_v7() is deprecated: use kili.exports.yolo(), the YOLO format the"
        " Kili app exports.",
        category=None,
    )
    def yolo_v7(
        self,
        project_id: str,
        output_path: str,
        layout: SplitOption = "split",
        with_assets: Optional[bool] = True,
        disable_tqdm: Optional[bool] = False,
        filter: Optional[ExportAssetFilter] = None,
        include_sent_back_labels: Optional[bool] = None,
        label_type_in: Optional[list[LabelType]] = None,
        export_type: Optional[ExportType] = None,
        bbox_as: YoloBoundingBoxes = "box",
    ):
        """Export project labels in YOLO v7 format, deprecated: use `yolo()`.

        Deprecated: `yolo()` exports the YOLO format the Kili app exports. YOLO v7 still
        works, with a `DeprecationWarning`, until a later release removes it.

        YOLO v7 format exports annotations with normalized coordinates, in the Ultralytics
        dataset format that every YOLO version from v5 to YOLO26 reads: a data.yaml file and a
        .txt file per image. It writes a dataset per task the project's jobs give:

        - The bounding boxes' task, when the project has a bounding box job, by `bbox_as`:
          Detect, the upright box around each; OBB, their four corners, so a rotated box keeps
          its angle; or Segment, their four corners beside the polygons.
        - Segment, a polygon per polygon and semantic segmentation part, when the project has a
          polygon or semantic job.

        With `layout="split"`, each job's folder is written for its own task: Segment for a job
        with a polygon or semantic tool, its bounding boxes as polygons; the bounding boxes' task
        otherwise. With `layout="merged"` and two tasks, each dataset goes in its own folder,
        `detect/` or `obb/`, and `segment/`, beside the shared `images/`; with one task, at the
        root of the archive. Points, lines, pose and classification are not exported.

        Args:
            project_id: Identifier of the project.
            output_path: Relative or full path of the archive that will contain
                the exported data.
            layout: Layout of the exported files. "split" means there is one folder
                per job, "merged" that there is one folder with every labels.
            bbox_as: How the bounding boxes are written: `"box"`, the upright box around each, for
                Detect; `"obb"`, their four corners, for OBB; `"polygon"`, their four corners, in
                Segment.
            with_assets: Download the assets in the export.
            disable_tqdm: Disable the progress bar if True.
            filter: Optional dictionary to filter assets whose labels are exported.
                See `ExportAssetFilter` for available filter options.
            label_type_in: Optional list of label type. Exported assets should have a label
                whose type belongs to that list.
                By default, only `DEFAULT` and `REVIEW` labels are exported.
            include_sent_back_labels: If True, the export will include the labels that
                have been sent back.
            export_type: Type of export. If not specified, automatically selects the optimal type:
                - For legacy workflow projects: uses `"latest"` (single label per asset)
                - For multi-step or multi-group workflow projects: uses `"latest_from_last_step"`
                  (supports multiple annotators)

                Available options:
                - `"latest_from_last_step"`: exports the latest labels from the last workflow step
                  (uses `latestLabels` field, supports multiple annotators).
                - `"latest_from_all_steps"`: exports latest labels from all workflow steps
                - `"latest"`: exports the latest label for each asset
                  (deprecated, use `"latest_from_last_step"` instead).
                - `"normal"`: exports all labels for each asset.

        Returns:
            Export information or None if export failed.
        """
        return self._export(
            project_id=project_id,
            output_path=output_path,
            with_assets=with_assets,
            disable_tqdm=disable_tqdm,
            filter=filter,
            include_sent_back_labels=include_sent_back_labels,
            label_type_in=label_type_in,
            layout=layout,
            bbox_as=bbox_as,
            fmt="yolo_v7",
            export_type=export_type,
        )

    @deprecated(
        "kili.exports.yolo_v8() is deprecated: use kili.exports.yolo(), the YOLO format the"
        " Kili app exports.",
        category=None,
    )
    def yolo_v8(
        self,
        project_id: str,
        output_path: str,
        layout: SplitOption = "split",
        with_assets: Optional[bool] = True,
        disable_tqdm: Optional[bool] = False,
        filter: Optional[ExportAssetFilter] = None,
        include_sent_back_labels: Optional[bool] = None,
        label_type_in: Optional[list[LabelType]] = None,
        export_type: Optional[ExportType] = None,
        bbox_as: YoloBoundingBoxes = "box",
    ):
        """Export project labels in YOLO v8 format, deprecated: use `yolo()`.

        Deprecated: `yolo()` exports the YOLO format the Kili app exports. YOLO v8 still
        works, with a `DeprecationWarning`, until a later release removes it.

        YOLO v8 format exports annotations with normalized coordinates, in the Ultralytics
        dataset format that every YOLO version from v5 to YOLO26 reads: a data.yaml file and a
        .txt file per image. It writes a dataset per task the project's jobs give:

        - The bounding boxes' task, when the project has a bounding box job, by `bbox_as`:
          Detect, the upright box around each; OBB, their four corners, so a rotated box keeps
          its angle; or Segment, their four corners beside the polygons.
        - Segment, a polygon per polygon and semantic segmentation part, when the project has a
          polygon or semantic job.

        With `layout="split"`, each job's folder is written for its own task: Segment for a job
        with a polygon or semantic tool, its bounding boxes as polygons; the bounding boxes' task
        otherwise. With `layout="merged"` and two tasks, each dataset goes in its own folder,
        `detect/` or `obb/`, and `segment/`, beside the shared `images/`; with one task, at the
        root of the archive. Points, lines, pose and classification are not exported.

        Args:
            project_id: Identifier of the project.
            output_path: Relative or full path of the archive that will contain
                the exported data.
            layout: Layout of the exported files. "split" means there is one folder
                per job, "merged" that there is one folder with every labels.
            bbox_as: How the bounding boxes are written: `"box"`, the upright box around each, for
                Detect; `"obb"`, their four corners, for OBB; `"polygon"`, their four corners, in
                Segment.
            with_assets: Download the assets in the export.
            disable_tqdm: Disable the progress bar if True.
            filter: Optional dictionary to filter assets whose labels are exported.
                See `ExportAssetFilter` for available filter options.
            label_type_in: Optional list of label type. Exported assets should have a label
                whose type belongs to that list.
                By default, only `DEFAULT` and `REVIEW` labels are exported.
            include_sent_back_labels: If True, the export will include the labels that
                have been sent back.
            export_type: Type of export. If not specified, automatically selects the optimal type:
                - For legacy workflow projects: uses `"latest"` (single label per asset)
                - For multi-step or multi-group workflow projects: uses `"latest_from_last_step"`
                  (supports multiple annotators)

                Available options:
                - `"latest_from_last_step"`: exports the latest labels from the last workflow step
                  (uses `latestLabels` field, supports multiple annotators).
                - `"latest_from_all_steps"`: exports latest labels from all workflow steps
                - `"latest"`: exports the latest label for each asset
                  (deprecated, use `"latest_from_last_step"` instead).
                - `"normal"`: exports all labels for each asset.

        Returns:
            Export information or None if export failed.
        """
        return self._export(
            project_id=project_id,
            output_path=output_path,
            with_assets=with_assets,
            disable_tqdm=disable_tqdm,
            filter=filter,
            include_sent_back_labels=include_sent_back_labels,
            label_type_in=label_type_in,
            layout=layout,
            bbox_as=bbox_as,
            fmt="yolo_v8",
            export_type=export_type,
        )

    def pascal_voc(
        self,
        project_id: str,
        output_path: str,
        with_assets: Optional[bool] = True,
        disable_tqdm: Optional[bool] = False,
        filter: Optional[ExportAssetFilter] = None,
        include_sent_back_labels: Optional[bool] = None,
        label_type_in: Optional[list[LabelType]] = None,
        export_type: Optional[ExportType] = None,
        ontology_version: OntologyVersionFilter = "all",
    ):
        """Export project labels in Pascal VOC format.

        Pascal VOC format exports annotations in XML format with pixel coordinates,
        suitable for object detection tasks. Each image has a corresponding XML file
        with bounding box annotations in the Pascal VOC XML schema. Polygons and semantic
        segmentations are not exported: Pascal VOC holds rectangles only.

        Args:
            project_id: Identifier of the project.
            output_path: Relative or full path of the archive that will contain
                the exported data.
            with_assets: Download the assets in the export.
            disable_tqdm: Disable the progress bar if True.
            filter: Optional dictionary to filter assets whose labels are exported.
                See `ExportAssetFilter` for available filter options.
            label_type_in: Optional list of label type. Exported assets should have a label
                whose type belongs to that list.
                By default, only `DEFAULT` and `REVIEW` labels are exported.
            include_sent_back_labels: If True, the export will include the labels that
                have been sent back.
            export_type: Type of export. If not specified, automatically selects the optimal type:
                - For legacy workflow projects: uses `"latest"` (single label per asset)
                - For multi-step or multi-group workflow projects: uses `"latest_from_last_step"`
                  (supports multiple annotators)

                Available options:
                - `"latest_from_last_step"`: exports the latest labels from the last workflow step
                  (uses `latestLabels` field, supports multiple annotators).
                - `"latest_from_all_steps"`: exports latest labels from all workflow steps
                - `"latest"`: exports the latest label for each asset
                  (deprecated, use `"latest_from_last_step"` instead).
                - `"normal"`: exports all labels for each asset.
            ontology_version: With ontology versioning activated for the organization, the labels
                exported by the ontology version they were made with: `"all"`, the labels of every
                version, or `"current"`, only those made with the project's current version. The
                export then holds, in `ontologies/`, the ontology of each version its labels use
                and a manifest. The manifest counts the labels of this export: with
                `export_type="normal"` on a multi-step project it holds, as the export does, the
                latest labels of each step, where an export from the app also holds the labels
                replaced on their step.

        Returns:
            Export information or None if export failed.
        """
        return self._export(
            project_id=project_id,
            output_path=output_path,
            with_assets=with_assets,
            disable_tqdm=disable_tqdm,
            filter=filter,
            include_sent_back_labels=include_sent_back_labels,
            label_type_in=label_type_in,
            layout="merged",
            fmt="pascal_voc",
            export_type=export_type,
            ontology_version=ontology_version,
        )

    def geojson(
        self,
        project_id: str,
        output_path: str,
        with_assets: Optional[bool] = True,
        disable_tqdm: Optional[bool] = False,
        filter: Optional[ExportAssetFilter] = None,
        include_sent_back_labels: Optional[bool] = None,
        label_type_in: Optional[list[LabelType]] = None,
        export_type: Optional[ExportType] = None,
        ontology_version: OntologyVersionFilter = "all",
    ):
        """Export project labels in GeoJSON format.

        GeoJSON format exports annotations with latitude/longitude coordinates,
        suitable for geospatial object detection tasks. This format is compatible
        with IMAGE and GEOSPATIAL project types.

        Args:
            project_id: Identifier of the project.
            output_path: Relative or full path of the archive that will contain
                the exported data.
            with_assets: Download the assets in the export.
            disable_tqdm: Disable the progress bar if True.
            filter: Optional dictionary to filter assets whose labels are exported.
                See `ExportAssetFilter` for available filter options.
            label_type_in: Optional list of label type. Exported assets should have a label
                whose type belongs to that list.
                By default, only `DEFAULT` and `REVIEW` labels are exported.
            include_sent_back_labels: If True, the export will include the labels that
                have been sent back.
            export_type: Type of export. If not specified, automatically selects the optimal type:
                - For legacy workflow projects: uses `"latest"` (single label per asset)
                - For multi-step or multi-group workflow projects: uses `"latest_from_last_step"`
                  (supports multiple annotators)

                Available options:
                - `"latest_from_last_step"`: exports the latest labels from the last workflow step
                  (uses `latestLabels` field, supports multiple annotators).
                - `"latest_from_all_steps"`: exports latest labels from all workflow steps
                - `"latest"`: exports the latest label for each asset
                  (deprecated, use `"latest_from_last_step"` instead).
                - `"normal"`: exports all labels for each asset.
            ontology_version: With ontology versioning activated for the organization, the labels
                exported by the ontology version they were made with: `"all"`, the labels of every
                version, or `"current"`, only those made with the project's current version. The
                export then holds, in `ontologies/`, the ontology of each version its labels use
                and a manifest. The manifest counts the labels of this export: with
                `export_type="normal"` on a multi-step project it holds, as the export does, the
                latest labels of each step, where an export from the app also holds the labels
                replaced on their step.

        Returns:
            Export information or None if export failed.
        """
        return self._export(
            project_id=project_id,
            output_path=output_path,
            with_assets=with_assets,
            disable_tqdm=disable_tqdm,
            filter=filter,
            include_sent_back_labels=include_sent_back_labels,
            label_type_in=label_type_in,
            layout="merged",
            fmt="geojson",
            export_type=export_type,
            ontology_version=ontology_version,
        )

    @typechecked
    def dataframe(
        self,
        project_id: str,
        label_fields: ListOrTuple[str] = (
            "author.email",
            "author.id",
            "createdAt",
            "id",
            "labelType",
        ),
        asset_fields: ListOrTuple[str] = ("externalId",),
    ) -> "pd.DataFrame":
        """Export project labels as a pandas DataFrame.

        This method returns label metadata in a structured pandas DataFrame format,
        making it easy to analyze and manipulate label data using pandas operations.
        Unlike file-based export methods, this returns the data directly in memory.

        Args:
            project_id: Identifier of the project.
            label_fields: All the fields to request among the possible fields for the labels.
                See [the documentation](https://api-docs.kili-technology.com/types/objects/label)
                for all possible fields.
            asset_fields: All the fields to request among the possible fields for the assets.
                See [the documentation](https://api-docs.kili-technology.com/types/objects/asset)
                for all possible fields.

        Returns:
            A pandas DataFrame containing the labels with the requested fields.

        Examples:
            >>> # Export labels with default fields
            >>> df = kili.exports.dataframe(project_id="project_id")

            >>> # Export labels with custom fields
            >>> df = kili.exports.dataframe(
            ...     project_id="project_id",
            ...     label_fields=["author.email", "id", "labelType", "createdAt", "jsonResponse"],
            ...     asset_fields=["externalId", "id", "content"]
            ... )

            >>> # Analyze label data with pandas
            >>> df.groupby("labelType").size()
            >>> df[df["author.email"] == "user@example.com"]
        """
        return self._client.export_labels_as_df(
            project_id=project_id,
            fields=label_fields,
            asset_fields=asset_fields,
        )

    def _export(
        self,
        *,
        annotation_modifier: Optional[CocoAnnotationModifier] = None,
        disable_tqdm: Optional[bool] = None,
        output_path: str,
        filter: Optional[ExportAssetFilter] = None,
        fmt: LabelFormat,
        include_sent_back_labels: Optional[bool] = None,
        label_type_in: Optional[list[LabelType]],
        layout: SplitOption = "split",
        normalized_coordinates: Optional[bool] = None,
        project_id: str,
        single_file: bool = False,
        with_assets: Optional[bool] = True,
        export_type: Optional[ExportType] = None,
        bbox_as: YoloBoundingBoxes = "box",
        ontology_version: OntologyVersionFilter = "all",
    ) -> Optional[list[dict[str, Union[list[str], str]]]]:
        """Export the project labels with the requested format into the requested output path.

        Args:
            project_id: Identifier of the project.
            output_path: Relative or full path of the archive that will contain
                the exported data.
            fmt: Format of the exported labels.
            layout: Layout of the exported files. "split" means there is one folder
                per job, "merged" that there is one folder with every labels.
            single_file: Layout of the exported labels. Single file mode is
                only available for some specific formats (COCO and Kili).
            disable_tqdm: Disable the progress bar if True.
            with_assets: Download the assets in the export.
            annotation_modifier: (For COCO export only) function that takes the COCO annotation, the
                COCO image, and the Kili annotation, and should return an updated COCO annotation.
            filter: Optional dictionary to filter assets whose labels are exported.
                See `ExportAssetFilter` for available filter options.
            normalized_coordinates: This parameter is only effective on the Kili (a.k.a raw) format.
                If True, the coordinates of the `(x, y)` vertices are normalized between 0 and 1.
                If False, the json response will contain additional fields with coordinates in
                absolute values, that is, in pixels.
                On a `GEOSPATIAL` project labeled in image pixel coordinates the absolute values
                are the default, since they are what that mode exists for: `None` and `False` both
                add them, and only `True` leaves the fractions alone.
            label_type_in: Optional list of label type. Exported assets should have a label
                whose type belongs to that list.
                By default, only `DEFAULT` and `REVIEW` labels are exported.
            include_sent_back_labels: If True, the export will include the labels that have been sent back.
            bbox_as: (For YOLO only) how the bounding boxes are written: `"box"`, for Detect;
                `"obb"`, for OBB; `"polygon"`, in Segment.
            ontology_version: With ontology versioning activated for the organization, the labels
                exported by the ontology version they were made with: `"all"`, the labels of every
                version, or `"current"`, only those made with the project's current version. The
                export then holds, in `ontologies/`, the ontology of each version its labels use
                and a manifest. The manifest counts the labels of this export: with
                `export_type="normal"` on a multi-step project it holds, as the export does, the
                latest labels of each step, where an export from the app also holds the labels
                replaced on their step.

        Returns:
            Export information or None if export failed.

        Examples:
            >>> # Export all labels in COCO format
            >>> kili.exports.coco(
            ...     project_id="my_project",
            ...     output_path="export.zip",
            ... )

            >>> # Export labels for specific assets
            >>> kili.exports.kili(
            ...     project_id="my_project",
            ...     output_path="filtered_export.zip",
            ...     filter={"external_id_strictly_in": ["batch_1"]},
            ... )
        """
        workflow_version = self._get_workflow_version(project_id)

        if export_type is None:
            export_type = self._get_optimal_export_type(workflow_version)
        else:
            self._validate_export_type_compatibility(workflow_version, export_type)

        asset_filter_kwargs = dict(filter) if filter else {}
        return self._client.export_labels(
            project_id=project_id,
            filename=output_path,
            fmt=fmt,
            layout=layout,
            single_file=single_file,
            disable_tqdm=disable_tqdm,
            with_assets=bool(with_assets),
            annotation_modifier=annotation_modifier,
            asset_filter_kwargs=asset_filter_kwargs,
            normalized_coordinates=normalized_coordinates,
            label_type_in=list(label_type_in) if label_type_in else None,
            include_sent_back_labels=include_sent_back_labels,
            export_type=export_type,
            bbox_as=bbox_as,
            ontology_version=ontology_version,
        )
