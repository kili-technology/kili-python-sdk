from pydantic import Field

from .base_model import BaseModel


class DeactivatePlugin(BaseModel):
    deactivate_plugin_on_project: str = Field(alias="deactivatePluginOnProject")
