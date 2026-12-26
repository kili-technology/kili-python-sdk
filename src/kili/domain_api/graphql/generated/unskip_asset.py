from pydantic import Field

from .base_model import BaseModel


class UnskipAsset(BaseModel):
    unskip_asset: bool = Field(alias="unskipAsset")
