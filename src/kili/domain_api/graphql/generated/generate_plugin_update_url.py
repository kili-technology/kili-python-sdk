from pydantic import Field

from .base_model import BaseModel


class GeneratePluginUpdateUrl(BaseModel):
    generate_update_url: str = Field(alias="generateUpdateUrl")
