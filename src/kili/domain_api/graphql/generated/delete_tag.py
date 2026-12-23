from pydantic import Field

from .base_model import BaseModel


class DeleteTag(BaseModel):
    delete_tag: bool = Field(alias="deleteTag")
