from pydantic import Field

from .base_model import BaseModel


class DataConnectionIsChecking(BaseModel):
    data_connection: "DataConnectionIsCheckingDataConnection" = Field(
        alias="dataConnection"
    )


class DataConnectionIsCheckingDataConnection(BaseModel):
    id: str
    is_checking: bool = Field(alias="isChecking")


DataConnectionIsChecking.model_rebuild()
