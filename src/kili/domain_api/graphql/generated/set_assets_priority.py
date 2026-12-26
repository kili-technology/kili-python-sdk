from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class SetAssetsPriority(BaseModel):
    set_assets_priority: "SetAssetsPrioritySetAssetsPriority" = Field(
        alias="setAssetsPriority"
    )


class SetAssetsPrioritySetAssetsPriority(BaseModel):
    succeeded: list["SetAssetsPrioritySetAssetsPrioritySucceeded"]
    declined: list["SetAssetsPrioritySetAssetsPriorityDeclined"]
    failed: list["SetAssetsPrioritySetAssetsPriorityFailed"]


class SetAssetsPrioritySetAssetsPrioritySucceeded(BaseModel):
    asset_id: str = Field(alias="assetId")
    external_id: Optional[str] = Field(alias="externalId")


class SetAssetsPrioritySetAssetsPriorityDeclined(BaseModel):
    asset_id: str = Field(alias="assetId")
    external_id: Optional[str] = Field(alias="externalId")


class SetAssetsPrioritySetAssetsPriorityFailed(BaseModel):
    asset_id: str = Field(alias="assetId")
    external_id: Optional[str] = Field(alias="externalId")
    details: Optional[str]


SetAssetsPriority.model_rebuild()
SetAssetsPrioritySetAssetsPriority.model_rebuild()
