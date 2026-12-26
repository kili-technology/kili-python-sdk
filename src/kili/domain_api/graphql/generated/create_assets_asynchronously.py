from pydantic import Field

from .base_model import BaseModel


class CreateAssetsAsynchronously(BaseModel):
    append_many_assets_asynchronously: "CreateAssetsAsynchronouslyAppendManyAssetsAsynchronously" = Field(
        alias="appendManyAssetsAsynchronously"
    )


class CreateAssetsAsynchronouslyAppendManyAssetsAsynchronously(BaseModel):
    id: str


CreateAssetsAsynchronously.model_rebuild()
