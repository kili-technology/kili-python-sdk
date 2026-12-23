from datetime import datetime
from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class SetProjectArchived(BaseModel):
    update_properties_in_project: Optional[
        "SetProjectArchivedUpdatePropertiesInProject"
    ] = Field(alias="updatePropertiesInProject")


class SetProjectArchivedUpdatePropertiesInProject(BaseModel):
    id: str
    archived_at: Optional[datetime] = Field(alias="archivedAt")


SetProjectArchived.model_rebuild()
