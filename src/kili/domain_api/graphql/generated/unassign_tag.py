from pydantic import Field

from .base_model import BaseModel


class UnassignTag(BaseModel):
    uncheck_tag: "UnassignTagUncheckTag" = Field(alias="uncheckTag")


class UnassignTagUncheckTag(BaseModel):
    id: str


UnassignTag.model_rebuild()
