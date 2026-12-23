from pydantic import Field

from .base_model import BaseModel


class CountAssets(BaseModel):
    count_assets: int = Field(alias="countAssets")
