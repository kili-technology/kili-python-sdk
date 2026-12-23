from datetime import datetime

from pydantic import Field

from .base_model import BaseModel


class ApiKeyExpiry(BaseModel):
    api_keys: list["ApiKeyExpiryApiKeys"] = Field(alias="apiKeys")


class ApiKeyExpiryApiKeys(BaseModel):
    expiry_date: datetime = Field(alias="expiryDate")


ApiKeyExpiry.model_rebuild()
