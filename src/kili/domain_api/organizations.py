"""Organizations domain namespace for the Kili Python SDK."""

from collections.abc import Iterator, Sequence
from datetime import datetime
from typing import List, Optional, TypedDict, TypeVar, Union, overload

from typeguard import typechecked
from typing_extensions import deprecated

from kili.domain_api.base import DomainNamespace
from kili.domain_api.common.listing import list_objects, read_objects, resolve_selection
from kili.domain_api.common.organization_usage import (
    USAGE_BY_PROJECT_METRICS,
    USAGE_METRICS,
    MetricTotal,
    MetricUsage,
    OrganizationMetrics,
    ProjectUsage,
    UsageDetail,
    as_utc,
    check_some_metric,
    get_usage,
    iterate_usage_by_project,
)
from kili.domain_api.common.user_validation import normalized_email
from kili.domain_api.graphql.generated.custom_fields import (
    OrganizationFields,
    OrganizationSelector,
)
from kili.domain_api.graphql.generated.custom_queries import Query
from kili.domain_api.graphql.generated.enums import Granularity, OrganizationMetricName
from kili.domain_api.graphql.generated.fragments import Organization
from kili.domain_api.graphql.generated.input_types import (
    OrganizationMetricsAnalyticsWhere,
    OrganizationMetricsWhere,
    OrganizationProjectMetricsWhere,
    OrganizationWhere,
    UserWhere,
)
from kili.domain_api.graphql.generated.views import OrganizationView

__all__ = [
    "DEFAULT_ORGANIZATION_FIELDS",
    "MetricTotal",
    "MetricUsage",
    "OrganizationFilter",
    "OrganizationMetrics",
    "OrganizationsNamespace",
    "ProjectUsage",
    "UsageDetail",
]

OrganizationViewT = TypeVar("OrganizationViewT", bound=OrganizationView)

DEFAULT_ORGANIZATION_FIELDS: tuple[OrganizationSelector, ...] = (
    OrganizationFields.id,
    OrganizationFields.name,
)


class OrganizationFilter(TypedDict, total=False):
    """The organizations to keep.

    Attributes:
        email: email of a user of the organization. Kili stores emails in lower case: the one
            given is lowercased. The API refuses an email no user has.
        organization_id: id of the organization.
    """

    email: Optional[str]
    organization_id: Optional[str]


def _organization_where(options: Optional[OrganizationFilter]) -> OrganizationWhere:
    """The filter the API takes."""
    options = options or {}
    email = options.get("email")
    return OrganizationWhere(
        id=options.get("organization_id") or None,
        user=UserWhere(email=normalized_email(email)) if email else None,
    )


def _usage_by_project_where(
    metrics: Sequence[OrganizationMetricName],
    start_date: Optional[datetime],
    end_date: Optional[datetime],
    search_query: Optional[str],
    organization_id: Optional[str],
) -> OrganizationProjectMetricsWhere:
    """The filter the API takes for the usage per project.

    Raises:
        ValueError: `metrics` is empty.
    """
    check_some_metric(metrics)
    return OrganizationProjectMetricsWhere(
        metrics=list(metrics),
        organization_id=organization_id or None,
        start_date=as_utc(start_date),
        end_date=as_utc(end_date),
        search_query=search_query,
    )


class OrganizationsNamespace(DomainNamespace):
    """The organizations you can see, and what they use of their licence.

    Examples:
        >>> kili = Kili()
        >>> organization = kili.organizations.list()[0]
        >>> kili.organizations.count()
        >>> usage = kili.organizations.usage()
        >>> projects = kili.organizations.usage_by_project(first=10)
    """

    def __init__(self, client) -> None:
        """Initialize the organizations namespace.

        Args:
            client: The Kili client instance
        """
        super().__init__(client, "organizations")

    @overload
    def list(
        self,
        *,
        fields: Optional[Sequence[OrganizationSelector]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[OrganizationFilter] = None,
    ) -> list[Organization]:
        ...

    @overload
    def list(
        self,
        *,
        view: type[OrganizationViewT],
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[OrganizationFilter] = None,
    ) -> List[OrganizationViewT]:
        ...

    @typechecked
    def list(
        self,
        *,
        fields: Optional[Sequence[OrganizationSelector]] = None,
        view: Optional[type[OrganizationViewT]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[OrganizationFilter] = None,
    ) -> Union[List[Organization], List[OrganizationViewT]]:
        """Get the organizations that match a set of criteria.

        Args:
            fields: The fields to fetch, among `OrganizationFields`. By default: the id and the
                name.
            view: A view of the organizations, which lists the fields to fetch: the
                organizations are returned as instances of it. Exclusive with `fields`.
            first: Maximum number of organizations to return.
            skip: Number of organizations to skip (they are ordered by their date of creation).
            disable_tqdm: If `True`, the progress bar will be disabled.
            filter: The organizations to keep. See `OrganizationFilter`.

        Returns:
            The organizations, with the fields asked for. Reading another field raises
            `FieldNotSelectedError`.

        Examples:
            >>> organizations = kili.organizations.list()
            >>> organizations[0].name

            >>> # An organization, with the emails of its users and the end of its licence
            >>> organization = kili.organizations.list(
            ...     filter={"organization_id": "my_organization"},
            ...     fields=[
            ...         OrganizationFields.name,
            ...         OrganizationFields.users().fields(UserFields.email),
            ...         OrganizationFields.license().fields(LicenseFields.expiry_date),
            ...     ],
            ... )[0]
            >>> organization.license.expiry_date

            >>> # The organization of a user
            >>> kili.organizations.list(filter={"email": "jane@example.com"})
        """
        where = _organization_where(filter)
        selection = resolve_selection(fields, view, DEFAULT_ORGANIZATION_FIELDS)
        rows = self._api.paginate(
            Query.organizations(where=where, first=0, skip=0).fields(*selection),
            "organizations",
            first=first,
            skip=skip,
            count=lambda: self._api.operations.count_organizations(where).count_organizations,
            disable_tqdm=self._disable_tqdm(disable_tqdm),
            description="Retrieving organizations",
        )
        return list_objects(rows, Organization, view)

    @overload
    def list_as_generator(
        self,
        *,
        fields: Optional[Sequence[OrganizationSelector]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[OrganizationFilter] = None,
    ) -> Iterator[Organization]:
        ...

    @overload
    def list_as_generator(
        self,
        *,
        view: type[OrganizationViewT],
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[OrganizationFilter] = None,
    ) -> Iterator[OrganizationViewT]:
        ...

    @typechecked
    def list_as_generator(
        self,
        *,
        fields: Optional[Sequence[OrganizationSelector]] = None,
        view: Optional[type[OrganizationViewT]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[OrganizationFilter] = None,
    ) -> Union[Iterator[Organization], Iterator[OrganizationViewT]]:
        """Iterate over the organizations that match a set of criteria.

        The organizations are fetched page after page, as the iteration goes: nothing is
        requested before the first one is read.

        Args:
            fields: The fields to fetch, among `OrganizationFields`. By default: the id and the
                name.
            view: A view of the organizations, which lists the fields to fetch: the
                organizations are returned as instances of it. Exclusive with `fields`.
            first: Maximum number of organizations to return.
            skip: Number of organizations to skip (they are ordered by their date of creation).
            filter: The organizations to keep. See `OrganizationFilter`.

        Returns:
            An iterator over the organizations, with the fields asked for.

        Examples:
            >>> for organization in kili.organizations.list_as_generator():
            ...     print(organization.name)
        """
        selection = resolve_selection(fields, view, DEFAULT_ORGANIZATION_FIELDS)
        rows = self._api.paginate(
            Query.organizations(where=_organization_where(filter), first=0, skip=0).fields(
                *selection
            ),
            "organizations",
            first=first,
            skip=skip,
            disable_tqdm=True,
            description="Retrieving organizations",
        )
        return read_objects(rows, Organization, view)

    @typechecked
    def count(self, filter: Optional[OrganizationFilter] = None) -> int:
        """Count the organizations that match a set of criteria.

        Args:
            filter: The organizations to count. See `OrganizationFilter`.

        Returns:
            The number of organizations that match.

        Examples:
            >>> kili.organizations.count()
        """
        where = _organization_where(filter)
        return self._api.operations.count_organizations(where).count_organizations

    @typechecked
    def usage(
        self,
        metrics: Sequence[OrganizationMetricName] = USAGE_METRICS,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        granularity: Optional[Granularity] = None,
        project_id: Optional[str] = None,
        organization_id: Optional[str] = None,
    ) -> List[MetricUsage]:
        """Get the usage metrics of your organization, as the Usage and license page shows them.

        Only organization admins can call it.

        Args:
            metrics: The metrics to return. Times (`LABELING_TIME`, `REVIEW_TIME`) are in seconds.
                The page counts annotations with `ROOT_NUMBER_OF_ANNOTATIONS` when your licence
                counts root annotations only, and with `NUMBER_OF_ANNOTATIONS` otherwise.
            start_date: Start of the period, floored to its day in UTC. Defaults to the start of
                your licence. A naive datetime is read as UTC.
            end_date: End of the period. Defaults to now. Usage is kept per UTC day: the day
                `end_date` falls in counts in full, unless `end_date` is its midnight. A naive
                datetime is read as UTC.
            granularity: Size of the buckets of the details: `DAY`, `WEEK`, `MONTH` or `YEAR`
                (the default); `HOUR` gives days too. The page uses `DAY` for a month and `MONTH`
                for a year.
            project_id: Restrict the metrics to this project.
            organization_id: Identifier of the organization, yours by default. Only Kili admins
                can name another, and the default start date still follows your own licence.

        Returns:
            One `MetricUsage` per metric with usage over the period: the `metric`, its `total`,
            and its `details`, one value per bucket and per project. A metric with no usage is
            absent: read it as 0.

        Raises:
            ValueError: `metrics` is empty.

        Examples:
            >>> from datetime import datetime
            >>> usage = kili.organizations.usage(
            ...     metrics=[
            ...         OrganizationMetricName.LABELED_ASSETS,
            ...         OrganizationMetricName.LABELING_TIME,
            ...     ],
            ...     start_date=datetime(2026, 10, 1),
            ...     end_date=datetime(2026, 11, 1),
            ...     granularity=Granularity.DAY,
            ... )
            >>> {metric.metric: metric.total for metric in usage}
        """
        check_some_metric(metrics)
        where = OrganizationMetricsAnalyticsWhere(
            metrics=list(metrics),
            organization_id=organization_id or None,
            project_id=project_id or None,
            start_date=as_utc(start_date),
            end_date=as_utc(end_date),
            granularity=granularity,
        )
        return get_usage(self._api, where)

    @typechecked
    def usage_by_project(
        self,
        metrics: Sequence[OrganizationMetricName] = USAGE_BY_PROJECT_METRICS,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        search_query: Optional[str] = None,
        organization_id: Optional[str] = None,
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
    ) -> List[ProjectUsage]:
        """Get the usage metrics per project, as the Usage and license page lists them.

        Only organization admins can call it. Projects come busiest first, ranked by the annotation
        metric your licence counts, which is added to the metrics asked for; a project with no usage
        of these metrics over the period is not listed. Every page ranks the whole organization
        again: on a large one, set `first` or narrow the period.

        Args:
            metrics: The metrics to total per project. Times (`LABELING_TIME`, `REVIEW_TIME`) are in
                seconds.
            start_date: Start of the period, floored to its day in UTC. Defaults to the start of
                your licence. A naive datetime is read as UTC.
            end_date: End of the period. Defaults to now. Usage is kept per UTC day: the day
                `end_date` falls in counts in full, unless `end_date` is its midnight. A naive
                datetime is read as UTC.
            search_query: Case-insensitive filter on the project title, description or id.
            organization_id: Identifier of the organization, yours by default. Only Kili admins
                can name another, and the default start date and the ranking still follow your own
                licence.
            first: Maximum number of projects to return.
            skip: Number of projects to skip, in rank order.
            disable_tqdm: If `True`, the progress bar will be disabled.

        Returns:
            One `ProjectUsage` per project: its `project_id`, `project_title`, `is_deleted`, and
            its `metrics`, the total of each metric the project has usage for: a missing one is 0.

        Raises:
            ValueError: `metrics` is empty.

        Examples:
            >>> projects = kili.organizations.usage_by_project(
            ...     metrics=[OrganizationMetricName.LABELED_ASSETS], first=2
            ... )
            >>> projects[0].project_title, projects[0].metrics[0].total
        """
        where = _usage_by_project_where(
            metrics, start_date, end_date, search_query, organization_id
        )
        projects = iterate_usage_by_project(
            self._api, where, first=first, skip=skip, disable_tqdm=self._disable_tqdm(disable_tqdm)
        )
        return [*projects]

    @typechecked
    def usage_by_project_as_generator(
        self,
        metrics: Sequence[OrganizationMetricName] = USAGE_BY_PROJECT_METRICS,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        search_query: Optional[str] = None,
        organization_id: Optional[str] = None,
        first: Optional[int] = None,
        skip: int = 0,
    ) -> Iterator[ProjectUsage]:
        """Iterate over the usage metrics per project.

        The projects are fetched page after page, as the iteration goes: nothing is requested
        before the first one is read. See `usage_by_project()` for the arguments and what each
        project holds.

        Returns:
            An iterator over the projects.

        Raises:
            ValueError: `metrics` is empty.

        Examples:
            >>> for project in kili.organizations.usage_by_project_as_generator():
            ...     print(project.project_title)
        """
        where = _usage_by_project_where(
            metrics, start_date, end_date, search_query, organization_id
        )
        return iterate_usage_by_project(self._api, where, first=first, skip=skip, disable_tqdm=True)

    @deprecated(
        "kili.organizations.metrics() is deprecated and will be removed: use"
        " kili.organizations.usage() instead, which counts as the Usage and license page of the"
        " app does.",
        # the line that called the method, past the wrapper every method of a namespace has
        stacklevel=2,
    )
    @typechecked
    def metrics(
        self,
        organization_id: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> OrganizationMetrics:
        """Get what an organization labeled over a period.

        !!! warning "Deprecated"
            This method will be removed: use `kili.organizations.usage()` instead, which counts as
            the Usage and license page of the app does. Only organization admins can call it.

        Args:
            organization_id: Identifier of the organization.
            start_date: Start of the period. Without it, the period has no start. A naive
                datetime is read as UTC.
            end_date: End of the period. Without it, the period has no end. A naive datetime is
                read as UTC.

        Returns:
            The number of annotations, the hours of labeling and the number of labeled assets
            of the organization over the period.

        Examples:
            >>> from datetime import datetime
            >>> metrics = kili.organizations.metrics(
            ...     organization_id="my_organization",
            ...     start_date=datetime(2026, 1, 1),
            ...     end_date=datetime(2026, 12, 31),
            ... )
            >>> metrics.number_of_labeled_assets
        """
        where = OrganizationMetricsWhere(
            organization_id=organization_id,
            start_date=as_utc(start_date),
            end_date=as_utc(end_date),
        )
        result = self._api.operations.organization_metrics(where).organization_metrics
        return OrganizationMetrics(
            number_of_annotations=result.number_of_annotations,
            number_of_hours=result.number_of_hours,
            number_of_labeled_assets=result.number_of_labeled_assets,
        )
