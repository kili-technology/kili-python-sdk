from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class ProjectDataConnections(BaseModel):
    projects: list["ProjectDataConnectionsProjects"]


class ProjectDataConnectionsProjects(BaseModel):
    id: str
    data_connections: Optional[
        list[Optional["ProjectDataConnectionsProjectsDataConnections"]]
    ] = Field(alias="dataConnections")


class ProjectDataConnectionsProjectsDataConnections(BaseModel):
    id: str


ProjectDataConnections.model_rebuild()
ProjectDataConnectionsProjects.model_rebuild()
