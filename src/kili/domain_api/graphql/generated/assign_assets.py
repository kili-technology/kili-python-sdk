from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class AssignAssets(BaseModel):
    assign_assets: "AssignAssetsAssignAssets" = Field(alias="assignAssets")


class AssignAssetsAssignAssets(BaseModel):
    succeeded: list["AssignAssetsAssignAssetsSucceeded"]
    declined: list["AssignAssetsAssignAssetsDeclined"]
    failed: list["AssignAssetsAssignAssetsFailed"]


class AssignAssetsAssignAssetsSucceeded(BaseModel):
    asset_id: str = Field(alias="assetId")
    external_id: Optional[str] = Field(alias="externalId")


class AssignAssetsAssignAssetsDeclined(BaseModel):
    asset_id: str = Field(alias="assetId")
    external_id: Optional[str] = Field(alias="externalId")


class AssignAssetsAssignAssetsFailed(BaseModel):
    asset_id: str = Field(alias="assetId")
    external_id: Optional[str] = Field(alias="externalId")
    details: Optional[str]


AssignAssets.model_rebuild()
AssignAssetsAssignAssets.model_rebuild()
