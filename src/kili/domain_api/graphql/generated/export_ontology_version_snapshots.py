from pydantic import Field

from .base_model import BaseModel


class ExportOntologyVersionSnapshots(BaseModel):
    ontology_version_snapshots: list[
        "ExportOntologyVersionSnapshotsOntologyVersionSnapshots"
    ] = Field(alias="ontologyVersionSnapshots")


class ExportOntologyVersionSnapshotsOntologyVersionSnapshots(BaseModel):
    number: int
    json_interface: str = Field(alias="jsonInterface")


ExportOntologyVersionSnapshots.model_rebuild()
