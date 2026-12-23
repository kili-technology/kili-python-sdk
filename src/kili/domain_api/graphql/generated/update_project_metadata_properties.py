from typing import Any, Optional

from pydantic import Field

from .base_model import BaseModel


class UpdateProjectMetadataProperties(BaseModel):
    update_properties_in_project: Optional[
        "UpdateProjectMetadataPropertiesUpdatePropertiesInProject"
    ] = Field(alias="updatePropertiesInProject")


class UpdateProjectMetadataPropertiesUpdatePropertiesInProject(BaseModel):
    id: str
    metadata_properties: Any = Field(alias="metadataProperties")


UpdateProjectMetadataProperties.model_rebuild()
