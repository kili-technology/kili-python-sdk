from typing import Optional

from pydantic import Field

from .base_model import BaseModel
from .enums import DataIntegrationPlatform, DataIntegrationStatus


class UpdateDataIntegration(BaseModel):
    update_properties_in_data_integration: "UpdateDataIntegrationUpdatePropertiesInDataIntegration" = Field(
        alias="updatePropertiesInDataIntegration"
    )


class UpdateDataIntegrationUpdatePropertiesInDataIntegration(BaseModel):
    id: str
    name: str
    platform: DataIntegrationPlatform
    status: DataIntegrationStatus
    allowed_paths: Optional[list[str]] = Field(alias="allowedPaths")
    allowed_projects: Optional[list[str]] = Field(alias="allowedProjects")
    include_root_files: Optional[bool] = Field(alias="includeRootFiles")
    internal_processing_authorized: Optional[bool] = Field(
        alias="internalProcessingAuthorized"
    )
    aws_access_point_arn: Optional[str] = Field(alias="awsAccessPointARN")
    aws_role_arn: Optional[str] = Field(alias="awsRoleARN")
    aws_role_external_id: Optional[str] = Field(alias="awsRoleExternalId")
    azure_connection_url: Optional[str] = Field(alias="azureConnectionURL")
    azure_is_using_service_credentials: Optional[bool] = Field(
        alias="azureIsUsingServiceCredentials"
    )
    azure_tenant_id: Optional[str] = Field(alias="azureTenantId")
    gcp_bucket_name: Optional[str] = Field(alias="gcpBucketName")
    s3_bucket_name: Optional[str] = Field(alias="s3BucketName")
    s3_endpoint: Optional[str] = Field(alias="s3Endpoint")
    s3_region: Optional[str] = Field(alias="s3Region")


UpdateDataIntegration.model_rebuild()
