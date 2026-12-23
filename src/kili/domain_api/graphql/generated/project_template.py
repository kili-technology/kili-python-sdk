from typing import Any, Optional

from pydantic import Field

from .base_model import BaseModel
from .enums import InputType


class ProjectTemplate(BaseModel):
    projects: list["ProjectTemplateProjects"]


class ProjectTemplateProjects(BaseModel):
    id: str
    input_type: InputType = Field(alias="inputType")
    json_interface: Optional[str] = Field(alias="jsonInterface")
    instructions: Optional[str]
    geospatial_settings: Optional[Any] = Field(alias="geospatialSettings")


ProjectTemplate.model_rebuild()
