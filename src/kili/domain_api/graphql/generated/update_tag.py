from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class UpdateTag(BaseModel):
    update_tag: "UpdateTagUpdateTag" = Field(alias="updateTag")


class UpdateTagUpdateTag(BaseModel):
    updated_tag: "UpdateTagUpdateTagUpdatedTag" = Field(alias="updatedTag")


class UpdateTagUpdateTagUpdatedTag(BaseModel):
    id: str
    label: str
    color: Optional[str]


UpdateTag.model_rebuild()
UpdateTagUpdateTag.model_rebuild()
