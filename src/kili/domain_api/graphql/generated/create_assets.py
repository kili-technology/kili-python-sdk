from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class CreateAssets(BaseModel):
    append_many_assets: Optional[list["CreateAssetsAppendManyAssets"]] = Field(
        alias="appendManyAssets"
    )


class CreateAssetsAppendManyAssets(BaseModel):
    id: str
    external_id: Optional[str] = Field(alias="externalId")


CreateAssets.model_rebuild()
