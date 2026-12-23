from pydantic import Field

from .base_model import BaseModel


class OrganizationMetrics(BaseModel):
    organization_metrics: "OrganizationMetricsOrganizationMetrics" = Field(
        alias="organizationMetrics"
    )


class OrganizationMetricsOrganizationMetrics(BaseModel):
    number_of_annotations: int = Field(alias="numberOfAnnotations")
    number_of_hours: float = Field(alias="numberOfHours")
    number_of_labeled_assets: int = Field(alias="numberOfLabeledAssets")


OrganizationMetrics.model_rebuild()
