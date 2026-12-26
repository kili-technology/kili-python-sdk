from typing import Optional

from pydantic import Field

from .base_model import BaseModel
from .enums import IssueStatus


class UpdateIssue(BaseModel):
    update_properties_in_issue: Optional["UpdateIssueUpdatePropertiesInIssue"] = Field(
        alias="updatePropertiesInIssue"
    )


class UpdateIssueUpdatePropertiesInIssue(BaseModel):
    id: str
    status: IssueStatus


UpdateIssue.model_rebuild()
