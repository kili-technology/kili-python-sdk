from typing import Optional

from pydantic import Field

from .base_model import BaseModel
from .enums import WorkflowVersion


class ProjectSteps(BaseModel):
    projects: list["ProjectStepsProjects"]


class ProjectStepsProjects(BaseModel):
    id: str
    workflow_version: Optional[WorkflowVersion] = Field(alias="workflowVersion")
    steps: list["ProjectStepsProjectsSteps"]


class ProjectStepsProjectsSteps(BaseModel):
    id: str
    name: str


ProjectSteps.model_rebuild()
ProjectStepsProjects.model_rebuild()
