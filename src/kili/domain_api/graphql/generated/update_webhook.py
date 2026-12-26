from pydantic import Field

from .base_model import BaseModel


class UpdateWebhook(BaseModel):
    update_webhook: str = Field(alias="updateWebhook")
