from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class ExportProjectOntologyVersion(BaseModel):
    projects: list["ExportProjectOntologyVersionProjects"]


class ExportProjectOntologyVersionProjects(BaseModel):
    id: str
    ontology_version_number: Optional[int] = Field(alias="ontologyVersionNumber")


ExportProjectOntologyVersion.model_rebuild()
