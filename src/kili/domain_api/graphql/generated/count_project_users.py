from pydantic import Field

from .base_model import BaseModel


class CountProjectUsers(BaseModel):
    count_project_users: int = Field(alias="countProjectUsers")
