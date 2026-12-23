from pydantic import Field

from .base_model import BaseModel


class CopyLabels(BaseModel):
    copy_labels: list[str] = Field(alias="copyLabels")
