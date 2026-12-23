"""The usage of an organization: what the API measures of it, as the namespace returns it."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.enums import OrganizationMetricName
from kili.domain_api.graphql.generated.input_types import (
    OrganizationMetricsAnalyticsWhere,
    OrganizationProjectMetricsWhere,
)
from kili.utils.tqdm import tqdm

# The metrics the Usage and license page totals on its usage card
USAGE_METRICS: tuple[OrganizationMetricName, ...] = (
    OrganizationMetricName.LABELED_ASSETS,
    OrganizationMetricName.NUMBER_OF_ANNOTATIONS,
    OrganizationMetricName.ROOT_NUMBER_OF_ANNOTATIONS,
    OrganizationMetricName.LABELING_TIME,
    OrganizationMetricName.REVIEW_TIME,
)

# The metrics its usage-by-project table totals, whichever annotation count the licence uses
USAGE_BY_PROJECT_METRICS: tuple[OrganizationMetricName, ...] = (
    OrganizationMetricName.LABELED_ASSETS,
    OrganizationMetricName.NUMBER_OF_ANNOTATIONS,
    OrganizationMetricName.ROOT_NUMBER_OF_ANNOTATIONS,
    OrganizationMetricName.LABELING_TIME,
)

# the API refuses to read the metrics of more projects in one page
USAGE_BY_PROJECT_PAGE_SIZE = 50


@dataclass(frozen=True)
class UsageDetail:
    """The usage of one project over one bucket of the period.

    Attributes:
        timestamp: start of the bucket.
        value: the usage of the project over the bucket.
    """

    timestamp: Optional[datetime]
    value: Optional[float]


@dataclass(frozen=True)
class MetricUsage:
    """The usage of an organization for one metric, over a period.

    Attributes:
        metric: the metric.
        total: its total over the period. Times are in seconds.
        details: its breakdown: one value per bucket of the period and per project.
    """

    metric: OrganizationMetricName
    total: float
    details: list[UsageDetail]


@dataclass(frozen=True)
class MetricTotal:
    """The total of one metric over a period.

    Attributes:
        metric: the metric.
        total: its total over the period. Times are in seconds.
    """

    metric: OrganizationMetricName
    total: float


@dataclass(frozen=True)
class ProjectUsage:
    """The usage of one project over a period.

    Attributes:
        project_id: id of the project.
        project_title: title of the project.
        is_deleted: whether the project was deleted since.
        metrics: the total of each metric the project has usage for. A metric that is absent
            is 0.
    """

    project_id: str
    project_title: str
    is_deleted: bool
    metrics: list[MetricTotal]


@dataclass(frozen=True)
class OrganizationMetrics:
    """What an organization labeled over a period.

    Attributes:
        number_of_annotations: number of annotations of its labels.
        number_of_hours: hours spent labeling.
        number_of_labeled_assets: number of assets labeled.
    """

    number_of_annotations: int
    number_of_hours: float
    number_of_labeled_assets: int


def check_some_metric(metrics: Sequence[OrganizationMetricName]) -> None:
    """Refuse to read no metric at all, which the API answers with an error that says little.

    Raises:
        ValueError: `metrics` is empty.
    """
    if len(metrics) == 0:
        raise ValueError(
            "No metric to read: give at least one in `metrics`, for example"
            " [OrganizationMetricName.LABELED_ASSETS]."
        )


def as_utc(date: Optional[datetime]) -> Optional[datetime]:
    """A date in UTC, a naive datetime being read as UTC."""
    if date is None:
        return None
    if date.tzinfo is None:
        return date.replace(tzinfo=timezone.utc)
    return date.astimezone(timezone.utc)


def get_usage(api: GraphQLApi, where: OrganizationMetricsAnalyticsWhere) -> list[MetricUsage]:
    """The usage of an organization, one item per metric that has some over the period."""
    usage = api.operations.organization_usage(where).organization_metrics_analytics
    return [
        MetricUsage(
            metric=item.metric,
            total=item.total,
            details=[
                UsageDetail(timestamp=detail.timestamp, value=detail.value)
                for detail in item.details or []
            ],
        )
        for item in usage or []
    ]


def iterate_usage_by_project(
    api: GraphQLApi,
    where: OrganizationProjectMetricsWhere,
    *,
    first: Optional[int],
    skip: int,
    disable_tqdm: Optional[bool],
) -> Iterator[ProjectUsage]:
    """Fetch the usage per project, page after page, as it is iterated over.

    The API answers a page with the number of projects that match: the progress bar gets its
    total from the first page.
    """
    returned = 0
    with tqdm(disable=disable_tqdm, desc="Retrieving usage by project") as progress:
        while first is None or returned < first:
            page_size = USAGE_BY_PROJECT_PAGE_SIZE
            if first is not None:
                page_size = min(page_size, first - returned)
            page = api.operations.organization_usage_by_project(
                where, page_size, skip + returned
            ).organization_metrics_analytics_by_project
            if progress.total is None:
                total = max(page.total_count - skip, 0)
                progress.total = total if first is None else min(total, first)
            for project in page.data:
                yield ProjectUsage(
                    project_id=project.project_id,
                    project_title=project.project_title,
                    is_deleted=project.is_deleted,
                    metrics=[
                        MetricTotal(metric=metric.metric, total=metric.total)
                        for metric in project.metrics
                    ],
                )
            progress.update(len(page.data))
            returned += len(page.data)
            if len(page.data) < page_size or skip + returned >= page.total_count:
                return
