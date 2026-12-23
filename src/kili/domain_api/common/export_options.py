"""What an export of labels is asked: its format, the labels and the assets it takes."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Optional

from kili_formats.layout import OntologyVersionFilter, YoloBoundingBoxes

from kili.domain_api.common.asset_filters import AssetFilter
from kili.domain_api.graphql.generated.enums import LabelType
from kili.domain_api.graphql.generated.input_types import AssetWhere

__all__ = [
    "DEFAULT_LABEL_TYPES",
    "DEPRECATED_YOLO_FORMATS",
    "CocoAnnotationModifier",
    "ExportOptions",
    "ExportType",
    "LabelFormat",
    "OntologyVersionFilter",
    "SplitOption",
    "YoloBoundingBoxes",
    "YoloFormat",
    "export_filter",
    "export_label_types",
]

ExportType = Literal["latest", "latest_from_last_step", "latest_from_all_steps", "normal"]
SplitOption = Literal["split", "merged"]
YoloFormat = Literal["yolo", "yolo_v4", "yolo_v5", "yolo_v7", "yolo_v8"]
LabelFormat = Literal["kili", "coco", "pascal_voc", "geojson", YoloFormat]

# the YOLO formats before "yolo", the one the Kili app exports
DEPRECATED_YOLO_FORMATS = ("yolo_v4", "yolo_v5", "yolo_v7", "yolo_v8")

DEFAULT_LABEL_TYPES = (LabelType.DEFAULT, LabelType.REVIEW)

CocoAnnotationModifier = Callable[[dict[str, Any], dict[str, Any], dict[str, Any]], dict[str, Any]]
"""Changes a COCO annotation before it is written.

It is given the annotation, the COCO image it is on and the Kili annotation it comes from, the
three as the dicts their formats define, and returns the annotation to write.
"""


@dataclass(frozen=True)
class ExportOptions:  # pylint: disable=too-many-instance-attributes
    """An export to make.

    Attributes:
        project_id: the project.
        where: the assets to export.
        label_format: the format of the labels.
        export_type: the labels of an asset to export.
        label_types: the types of the labels to export.
        output_file: the archive to write.
        with_assets: whether the media of the assets are downloaded into the archive.
        include_sent_back_labels: whether the labels sent back to the queue are exported.
        split_option: one dataset per job, or a single one.
        single_file: in the Kili format, one file for all the assets.
        normalized_coordinates: in the Kili format, the coordinates to write.
        annotation_modifier: in the COCO format, changes each annotation.
        bbox_as: in the YOLO formats, how the bounding boxes are written.
        ontology_version: the labels to keep, by the ontology version they were made with.
    """

    project_id: str
    where: AssetWhere
    label_format: LabelFormat
    export_type: ExportType
    label_types: tuple[LabelType, ...]
    output_file: Path
    with_assets: bool
    include_sent_back_labels: bool = True
    split_option: SplitOption = "split"
    single_file: bool = False
    normalized_coordinates: Optional[bool] = None
    annotation_modifier: Optional[CocoAnnotationModifier] = None
    bbox_as: YoloBoundingBoxes = "box"
    ontology_version: OntologyVersionFilter = "all"


def export_label_types(label_type_in: Optional[Sequence[LabelType]]) -> tuple[LabelType, ...]:
    """The types of the labels an export takes: the ones asked for, else the ones made by hand."""
    return DEFAULT_LABEL_TYPES if label_type_in is None else tuple(label_type_in)


def export_filter(
    asset_filter: Optional[AssetFilter], label_types: Sequence[LabelType]
) -> AssetFilter:
    """The assets an export takes: the ones of the filter that have a label of a type to export.

    Raises:
        ValueError: the filter gives label types, which are an argument of the export.
    """
    options = asset_filter.copy() if asset_filter else AssetFilter()
    if options.get("label_type_in") is not None:
        raise ValueError(
            "Filter label_type_in given: give the types of the labels to export in the"
            " `label_type_in` argument of the export instead."
        )
    options["label_type_in"] = list(label_types)
    return options
