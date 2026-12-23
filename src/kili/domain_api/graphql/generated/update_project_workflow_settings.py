from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class UpdateProjectWorkflowSettings(BaseModel):
    update_properties_in_project: Optional[
        "UpdateProjectWorkflowSettingsUpdatePropertiesInProject"
    ] = Field(alias="updatePropertiesInProject")


class UpdateProjectWorkflowSettingsUpdatePropertiesInProject(BaseModel):
    id: str
    can_navigate_between_assets: Optional[bool] = Field(
        alias="canNavigateBetweenAssets"
    )
    can_skip_asset: Optional[bool] = Field(alias="canSkipAsset")
    should_auto_assign: Optional[bool] = Field(alias="shouldAutoAssign")


UpdateProjectWorkflowSettings.model_rebuild()
