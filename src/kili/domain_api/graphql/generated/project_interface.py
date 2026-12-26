from typing import Optional

from pydantic import Field

from .base_model import BaseModel
from .enums import InputType


class ProjectInterface(BaseModel):
    projects: list["ProjectInterfaceProjects"]


class ProjectInterfaceProjects(BaseModel):
    id: str
    input_type: InputType = Field(alias="inputType")
    json_interface: Optional[str] = Field(alias="jsonInterface")


ProjectInterface.model_rebuild()
