from pydantic import Field

from .base_model import BaseModel


class UpdatePluginRunner(BaseModel):
    update_plugin_runner: str = Field(alias="updatePluginRunner")
