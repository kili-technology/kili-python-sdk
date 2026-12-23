from typing import Optional

from pydantic import Field

from .base_model import BaseModel
from .enums import InputType, WorkflowVersion


class ProjectCopySource(BaseModel):
    projects: list["ProjectCopySourceProjects"]


class ProjectCopySourceProjects(BaseModel):
    id: str
    title: Optional[str]
    input_type: InputType = Field(alias="inputType")
    workflow_version: Optional[WorkflowVersion] = Field(alias="workflowVersion")


ProjectCopySource.model_rebuild()
