from datetime import datetime
from typing import Any, Optional

from pydantic import Field

from .base_model import BaseModel
from .enums import LabelType, Status


class ExportAssetsLatestLabels(BaseModel):
    assets: list["ExportAssetsLatestLabelsAssets"]


class ExportAssetsLatestLabelsAssets(BaseModel):
    id: str
    external_id: Optional[str] = Field(alias="externalId")
    content: str
    json_content: Optional[str] = Field(alias="jsonContent")
    json_metadata: Optional[str] = Field(alias="jsonMetadata")
    status: Status
    page_resolutions: Optional[
        list["ExportAssetsLatestLabelsAssetsPageResolutions"]
    ] = Field(alias="pageResolutions")
    resolution: Optional["ExportAssetsLatestLabelsAssetsResolution"]
    geospatial_export_metadata: Optional[Any] = Field(
        alias="geospatialExportMetadata", default=None
    )
    latest_labels: list["ExportAssetsLatestLabelsAssetsLatestLabels"] = Field(
        alias="latestLabels"
    )


class ExportAssetsLatestLabelsAssetsPageResolutions(BaseModel):
    page_number: int = Field(alias="pageNumber")
    height: int
    width: int
    rotation: Optional[int]


class ExportAssetsLatestLabelsAssetsResolution(BaseModel):
    height: int
    width: int


class ExportAssetsLatestLabelsAssetsLatestLabels(BaseModel):
    id: str
    author: "ExportAssetsLatestLabelsAssetsLatestLabelsAuthor"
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


class ExportAssetsLatestLabelsAssetsLatestLabelsAuthor(BaseModel):
    id: str
    email: str
    firstname: Optional[str]
    lastname: Optional[str]


ExportAssetsLatestLabels.model_rebuild()
ExportAssetsLatestLabelsAssets.model_rebuild()
ExportAssetsLatestLabelsAssetsLatestLabels.model_rebuild()
