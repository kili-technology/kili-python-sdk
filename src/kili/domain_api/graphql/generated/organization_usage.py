from datetime import datetime
from typing import Optional

from pydantic import Field

from .base_model import BaseModel
from .enums import OrganizationMetricName


class OrganizationUsage(BaseModel):
    organization_metrics_analytics: Optional[
        list["OrganizationUsageOrganizationMetricsAnalytics"]
    ] = Field(alias="organizationMetricsAnalytics")


class OrganizationUsageOrganizationMetricsAnalytics(BaseModel):
    metric: OrganizationMetricName
    total: float
    details: Optional[list["OrganizationUsageOrganizationMetricsAnalyticsDetails"]]


class OrganizationUsageOrganizationMetricsAnalyticsDetails(BaseModel):
    timestamp: Optional[datetime]
    value: Optional[float]


OrganizationUsage.model_rebuild()
OrganizationUsageOrganizationMetricsAnalytics.model_rebuild()
