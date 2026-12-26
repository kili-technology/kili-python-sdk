from pydantic import Field

from .base_model import BaseModel
from .enums import InputType


class AssetImportProject(BaseModel):
    projects: list["AssetImportProjectProjects"]


class AssetImportProjectProjects(BaseModel):
    id: str
    input_type: InputType = Field(alias="inputType")


AssetImportProject.model_rebuild()
