from datetime import datetime
from typing import Any, Optional

from pydantic import Field

from .base_model import BaseModel
from .enums import LabelType, Status


class ExportAssetsLatestLabelWithOntologyVersion(BaseModel):
    assets: list["ExportAssetsLatestLabelWithOntologyVersionAssets"]


class ExportAssetsLatestLabelWithOntologyVersionAssets(BaseModel):
    id: str
    external_id: Optional[str] = Field(alias="externalId")
    content: str
    json_content: Optional[str] = Field(alias="jsonContent")
    json_metadata: Optional[str] = Field(alias="jsonMetadata")
    status: Status
    page_resolutions: Optional[
        list["ExportAssetsLatestLabelWithOntologyVersionAssetsPageResolutions"]
    ] = Field(alias="pageResolutions")
    resolution: Optional["ExportAssetsLatestLabelWithOntologyVersionAssetsResolution"]
    geospatial_export_metadata: Optional[Any] = Field(
        alias="geospatialExportMetadata", default=None
    )
    latest_label: Optional[
        "ExportAssetsLatestLabelWithOntologyVersionAssetsLatestLabel"
    ] = Field(alias="latestLabel")


class ExportAssetsLatestLabelWithOntologyVersionAssetsPageResolutions(BaseModel):
    page_number: int = Field(alias="pageNumber")
    height: int
    width: int
    rotation: Optional[int]


class ExportAssetsLatestLabelWithOntologyVersionAssetsResolution(BaseModel):
    height: int
    width: int


class ExportAssetsLatestLabelWithOntologyVersionAssetsLatestLabel(BaseModel):
    id: str
    author: "ExportAssetsLatestLabelWithOntologyVersionAssetsLatestLabelAuthor"
    json_response: str = Field(alias="jsonResponse")
    json_response_url: Optional[str] = Field(alias="jsonResponseUrl", default=None)
    annotations_scalar: Optional[list[Any]] = Field(
        alias="annotationsScalar", default=None
    )
    created_at: datetime = Field(alias="createdAt")
    is_latest_label_for_user: bool = Field(alias="isLatestLabelForUser")
    is_sent_back_to_queue: Optional[bool] = Field(alias="isSentBackToQueue")
    label_type: LabelType = Field(alias="labelType")
    model_name: Optional[str] = Field(alias="modelName")
    recorded_ontology_version: Optional[int] = Field(alias="recordedOntologyVersion")


class ExportAssetsLatestLabelWithOntologyVersionAssetsLatestLabelAuthor(BaseModel):
    id: str
    email: str
    firstname: Optional[str]
    lastname: Optional[str]


ExportAssetsLatestLabelWithOntologyVersion.model_rebuild()
ExportAssetsLatestLabelWithOntologyVersionAssets.model_rebuild()
ExportAssetsLatestLabelWithOntologyVersionAssetsLatestLabel.model_rebuild()
