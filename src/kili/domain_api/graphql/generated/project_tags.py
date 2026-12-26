from pydantic import Field

from .base_model import BaseModel


class ProjectTags(BaseModel):
    list_tags_by_project: list["ProjectTagsListTagsByProject"] = Field(
        alias="listTagsByProject"
    )


class ProjectTagsListTagsByProject(BaseModel):
    id: str
    label: str


ProjectTags.model_rebuild()
