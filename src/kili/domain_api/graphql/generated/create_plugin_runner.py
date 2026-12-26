from pydantic import Field

from .base_model import BaseModel


class CreatePluginRunner(BaseModel):
    create_plugin_runner: str = Field(alias="createPluginRunner")
