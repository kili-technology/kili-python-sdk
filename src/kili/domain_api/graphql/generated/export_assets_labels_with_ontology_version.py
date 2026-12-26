from datetime import datetime
from typing import Any, Optional

from pydantic import Field

from .base_model import BaseModel
from .enums import LabelType, Status


class ExportAssetsLabelsWithOntologyVersion(BaseModel):
    assets: list["ExportAssetsLabelsWithOntologyVersionAssets"]


class ExportAssetsLabelsWithOntologyVersionAssets(BaseModel):
    id: str
    external_id: Optional[str] = Field(alias="externalId")
    content: str
    json_content: Optional[str] = Field(alias="jsonContent")
    json_metadata: Optional[str] = Field(alias="jsonMetadata")
    status: Status
    page_resolutions: Optional[
        list["ExportAssetsLabelsWithOntologyVersionAssetsPageResolutions"]
    ] = Field(alias="pageResolutions")
    resolution: Optional["ExportAssetsLabelsWithOntologyVersionAssetsResolution"]
    geospatial_export_metadata: Optional[Any] = Field(
        alias="geospatialExportMetadata", default=None
    )
    labels: list["ExportAssetsLabelsWithOntologyVersionAssetsLabels"]


class ExportAssetsLabelsWithOntologyVersionAssetsPageResolutions(BaseModel):
    page_number: int = Field(alias="pageNumber")
    height: int
    width: int
    rotation: Optional[int]


class ExportAssetsLabelsWithOntologyVersionAssetsResolution(BaseModel):
    height: int
    width: int


class ExportAssetsLabelsWithOntologyVersionAssetsLabels(BaseModel):
    id: str
    author: "ExportAssetsLabelsWithOntologyVersionAssetsLabelsAuthor"
    json_response: str = Field(alias="jsonResponse")
    json_response_url: Optional[str] = Field(alias="jsonResponseUrl", default=None)
    annotations_scalar: Optional[list[Any]] = Field(
        alias="annotationsScalar", default=None
    )
    created_at: datetime = Field(alias="createdAt")
    is_last_for_step: bool = Field(alias="isLastForStep")
    is_latest_label_for_user: bool = Field(alias="isLatestLabelForUser")
    is_sent_back_to_queue: Optional[bool] = Field(alias="isSentBackToQueue")
    label_type: LabelType = Field(alias="labelType")
    model_name: Optional[str] = Field(alias="modelName")
    recorded_ontology_version: Optional[int] = Field(alias="recordedOntologyVersion")


class ExportAssetsLabelsWithOntologyVersionAssetsLabelsAuthor(BaseModel):
    id: str
    email: str
    firstname: Optional[str]
    lastname: Optional[str]


ExportAssetsLabelsWithOntologyVersion.model_rebuild()
ExportAssetsLabelsWithOntologyVersionAssets.model_rebuild()
ExportAssetsLabelsWithOntologyVersionAssetsLabels.model_rebuild()
