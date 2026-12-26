from typing import Optional

from pydantic import Field

from .base_model import BaseModel
from .enums import InputType


class ProjectMediaSource(BaseModel):
    projects: list["ProjectMediaSourceProjects"]


class ProjectMediaSourceProjects(BaseModel):
    id: str
    input_type: InputType = Field(alias="inputType")
    data_connections: Optional[
        list[Optional["ProjectMediaSourceProjectsDataConnections"]]
    ] = Field(alias="dataConnections")


class ProjectMediaSourceProjectsDataConnections(BaseModel):
    id: str


ProjectMediaSource.model_rebuild()
ProjectMediaSourceProjects.model_rebuild()
