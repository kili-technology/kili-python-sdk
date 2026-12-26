from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class ExistingAssetExternalIds(BaseModel):
    filter_existing_assets: Optional[list[str]] = Field(alias="filterExistingAssets")
