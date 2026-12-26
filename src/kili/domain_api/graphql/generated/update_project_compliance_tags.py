from typing import Optional

from pydantic import Field

from .base_model import BaseModel
from .enums import ComplianceTag


class UpdateProjectComplianceTags(BaseModel):
    update_properties_in_project: Optional[
        "UpdateProjectComplianceTagsUpdatePropertiesInProject"
    ] = Field(alias="updatePropertiesInProject")


class UpdateProjectComplianceTagsUpdatePropertiesInProject(BaseModel):
    id: str
    compliance_tags: Optional[list[Optional[ComplianceTag]]] = Field(
        alias="complianceTags"
    )


UpdateProjectComplianceTags.model_rebuild()
