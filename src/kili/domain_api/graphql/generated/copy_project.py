from pydantic import Field

from .base_model import BaseModel


class CopyProject(BaseModel):
    copy_project: str = Field(alias="copyProject")
