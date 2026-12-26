from datetime import datetime

from pydantic import Field

from .base_model import BaseModel
from .enums import LogType


class PluginBuildErrors(BaseModel):
    get_plugin_build_errors: list["PluginBuildErrorsGetPluginBuildErrors"] = Field(
        alias="getPluginBuildErrors"
    )


class PluginBuildErrorsGetPluginBuildErrors(BaseModel):
    content: str
    log_type: LogType = Field(alias="logType")
    created_at: datetime = Field(alias="createdAt")
    plugin_name: str = Field(alias="pluginName")


PluginBuildErrors.model_rebuild()
