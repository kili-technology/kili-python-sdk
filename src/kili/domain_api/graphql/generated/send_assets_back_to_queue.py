from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class SendAssetsBackToQueue(BaseModel):
    send_assets_back_to_queue: "SendAssetsBackToQueueSendAssetsBackToQueue" = Field(
        alias="sendAssetsBackToQueue"
    )


class SendAssetsBackToQueueSendAssetsBackToQueue(BaseModel):
    succeeded: list["SendAssetsBackToQueueSendAssetsBackToQueueSucceeded"]
    declined: list["SendAssetsBackToQueueSendAssetsBackToQueueDeclined"]
    failed: list["SendAssetsBackToQueueSendAssetsBackToQueueFailed"]


class SendAssetsBackToQueueSendAssetsBackToQueueSucceeded(BaseModel):
    asset_id: str = Field(alias="assetId")
    external_id: Optional[str] = Field(alias="externalId")


class SendAssetsBackToQueueSendAssetsBackToQueueDeclined(BaseModel):
    asset_id: str = Field(alias="assetId")
    external_id: Optional[str] = Field(alias="externalId")


class SendAssetsBackToQueueSendAssetsBackToQueueFailed(BaseModel):
    asset_id: str = Field(alias="assetId")
    external_id: Optional[str] = Field(alias="externalId")
    details: Optional[str]


SendAssetsBackToQueue.model_rebuild()
SendAssetsBackToQueueSendAssetsBackToQueue.model_rebuild()
