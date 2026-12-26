from datetime import datetime
from typing import Optional

from pydantic import Field

from .base_model import BaseModel
from .enums import PluginHandlerType


class OrganizationPlugins(BaseModel):
    list_plugins: list["OrganizationPluginsListPlugins"] = Field(alias="listPlugins")


class OrganizationPluginsListPlugins(BaseModel):
    id: Optional[str]
    name: str
    project_ids: Optional[list[str]] = Field(alias="projectIds")
    handler_types: list[PluginHandlerType] = Field(alias="handlerTypes")
    event_matcher: list[str] = Field(alias="eventMatcher")
    organization_id: str = Field(alias="organizationId")
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")


OrganizationPlugins.model_rebuild()
