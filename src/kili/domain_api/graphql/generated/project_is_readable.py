from .base_model import BaseModel


class ProjectIsReadable(BaseModel):
    projects: list["ProjectIsReadableProjects"]


class ProjectIsReadableProjects(BaseModel):
    id: str


ProjectIsReadable.model_rebuild()
