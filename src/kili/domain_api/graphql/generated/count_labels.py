from pydantic import Field

from .base_model import BaseModel


class CountLabels(BaseModel):
    count_labels: int = Field(alias="countLabels")
