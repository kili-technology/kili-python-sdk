from pydantic import Field

from .base_model import BaseModel


class AssetUploadUrls(BaseModel):
    create_upload_bucket_signed_urls: list[str] = Field(
        alias="createUploadBucketSignedUrls"
    )
