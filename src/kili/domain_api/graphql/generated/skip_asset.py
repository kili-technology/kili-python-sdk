from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class SkipAsset(BaseModel):
    skip_asset: Optional["SkipAssetSkipAsset"] = Field(alias="skipAsset")


class SkipAssetSkipAsset(BaseModel):
    id: str


SkipAsset.model_rebuild()
