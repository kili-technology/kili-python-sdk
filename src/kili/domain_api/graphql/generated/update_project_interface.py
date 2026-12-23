from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class UpdateProjectInterface(BaseModel):
    update_properties_in_project: Optional[
        "UpdateProjectInterfaceUpdatePropertiesInProject"
    ] = Field(alias="updatePropertiesInProject")


class UpdateProjectInterfaceUpdatePropertiesInProject(BaseModel):
    id: str
    json_interface: Optional[str] = Field(alias="jsonInterface")


UpdateProjectInterface.model_rebuild()
