from pydantic import Field

from .base_model import BaseModel


class OrganizationTags(BaseModel):
    list_tags_by_org: list["OrganizationTagsListTagsByOrg"] = Field(
        alias="listTagsByOrg"
    )


class OrganizationTagsListTagsByOrg(BaseModel):
    id: str
    label: str


OrganizationTags.model_rebuild()
