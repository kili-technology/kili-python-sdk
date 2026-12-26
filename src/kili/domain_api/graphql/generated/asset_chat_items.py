from typing import Optional

from pydantic import Field

from .base_model import BaseModel
from .enums import ChatItemRole


class AssetChatItems(BaseModel):
    chat_items: list["AssetChatItemsChatItems"] = Field(alias="chatItems")


class AssetChatItemsChatItems(BaseModel):
    id: str
    external_id: Optional[str] = Field(alias="externalId")
    role: ChatItemRole


AssetChatItems.model_rebuild()
