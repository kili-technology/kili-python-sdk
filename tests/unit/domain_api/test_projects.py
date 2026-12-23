"""The projects namespace, with the members and the workflow of a project."""

import json
import warnings
from typing import Optional

import pytest
import requests
from typeguard import TypeCheckError

from kili.domain_api.common import project_creation
from kili.domain_api.common.tag_ids import tag_ids_of_labels
from kili.domain_api.enums import (
    ComplianceTag,
    DemoProjectType,
    InputType,
    ProjectRole,
    ProjectUserStatus,
    StepType,
)
from kili.domain_api.fields import (
    ProjectFields,
    ProjectUserFields,
    ProjectWorkflowStepFields,
    UserFields,
)
from kili.domain_api.graphql.partial import FieldNotSelectedError
from kili.domain_api.models import (
    Project,
    ProjectUser,
    ProjectWorkflowSettings,
    ProjectWorkflowStep,
)
from kili.domain_api.views import ProjectUserView, ProjectView, ProjectWorkflowStepView, UserView
from kili.exceptions import MutationOutcomeUnknownError, NotFound
from kili.utils.logcontext import LogContext

INTERFACE = {"jobs": {"JOB": {"mlTask": "CLASSIFICATION"}}}

TAGS = [
    {"id": "tag-1", "label": "production"},
    {"id": "tag-2", "label": "draft"},
    {"id": "tag-3", "label": "twice"},
    {"id": "tag-4", "label": "twice"},
]


def paged(rows):
    """Answer a root field from the rows: a page of them when the request asks for a page."""

    def answer(variables):
        skip = variables.get("skip", 0)
        return rows[skip : skip + variables.get("first", len(rows))]

    return answer


def project_info(project_id="project-1", **fields):
    return {"id": project_id, "title": "Invoices", "description": "", "instructions": "", **fields}


# ---------------------------------------------------------------------------------------------
# projects: list, count
# ---------------------------------------------------------------------------------------------


def test_list_returns_the_projects_with_the_default_fields(kili, api):
    api.answer("countProjects", 1)
    api.answer_pages(
        "projects",
        [
            {
                "id": "project-1",
                "title": "Invoices",
                "inputType": "PDF",
                "jsonInterface": json.dumps(INTERFACE),
                "consensusTotCoverage": 0,
                "minConsensusSize": 1,
                "reviewCoverage": 100,
                "roles": [
                    {
                        "id": "role-1",
                        "role": "ADMIN",
                        "user": {"id": "user-1", "email": "ann@kili.test"},
                    }
                ],
            }
        ],
    )

    projects = kili.projects.list()

    assert len(projects) == 1
    project = projects[0]
    assert isinstance(project, Project)
    assert (project.id, project.title, project.input_type) == ("project-1", "Invoices", "PDF")
    assert project.input_type is InputType.PDF
    assert project.json_interface == INTERFACE
    assert project.roles is not None
    assert (project.roles[0].role, project.roles[0].user.email) == (
        ProjectRole.ADMIN,
        "ann@kili.test",
    )
    with pytest.raises(FieldNotSelectedError, match="ProjectFields.description"):
        _ = project.description
    assert api.documents_of("projects") == [
        "query projects($where_0: ProjectWhere!, $first_0: PageSize!, $skip_0: Int!) {\n"
        "  projects(where: $where_0, first: $first_0, skip: $skip_0) {\n"
        "    id\n"
        "    title\n"
        "    inputType\n"
        "    jsonInterface\n"
        "    consensusTotCoverage\n"
        "    minConsensusSize\n"
        "    reviewCoverage\n"
        "    roles {\n"
        "      id\n"
        "      role\n"
        "      user {\n"
        "        id\n"
        "        email\n"
        "      }\n"
        "    }\n"
        "  }\n"
        "}"
    ]
    assert api.variables_of("projects") == [{"where": {}, "first": 1, "skip": 0}]
    assert api.variables_of("countProjects") == [{"where": {}}]


def test_list_fetches_the_fields_asked_for(kili, api):
    api.answer("countProjects", 1)
    api.answer_pages(
        "projects",
        [{"id": "project-1", "numberOfAssets": 12, "author": {"email": "ann@kili.test"}}],
    )

    projects = kili.projects.list(
        fields=[
            ProjectFields.id,
            ProjectFields.number_of_assets,
            ProjectFields.author().fields(UserFields.email),
        ]
    )

    assert (projects[0].number_of_assets, projects[0].author.email) == (12, "ann@kili.test")
    assert (
        "    id\n    numberOfAssets\n    author {\n      email\n    }\n"
        in api.documents_of("projects")[0]
    )


def test_list_with_a_view_fetches_its_fields_and_returns_it(kili, api):
    class Member(ProjectUserView):
        role: ProjectRole

    class Summary(ProjectView):
        id: str
        title: Optional[str]
        roles: list[Member]

    api.answer("countProjects", 1)
    api.answer_pages(
        "projects", [{"id": "project-1", "title": "Invoices", "roles": [{"role": "REVIEWER"}]}]
    )

    projects = kili.projects.list(view=Summary)

    assert projects == [
        Summary(id="project-1", title="Invoices", roles=[Member(role=ProjectRole.REVIEWER)])
    ]
    assert "    id\n    title\n    roles {\n      role\n    }\n" in api.documents_of("projects")[0]


def test_list_refuses_fields_with_a_view(kili):
    class OnlyId(ProjectView):
        id: str

    with pytest.raises(ValueError, match="`fields` and `view` both given"):
        kili.projects.list(fields=[ProjectFields.id], view=OnlyId)


def test_list_refuses_the_fields_of_another_object(kili):
    with pytest.raises(TypeCheckError):
        kili.projects.list(fields=[UserFields.email])


def test_list_pages_through_the_projects(kili, api):
    api.answer("countProjects", 250)
    api.answer_pages("projects", [{"id": f"project-{index}"} for index in range(250)])

    projects = kili.projects.list(fields=[ProjectFields.id], skip=20, first=180)

    assert [project.id for project in projects] == [f"project-{index}" for index in range(20, 200)]
    assert [(v["skip"], v["first"]) for v in api.variables_of("projects")] == [(20, 100), (120, 80)]


def test_the_filter_becomes_the_where_of_the_request(kili, api):
    api.answer("countProjects", 0)

    kili.projects.list(
        filter={
            "archived": False,
            "deleted": True,
            "organization_id": "organization-1",
            "project_id": "project-1",
            "search_query": "Invoices%",
            "starred": True,
            "updated_at_gte": "2026-01-01",
            "updated_at_lte": "2026-12-31",
        }
    )

    assert api.variables_of("countProjects") == [
        {
            "where": {
                "archived": False,
                "deleted": True,
                "organizationId": "organization-1",
                "id": "project-1",
                "searchQuery": "Invoices%",
                "starred": True,
                "updatedAtGte": "2026-01-01",
                "updatedAtLte": "2026-12-31",
            }
        }
    ]
    assert "projects" not in api.root_fields  # nothing to fetch


def test_an_unknown_filter_is_refused(kili):
    with pytest.raises(TypeCheckError):
        kili.projects.count(filter={"title": "Invoices"})


def test_the_tag_labels_of_the_filter_are_looked_up_in_the_organization(kili, api):
    api.answer("listTagsByOrg", TAGS)
    api.answer("countProjects", 2)

    count = kili.projects.count(filter={"tags_in": ["draft", "production"]})

    assert count == 2
    assert api.variables_of("countProjects") == [{"where": {"tagIds": ["tag-2", "tag-1"]}}]


def test_no_tag_label_filters_on_no_tag(kili, api):
    api.answer("countProjects", 2)

    kili.projects.count(filter={"tags_in": []})

    assert api.root_fields == ["countProjects"]
    assert api.variables_of("countProjects") == [{"where": {}}]


@pytest.mark.parametrize(
    ("label", "message"),
    [
        (
            "unknown",
            r"^Tag `unknown` not found in organization. Its tags: \['production', 'draft', 'twice'\]$",
        ),
        ("twice", r"^Several tags with ids \(\['tag-3', 'tag-4'\]\) have the same label `twice`.$"),
    ],
)
def test_a_label_of_no_tag_or_of_several_is_refused(kili, api, label, message):
    api.answer("listTagsByOrg", TAGS)

    with pytest.raises(ValueError, match=message):
        kili.projects.list(filter={"tags_in": [label]})

    assert api.root_fields == ["listTagsByOrg"]


def test_tag_ids_come_in_the_order_of_the_labels(kili, api):
    api.answer("listTagsByOrg", TAGS)

    tag_ids = tag_ids_of_labels(kili.graphql, ["draft", "production", "draft"])

    assert tag_ids == ["tag-2", "tag-1", "tag-2"]


def test_the_generator_requests_nothing_before_it_is_read_and_does_not_count(kili, api):
    api.answer_pages("projects", [{"id": f"project-{index}"} for index in range(150)])

    projects = kili.projects.list_as_generator(fields=[ProjectFields.id])

    assert api.requests == []
    assert next(projects).id == "project-0"
    assert api.root_fields == ["projects"]
    assert len(list(projects)) == 149
    assert api.root_fields == ["projects", "projects"]


def test_the_generator_looks_up_the_tags_when_it_is_called(kili, api):
    api.answer("listTagsByOrg", TAGS)

    with pytest.raises(ValueError, match="Tag `unknown` not found"):
        kili.projects.list_as_generator(filter={"tags_in": ["unknown"]})


def test_the_generator_with_a_view(kili, api):
    class OnlyId(ProjectView):
        id: str

    api.answer_pages("projects", [{"id": "project-1"}])

    assert list(kili.projects.list_as_generator(view=OnlyId, first=1)) == [OnlyId(id="project-1")]
    assert api.variables_of("projects") == [{"where": {}, "first": 1, "skip": 0}]


def test_count(kili, api):
    api.answer("countProjects", 7)

    assert kili.projects.count(filter={"archived": True}) == 7
    assert api.variables_of("countProjects") == [{"where": {"archived": True}}]


# ---------------------------------------------------------------------------------------------
# projects: create
# ---------------------------------------------------------------------------------------------


def test_create_sends_the_project_and_returns_it(kili, api):
    api.answer("createProject", {"id": "project-new"})
    api.answer("projects", [{"id": "project-new"}])

    project = kili.projects.create(
        title="Invoices", input_type=InputType.PDF, json_interface=INTERFACE
    )

    assert isinstance(project, Project)
    assert project.id == "project-new"
    assert api.variables_of("createProject") == [
        {
            "data": {
                "title": "Invoices",
                "description": "",
                "inputType": "PDF",
                "jsonInterface": json.dumps(INTERFACE),
            }
        }
    ]
    assert api.root_fields == ["createProject", "projects"]
    assert api.variables_of("projects") == [{"where": {"id": "project-new"}}]


def test_create_with_compliance_tags_and_pixel_labeling(kili, api):
    api.answer("createProject", {"id": "project-new"})
    api.answer("projects", [{"id": "project-new"}])

    kili.projects.create(
        title="Fields",
        description="Satellite images",
        input_type=InputType.GEOSPATIAL,
        json_interface=INTERFACE,
        compliance_tags=[ComplianceTag.PHI, ComplianceTag.PII],
        pixel_labeling=True,
    )

    data = api.variables_of("createProject")[0]["data"]
    assert data["complianceTags"] == ["PHI", "PII"]
    assert data["pixelLabeling"] is True
    assert data["description"] == "Satellite images"


def test_create_from_a_demo_project_sends_no_interface(kili, api):
    api.answer("createProject", {"id": "project-new"})
    api.answer("projects", [{"id": "project-new"}])

    kili.projects.create(title="Demo", from_demo_project=DemoProjectType.DEMO_TEXT_TUTORIAL)

    assert api.variables_of("createProject") == [
        {"data": {"title": "Demo", "description": "", "fromDemoProject": "DEMO_TEXT_TUTORIAL"}}
    ]


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({}, "`input_type` and `json_interface` must be set"),
        ({"input_type": InputType.IMAGE}, "`input_type` and `json_interface` must be set"),
        ({"json_interface": INTERFACE}, "`input_type` and `json_interface` must be set"),
        (
            {"input_type": InputType.IMAGE, "json_interface": INTERFACE, "pixel_labeling": True},
            "`pixel_labeling` is only available for `GEOSPATIAL` projects",
        ),
        (
            {"project_id": "source", "pixel_labeling": True},
            "`pixel_labeling` cannot be set when copying a project",
        ),
        (
            {"from_demo_project": DemoProjectType.DEMO_TEXT_TUTORIAL, "pixel_labeling": True},
            "`pixel_labeling` cannot be set when creating a project from a demo project",
        ),
        (
            {"project_id": "source", "input_type": InputType.IMAGE},
            "cannot be set with `project_id`",
        ),
        (
            {"project_id": "source", "json_interface": INTERFACE},
            "cannot be set with `project_id`",
        ),
        (
            {"project_id": "source", "from_demo_project": DemoProjectType.DEMO_TEXT_TUTORIAL},
            "cannot be set with `project_id`",
        ),
    ],
)
def test_create_refuses_arguments_that_do_not_go_together(kili, api, arguments, message):
    with pytest.raises(ValueError, match=message):
        kili.projects.create(title="Invoices", **arguments)

    assert api.requests == []


def test_create_refuses_an_input_type_given_by_its_name(kili):
    with pytest.raises(TypeCheckError):
        kili.projects.create(title="Invoices", input_type="PDF", json_interface=INTERFACE)


def test_create_tags_the_project_with_the_tags_of_those_labels(kili, api):
    api.answer("listTagsByOrg", TAGS)
    api.answer("createProject", {"id": "project-new"})
    api.answer("projects", [{"id": "project-new"}])
    api.answer("checkTag", lambda variables: {"id": variables["data"]["tagId"]})

    kili.projects.create(
        title="Invoices",
        input_type=InputType.PDF,
        json_interface=INTERFACE,
        tags=["draft", "production", "draft"],
    )

    assert api.root_fields == ["listTagsByOrg", "createProject", "projects", "checkTag", "checkTag"]
    assert api.variables_of("checkTag") == [
        {"data": {"projectId": "project-new", "tagId": "tag-2"}},
        {"data": {"projectId": "project-new", "tagId": "tag-1"}},
    ]


def test_create_with_an_unknown_tag_creates_nothing(kili, api):
    api.answer("listTagsByOrg", TAGS)

    with pytest.raises(ValueError, match="Tag `unknown` not found"):
        kili.projects.create(
            title="Invoices", input_type=InputType.PDF, json_interface=INTERFACE, tags=["unknown"]
        )

    assert api.root_fields == ["listTagsByOrg"]


def test_create_waits_until_the_project_can_be_read(kili, api, monkeypatch):
    sleeps = []
    monkeypatch.setattr(project_creation.time, "sleep", sleeps.append)
    reads = iter([[], [], [{"id": "project-new"}]])
    api.answer("createProject", {"id": "project-new"})
    api.answer("projects", lambda _: next(reads))

    project = kili.projects.create(
        title="Invoices", input_type=InputType.PDF, json_interface=INTERFACE
    )

    assert project.id == "project-new"
    assert sleeps == [1, 1]
    assert api.root_fields == ["createProject", "projects", "projects", "projects"]


def test_create_gives_up_on_a_project_that_cannot_be_read_after_a_minute(kili, api, monkeypatch):
    clock = iter([0, 30, 61])
    monkeypatch.setattr(project_creation.time, "sleep", lambda _: None)
    monkeypatch.setattr(project_creation.time, "monotonic", lambda: next(clock))
    api.answer("createProject", {"id": "project-new"})
    api.answer("projects", [])

    with pytest.raises(NotFound, match="project-new.*could not be read"):
        kili.projects.create(title="Invoices", input_type=InputType.PDF, json_interface=INTERFACE)

    assert api.root_fields == ["createProject", "projects", "projects"]


def test_create_without_a_project_in_the_answer(kili, api):
    api.answer("createProject", None)

    with pytest.raises(NotFound, match="returned no project"):
        kili.projects.create(title="Invoices", input_type=InputType.PDF, json_interface=INTERFACE)


def source_project(**fields):
    return {
        "id": "source",
        "inputType": "GEOSPATIAL",
        "jsonInterface": json.dumps(INTERFACE),
        "instructions": "",
        "geospatialSettings": None,
        **fields,
    }


def answer_a_creation_from(api, source):
    """Make the API hold the project `source`, and create the project `project-new`."""

    def projects(variables):
        return [source if variables["where"]["id"] == "source" else {"id": "project-new"}]

    api.answer("projects", projects)
    api.answer("createProject", {"id": "project-new"})
    api.answer("updatePropertiesInProject", project_info("project-new"))
    api.answer("checkTag", lambda variables: {"id": variables["data"]["tagId"]})
    api.answer("listTagsByOrg", TAGS)
    api.answer("listTagsByProject", [])


def test_create_from_a_project_takes_its_settings(kili, api):
    answer_a_creation_from(
        api,
        source_project(
            instructions="https://kili.test/guide",
            geospatialSettings={"labelingCRSCode": "PIXEL"},
        ),
    )

    project = kili.projects.create(
        title="Fields 2", description="Second round", project_id="source"
    )

    assert project.id == "project-new"
    assert api.variables_of("createProject") == [
        {
            "data": {
                "title": "Fields 2",
                "description": "Second round",
                "inputType": "GEOSPATIAL",
                "jsonInterface": json.dumps(INTERFACE),
                "pixelLabeling": True,
            }
        }
    ]
    assert api.variables_of("updatePropertiesInProject") == [
        {"data": {"instructions": "https://kili.test/guide"}, "where": {"id": "project-new"}}
    ]
    assert api.variables_of("listTagsByProject") == [{"projectId": "source"}]


@pytest.mark.parametrize("geospatial_settings", [None, {}, {"labelingCRSCode": "EPSG:3857"}])
def test_create_from_a_project_does_not_invent_the_pixel_labeling(kili, api, geospatial_settings):
    answer_a_creation_from(api, source_project(geospatialSettings=geospatial_settings))

    kili.projects.create(title="Fields 2", project_id="source")

    assert "pixelLabeling" not in api.variables_of("createProject")[0]["data"]
    assert "updatePropertiesInProject" not in api.root_fields  # no instructions to copy


def test_create_from_a_project_gives_its_tags_and_the_tags_asked_for(kili, api):
    answer_a_creation_from(api, source_project())
    api.answer(
        "listTagsByProject",
        [{"id": "tag-1", "label": "production"}, {"id": "tag-9", "label": "elsewhere"}],
    )

    with pytest.warns(UserWarning, match="Tag tag-9 doesn't belong to your organization") as caught:
        kili.projects.create(title="Fields 2", project_id="source", tags=["draft", "production"])

    assert [warning.filename for warning in caught] == [__file__]  # the line of the call
    assert [variables["data"]["tagId"] for variables in api.variables_of("checkTag")] == [
        "tag-1",
        "tag-2",
    ]
    # the tags asked for are found, and the project read, before anything is created
    assert api.root_fields.index("createProject") > api.root_fields.index("listTagsByProject")


def test_create_from_a_project_that_is_not_found_creates_nothing(kili, api):
    api.answer("projects", [])

    with pytest.raises(NotFound, match="source"):
        kili.projects.create(title="Fields 2", project_id="source")

    assert api.root_fields == ["projects"]


# ---------------------------------------------------------------------------------------------
# projects: updates, archive, delete
# ---------------------------------------------------------------------------------------------


def test_update_info_sends_what_is_given(kili, api):
    api.answer(
        "updatePropertiesInProject",
        project_info(title="Receipts", instructions="https://kili.test/guide"),
    )

    project = kili.projects.update_info(
        "project-1", title="Receipts", instructions="https://kili.test/guide"
    )

    assert isinstance(project, Project)
    assert (project.id, project.title, project.description, project.instructions) == (
        "project-1",
        "Receipts",
        "",
        "https://kili.test/guide",
    )
    assert api.variables_of("updatePropertiesInProject") == [
        {
            "data": {"title": "Receipts", "instructions": "https://kili.test/guide"},
            "where": {"id": "project-1"},
        }
    ]


def test_update_info_can_empty_a_text(kili, api):
    api.answer("updatePropertiesInProject", project_info())

    kili.projects.update_info("project-1", description="")

    assert api.variables_of("updatePropertiesInProject")[0]["data"] == {"description": ""}


def test_update_info_of_a_project_the_api_does_not_return(kili, api):
    api.answer("updatePropertiesInProject", None)

    with pytest.raises(NotFound, match="project-1"):
        kili.projects.update_info("project-1", title="Receipts")


def test_update_interface_sends_the_interface_and_returns_it_parsed(kili, api):
    api.answer(
        "updatePropertiesInProject",
        lambda variables: {"id": "project-1", "jsonInterface": variables["data"]["jsonInterface"]},
    )

    project = kili.projects.update_interface("project-1", INTERFACE)

    assert project.json_interface == INTERFACE
    assert api.variables_of("updatePropertiesInProject") == [
        {"data": {"jsonInterface": json.dumps(INTERFACE)}, "where": {"id": "project-1"}}
    ]


def test_update_workflow_settings_keeps_what_is_set_to_false(kili, api):
    api.answer(
        "updatePropertiesInProject",
        {
            "id": "project-1",
            "canNavigateBetweenAssets": True,
            "canSkipAsset": False,
            "shouldAutoAssign": True,
        },
    )

    project = kili.projects.update_workflow_settings(
        "project-1", can_skip_asset=False, should_auto_assign=True
    )

    assert (project.can_navigate_between_assets, project.can_skip_asset) == (True, False)
    assert project.should_auto_assign is True
    assert api.variables_of("updatePropertiesInProject") == [
        {"data": {"canSkipAsset": False, "shouldAutoAssign": True}, "where": {"id": "project-1"}}
    ]


def test_update_metadata_properties_completes_each_property(kili, api):
    api.answer(
        "updatePropertiesInProject",
        lambda variables: {
            "id": "project-1",
            "metadataProperties": variables["data"]["metadataProperties"],
        },
    )
    properties = {"customer": {}, "price": {"type": "number", "visibleByLabeler": False}}

    project = kili.projects.update_metadata_properties("project-1", properties)

    assert project.metadata_properties == {
        "customer": {
            "filterable": True,
            "type": "string",
            "visibleByLabeler": True,
            "visibleByReviewer": True,
        },
        "price": {
            "filterable": True,
            "type": "number",
            "visibleByLabeler": False,
            "visibleByReviewer": True,
        },
    }
    assert properties == {"customer": {}, "price": {"type": "number", "visibleByLabeler": False}}
    assert api.variables_of("updatePropertiesInProject")[0]["where"] == {"id": "project-1"}


def test_update_privacy_settings_changes_both(kili, api):
    api.answer("updateProjectAnonymization", {"id": "project-1", "isAnonymized": True})
    api.answer("updatePropertiesInProject", {"id": "project-1", "complianceTags": ["PHI"]})

    project = kili.projects.update_privacy_settings(
        "project-1", compliance_tags=[ComplianceTag.PHI], should_anonymize=True
    )

    assert (project.id, project.is_anonymized) == ("project-1", True)
    assert project.compliance_tags == [ComplianceTag.PHI]
    assert api.root_fields == ["updateProjectAnonymization", "updatePropertiesInProject"]
    assert api.variables_of("updateProjectAnonymization") == [
        {"input": {"id": "project-1", "shouldAnonymize": True}}
    ]
    assert api.variables_of("updatePropertiesInProject") == [
        {"data": {"complianceTags": ["PHI"]}, "where": {"id": "project-1"}}
    ]


def test_update_privacy_settings_changes_only_what_is_given(kili, api):
    api.answer("updateProjectAnonymization", {"id": "project-1", "isAnonymized": False})

    project = kili.projects.update_privacy_settings("project-1", should_anonymize=False)

    assert project.is_anonymized is False
    assert api.root_fields == ["updateProjectAnonymization"]
    with pytest.raises(FieldNotSelectedError):
        _ = project.compliance_tags


def test_update_privacy_settings_can_remove_the_compliance_tags(kili, api):
    api.answer("updatePropertiesInProject", {"id": "project-1", "complianceTags": []})

    project = kili.projects.update_privacy_settings("project-1", compliance_tags=[])

    assert project.compliance_tags == []
    assert api.root_fields == ["updatePropertiesInProject"]
    assert api.variables_of("updatePropertiesInProject")[0]["data"] == {"complianceTags": []}


@pytest.mark.parametrize(
    ("method", "arguments"),
    [
        ("update_info", "`description`, `title` or `instructions`"),
        ("update_workflow_settings", "`can_navigate_between_assets`, `can_skip_asset` or"),
        ("update_privacy_settings", "`compliance_tags` or `should_anonymize`"),
    ],
)
def test_an_update_of_nothing_is_refused(kili, api, method, arguments):
    with pytest.raises(ValueError, match=f"Nothing to update: give {arguments}"):
        getattr(kili.projects, method)("project-1")

    assert api.requests == []


@pytest.mark.parametrize(
    ("method", "archived", "archived_at"),
    [("archive", True, "2026-12-22T10:00:00.000Z"), ("unarchive", False, None)],
)
def test_archive_and_unarchive(kili, api, method, archived, archived_at):
    api.answer("updatePropertiesInProject", {"id": "project-1", "archivedAt": archived_at})

    project = getattr(kili.projects, method)("project-1")

    assert project.id == "project-1"
    assert (project.archived_at is not None) is archived
    assert api.variables_of("updatePropertiesInProject") == [
        {"data": {"archived": archived}, "where": {"id": "project-1"}}
    ]


def test_delete_returns_the_id_of_the_project(kili, api):
    api.answer("deleteProjectAsynchronously", "project-1")

    assert kili.projects.delete("project-1") == "project-1"
    assert api.variables_of("deleteProjectAsynchronously") == [{"where": {"id": "project-1"}}]


# ---------------------------------------------------------------------------------------------
# projects: copy
# ---------------------------------------------------------------------------------------------


def copy_source(**fields):
    return {
        "id": "source",
        "title": "Invoices",
        "inputType": "PDF",
        "workflowVersion": "V2",
        **fields,
    }


def answer_a_copy_of(api, source, titles=()):
    """Make the API hold `source`, and projects of those titles, and copy it to `copy-1`."""

    def projects(variables):
        if "searchQuery" in variables["where"]:
            return paged([{"title": title} for title in titles])(variables)
        return [{**source, "dataConnections": source.get("dataConnections", [])}]

    api.answer("projects", projects)
    api.answer("copyProject", "copy-1")
    api.answer(
        "updatePropertiesInProject",
        lambda variables: project_info(
            "copy-1",
            title=variables["data"]["title"],
            description=variables["data"].get("description", "Bills"),
        ),
    )


def test_copy_copies_the_project_and_names_the_copy(kili, api):
    answer_a_copy_of(api, copy_source())

    copy = kili.projects.copy("source")

    assert isinstance(copy, Project)
    assert (copy.id, copy.title, copy.description) == ("copy-1", "Invoices (copy)", "Bills")
    assert api.variables_of("copyProject") == [
        {"data": {"projectId": "source", "shouldCopyAssets": False, "shouldCopyUsers": True}}
    ]
    assert api.variables_of("updatePropertiesInProject") == [
        {"data": {"title": "Invoices (copy)"}, "where": {"id": "copy-1"}}
    ]
    assert {"where": {"searchQuery": "Invoices%"}, "first": 100, "skip": 0} in api.variables_of(
        "projects"
    )
    assert "copyLabels" not in api.root_fields


def test_copy_gives_the_api_ten_minutes(kili, api):
    answer_a_copy_of(api, copy_source())

    kili.projects.copy("source")

    copies = [
        call for call in api.graphql_client.execute.call_args_list if "copyProject" in call.args[0]
    ]
    assert [call.kwargs["timeout"] for call in copies] == [600]


@pytest.mark.parametrize(
    ("titles", "title"),
    [
        (["Invoices"], "Invoices (copy)"),
        (["Invoices", "Invoices (copy)"], "Invoices (copy 1)"),
        (["Invoices", "Invoices (copy)", "Invoices (copy 1)"], "Invoices (copy 2)"),
        (["Invoices", "Invoices (copy 1)"], "Invoices (copy)"),
    ],
)
def test_copy_finds_a_title_that_is_not_taken(kili, api, titles, title):
    answer_a_copy_of(api, copy_source(), titles)

    assert kili.projects.copy("source").title == title


def test_copy_with_a_title_and_a_description(kili, api):
    answer_a_copy_of(api, copy_source())

    copy = kili.projects.copy(
        "source", title="Second round", description="", copy_members=False, copy_assets=True
    )

    assert (copy.title, copy.description) == ("Second round", "")
    assert api.variables_of("copyProject") == [
        {"data": {"projectId": "source", "shouldCopyAssets": True, "shouldCopyUsers": False}}
    ]
    assert api.variables_of("updatePropertiesInProject")[0]["data"] == {
        "title": "Second round",
        "description": "",
    }
    # no title to find
    assert all("searchQuery" not in v["where"] for v in api.variables_of("projects"))


@pytest.mark.parametrize(
    ("arguments", "argument"),
    [
        ({"copy_labels": True}, "copy_assets"),
        ({"copy_labels": True, "copy_assets": True, "copy_members": False}, "copy_members"),
    ],
)
def test_copy_of_the_labels_needs_the_assets_and_the_members(kili, api, arguments, argument):
    with pytest.raises(ValueError, match=f"`{argument}` must be set to `True`"):
        kili.projects.copy("source", **arguments)

    assert api.requests == []


def test_copy_of_a_project_that_is_not_found(kili, api):
    api.answer("projects", [])

    with pytest.raises(NotFound, match="source"):
        kili.projects.copy("source")

    assert "copyProject" not in api.root_fields


@pytest.mark.parametrize("input_type", ["LLM_INSTR_FOLLOWING", "LLM_RLHF", "LLM_STATIC"])
def test_copy_refuses_a_project_of_conversations(kili, api, input_type):
    answer_a_copy_of(api, copy_source(inputType=input_type))

    with pytest.raises(NotImplementedError, match=f"input type {input_type} is not supported"):
        kili.projects.copy("source")

    assert "copyProject" not in api.root_fields


def test_copy_refuses_the_assets_of_a_cloud_storage(kili, api):
    answer_a_copy_of(api, copy_source(dataConnections=[{"id": "connection-1"}]))

    with pytest.raises(NotImplementedError, match="cloud storage is not supported"):
        kili.projects.copy("source", copy_assets=True)

    assert "copyProject" not in api.root_fields


def test_copy_without_the_assets_does_not_read_the_cloud_storages(kili, api):
    answer_a_copy_of(api, copy_source(dataConnections=[{"id": "connection-1"}]))

    kili.projects.copy("source")

    assert not any("dataConnections" in document for document in api.documents_of("projects"))


@pytest.mark.parametrize("workflow_version", ["V1", None])
def test_copy_refuses_the_labels_of_a_project_of_the_first_workflow(kili, api, workflow_version):
    answer_a_copy_of(api, copy_source(workflowVersion=workflow_version))

    with pytest.raises(NotImplementedError, match="on the legacy workflow"):
        kili.projects.copy("source", copy_assets=True, copy_labels=True)

    assert "copyProject" not in api.root_fields


def answer_the_assets(api, source_assets, copied_assets):
    api.answer(
        "assets",
        lambda variables: paged(
            source_assets if variables["where"]["project"]["id"] == "source" else copied_assets
        )(variables),
    )
    api.answer("copyLabels", ["label-copy"])


def test_copy_copies_the_labels_asset_by_asset(kili, api):
    answer_a_copy_of(api, copy_source(workflowVersion="V3"))
    api.answer("countLabels", 3)
    answer_the_assets(
        api,
        [
            {"id": "asset-1", "externalId": "one.pdf", "labels": [{"id": "label-1"}]},
            {"id": "asset-2", "externalId": "two.pdf", "labels": []},
            {"id": "asset-3", "externalId": "three.pdf", "labels": [{"id": "l-2"}, {"id": "l-3"}]},
        ],
        [
            {"id": "copy-3", "externalId": "three.pdf"},
            {"id": "copy-2", "externalId": "two.pdf"},
            {"id": "copy-1", "externalId": "one.pdf"},
        ],
    )

    kili.projects.copy("source", copy_assets=True, copy_labels=True)

    assert api.variables_of("countLabels") == [{"where": {"project": {"id": "source"}}}]
    assert api.variables_of("copyLabels") == [
        {
            "data": {
                "srcAssetId": "asset-1",
                "dstAssetId": "copy-1",
                "projectId": "copy-1",
                "skipRebuilds": True,
            }
        },
        {
            "data": {
                "srcAssetId": "asset-3",
                "dstAssetId": "copy-3",
                "projectId": "copy-1",
                "skipRebuilds": False,
            }
        },
    ]
    assert (
        "    id\n    externalId\n    labels {\n      id\n    }\n" in api.documents_of("assets")[0]
    )


def test_copy_of_a_project_without_labels_reads_no_asset(kili, api):
    answer_a_copy_of(api, copy_source())
    api.answer("countLabels", 0)

    kili.projects.copy("source", copy_assets=True, copy_labels=True)

    assert "assets" not in api.root_fields
    assert "copyLabels" not in api.root_fields


def test_copy_of_the_labels_of_an_asset_the_copy_does_not_have(kili, api):
    answer_a_copy_of(api, copy_source())
    api.answer("countLabels", 1)
    answer_the_assets(
        api, [{"id": "asset-1", "externalId": "one.pdf", "labels": [{"id": "label-1"}]}], []
    )

    with pytest.raises(
        ValueError, match="Asset with externalId one.pdf not found in new project copy-1"
    ):
        kili.projects.copy("source", copy_assets=True, copy_labels=True)


def test_copy_does_not_send_again_a_copy_whose_outcome_is_unknown(kili, api):
    answer_a_copy_of(api, copy_source())
    api.raise_on(
        "copyProject", MutationOutcomeUnknownError("copyProject", requests.ConnectionError("reset"))
    )

    with pytest.raises(MutationOutcomeUnknownError):
        kili.projects.copy("source")

    assert api.root_fields.count("copyProject") == 1
    assert "updatePropertiesInProject" not in api.root_fields


# ---------------------------------------------------------------------------------------------
# projects.users
# ---------------------------------------------------------------------------------------------


def member(user, role="LABELER", status="ACTIVATED"):
    return {
        "role": role,
        "status": status,
        "activated": True,
        "starred": False,
        "user": {"id": user, "email": f"{user}@kili.test"},
    }


MEMBERS = [
    member("ann", "ADMIN", "ORG_ADMIN"),
    member("bob", "LABELER", "ORG_SUSPENDED"),
    member("cid", "REVIEWER"),
    member("dan"),
]


def test_users_list_returns_the_members_whose_access_is_active(kili, api):
    api.answer_pages("projectUsers", MEMBERS)

    members = kili.projects.users.list("project-1")

    assert all(isinstance(row, ProjectUser) for row in members)
    assert [(row.user.email, row.role, row.status) for row in members] == [
        ("ann@kili.test", ProjectRole.ADMIN, ProjectUserStatus.ORG_ADMIN),
        ("cid@kili.test", ProjectRole.REVIEWER, ProjectUserStatus.ACTIVATED),
        ("dan@kili.test", ProjectRole.LABELER, ProjectUserStatus.ACTIVATED),
    ]
    assert (members[0].activated, members[0].starred, members[0].user.id) == (True, False, "ann")
    assert api.documents_of("projectUsers") == [
        "query projectUsers($where_0: ProjectUserWhere!, $first_0: PageSize!, $skip_0: Int!) {\n"
        "  projectUsers(where: $where_0, first: $first_0, skip: $skip_0) {\n"
        "    role\n"
        "    status\n"
        "    activated\n"
        "    starred\n"
        "    user {\n"
        "      id\n"
        "      email\n"
        "    }\n"
        "  }\n"
        "}"
    ]
    assert api.variables_of("projectUsers") == [
        {"where": {"project": {"id": "project-1"}, "deleted": False}, "first": 100, "skip": 0}
    ]
    assert api.root_fields == ["projectUsers"]  # no progress bar, nothing to count


def test_users_list_counts_each_status_for_its_progress_bar(kili, api):
    api.answer("countProjectUsers", lambda v: 2 if v["where"]["status"] == "ACTIVATED" else 1)
    api.answer_pages("projectUsers", MEMBERS)

    members = kili.projects.users.list("project-1", disable_tqdm=False)

    assert len(members) == 3
    assert [v["where"]["status"] for v in api.variables_of("countProjectUsers")] == [
        "ACTIVATED",
        "ORG_ADMIN",
    ]


def test_users_list_skips_and_limits_the_members_kept(kili, api):
    api.answer_pages("projectUsers", MEMBERS)

    members = kili.projects.users.list("project-1", first=1, skip=1)

    assert [row.user.email for row in members] == ["cid@kili.test"]


def test_users_list_filters_on_a_status_it_does_not_return(kili, api):
    api.answer_pages(
        "projectUsers", [{"role": row["role"], "status": row["status"]} for row in MEMBERS]
    )

    members = kili.projects.users.list("project-1", fields=[ProjectUserFields.role])

    assert [row.role for row in members] == ["ADMIN", "REVIEWER", "LABELER"]
    assert "    role\n    status\n" in api.documents_of("projectUsers")[0]
    with pytest.raises(FieldNotSelectedError, match="ProjectUserFields.status"):
        _ = members[0].status


def test_users_list_of_one_status_lets_the_api_filter(kili, api):
    api.answer("countProjectUsers", 2)
    api.answer_pages("projectUsers", [member("cid", "REVIEWER"), member("dan")])

    members = kili.projects.users.list(
        "project-1",
        fields=[ProjectUserFields.role],
        first=1,
        skip=1,
        filter={"status_in": [ProjectUserStatus.ACTIVATED]},
    )

    assert len(members) == 1
    where = {"project": {"id": "project-1"}, "deleted": False, "status": "ACTIVATED"}
    assert api.variables_of("projectUsers") == [{"where": where, "first": 1, "skip": 1}]
    assert api.variables_of("countProjectUsers") == [{"where": where}]
    assert "status" not in api.documents_of("projectUsers")[0]


def test_users_list_of_every_status(kili, api):
    api.answer("countProjectUsers", 4)
    api.answer_pages("projectUsers", MEMBERS)

    members = kili.projects.users.list("project-1", filter={"status_in": None})

    assert [row.status for row in members] == [
        "ORG_ADMIN",
        "ORG_SUSPENDED",
        "ACTIVATED",
        "ACTIVATED",
    ]
    assert api.variables_of("countProjectUsers") == [
        {"where": {"project": {"id": "project-1"}, "deleted": False}}
    ]


def test_users_list_of_no_status_requests_nothing(kili, api):
    assert kili.projects.users.list("project-1", filter={"status_in": []}) == []
    assert kili.projects.users.count("project-1", filter={"status_in": []}) == 0
    assert api.requests == []


def test_the_filter_of_the_members_becomes_the_where_of_the_request(kili, api):
    api.answer("countProjectUsers", 0)

    kili.projects.users.count(
        "project-1",
        filter={
            "email": "ann@kili.test",
            "id": "role-1",
            "organization_id": "organization-1",
            "status_in": None,
        },
    )

    assert api.variables_of("countProjectUsers") == [
        {
            "where": {
                "id": "role-1",
                "project": {"id": "project-1"},
                "user": {"email": "ann@kili.test", "organization": {"id": "organization-1"}},
                "deleted": False,
            }
        }
    ]


def test_users_list_with_a_view(kili, api):
    class Account(UserView):
        email: str

    class Member(ProjectUserView):
        role: ProjectRole
        user: Account

    api.answer_pages("projectUsers", MEMBERS)

    members = kili.projects.users.list("project-1", view=Member, first=1)

    assert members == [Member(role=ProjectRole.ADMIN, user=Account(email="ann@kili.test"))]


def test_the_generator_of_the_members_requests_nothing_before_it_is_read(kili, api):
    api.answer_pages("projectUsers", MEMBERS)

    members = kili.projects.users.list_as_generator("project-1")

    assert api.requests == []
    assert next(members).user.email == "ann@kili.test"
    assert [row.user.email for row in members] == ["cid@kili.test", "dan@kili.test"]
    assert api.root_fields == ["projectUsers"]


def test_users_count_adds_up_the_statuses(kili, api):
    api.answer("countProjectUsers", lambda v: 5 if v["where"]["status"] == "ACTIVATED" else 2)

    assert kili.projects.users.count("project-1") == 7
    assert (
        kili.projects.users.count(
            "project-1",
            filter={"status_in": [ProjectUserStatus.ORG_ADMIN, ProjectUserStatus.ORG_ADMIN]},
        )
        == 2
    )
    assert [v["where"]["status"] for v in api.variables_of("countProjectUsers")] == [
        "ACTIVATED",
        "ORG_ADMIN",
        "ORG_ADMIN",
    ]


def test_users_create_returns_the_member(kili, api):
    api.answer(
        "appendToRoles",
        {
            "id": "project-1",
            "roles": [
                {"id": "role-1", "role": "ADMIN", "user": {"id": "ann", "email": "ann@kili.test"}},
                {
                    "id": "role-2",
                    "role": "REVIEWER",
                    "user": {"id": "bob", "email": "bob@kili.test"},
                },
            ],
        },
    )

    created = kili.projects.users.create("project-1", "Bob@Kili.test", ProjectRole.REVIEWER)

    assert isinstance(created, ProjectUser)
    assert (created.id, created.role, created.user.id) == ("role-2", ProjectRole.REVIEWER, "bob")
    assert api.variables_of("appendToRoles") == [
        {"data": {"userEmail": "Bob@Kili.test", "role": "REVIEWER"}, "where": {"id": "project-1"}}
    ]


def test_users_create_gives_the_role_of_labeler_by_default(kili, api):
    api.answer(
        "appendToRoles",
        {
            "id": "project-1",
            "roles": [{"id": "role-1", "role": "LABELER", "user": {"id": "a", "email": "a@k.io"}}],
        },
    )

    assert kili.projects.users.create("project-1", "a@k.io").role == ProjectRole.LABELER
    assert api.variables_of("appendToRoles")[0]["data"]["role"] == "LABELER"


@pytest.mark.parametrize(
    "answer", [None, {"id": "project-1", "roles": None}, {"id": "p", "roles": []}]
)
def test_users_create_of_a_member_the_api_does_not_return(kili, api, answer):
    api.answer("appendToRoles", answer)

    with pytest.raises(NotFound, match="bob@kili.test with the role LABELER"):
        kili.projects.users.create("project-1", "bob@kili.test")


def test_users_create_refuses_a_role_given_by_its_name(kili):
    with pytest.raises(TypeCheckError):
        kili.projects.users.create("project-1", "bob@kili.test", "REVIEWER")


def test_users_update_changes_the_role(kili, api):
    api.answer(
        "updatePropertiesInRole",
        {"id": "role-2", "role": "TEAM_MANAGER", "user": {"id": "bob", "email": "bob@kili.test"}},
    )

    updated = kili.projects.users.update("project-1", "bob@kili.test", ProjectRole.TEAM_MANAGER)

    assert (updated.id, updated.role, updated.user.email) == (
        "role-2",
        ProjectRole.TEAM_MANAGER,
        "bob@kili.test",
    )
    assert api.variables_of("updatePropertiesInRole") == [
        {
            "data": {"role": "TEAM_MANAGER"},
            "where": {"project": {"id": "project-1"}, "user": {"email": "bob@kili.test"}},
        }
    ]


def test_users_update_of_a_member_the_api_does_not_return(kili, api):
    api.answer("updatePropertiesInRole", None)

    with pytest.raises(NotFound, match="bob@kili.test"):
        kili.projects.users.update("project-1", "bob@kili.test", ProjectRole.REVIEWER)


def test_users_remove(kili, api):
    api.answer("deleteFromRoles", {"id": "project-1"})

    assert kili.projects.users.remove("project-1", "bob@kili.test") is None
    assert api.variables_of("deleteFromRoles") == [
        {"where": {"project": {"id": "project-1"}, "user": {"email": "bob@kili.test"}}}
    ]


# ---------------------------------------------------------------------------------------------
# projects.workflow
# ---------------------------------------------------------------------------------------------


def step(step_id, name, step_type="REVIEW", group="group-1", assignees=(), **settings):
    return {
        "id": step_id,
        "name": name,
        "type": step_type,
        "stepGroupId": group,
        "sendBackStepId": settings.get("send_back"),
        "consensusCoverage": settings.get("coverage"),
        "numberOfExpectedLabelsForConsensus": settings.get("labels"),
        "stepCoverage": settings.get("step_coverage"),
        "assignees": [{"id": user, "email": f"{user}@kili.test"} for user in assignees],
    }


def workflow(project_id, steps, version="V2", groups=(("group-1", "Team 1"),), enforce=True):
    return {
        "id": project_id,
        "workflowVersion": version,
        "enforceStepSeparation": enforce,
        "steps": steps,
        "stepGroups": [{"id": group_id, "name": name} for group_id, name in groups],
    }


def answer_workflows(api, *workflows):
    """Make the API hold those workflows, and accept their editions."""
    by_project = {row["id"]: row for row in workflows}

    def projects(variables):
        project_id = variables["where"]["id"]
        return [by_project[project_id]] if project_id in by_project else []

    api.answer("projects", projects)
    api.answer(
        "editProjectWorkflowSettings",
        lambda variables: {
            "enforceStepSeparation": True,
            "steps": [
                {"id": row["id"], "name": row["name"], "type": row["type"]}
                for row in by_project[variables["input"]["projectId"]]["steps"]
            ],
        },
    )


def edition_of(api):
    """The only edition of a workflow the SDK sent."""
    (variables,) = api.variables_of("editProjectWorkflowSettings")
    return variables["input"]


TWO_STEPS = [
    step("step-label", "Label", "DEFAULT", assignees=["ann", "dan"]),
    step("step-review", "Review", assignees=["ann", "cid"]),
]

TWO_GROUPS = workflow(
    "project-3",
    [
        step("label-1", "Label", "DEFAULT", "group-1", assignees=["ann"]),
        step("review-1", "Review", "REVIEW", "group-1", assignees=["ann"]),
        step("label-2", "Label", "DEFAULT", "group-2", assignees=["cid"]),
        step("review-2", "Second review", "REVIEW", "group-2", assignees=["cid"]),
    ],
    version="V3",
    groups=(("group-1", "Team 1"), ("group-2", "Team 2")),
)


def test_workflow_list_returns_the_steps(kili, api):
    api.answer(
        "projects",
        [
            {
                "steps": [
                    {
                        "id": "step-label",
                        "name": "Label",
                        "type": "DEFAULT",
                        "stepGroupId": "group-1",
                        "assignees": [{"id": "ann", "email": "ann@kili.test"}],
                    }
                ]
            }
        ],
    )

    steps = kili.projects.workflow.list("project-1")

    assert isinstance(steps[0], ProjectWorkflowStep)
    assert (steps[0].id, steps[0].name, steps[0].type_, steps[0].step_group_id) == (
        "step-label",
        "Label",
        StepType.DEFAULT,
        "group-1",
    )
    assert steps[0].assignees[0].email == "ann@kili.test"
    assert api.documents_of("projects") == [
        "query projectWorkflowSteps($where_0: ProjectWhere!, $first_0: PageSize!, $skip_0: Int!) {\n"
        "  projects(where: $where_0, first: $first_0, skip: $skip_0) {\n"
        "    steps {\n"
        "      id\n"
        "      name\n"
        "      type\n"
        "      stepGroupId\n"
        "      assignees {\n"
        "        id\n"
        "        email\n"
        "      }\n"
        "    }\n"
        "  }\n"
        "}"
    ]
    assert api.variables_of("projects") == [{"where": {"id": "project-1"}, "first": 1, "skip": 0}]


def test_workflow_list_fetches_the_fields_asked_for(kili, api):
    api.answer("projects", [{"steps": [{"name": "Label", "consensusCoverage": 50}]}])

    steps = kili.projects.workflow.list(
        "project-1",
        fields=[ProjectWorkflowStepFields.name, ProjectWorkflowStepFields.consensus_coverage],
    )

    assert (steps[0].name, steps[0].consensus_coverage) == ("Label", 50)
    assert (
        "    steps {\n      name\n      consensusCoverage\n    }\n"
        in api.documents_of("projects")[0]
    )


def test_workflow_list_with_a_view(kili, api):
    class NamedStep(ProjectWorkflowStepView):
        name: str
        type_: StepType

    api.answer("projects", [{"steps": [{"name": "Review", "type": "REVIEW"}]}])

    steps = kili.projects.workflow.list("project-1", view=NamedStep)

    assert steps == [NamedStep(name="Review", type_=StepType.REVIEW)]


def test_workflow_list_of_a_project_without_steps(kili, api):
    api.answer("projects", [{"steps": []}])

    assert kili.projects.workflow.list("project-1") == []


def test_workflow_list_of_a_project_that_is_not_found(kili, api):
    api.answer("projects", [])

    with pytest.raises(NotFound, match="project-1"):
        kili.projects.workflow.list("project-1")


def test_workflow_update_of_the_step_separation_reads_nothing(kili, api):
    answer_workflows(api, workflow("project-1", TWO_STEPS))

    settings = kili.projects.workflow.update("project-1", enforce_step_separation=True)

    assert isinstance(settings, ProjectWorkflowSettings)
    assert settings.enforce_step_separation is True
    assert settings.steps is not None
    assert [(row.id, row.name, row.type_) for row in settings.steps] == [
        ("step-label", "Label", StepType.DEFAULT),
        ("step-review", "Review", StepType.REVIEW),
    ]
    assert api.root_fields == ["editProjectWorkflowSettings"]
    assert edition_of(api) == {
        "projectId": "project-1",
        "enforceStepSeparation": True,
        "steps": {"creates": [], "updates": [], "deletes": []},
    }


def test_workflow_update_creates_and_updates_steps_given_by_their_id(kili, api):
    answer_workflows(api, workflow("project-1", TWO_STEPS))

    kili.projects.workflow.update(
        "project-1",
        create_steps=[
            {
                "name": "Second review",
                "type": StepType.REVIEW,
                "assignees": ["ann"],
                "step_coverage": 50,
                "send_back_step_id": "step-label",
                "step_group_id": "group-1",
            },
            {
                "name": "Second label",
                "type": StepType.DEFAULT,
                "assignees": ["dan"],
                "consensus_coverage": 100,
                "number_of_expected_labels_for_consensus": 2,
            },
        ],
        update_steps=[{"id": "step-label", "name": "Annotation", "assignees": ["dan"]}],
    )

    assert api.root_fields == ["editProjectWorkflowSettings"]  # no step to look up
    edition = edition_of(api)
    assert "enforceStepSeparation" not in edition
    assert edition["steps"] == {
        "creates": [
            {
                "name": "Second review",
                "type": "REVIEW",
                "assignees": ["ann"],
                "stepCoverage": 50,
                "sendBackStepId": "step-label",
                "stepGroupId": "group-1",
            },
            {
                "name": "Second label",
                "type": "DEFAULT",
                "assignees": ["dan"],
                "consensusCoverage": 100,
                "numberOfExpectedLabelsForConsensus": 2,
            },
        ],
        "updates": [{"id": "step-label", "name": "Annotation", "assignees": ["dan"]}],
        "deletes": [],
    }


def test_workflow_update_finds_the_steps_given_by_their_name(kili, api):
    answer_workflows(api, TWO_GROUPS)

    kili.projects.workflow.update(
        "project-3",
        update_steps=[
            {"name": "Second review", "step_coverage": 20},
            {"name": "Label", "group_name": "Team 2", "type": StepType.DEFAULT},
        ],
        delete_steps=[
            "review-1",
            "Second review",
            {"name": "Label", "group_name": "Team 1"},
            "review-1",
        ],
    )

    # the workflow is read once
    assert api.root_fields == ["projects", "editProjectWorkflowSettings"]
    assert edition_of(api)["steps"] == {
        "creates": [],
        # the name said which step it is: it is not sent as a new name
        "updates": [{"id": "review-2", "stepCoverage": 20}, {"id": "label-2", "type": "DEFAULT"}],
        "deletes": ["review-1", "review-2", "label-1"],
    }


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({"update_steps": [{"step_coverage": 50}]}, "given by its id, or by its name"),
        (
            {"update_steps": [{"id": "review-1", "group_name": "Team 1"}]},
            "group_name goes with a step given by its name",
        ),
    ],
)
def test_workflow_update_refuses_a_step_badly_designated(kili, api, arguments, message):
    with pytest.raises(ValueError, match=message):
        kili.projects.workflow.update("project-3", **arguments)

    assert api.requests == []


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({"update_steps": [{"name": "QA"}]}, "Step 'QA' not found in project workflow"),
        ({"update_steps": [{"name": "Label"}]}, "Multiple steps named 'Label' exist across groups"),
        (
            {"update_steps": [{"name": "Label", "group_name": "Team 9"}]},
            "Group 'Team 9' not found in project workflow",
        ),
        (
            {"update_steps": [{"name": "Second review", "group_name": "Team 1"}]},
            "Step 'Second review' not found in group 'Team 1'",
        ),
        ({"delete_steps": ["QA"]}, "Step 'QA' not found in project workflow"),
        ({"delete_steps": [{"name": "Label"}]}, "Multiple steps named 'Label' exist"),
    ],
)
def test_workflow_update_refuses_a_step_it_does_not_find(kili, api, arguments, message):
    answer_workflows(api, TWO_GROUPS)

    with pytest.raises(ValueError, match=message):
        kili.projects.workflow.update("project-3", **arguments)

    assert "editProjectWorkflowSettings" not in api.root_fields


def test_a_group_name_needs_the_multi_group_workflow(kili, api):
    answer_workflows(api, workflow("project-1", TWO_STEPS))

    with pytest.raises(
        ValueError, match="group_name is only supported in the multi-group workflow"
    ):
        kili.projects.workflow.update(
            "project-1",
            update_steps=[{"name": "Label", "group_name": "Team 1", "step_coverage": 5}],
        )


def test_workflow_update_of_a_step_by_name_in_a_project_that_is_not_found(kili, api):
    answer_workflows(api)

    with pytest.raises(NotFound, match="project-1"):
        kili.projects.workflow.update("project-1", delete_steps=["Review"])


def test_workflow_update_refuses_a_step_type_given_by_its_name(kili):
    with pytest.raises(TypeCheckError):
        kili.projects.workflow.update(
            "project-1", create_steps=[{"name": "Review", "type": "REVIEW", "assignees": []}]
        )


ACTIVATED_MEMBERS = [
    {"role": "ADMIN", "user": {"id": "ann", "email": "ann@kili.test"}},
    {"role": "REVIEWER", "user": {"id": "bob", "email": "bob@kili.test"}},
    {"role": "LABELER", "user": {"id": "eve", "email": "eve@kili.test"}},
]


def test_add_reviewers_assigns_the_members_who_can_review(kili, api):
    answer_workflows(api, workflow("project-1", TWO_STEPS))
    api.answer_pages("projectUsers", ACTIVATED_MEMBERS)

    with pytest.warns(
        UserWarning,
        match=r"not added \(not found or can not review\): eve@kili.test, zoe@kili.test",
    ) as caught:
        added = kili.projects.workflow.add_reviewers(
            "project-1",
            ["bob@kili.test", "eve@kili.test", "ann@kili.test", "zoe@kili.test"],
            step_name="Review",
        )

    assert added == ["bob@kili.test", "ann@kili.test"]
    assert [warning.filename for warning in caught] == [__file__]  # the line of the call
    assert edition_of(api) == {
        "projectId": "project-1",
        "steps": {
            "creates": [],
            # the reviewers the step had, then the new ones
            "updates": [{"id": "step-review", "assignees": ["ann", "cid", "bob"]}],
            "deletes": [],
        },
    }
    assert api.variables_of("projectUsers") == [
        {
            "where": {"project": {"id": "project-1"}, "status": "ACTIVATED", "deleted": False},
            "first": 100,
            "skip": 0,
        }
    ]


def test_add_reviewers_who_all_review_already_changes_nothing(kili, api):
    answer_workflows(api, workflow("project-1", TWO_STEPS))
    api.answer_pages("projectUsers", ACTIVATED_MEMBERS)

    added = kili.projects.workflow.add_reviewers(
        "project-1", ["ann@kili.test"], step_id="step-review"
    )

    assert added == ["ann@kili.test"]
    assert "editProjectWorkflowSettings" not in api.root_fields


@pytest.mark.parametrize(
    ("method", "step_name", "message"),
    [
        ("add_reviewers", "Label", "must be a review step, can't add reviewers to a label step"),
        (
            "remove_reviewers",
            "Label",
            "must be a review step, can't remove reviewers from a label step",
        ),
        ("add_reviewers", "QA", "Step 'QA' not found in project workflow"),
        ("add_reviewers", None, "Provide either step_id, or step_name"),
        ("add_labelers", "Label", "Assigning labelers to a step requires the multi-group workflow"),
        (
            "remove_labelers",
            "Label",
            "Assigning labelers to a step requires the multi-group workflow",
        ),
    ],
)
def test_the_assignees_of_a_step_that_does_not_take_them(kili, api, method, step_name, message):
    answer_workflows(api, workflow("project-1", TWO_STEPS))
    api.answer_pages("projectUsers", ACTIVATED_MEMBERS)

    with pytest.raises(ValueError, match=message):
        getattr(kili.projects.workflow, method)("project-1", ["ann@kili.test"], step_name=step_name)

    assert "editProjectWorkflowSettings" not in api.root_fields


@pytest.mark.parametrize(
    ("designation", "message"),
    [
        ({"step_id": "step-review", "step_name": "Review"}, "Provide either step_id, or step_name"),
        (
            {"step_id": "step-review", "group_name": "Team 1"},
            "group_name goes with step_name only, not with step_id",
        ),
        ({"step_id": "step-qa"}, "Step 'step-qa' not found in project workflow"),
    ],
)
def test_a_step_badly_designated_takes_no_assignee(kili, api, designation, message):
    answer_workflows(api, workflow("project-1", TWO_STEPS))

    with pytest.raises(ValueError, match=message):
        kili.projects.workflow.add_reviewers("project-1", ["ann@kili.test"], **designation)


def test_remove_reviewers_takes_them_off_the_step(kili, api):
    answer_workflows(api, workflow("project-1", TWO_STEPS))

    with pytest.warns(UserWarning, match="not assigned to this step: dan@kili.test") as caught:
        removed = kili.projects.workflow.remove_reviewers(
            "project-1", ["cid@kili.test", "dan@kili.test"], step_id="step-review"
        )

    assert removed == ["cid@kili.test"]
    assert [warning.filename for warning in caught] == [__file__]  # the line of the call
    assert edition_of(api)["steps"]["updates"] == [{"id": "step-review", "assignees": ["ann"]}]
    assert "projectUsers" not in api.root_fields  # the step says who its assignees are


def test_remove_reviewers_keeps_one_assignee_on_the_step(kili, api):
    answer_workflows(api, workflow("project-1", TWO_STEPS))

    with pytest.raises(ValueError, match="Cannot remove all assignees from a step"):
        kili.projects.workflow.remove_reviewers(
            "project-1", ["cid@kili.test", "ann@kili.test"], step_name="Review"
        )

    assert "editProjectWorkflowSettings" not in api.root_fields


def test_remove_reviewers_who_do_not_review_changes_nothing(kili, api):
    answer_workflows(api, workflow("project-1", TWO_STEPS))

    with pytest.warns(UserWarning, match="not assigned to this step: dan@kili.test"):
        removed = kili.projects.workflow.remove_reviewers(
            "project-1", ["dan@kili.test"], step_name="Review"
        )

    assert removed == []
    assert "editProjectWorkflowSettings" not in api.root_fields


def test_add_labelers_assigns_members_to_a_labeling_step_of_a_group(kili, api):
    answer_workflows(api, TWO_GROUPS)
    api.answer_pages("projectUsers", ACTIVATED_MEMBERS)

    with pytest.warns(UserWarning, match=r"not added \(not project members\): zoe@kili.test"):
        added = kili.projects.workflow.add_labelers(
            "project-3", ["eve@kili.test", "zoe@kili.test"], step_name="Label", group_name="Team 2"
        )

    assert added == ["eve@kili.test"]  # a labeler labels
    assert edition_of(api)["steps"]["updates"] == [{"id": "label-2", "assignees": ["cid", "eve"]}]


def test_remove_labelers_takes_them_off_a_labeling_step(kili, api):
    answer_workflows(
        api,
        workflow(
            "project-3", [step("label-1", "Label", "DEFAULT", assignees=["ann", "eve"])], "V3"
        ),
    )

    removed = kili.projects.workflow.remove_labelers(
        "project-3", ["eve@kili.test"], step_name="Label"
    )

    assert removed == ["eve@kili.test"]
    assert edition_of(api)["steps"]["updates"] == [{"id": "label-1", "assignees": ["ann"]}]


@pytest.mark.parametrize("method", ["add_labelers", "remove_labelers"])
def test_labelers_are_not_assigned_to_a_review_step(kili, api, method):
    answer_workflows(api, TWO_GROUPS)
    api.answer_pages("projectUsers", ACTIVATED_MEMBERS)

    with pytest.raises(ValueError, match="The step must be a labeling step"):
        getattr(kili.projects.workflow, method)("project-3", ["ann@kili.test"], step_id="review-1")


def test_the_emails_of_the_assignees_are_a_list(kili):
    with pytest.raises(TypeCheckError):
        kili.projects.workflow.add_reviewers("project-1", "ann@kili.test", step_name="Review")


SOURCE = workflow(
    "source",
    [
        step("s-label", "Annotation", "DEFAULT", labels=2, coverage=50),
        step("s-review", "Review", "REVIEW", step_coverage=30, send_back="s-label"),
        step("s-final", "Final review", "REVIEW", send_back="s-review"),
    ],
    enforce=False,
)

DESTINATION = workflow(
    "destination",
    [step("d-label", "Label", "DEFAULT", labels=3, coverage=100), step("d-review", "Review")],
)


def answer_a_workflow_copy(api, destination=DESTINATION, source=SOURCE, labels=0, activated=3):
    answer_workflows(api, source, destination)
    api.answer("countLabels", labels)
    api.answer("countProjectUsers", activated)
    api.answer_pages("projectUsers", ACTIVATED_MEMBERS)
    answers = iter(
        [
            # the steps once copied: the first step of the destination is kept
            [
                ("d-label", "Annotation", "DEFAULT"),
                ("n-review", "Review", "REVIEW"),
                ("n-final", "Final review", "REVIEW"),
            ],
            [
                ("d-label", "Annotation", "DEFAULT"),
                ("n-review", "Review", "REVIEW"),
                ("n-final", "Final review", "REVIEW"),
            ],
        ]
    )
    api.answer(
        "editProjectWorkflowSettings",
        lambda _: {
            "enforceStepSeparation": False,
            "steps": [
                {"id": step_id, "name": name, "type": step_type}
                for step_id, name, step_type in next(answers)
            ],
        },
    )


def test_copy_from_project_replaces_the_steps_of_the_destination(kili, api):
    answer_a_workflow_copy(api)

    settings = kili.projects.workflow.copy_from_project(
        destination_project_id="destination", source_project_id="source"
    )

    assert isinstance(settings, ProjectWorkflowSettings)
    assert settings.enforce_step_separation is False
    assert settings.steps is not None
    assert [row.name for row in settings.steps] == ["Annotation", "Review", "Final review"]
    copy, send_back = (v["input"] for v in api.variables_of("editProjectWorkflowSettings"))
    assert copy == {
        "projectId": "destination",
        "enforceStepSeparation": False,
        "steps": {
            # the first step cannot be deleted: it becomes the first step of the source
            "updates": [
                {
                    "id": "d-label",
                    "name": "Annotation",
                    "consensusCoverage": 50,
                    "numberOfExpectedLabelsForConsensus": 2,
                }
            ],
            "deletes": ["d-review"],
            "creates": [
                # a review step is assigned to the members who can review
                {
                    "name": "Review",
                    "type": "REVIEW",
                    "assignees": ["ann", "bob"],
                    "stepCoverage": 30,
                },
                {"name": "Final review", "type": "REVIEW", "assignees": ["ann", "bob"]},
            ],
        },
    }
    # the steps a step sends back to are found by their name among the new steps
    assert send_back == {
        "projectId": "destination",
        "steps": {
            "creates": [],
            "updates": [
                {"id": "n-review", "sendBackStepId": "d-label"},
                {"id": "n-final", "sendBackStepId": "n-review"},
            ],
            "deletes": [],
        },
    }
    assert api.variables_of("countLabels") == [{"where": {"project": {"id": "destination"}}}]
    assert api.variables_of("countProjectUsers") == [
        {"where": {"project": {"id": "destination"}, "status": "ACTIVATED", "deleted": False}}
    ]


def test_copy_from_project_removes_the_consensus_the_source_does_not_have(kili, api):
    source = workflow("source", [step("s-label", "Label", "DEFAULT"), step("s-review", "Review")])
    answer_a_workflow_copy(api, source=source)

    kili.projects.workflow.copy_from_project("destination", "source")

    (variables,) = api.variables_of("editProjectWorkflowSettings")  # no step sends back
    assert variables["input"]["steps"]["updates"] == [
        {
            "id": "d-label",
            "name": "Label",
            "consensusCoverage": None,
            "numberOfExpectedLabelsForConsensus": None,
        }
    ]
    # the labeling steps created are assigned to every activated member
    assert "countProjectUsers" not in api.root_fields  # no consensus: no labeler to count


def test_copy_from_project_to_a_project_without_steps_creates_them_all(kili, api):
    answer_a_workflow_copy(api, destination=workflow("destination", []))

    kili.projects.workflow.copy_from_project("destination", "source")

    steps = api.variables_of("editProjectWorkflowSettings")[0]["input"]["steps"]
    assert (steps["updates"], steps["deletes"]) == ([], [])
    assert steps["creates"][0] == {
        "name": "Annotation",
        "type": "DEFAULT",
        # a labeling step is assigned to every activated member
        "assignees": ["ann", "bob", "eve"],
        "consensusCoverage": 50,
        "numberOfExpectedLabelsForConsensus": 2,
    }
    assert [created["name"] for created in steps["creates"]] == [
        "Annotation",
        "Review",
        "Final review",
    ]


def test_copy_from_project_to_itself(kili, api):
    with pytest.raises(ValueError, match="must be different. Got the same ID: source"):
        kili.projects.workflow.copy_from_project("source", "source")

    assert api.requests == []


@pytest.mark.parametrize(
    ("source", "message"),
    [
        (workflow("source", []), "Source project source has no workflow steps to copy"),
        (
            workflow(
                "source", [step("a", "Label", "DEFAULT"), step("b", "Label", "DEFAULT", "g-2")]
            ),
            "Source project source has 2 step groups",
        ),
        (
            workflow("source", [step("a", "Review"), step("b", "Review")]),
            "Source project source has duplicate step names",
        ),
    ],
)
def test_copy_from_project_refuses_a_workflow_it_cannot_copy(kili, api, source, message):
    answer_a_workflow_copy(api, source=source)

    with pytest.raises(ValueError, match=message):
        kili.projects.workflow.copy_from_project("destination", "source")

    assert "editProjectWorkflowSettings" not in api.root_fields


@pytest.mark.parametrize(
    ("answers", "message"),
    [
        (
            {"destination": workflow("destination", DESTINATION["steps"], version="V3")},
            "Destination project destination does not use the multi-step workflow",
        ),
        ({"labels": 4}, r"Destination project destination already has 4 label\(s\)"),
        (
            {"activated": 1},
            r"has 1 activated labeler\(s\), but the source workflow requires 2 for consensus",
        ),
    ],
)
def test_copy_from_project_refuses_a_destination_that_cannot_take_it(kili, api, answers, message):
    answer_a_workflow_copy(api, **answers)

    with pytest.raises(ValueError, match=message):
        kili.projects.workflow.copy_from_project("destination", "source")

    assert "editProjectWorkflowSettings" not in api.root_fields


def test_copy_from_project_of_a_project_that_is_not_found(kili, api):
    answer_workflows(api, DESTINATION)

    with pytest.raises(NotFound, match="source"):
        kili.projects.workflow.copy_from_project("destination", "source")


# ---------------------------------------------------------------------------------------------
# the namespaces
# ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("call", "root_field", "name"),
    [
        (lambda kili: kili.projects.count(), "countProjects", "projects.count"),
        (
            lambda kili: kili.projects.users.count("project-1", filter={"status_in": None}),
            "countProjectUsers",
            "projects.users.count",
        ),
    ],
)
def test_a_call_is_named_in_the_headers_of_its_requests(kili, api, call, root_field, name):
    api.answer(root_field, 0)

    call(kili)

    assert LogContext()["kili-client-method-name"] == name


def test_a_call_on_the_workflow_is_named_in_the_headers_of_its_requests(kili, api):
    api.answer("projects", [{"steps": []}])

    kili.projects.workflow.list("project-1")

    assert LogContext()["kili-client-method-name"] == "projects.workflow.list"


def test_the_nested_namespaces_are_built_once(kili):
    assert kili.projects.users is kili.projects.users
    assert kili.projects.workflow is kili.projects.workflow


@pytest.mark.parametrize(
    ("namespace", "method"),
    [
        (lambda kili: kili.projects, r"kili\.projects\.list\(\)"),
        (lambda kili: kili.projects.users, r"kili\.projects\.users\.create\(\)"),
        (lambda kili: kili.projects.workflow, r"kili\.projects\.workflow\.add_reviewers\(\)"),
    ],
)
def test_calling_a_namespace_lists_its_methods(kili, namespace, method):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        with pytest.raises(TypeError, match=method):
            namespace(kili)("project-1")
