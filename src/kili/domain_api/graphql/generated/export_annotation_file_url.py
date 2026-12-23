from pydantic import Field

from .base_model import BaseModel


class ExportAnnotationFileUrl(BaseModel):
    annotation_file_url: str = Field(alias="annotationFileUrl")
