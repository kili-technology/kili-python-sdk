from pydantic import Field

from .base_model import BaseModel


class CreateIssues(BaseModel):
    create_issues: list["CreateIssuesCreateIssues"] = Field(alias="createIssues")


class CreateIssuesCreateIssues(BaseModel):
    id: str


CreateIssues.model_rebuild()
