from pydantic import Field

from .base_model import BaseModel


class PluginRunnerStatus(BaseModel):
    get_plugin_runner_status: str = Field(alias="getPluginRunnerStatus")
