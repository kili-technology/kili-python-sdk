"""The organizations namespace."""

from datetime import datetime, timedelta, timezone
from typing import Optional

import pytest
from typeguard import TypeCheckError

from kili.domain_api.enums import Granularity, LicenseType, OrganizationMetricName
from kili.domain_api.fields import LicenseFields, OrganizationFields, UserFields
from kili.domain_api.graphql.partial import FieldNotSelectedError
from kili.domain_api.models import Organization
from kili.domain_api.organizations import (
    MetricTotal,
    MetricUsage,
    OrganizationMetrics,
    ProjectUsage,
    UsageDetail,
)
from kili.domain_api.views import LicenseView, OrganizationView
from kili.utils.logcontext import LogContext

LABELED_ASSETS = OrganizationMetricName.LABELED_ASSETS
LABELING_TIME = OrganizationMetricName.LABELING_TIME


def organization_rows(count):
    return [{"id": f"organization-{index}"} for index in range(count)]


def project_rows(count):
    return [
        {
            "projectId": f"project-{index}",
            "projectTitle": f"Project {index}",
            "isDeleted": False,
            "metrics": [{"metric": "LABELED_ASSETS", "total": float(count - index)}],
        }
        for index in range(count)
    ]


def answer_usage_by_project(api, rows):
    """Answer the usage per project as the API pages it: a page, and the number of projects."""
    api.answer(
        "organizationMetricsAnalyticsByProject",
        lambda variables: {
            "data": rows[variables["skip"] : variables["skip"] + variables["first"]],
            "totalCount": len(rows),
        },
    )


def test_list_returns_the_organizations_with_the_default_fields(kili, api):
    api.answer("countOrganizations", 1)
    api.answer_pages("organizations", [{"id": "organization-1", "name": "Kili"}])

    organizations = kili.organizations.list()

    assert len(organizations) == 1
    organization = organizations[0]
    assert isinstance(organization, Organization)
    assert (organization.id, organization.name) == ("organization-1", "Kili")
    with pytest.raises(FieldNotSelectedError, match="OrganizationFields.license"):
        _ = organization.license
    assert api.documents_of("organizations") == [
        "query organizations($where_0: OrganizationWhere!, $first_0: PageSize!, $skip_0: Int!) {\n"
        "  organizations(where: $where_0, first: $first_0, skip: $skip_0) {\n"
        "    id\n"
        "    name\n"
        "  }\n"
        "}"
    ]
    assert api.variables_of("organizations") == [{"where": {}, "first": 1, "skip": 0}]
    assert api.variables_of("countOrganizations") == [{"where": {}}]


def test_list_fetches_the_users_and_the_licence_asked_for(kili, api):
    api.answer("countOrganizations", 1)
    api.answer_pages(
        "organizations",
        [
            {
                "createdAt": "2026-01-05T09:00:00.000Z",
                "activeUsersCount": 2,
                "users": [{"email": "jane@kili.test"}, {"email": "john@kili.test"}],
                "license": {"type": "PAID", "expiryDate": "2036-02-22T10:31:40+01:00", "seats": 5},
            }
        ],
    )

    organization = kili.organizations.list(
        fields=[
            OrganizationFields.created_at,
            OrganizationFields.active_users_count,
            OrganizationFields.users().fields(UserFields.email),
            OrganizationFields.license().fields(
                LicenseFields.type_, LicenseFields.expiry_date, LicenseFields.seats
            ),
        ]
    )[0]

    assert organization.created_at.year == 2026
    assert organization.active_users_count == 2
    assert [user.email for user in organization.users] == ["jane@kili.test", "john@kili.test"]
    assert organization.license.type_ == LicenseType.PAID
    assert organization.license.expiry_date == "2036-02-22T10:31:40+01:00"
    assert organization.license.seats == 5
    assert (
        "    createdAt\n    activeUsersCount\n    users {\n      email\n    }\n"
        "    license {\n      type\n      expiryDate\n      seats\n    }\n"
        in api.documents_of("organizations")[0]
    )


def test_list_with_a_view_fetches_its_fields_and_returns_it(kili, api):
    class Seats(LicenseView):
        seats: Optional[int]

    class Licensed(OrganizationView):
        name: str
        license: Optional[Seats]

    api.answer("countOrganizations", 1)
    api.answer_pages("organizations", [{"name": "Kili", "license": {"seats": 5}}])

    organizations = kili.organizations.list(view=Licensed)

    assert organizations == [Licensed(name="Kili", license=Seats(seats=5))]
    assert "    name\n    license {\n      seats\n    }\n" in api.documents_of("organizations")[0]


def test_list_refuses_fields_with_a_view(kili):
    class OnlyId(OrganizationView):
        id: str

    with pytest.raises(ValueError, match="`fields` and `view` both given"):
        kili.organizations.list(fields=[OrganizationFields.id], view=OnlyId)


def test_list_refuses_the_fields_of_another_object(kili):
    with pytest.raises(TypeCheckError):
        kili.organizations.list(fields=[LicenseFields.seats])


def test_list_pages_through_the_organizations(kili, api):
    api.answer("countOrganizations", 250)
    api.answer_pages("organizations", organization_rows(250))

    organizations = kili.organizations.list(fields=[OrganizationFields.id], skip=20, first=180)

    assert [organization.id for organization in organizations] == [
        f"organization-{index}" for index in range(20, 200)
    ]
    assert [(v["skip"], v["first"]) for v in api.variables_of("organizations")] == [
        (20, 100),
        (120, 80),
    ]


def test_the_filter_becomes_the_where_of_the_request(kili, api):
    api.answer("countOrganizations", 0)

    organizations = kili.organizations.list(
        filter={"email": "Jane@Kili.Test", "organization_id": "organization-1"}
    )

    assert organizations == []
    assert api.variables_of("countOrganizations") == [
        {"where": {"id": "organization-1", "user": {"email": "jane@kili.test"}}}
    ]
    assert "organizations" not in api.root_fields  # nothing to fetch


def test_an_unknown_filter_is_refused(kili):
    with pytest.raises(TypeCheckError):
        kili.organizations.count(filter={"id": "organization-1"})


def test_the_generator_requests_nothing_before_it_is_read_and_does_not_count(kili, api):
    api.answer_pages("organizations", organization_rows(150))

    organizations = kili.organizations.list_as_generator(
        fields=[OrganizationFields.id], filter={"email": "jane@kili.test"}
    )

    assert api.requests == []
    assert next(organizations).id == "organization-0"
    assert api.root_fields == ["organizations"]
    assert len(list(organizations)) == 149
    assert api.root_fields == ["organizations", "organizations"]
    assert api.variables_of("organizations")[0]["where"] == {"user": {"email": "jane@kili.test"}}


def test_the_generator_returns_the_view(kili, api):
    class OnlyId(OrganizationView):
        id: str

    api.answer_pages("organizations", organization_rows(2))

    organizations = kili.organizations.list_as_generator(view=OnlyId, first=1)

    assert list(organizations) == [OnlyId(id="organization-0")]


def test_count_counts_the_organizations_of_the_filter(kili, api):
    api.answer("countOrganizations", 4)

    assert kili.organizations.count(filter={"organization_id": "organization-1"}) == 4
    assert api.variables_of("countOrganizations") == [{"where": {"id": "organization-1"}}]


def test_usage_returns_each_metric_with_its_total_and_its_details(kili, api):
    api.answer(
        "organizationMetricsAnalytics",
        [
            {
                "metric": "LABELED_ASSETS",
                "total": 12.0,
                "details": [
                    {"timestamp": "2026-10-01T00:00:00.000Z", "value": 5.0},
                    {"timestamp": "2026-10-02T00:00:00.000Z", "value": 7.0},
                ],
            },
            {"metric": "LABELING_TIME", "total": 340.5, "details": None},
        ],
    )

    usage = kili.organizations.usage()

    assert usage == [
        MetricUsage(
            metric=LABELED_ASSETS,
            total=12.0,
            details=[
                UsageDetail(timestamp=datetime(2026, 10, 1, tzinfo=timezone.utc), value=5.0),
                UsageDetail(timestamp=datetime(2026, 10, 2, tzinfo=timezone.utc), value=7.0),
            ],
        ),
        MetricUsage(metric=LABELING_TIME, total=340.5, details=[]),
    ]
    assert api.variables_of("organizationMetricsAnalytics") == [
        {
            "where": {
                "metrics": [
                    "LABELED_ASSETS",
                    "NUMBER_OF_ANNOTATIONS",
                    "ROOT_NUMBER_OF_ANNOTATIONS",
                    "LABELING_TIME",
                    "REVIEW_TIME",
                ]
            }
        }
    ]


def test_usage_sends_its_period_in_utc_and_its_other_arguments(kili, api):
    api.answer("organizationMetricsAnalytics", [])
    paris = timezone(timedelta(hours=2))

    usage = kili.organizations.usage(
        metrics=[LABELED_ASSETS],
        start_date=datetime(2026, 10, 1),
        end_date=datetime(2026, 11, 1, 1, 30, tzinfo=paris),
        granularity=Granularity.DAY,
        project_id="project-1",
        organization_id="organization-1",
    )

    assert usage == []
    assert api.variables_of("organizationMetricsAnalytics") == [
        {
            "where": {
                "metrics": ["LABELED_ASSETS"],
                "startDate": "2026-10-01T00:00:00Z",
                "endDate": "2026-10-31T23:30:00Z",
                "granularity": "DAY",
                "projectId": "project-1",
                "organizationId": "organization-1",
            }
        }
    ]


def test_usage_of_an_organization_without_any_is_empty(kili, api):
    api.answer("organizationMetricsAnalytics", None)

    assert kili.organizations.usage(metrics=[LABELED_ASSETS]) == []


def test_usage_needs_a_metric(kili, api):
    with pytest.raises(ValueError, match="No metric to read"):
        kili.organizations.usage(metrics=[])

    assert api.requests == []


def test_usage_refuses_a_metric_given_by_its_name(kili):
    with pytest.raises(TypeCheckError):
        kili.organizations.usage(metrics=["LABELED_ASSETS"])


def test_usage_by_project_returns_the_projects_with_their_totals(kili, api):
    answer_usage_by_project(api, project_rows(2))

    projects = kili.organizations.usage_by_project(
        metrics=[LABELED_ASSETS],
        start_date=datetime(2026, 10, 1),
        end_date=datetime(2026, 11, 1),
        search_query="shelves",
        organization_id="organization-1",
    )

    assert projects == [
        ProjectUsage(
            project_id="project-0",
            project_title="Project 0",
            is_deleted=False,
            metrics=[MetricTotal(metric=LABELED_ASSETS, total=2.0)],
        ),
        ProjectUsage(
            project_id="project-1",
            project_title="Project 1",
            is_deleted=False,
            metrics=[MetricTotal(metric=LABELED_ASSETS, total=1.0)],
        ),
    ]
    assert api.variables_of("organizationMetricsAnalyticsByProject") == [
        {
            "where": {
                "metrics": ["LABELED_ASSETS"],
                "startDate": "2026-10-01T00:00:00Z",
                "endDate": "2026-11-01T00:00:00Z",
                "searchQuery": "shelves",
                "organizationId": "organization-1",
            },
            "first": 50,
            "skip": 0,
        }
    ]


def test_usage_by_project_asks_for_the_default_metrics(kili, api):
    answer_usage_by_project(api, [])

    assert kili.organizations.usage_by_project() == []
    assert api.variables_of("organizationMetricsAnalyticsByProject")[0]["where"] == {
        "metrics": [
            "LABELED_ASSETS",
            "NUMBER_OF_ANNOTATIONS",
            "ROOT_NUMBER_OF_ANNOTATIONS",
            "LABELING_TIME",
        ]
    }


def test_usage_by_project_pages_by_fifty_until_the_last_project(kili, api):
    answer_usage_by_project(api, project_rows(120))

    projects = kili.organizations.usage_by_project(metrics=[LABELED_ASSETS])

    assert [project.project_id for project in projects] == [f"project-{i}" for i in range(120)]
    assert [
        (v["skip"], v["first"]) for v in api.variables_of("organizationMetricsAnalyticsByProject")
    ] == [(0, 50), (50, 50), (100, 50)]


def test_usage_by_project_stops_at_the_total_without_an_empty_page(kili, api):
    answer_usage_by_project(api, project_rows(100))

    projects = kili.organizations.usage_by_project(metrics=[LABELED_ASSETS])

    assert len(projects) == 100
    assert len(api.variables_of("organizationMetricsAnalyticsByProject")) == 2


def test_usage_by_project_skips_and_limits(kili, api):
    answer_usage_by_project(api, project_rows(200))

    projects = kili.organizations.usage_by_project(metrics=[LABELED_ASSETS], skip=30, first=70)

    assert [project.project_id for project in projects] == [f"project-{i}" for i in range(30, 100)]
    assert [
        (v["skip"], v["first"]) for v in api.variables_of("organizationMetricsAnalyticsByProject")
    ] == [(30, 50), (80, 20)]


def test_usage_by_project_of_no_project_requests_nothing(kili, api):
    assert kili.organizations.usage_by_project(metrics=[LABELED_ASSETS], first=0) == []
    assert api.requests == []


def test_usage_by_project_needs_a_metric(kili, api):
    with pytest.raises(ValueError, match="No metric to read"):
        kili.organizations.usage_by_project(metrics=[])

    assert api.requests == []


def test_the_usage_by_project_generator_requests_nothing_before_it_is_read(kili, api):
    answer_usage_by_project(api, project_rows(70))

    projects = kili.organizations.usage_by_project_as_generator(metrics=[LABELED_ASSETS])

    assert api.requests == []
    assert next(projects).project_id == "project-0"
    assert len(api.requests) == 1
    assert len(list(projects)) == 69
    assert len(api.requests) == 2


def test_the_usage_by_project_generator_checks_its_metrics_when_it_is_called(kili):
    with pytest.raises(ValueError, match="No metric to read"):
        kili.organizations.usage_by_project_as_generator(metrics=[])


def test_metrics_is_deprecated_and_returns_what_the_organization_labeled(kili, api):
    api.answer(
        "organizationMetrics",
        {"numberOfAnnotations": 18, "numberOfHours": 5.5, "numberOfLabeledAssets": 3},
    )

    with pytest.warns(DeprecationWarning) as records:
        metrics = kili.organizations.metrics(
            organization_id="organization-1",
            start_date=datetime(2026, 1, 1),
            end_date=datetime(2026, 1, 5, 12, tzinfo=timezone(timedelta(hours=-5))),
        )

    assert [str(record.message) for record in records] == [
        "kili.organizations.metrics() is deprecated and will be removed: use"
        " kili.organizations.usage() instead, which counts as the Usage and license page of the"
        " app does."
    ]
    # reported in the caller's file: Python hides a deprecation reported in the SDK's
    assert records[0].filename == __file__
    assert metrics == OrganizationMetrics(
        number_of_annotations=18, number_of_hours=5.5, number_of_labeled_assets=3
    )
    assert api.variables_of("organizationMetrics") == [
        {
            "where": {
                "organizationId": "organization-1",
                "startDate": "2026-01-01T00:00:00Z",
                "endDate": "2026-01-05T17:00:00Z",
            }
        }
    ]


def test_metrics_without_dates_bounds_no_period(kili, api):
    api.answer(
        "organizationMetrics",
        {"numberOfAnnotations": 0, "numberOfHours": 0, "numberOfLabeledAssets": 0},
    )

    with pytest.warns(DeprecationWarning):
        kili.organizations.metrics("organization-1")

    assert api.variables_of("organizationMetrics") == [
        {"where": {"organizationId": "organization-1"}}
    ]


def test_a_call_is_named_in_the_headers_of_its_requests(kili, api):
    api.answer("countOrganizations", 0)

    kili.organizations.count()

    assert LogContext()["kili-client-method-name"] == "organizations.count"


def test_calling_the_namespace_lists_its_methods(kili):
    with pytest.raises(TypeError, match=r"kili\.organizations\.usage_by_project\(\)"):
        kili.organizations()
