from pydantic import Field

from .base_model import BaseModel


class DeletePlugin(BaseModel):
    delete_plugin: str = Field(alias="deletePlugin")
