from pydantic import Field

from .base_model import BaseModel


class UpdateProjectAnonymization(BaseModel):
    update_project_anonymization: "UpdateProjectAnonymizationUpdateProjectAnonymization" = Field(
        alias="updateProjectAnonymization"
    )


class UpdateProjectAnonymizationUpdateProjectAnonymization(BaseModel):
    id: str
    is_anonymized: bool = Field(alias="isAnonymized")


UpdateProjectAnonymization.model_rebuild()
