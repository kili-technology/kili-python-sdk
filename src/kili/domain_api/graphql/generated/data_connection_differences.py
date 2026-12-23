from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class DataConnectionDifferences(BaseModel):
    data_connection: "DataConnectionDifferencesDataConnection" = Field(
        alias="dataConnection"
    )


class DataConnectionDifferencesDataConnection(BaseModel):
    id: str
    project_id: str = Field(alias="projectId")
    is_checking: bool = Field(alias="isChecking")
    number_of_assets: int = Field(alias="numberOfAssets")
    data_differences_summary: Optional[
        "DataConnectionDifferencesDataConnectionDataDifferencesSummary"
    ] = Field(alias="dataDifferencesSummary")


class DataConnectionDifferencesDataConnectionDataDifferencesSummary(BaseModel):
    added: int
    removed: int
    total: int
    warnings: Optional[list[str]]
    error: Optional[str]


DataConnectionDifferences.model_rebuild()
DataConnectionDifferencesDataConnection.model_rebuild()
