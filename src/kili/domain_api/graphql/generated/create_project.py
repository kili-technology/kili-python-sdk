from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class CreateProject(BaseModel):
    create_project: Optional["CreateProjectCreateProject"] = Field(
        alias="createProject"
    )


class CreateProjectCreateProject(BaseModel):
    id: str


CreateProject.model_rebuild()
