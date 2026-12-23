from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class AddDataConnection(BaseModel):
    add_data_connection: "AddDataConnectionAddDataConnection" = Field(
        alias="addDataConnection"
    )


class AddDataConnectionAddDataConnection(BaseModel):
    id: str
    project_id: str = Field(alias="projectId")
    data_integration_id: str = Field(alias="dataIntegrationId")
    selected_folders: Optional[list[str]] = Field(alias="selectedFolders")
    prefix: Optional[str]
    include: Optional[list[str]]
    exclude: Optional[list[str]]


AddDataConnection.model_rebuild()
