from pydantic import Field

from .base_model import BaseModel


class SetAssetConsensus(BaseModel):
    set_asset_consensus: bool = Field(alias="setAssetConsensus")
