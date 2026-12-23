from pydantic import Field

from .base_model import BaseModel


class AssignTag(BaseModel):
    check_tag: "AssignTagCheckTag" = Field(alias="checkTag")


class AssignTagCheckTag(BaseModel):
    id: str


AssignTag.model_rebuild()
