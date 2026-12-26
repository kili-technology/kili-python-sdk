from typing import Any, Optional

from pydantic import Field

from .base_model import BaseModel
from .enums import InputType


class ExportProject(BaseModel):
    projects: list["ExportProjectProjects"]


class ExportProjectProjects(BaseModel):
    id: str
    title: Optional[str]
    description: Optional[str]
    input_type: InputType = Field(alias="inputType")
    json_interface: Optional[str] = Field(alias="jsonInterface")
    geospatial_settings: Optional[Any] = Field(alias="geospatialSettings")
    data_connections: Optional[
        list[Optional["ExportProjectProjectsDataConnections"]]
    ] = Field(alias="dataConnections")


class ExportProjectProjectsDataConnections(BaseModel):
    id: str


ExportProject.model_rebuild()
ExportProjectProjects.model_rebuild()
