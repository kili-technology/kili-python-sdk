from typing import Optional

from pydantic import Field

from .base_model import BaseModel
from .enums import StepType, WorkflowVersion


class ProjectWorkflow(BaseModel):
    projects: list["ProjectWorkflowProjects"]


class ProjectWorkflowProjects(BaseModel):
    id: str
    workflow_version: Optional[WorkflowVersion] = Field(alias="workflowVersion")
    enforce_step_separation: Optional[bool] = Field(alias="enforceStepSeparation")
    steps: list["ProjectWorkflowProjectsSteps"]
    step_groups: list["ProjectWorkflowProjectsStepGroups"] = Field(alias="stepGroups")


class ProjectWorkflowProjectsSteps(BaseModel):
    id: str
    name: str
    type_: StepType = Field(alias="type")
    step_group_id: str = Field(alias="stepGroupId")
    send_back_step_id: Optional[str] = Field(alias="sendBackStepId")
    consensus_coverage: Optional[int] = Field(alias="consensusCoverage")
    number_of_expected_labels_for_consensus: Optional[int] = Field(
        alias="numberOfExpectedLabelsForConsensus"
    )
    step_coverage: Optional[int] = Field(alias="stepCoverage")
    assignees: list["ProjectWorkflowProjectsStepsAssignees"]


class ProjectWorkflowProjectsStepsAssignees(BaseModel):
    id: str
    email: str


class ProjectWorkflowProjectsStepGroups(BaseModel):
    id: str
    name: str


ProjectWorkflow.model_rebuild()
ProjectWorkflowProjects.model_rebuild()
ProjectWorkflowProjectsSteps.model_rebuild()
