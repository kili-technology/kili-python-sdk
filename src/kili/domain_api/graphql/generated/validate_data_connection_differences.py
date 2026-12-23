from pydantic import Field

from .base_model import BaseModel


class ValidateDataConnectionDifferences(BaseModel):
    validate_data_differences: "ValidateDataConnectionDifferencesValidateDataDifferences" = Field(
        alias="validateDataDifferences"
    )


class ValidateDataConnectionDifferencesValidateDataDifferences(BaseModel):
    id: str


ValidateDataConnectionDifferences.model_rebuild()
