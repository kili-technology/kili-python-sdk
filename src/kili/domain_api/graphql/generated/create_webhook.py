from pydantic import Field

from .base_model import BaseModel


class CreateWebhook(BaseModel):
    create_webhook: str = Field(alias="createWebhook")
