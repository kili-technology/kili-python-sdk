from typing import Optional

from pydantic import Field

from .base_model import BaseModel
from .enums import StepType


class EditProjectWorkflow(BaseModel):
    edit_project_workflow_settings: "EditProjectWorkflowEditProjectWorkflowSettings" = (
        Field(alias="editProjectWorkflowSettings")
    )


class EditProjectWorkflowEditProjectWorkflowSettings(BaseModel):
    enforce_step_separation: bool = Field(alias="enforceStepSeparation")
    steps: Optional[list["EditProjectWorkflowEditProjectWorkflowSettingsSteps"]]


class EditProjectWorkflowEditProjectWorkflowSettingsSteps(BaseModel):
    id: str
    name: str
    type_: StepType = Field(alias="type")


EditProjectWorkflow.model_rebuild()
EditProjectWorkflowEditProjectWorkflowSettings.model_rebuild()
