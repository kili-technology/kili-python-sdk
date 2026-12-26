from pydantic import Field

from .base_model import BaseModel


class ComputeDataConnectionDifferences(BaseModel):
    compute_differences: "ComputeDataConnectionDifferencesComputeDifferences" = Field(
        alias="computeDifferences"
    )


class ComputeDataConnectionDifferencesComputeDifferences(BaseModel):
    id: str


ComputeDataConnectionDifferences.model_rebuild()
