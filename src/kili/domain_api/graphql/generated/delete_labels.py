from pydantic import Field

from .base_model import BaseModel


class DeleteLabels(BaseModel):
    delete_labels: list[str] = Field(alias="deleteLabels")
