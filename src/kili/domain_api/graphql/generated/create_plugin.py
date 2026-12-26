from pydantic import Field

from .base_model import BaseModel


class CreatePlugin(BaseModel):
    create_plugin: str = Field(alias="createPlugin")
