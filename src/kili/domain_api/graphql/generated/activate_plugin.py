from pydantic import Field

from .base_model import BaseModel


class ActivatePlugin(BaseModel):
    activate_plugin_on_project: str = Field(alias="activatePluginOnProject")
