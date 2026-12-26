"""The tags namespace."""

import pytest
import requests
from typeguard import TypeCheckError

from kili.domain_api.fields import TagFields, UserFields
from kili.domain_api.graphql.partial import FieldNotSelectedError
from kili.domain_api.models import Tag
from kili.domain_api.views import TagView
from kili.exceptions import GraphQLError, MutationOutcomeUnknownError
from kili.utils.logcontext import LogContext

ORGANIZATION_TAGS = [
    {"id": "tag-1", "label": "important"},
    {"id": "tag-2", "label": "reviewed"},
    {"id": "tag-3", "label": "urgent"},
]


def answer_tags(api, project_tag_ids=()):
    """Answer the tags of the organization, and the ones a project has."""
    api.answer("listTagsByOrg", ORGANIZATION_TAGS)
    api.answer(
        "listTagsByProject", [tag for tag in ORGANIZATION_TAGS if tag["id"] in project_tag_ids]
    )
    api.answer("checkTag", lambda variables: {"id": variables["data"]["tagId"]})
    api.answer("uncheckTag", lambda variables: {"id": variables["tagId"]})


def id_and_label(tags):
    return [(tag.id, tag.label) for tag in tags]


def test_list_returns_the_tags_of_the_organization_with_the_default_fields(kili, api):
    api.answer(
        "listTagsByOrg",
        [
            {
                "id": "tag-1",
                "organizationId": "organization-1",
                "label": "important",
                "checkedForProjects": ["project-1", "project-2"],
            }
        ],
    )

    tags = kili.tags.list()

    assert len(tags) == 1
    tag = tags[0]
    assert isinstance(tag, Tag)
    assert (tag.id, tag.organization_id, tag.label, tag.checked_for_projects) == (
        "tag-1",
        "organization-1",
        "important",
        ["project-1", "project-2"],
    )
    with pytest.raises(FieldNotSelectedError, match="TagFields.color"):
        _ = tag.color
    assert api.documents_of("listTagsByOrg") == [
        "query tags {\n"
        "  listTagsByOrg {\n"
        "    id\n"
        "    organizationId\n"
        "    label\n"
        "    checkedForProjects\n"
        "  }\n"
        "}"
    ]
    assert api.variables_of("listTagsByOrg") == [{}]


def test_list_of_a_project_returns_the_tags_assigned_to_it(kili, api):
    api.answer(
        "listTagsByProject",
        [
            {
                "id": "tag-1",
                "organizationId": "organization-1",
                "label": "important",
                "checkedForProjects": ["project-1"],
            }
        ],
    )

    tags = kili.tags.list("project-1")

    assert id_and_label(tags) == [("tag-1", "important")]
    assert api.documents_of("listTagsByProject") == [
        "query tags($projectId_0: ID!) {\n"
        "  listTagsByProject(projectId: $projectId_0) {\n"
        "    id\n"
        "    organizationId\n"
        "    label\n"
        "    checkedForProjects\n"
        "  }\n"
        "}"
    ]
    assert api.variables_of("listTagsByProject") == [{"projectId": "project-1"}]
    assert api.root_fields == ["listTagsByProject"]


def test_list_fetches_the_fields_asked_for(kili, api):
    api.answer("listTagsByOrg", [{"label": "important", "color": "#ff0000"}])

    tags = kili.tags.list(fields=[TagFields.label, TagFields.color])

    assert (tags[0].label, tags[0].color) == ("important", "#ff0000")
    with pytest.raises(FieldNotSelectedError, match="TagFields.id"):
        _ = tags[0].id
    assert "  listTagsByOrg {\n    label\n    color\n  }\n" in api.documents_of("listTagsByOrg")[0]


def test_list_with_a_view_fetches_its_fields_and_returns_it(kili, api):
    class Coloured(TagView):
        label: str
        color: str

    api.answer("listTagsByProject", [{"label": "important", "color": "#ff0000"}])

    tags = kili.tags.list(project_id="project-1", view=Coloured)

    assert tags == [Coloured(label="important", color="#ff0000")]
    assert "    label\n    color\n" in api.documents_of("listTagsByProject")[0]


def test_list_refuses_fields_with_a_view(kili):
    class OnlyId(TagView):
        id: str

    with pytest.raises(ValueError, match="`fields` and `view` both given"):
        kili.tags.list(fields=[TagFields.id], view=OnlyId)


def test_list_refuses_the_fields_of_another_object(kili):
    with pytest.raises(TypeCheckError):
        kili.tags.list(fields=[UserFields.id])


def test_list_refuses_a_field_given_by_its_name(kili):
    with pytest.raises(TypeCheckError):
        kili.tags.list(fields=["id"])


def test_create_sends_the_tag_and_returns_it(kili, api):
    api.answer("createTag", {"id": "tag-9", "label": "important", "color": "#ff0000"})

    tag = kili.tags.create(name="important", color="#ff0000")

    assert isinstance(tag, Tag)
    assert (tag.id, tag.label, tag.color) == ("tag-9", "important", "#ff0000")
    with pytest.raises(FieldNotSelectedError, match="TagFields.organization_id"):
        _ = tag.organization_id
    assert api.variables_of("createTag") == [{"data": {"label": "important", "color": "#ff0000"}}]


def test_create_without_colour_lets_the_api_choose_it(kili, api):
    api.answer("createTag", {"id": "tag-9", "label": "important", "color": "#733AFB"})

    tag = kili.tags.create("important")

    assert tag.color == "#733AFB"
    assert api.variables_of("createTag") == [{"data": {"label": "important"}}]


def test_create_lets_the_refusal_of_the_api_through(kili, api):
    api.raise_on("createTag", GraphQLError([{"message": "Tag already exists"}]))

    with pytest.raises(GraphQLError, match="Tag already exists"):
        kili.tags.create(name="important")


def test_update_renames_the_tag_of_the_label(kili, api):
    answer_tags(api)
    api.answer("updateTag", {"updatedTag": {"id": "tag-2", "label": "checked", "color": "#00ff00"}})

    tag = kili.tags.update(tag_name="reviewed", new_name="checked")

    assert (tag.id, tag.label, tag.color) == ("tag-2", "checked", "#00ff00")
    assert api.variables_of("updateTag") == [{"tagId": "tag-2", "data": {"label": "checked"}}]
    assert api.root_fields == ["listTagsByOrg", "updateTag"]


def test_update_of_an_unknown_label_changes_nothing(kili, api):
    answer_tags(api)

    with pytest.raises(ValueError, match="Tag `unknown` not found in organization"):
        kili.tags.update(tag_name="unknown", new_name="checked")

    assert api.root_fields == ["listTagsByOrg"]


def test_delete_deletes_the_tag_of_the_label(kili, api):
    answer_tags(api)
    api.answer("deleteTag", True)

    assert kili.tags.delete(tag_name="urgent") is None
    assert api.variables_of("deleteTag") == [{"tagId": "tag-3"}]


def test_delete_of_an_unknown_label_deletes_nothing(kili, api):
    answer_tags(api)

    with pytest.raises(ValueError, match="Tag `unknown` not found in organization"):
        kili.tags.delete(tag_name="unknown")

    assert api.root_fields == ["listTagsByOrg"]


def test_a_label_several_tags_have_is_refused(kili, api):
    api.answer("listTagsByOrg", [*ORGANIZATION_TAGS, {"id": "tag-4", "label": "urgent"}])

    with pytest.raises(ValueError, match="Several tags .* have the same label `urgent`"):
        kili.tags.delete(tag_name="urgent")

    assert api.root_fields == ["listTagsByOrg"]


def test_assign_assigns_the_tag_of_a_label(kili, api):
    answer_tags(api)

    tags = kili.tags.assign("project-1", "reviewed")

    assert all(isinstance(tag, Tag) for tag in tags)
    assert id_and_label(tags) == [("tag-2", "reviewed")]
    assert api.variables_of("checkTag") == [{"data": {"tagId": "tag-2", "projectId": "project-1"}}]
    assert api.variables_of("listTagsByProject") == [{"projectId": "project-1"}]


def test_assign_assigns_each_tag_once_and_skips_the_ones_of_the_project(kili, api):
    answer_tags(api, project_tag_ids=["tag-1"])

    tags = kili.tags.assign(
        project_id="project-1", tags=["urgent", "important", "urgent", "reviewed"]
    )

    assert id_and_label(tags) == [
        ("tag-3", "urgent"),
        ("tag-1", "important"),
        ("tag-3", "urgent"),
        ("tag-2", "reviewed"),
    ]
    assert [variables["data"]["tagId"] for variables in api.variables_of("checkTag")] == [
        "tag-3",
        "tag-2",
    ]
    assert api.root_fields == ["listTagsByOrg", "listTagsByProject", "checkTag", "checkTag"]


def test_assign_of_tags_the_project_all_has_assigns_nothing(kili, api):
    answer_tags(api, project_tag_ids=["tag-1", "tag-2"])

    tags = kili.tags.assign("project-1", tags=("important", "reviewed"))

    assert id_and_label(tags) == [("tag-1", "important"), ("tag-2", "reviewed")]
    assert "checkTag" not in api.root_fields


def test_assign_refuses_a_tag_given_with_tags(kili, api):
    with pytest.raises(ValueError, match="Give `tag` or `tags`: not both."):
        kili.tags.assign("project-1", tag="reviewed", tags=["important", "urgent"])

    assert api.requests == []


def test_assign_of_no_tag_requests_nothing(kili, api):
    assert kili.tags.assign("project-1", tags=[]) == []
    assert api.requests == []


def test_assign_needs_a_tag(kili, api):
    with pytest.raises(ValueError, match="Either `tag` or `tags` must be provided"):
        kili.tags.assign("project-1")

    assert api.requests == []


def test_assign_of_an_unknown_label_assigns_nothing(kili, api):
    answer_tags(api)

    with pytest.raises(ValueError, match="Tag `unknown` not found in organization"):
        kili.tags.assign("project-1", tags=["important", "unknown"])

    assert api.root_fields == ["listTagsByOrg"]


def test_assign_refuses_one_label_given_as_the_labels(kili):
    with pytest.raises(TypeCheckError):
        kili.tags.assign("project-1", tags="important")


def test_assign_says_which_tag_a_lost_request_was_sent_for(kili, api):
    answer_tags(api, project_tag_ids=["tag-1"])

    def answer(variables):
        if variables["data"]["tagId"] == "tag-3":
            raise MutationOutcomeUnknownError("checkTag", requests.ConnectionError("reset"))
        return {"id": variables["data"]["tagId"]}

    api.answer("checkTag", answer)

    with pytest.raises(MutationOutcomeUnknownError) as raised:
        kili.tags.assign("project-1", tags=["important", "reviewed", "urgent"])

    assert raised.value.index == 2
    assert [variables["data"]["tagId"] for variables in api.variables_of("checkTag")] == [
        "tag-2",
        "tag-3",
    ]


def test_unassign_removes_the_tag_of_a_label(kili, api):
    answer_tags(api, project_tag_ids=["tag-1", "tag-2"])

    tags = kili.tags.unassign("project-1", "reviewed")

    assert all(isinstance(tag, Tag) for tag in tags)
    assert id_and_label(tags) == [("tag-2", "reviewed")]
    assert api.variables_of("uncheckTag") == [{"projectId": "project-1", "tagId": "tag-2"}]


def test_unassign_removes_each_tag_once(kili, api):
    answer_tags(api, project_tag_ids=["tag-1", "tag-2", "tag-3"])

    tags = kili.tags.unassign(project_id="project-1", tags=("urgent", "important", "urgent"))

    assert id_and_label(tags) == [("tag-3", "urgent"), ("tag-1", "important"), ("tag-3", "urgent")]
    assert [variables["tagId"] for variables in api.variables_of("uncheckTag")] == [
        "tag-3",
        "tag-1",
    ]
    assert api.root_fields == ["listTagsByOrg", "listTagsByProject", "uncheckTag", "uncheckTag"]


def test_unassign_all_removes_every_tag_of_the_project(kili, api):
    answer_tags(api, project_tag_ids=["tag-1", "tag-3"])

    tags = kili.tags.unassign("project-1", all=True)

    assert id_and_label(tags) == [("tag-1", "important"), ("tag-3", "urgent")]
    assert [variables["tagId"] for variables in api.variables_of("uncheckTag")] == [
        "tag-1",
        "tag-3",
    ]
    assert api.root_fields == ["listTagsByProject", "uncheckTag", "uncheckTag"]


def test_unassign_all_of_a_project_without_tag_removes_nothing(kili, api):
    answer_tags(api)

    assert kili.tags.unassign("project-1", all=True) == []
    assert api.root_fields == ["listTagsByProject"]


def test_unassign_of_a_tag_the_project_has_not_removes_nothing(kili, api):
    answer_tags(api, project_tag_ids=["tag-2", "tag-1"])

    with pytest.raises(ValueError) as raised:
        kili.tags.unassign("project-1", tags=["important", "urgent"])

    assert str(raised.value) == (
        "Tag `urgent` (id tag-3) not found in project with tag ids: ['tag-1', 'tag-2']"
    )
    assert "uncheckTag" not in api.root_fields


def test_unassign_of_an_unknown_label_removes_nothing(kili, api):
    answer_tags(api, project_tag_ids=["tag-1"])

    with pytest.raises(ValueError, match="Tag `unknown` not found in organization"):
        kili.tags.unassign("project-1", tag="unknown")

    assert api.root_fields == ["listTagsByOrg"]


def test_unassign_refuses_a_tag_given_with_tags(kili, api):
    with pytest.raises(ValueError, match="Give `tag` or `tags`: not both."):
        kili.tags.unassign("project-1", tag="reviewed", tags=["important", "urgent"])

    assert api.requests == []


def test_unassign_of_no_tag_requests_nothing(kili, api):
    assert kili.tags.unassign("project-1", tags=[]) == []
    assert api.requests == []


@pytest.mark.parametrize(
    "arguments",
    [{}, {"all": False}, {"tag": "important", "all": True}, {"tags": ["important"], "all": True}],
)
def test_unassign_needs_tags_or_all_and_not_both(kili, api, arguments):
    with pytest.raises(ValueError, match="Exactly one of `tag`, `tags`, or `all` must be provided"):
        kili.tags.unassign("project-1", **arguments)

    assert api.requests == []


def test_unassign_says_which_tag_a_lost_request_was_sent_for(kili, api):
    answer_tags(api, project_tag_ids=["tag-1", "tag-2", "tag-3"])

    def answer(variables):
        if variables["tagId"] == "tag-2":
            raise MutationOutcomeUnknownError("uncheckTag", requests.ConnectionError("reset"))
        return {"id": variables["tagId"]}

    api.answer("uncheckTag", answer)

    with pytest.raises(MutationOutcomeUnknownError) as raised:
        kili.tags.unassign("project-1", all=True)

    assert raised.value.index == 1
    assert [variables["tagId"] for variables in api.variables_of("uncheckTag")] == [
        "tag-1",
        "tag-2",
    ]


def test_unassign_refuses_all_left_to_none(kili):
    with pytest.raises(TypeCheckError):
        kili.tags.unassign("project-1", all=None)


def test_a_call_is_named_in_the_headers_of_its_requests(kili, api):
    api.answer("listTagsByOrg", [])

    kili.tags.list()

    assert LogContext()["kili-client-method-name"] == "tags.list"


def test_calling_the_namespace_lists_its_methods(kili):
    with pytest.raises(TypeError, match=r"kili\.tags\.unassign\(\)"):
        kili.tags(project_id="project-1")
