from typing import Optional

from pydantic import Field

from .base_model import BaseModel


class AssetImportLicense(BaseModel):
    viewer: Optional["AssetImportLicenseViewer"]


class AssetImportLicenseViewer(BaseModel):
    id: str
    organization: Optional["AssetImportLicenseViewerOrganization"]


class AssetImportLicenseViewerOrganization(BaseModel):
    id: str
    license: Optional["AssetImportLicenseViewerOrganizationLicense"]


class AssetImportLicenseViewerOrganizationLicense(BaseModel):
    upload_local_data: Optional[bool] = Field(alias="uploadLocalData")


AssetImportLicense.model_rebuild()
AssetImportLicenseViewer.model_rebuild()
AssetImportLicenseViewerOrganization.model_rebuild()
