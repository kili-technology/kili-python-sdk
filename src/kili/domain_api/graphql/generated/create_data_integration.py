from typing import Optional

from pydantic import Field

from .base_model import BaseModel
from .enums import DataIntegrationPlatform, DataIntegrationStatus


class CreateDataIntegration(BaseModel):
    create_data_integration: "CreateDataIntegrationCreateDataIntegration" = Field(
        alias="createDataIntegration"
    )


class CreateDataIntegrationCreateDataIntegration(BaseModel):
    id: str
    name: str
    platform: DataIntegrationPlatform
    status: DataIntegrationStatus
    allowed_paths: Optional[list[str]] = Field(alias="allowedPaths")
    allowed_projects: Optional[list[str]] = Field(alias="allowedProjects")
    include_root_files: Optional[bool] = Field(alias="includeRootFiles")
    internal_processing_authorized: Optional[bool] = Field(
        alias="internalProcessingAuthorized"
    )


CreateDataIntegration.model_rebuild()
