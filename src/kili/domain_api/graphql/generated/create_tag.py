from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class CreateTag(BaseModel):
    create_tag: "CreateTagCreateTag" = Field(alias="createTag")


class CreateTagCreateTag(BaseModel):
    id: str
    label: str
    color: Optional[str]


CreateTag.model_rebuild()
