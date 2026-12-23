from typing import Optional

from pydantic import Field

from .base_model import BaseModel
from .enums import DataIntegrationPlatform, DataIntegrationStatus


class DataConnectionSource(BaseModel):
    data_connection: "DataConnectionSourceDataConnection" = Field(
        alias="dataConnection"
    )


class DataConnectionSourceDataConnection(BaseModel):
    id: str
    project_id: str = Field(alias="projectId")
    is_checking: bool = Field(alias="isChecking")
    selected_folders: Optional[list[str]] = Field(alias="selectedFolders")
    prefix: Optional[str]
    include: Optional[list[str]]
    exclude: Optional[list[str]]
    data_integration: "DataConnectionSourceDataConnectionDataIntegration" = Field(
        alias="dataIntegration"
    )


class DataConnectionSourceDataConnectionDataIntegration(BaseModel):
    id: str
    platform: DataIntegrationPlatform
    status: DataIntegrationStatus
    azure_is_using_service_credentials: Optional[bool] = Field(
        alias="azureIsUsingServiceCredentials"
    )
    azure_sas_token: Optional[str] = Field(alias="azureSASToken")
    azure_connection_url: Optional[str] = Field(alias="azureConnectionURL")


DataConnectionSource.model_rebuild()
DataConnectionSourceDataConnection.model_rebuild()
