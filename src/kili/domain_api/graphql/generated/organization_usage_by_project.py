from pydantic import Field

from .base_model import BaseModel
from .enums import OrganizationMetricName


class OrganizationUsageByProject(BaseModel):
    organization_metrics_analytics_by_project: "OrganizationUsageByProjectOrganizationMetricsAnalyticsByProject" = Field(
        alias="organizationMetricsAnalyticsByProject"
    )


class OrganizationUsageByProjectOrganizationMetricsAnalyticsByProject(BaseModel):
    data: list["OrganizationUsageByProjectOrganizationMetricsAnalyticsByProjectData"]
    total_count: int = Field(alias="totalCount")


class OrganizationUsageByProjectOrganizationMetricsAnalyticsByProjectData(BaseModel):
    project_id: str = Field(alias="projectId")
    project_title: str = Field(alias="projectTitle")
    is_deleted: bool = Field(alias="isDeleted")
    metrics: list[
        "OrganizationUsageByProjectOrganizationMetricsAnalyticsByProjectDataMetrics"
    ]


class OrganizationUsageByProjectOrganizationMetricsAnalyticsByProjectDataMetrics(
    BaseModel
):
    metric: OrganizationMetricName
    total: float


OrganizationUsageByProject.model_rebuild()
OrganizationUsageByProjectOrganizationMetricsAnalyticsByProject.model_rebuild()
OrganizationUsageByProjectOrganizationMetricsAnalyticsByProjectData.model_rebuild()
