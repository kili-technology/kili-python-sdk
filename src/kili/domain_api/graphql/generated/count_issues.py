from pydantic import Field

from .base_model import BaseModel


class CountIssues(BaseModel):
    count_issues: int = Field(alias="countIssues")
