from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class AppendManyLabels(BaseModel):
    append_many_labels: Optional[list["AppendManyLabelsAppendManyLabels"]] = Field(
        alias="appendManyLabels"
    )


class AppendManyLabelsAppendManyLabels(BaseModel):
    id: str
    asset_id: str = Field(alias="assetId")


AppendManyLabels.model_rebuild()
