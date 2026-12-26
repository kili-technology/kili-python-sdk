from .base_model import BaseModel
from .enums import NotificationStatus


class AssetImportStatus(BaseModel):
    notifications: list["AssetImportStatusNotifications"]


class AssetImportStatusNotifications(BaseModel):
    id: str
    status: NotificationStatus


AssetImportStatus.model_rebuild()
