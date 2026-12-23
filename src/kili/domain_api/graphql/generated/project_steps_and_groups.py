from typing import Optional

from pydantic import Field

from .base_model import BaseModel
from .enums import WorkflowVersion


class ProjectStepsAndGroups(BaseModel):
    projects: list["ProjectStepsAndGroupsProjects"]


class ProjectStepsAndGroupsProjects(BaseModel):
    id: str
    workflow_version: Optional[WorkflowVersion] = Field(alias="workflowVersion")
    steps: list["ProjectStepsAndGroupsProjectsSteps"]
    step_groups: list["ProjectStepsAndGroupsProjectsStepGroups"] = Field(
        alias="stepGroups"
    )


class ProjectStepsAndGroupsProjectsSteps(BaseModel):
    id: str
    name: str
    step_group_id: str = Field(alias="stepGroupId")


class ProjectStepsAndGroupsProjectsStepGroups(BaseModel):
    id: str
    name: str


ProjectStepsAndGroups.model_rebuild()
ProjectStepsAndGroupsProjects.model_rebuild()
