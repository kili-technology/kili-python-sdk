from pydantic import Field

from .base_model import BaseModel


class CountProjects(BaseModel):
    count_projects: int = Field(alias="countProjects")
