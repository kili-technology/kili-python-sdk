from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class AddAssetsToReview(BaseModel):
    add_assets_to_review: "AddAssetsToReviewAddAssetsToReview" = Field(
        alias="addAssetsToReview"
    )


class AddAssetsToReviewAddAssetsToReview(BaseModel):
    succeeded: list["AddAssetsToReviewAddAssetsToReviewSucceeded"]
    declined: list["AddAssetsToReviewAddAssetsToReviewDeclined"]
    failed: list["AddAssetsToReviewAddAssetsToReviewFailed"]


class AddAssetsToReviewAddAssetsToReviewSucceeded(BaseModel):
    asset_id: str = Field(alias="assetId")
    external_id: Optional[str] = Field(alias="externalId")


class AddAssetsToReviewAddAssetsToReviewDeclined(BaseModel):
    asset_id: str = Field(alias="assetId")
    external_id: Optional[str] = Field(alias="externalId")


class AddAssetsToReviewAddAssetsToReviewFailed(BaseModel):
    asset_id: str = Field(alias="assetId")
    external_id: Optional[str] = Field(alias="externalId")
    details: Optional[str]


AddAssetsToReview.model_rebuild()
AddAssetsToReviewAddAssetsToReview.model_rebuild()
