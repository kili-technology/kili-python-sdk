from datetime import datetime
from typing import Optional

from pydantic import Field

from .base_model import BaseModel
from .enums import LogType


class PluginLogs(BaseModel):
    get_plugin_logs: list["PluginLogsGetPluginLogs"] = Field(alias="getPluginLogs")


class PluginLogsGetPluginLogs(BaseModel):
    content: str
    log_type: LogType = Field(alias="logType")
    created_at: datetime = Field(alias="createdAt")
    plugin_name: str = Field(alias="pluginName")
    project_id: str = Field(alias="projectId")
    run_id: str = Field(alias="runId")
    metadata: "PluginLogsGetPluginLogsMetadata"


class PluginLogsGetPluginLogsMetadata(BaseModel):
    asset_id: Optional[str] = Field(alias="assetId")
    label_id: Optional[str] = Field(alias="labelId")


PluginLogs.model_rebuild()
PluginLogsGetPluginLogs.model_rebuild()
