from pydantic import Field

from .base_model import BaseModel


class UpdateAssets(BaseModel):
    update_properties_in_assets: list["UpdateAssetsUpdatePropertiesInAssets"] = Field(
        alias="updatePropertiesInAssets"
    )


class UpdateAssetsUpdatePropertiesInAssets(BaseModel):
    id: str


UpdateAssets.model_rebuild()
