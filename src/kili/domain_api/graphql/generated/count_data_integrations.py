from pydantic import Field

from .base_model import BaseModel


class CountDataIntegrations(BaseModel):
    count_data_integrations: int = Field(alias="countDataIntegrations")
