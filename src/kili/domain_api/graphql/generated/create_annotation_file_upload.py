from pydantic import Field

from .base_model import BaseModel


class CreateAnnotationFileUpload(BaseModel):
    create_annotation_file_upload: "CreateAnnotationFileUploadCreateAnnotationFileUpload" = Field(
        alias="createAnnotationFileUpload"
    )


class CreateAnnotationFileUploadCreateAnnotationFileUpload(BaseModel):
    file_id: str = Field(alias="fileId")
    upload_url: str = Field(alias="uploadUrl")


CreateAnnotationFileUpload.model_rebuild()
