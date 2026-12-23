from pydantic import Field

from .base_model import BaseModel


class DeleteDataIntegration(BaseModel):
    delete_data_integration: str = Field(alias="deleteDataIntegration")
