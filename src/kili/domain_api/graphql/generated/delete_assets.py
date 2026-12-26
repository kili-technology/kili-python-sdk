from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class DeleteAssets(BaseModel):
    delete_assets: "DeleteAssetsDeleteAssets" = Field(alias="deleteAssets")


class DeleteAssetsDeleteAssets(BaseModel):
    succeeded: list["DeleteAssetsDeleteAssetsSucceeded"]
    declined: list["DeleteAssetsDeleteAssetsDeclined"]
    failed: list["DeleteAssetsDeleteAssetsFailed"]


class DeleteAssetsDeleteAssetsSucceeded(BaseModel):
    asset_id: str = Field(alias="assetId")
    external_id: Optional[str] = Field(alias="externalId")


class DeleteAssetsDeleteAssetsDeclined(BaseModel):
    asset_id: str = Field(alias="assetId")
    external_id: Optional[str] = Field(alias="externalId")


class DeleteAssetsDeleteAssetsFailed(BaseModel):
    asset_id: str = Field(alias="assetId")
    external_id: Optional[str] = Field(alias="externalId")
    details: Optional[str]


DeleteAssets.model_rebuild()
DeleteAssetsDeleteAssets.model_rebuild()
