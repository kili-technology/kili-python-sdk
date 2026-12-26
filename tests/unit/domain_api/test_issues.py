"""The issues namespace."""

import io
import json
from typing import Optional

import pytest
import requests
from typeguard import TypeCheckError

from kili.adapters.http_client import HttpClient
from kili.domain_api.enums import IssueStatus, IssueType
from kili.domain_api.fields import AssetFields, CommentFields, IssueFields, UserFields
from kili.domain_api.graphql.partial import FieldNotSelectedError
from kili.domain_api.models import Issue
from kili.domain_api.views import AssetView, IssueView
from kili.exceptions import MutationOutcomeUnknownError, NotFound
from kili.utils.logcontext import LogContext

STEPS = [
    {"id": "step-labeling", "name": "Labeling"},
    {"id": "step-review-a", "name": "Review"},
    {"id": "step-review-b", "name": "Review"},
]


def issue_rows(count):
    return [{"id": f"issue-{index}", "status": "OPEN"} for index in range(count)]


def test_list_returns_the_issues_with_the_default_fields(kili, api):
    api.answer("countIssues", 1)
    api.answer_pages(
        "issues",
        [
            {
                "id": "issue-1",
                "createdAt": "2026-12-01T10:00:00.000Z",
                "status": "OPEN",
                "type": "ISSUE",
                "assetId": "asset-1",
                "comments": [
                    {
                        "id": "comment-1",
                        "text": "Missing an object",
                        "authorIdUser": "user-1",
                        "createdAt": "2026-12-01T10:00:00.000Z",
                    }
                ],
            }
        ],
    )

    issues = kili.issues.list("project-1")

    assert len(issues) == 1
    issue = issues[0]
    assert isinstance(issue, Issue)
    assert (issue.id, issue.status, issue.type_) == ("issue-1", IssueStatus.OPEN, IssueType.ISSUE)
    assert issue.created_at.year == 2026
    assert issue.comments[0].text == "Missing an object"
    with pytest.raises(FieldNotSelectedError, match="IssueFields.label_id"):
        _ = issue.label_id
    assert api.documents_of("issues") == [
        "query issues($where_0: IssueWhere!, $first_0: PageSize!, $skip_0: Int!) {\n"
        "  issues(where: $where_0, first: $first_0, skip: $skip_0) {\n"
        "    id\n"
        "    createdAt\n"
        "    status\n"
        "    type\n"
        "    assetId\n"
        "    comments {\n"
        "      id\n"
        "      text\n"
        "      authorIdUser\n"
        "      createdAt\n"
        "    }\n"
        "  }\n"
        "}"
    ]
    assert api.variables_of("issues") == [
        {"where": {"project": {"id": "project-1"}, "type": "ISSUE"}, "first": 1, "skip": 0}
    ]


def test_list_asks_for_the_same_document_each_time(kili, api):
    """The page size is remembered per document: the default fields are not altered by a call."""
    api.answer("countIssues", 1)
    api.answer_pages("issues", issue_rows(1))

    kili.issues.list("project-1")
    kili.issues.list("project-1")

    first, second = api.documents_of("issues")
    assert first == second


def test_list_fetches_the_fields_asked_for(kili, api):
    api.answer("countIssues", 1)
    api.answer_pages("issues", [{"id": "issue-1", "authorUser": {"email": "ann@kili.test"}}])

    issues = kili.issues.list(
        "project-1",
        fields=[IssueFields.id, IssueFields.author_user().fields(UserFields.email)],
    )

    assert issues[0].author_user.email == "ann@kili.test"
    assert "    id\n    authorUser {\n      email\n    }\n" in api.documents_of("issues")[0]


def test_list_with_a_view_fetches_its_fields_and_returns_it(kili, api):
    class IssueAsset(AssetView):
        external_id: Optional[str]

    class ReviewIssue(IssueView):
        id: str
        status: IssueStatus
        label_id: Optional[str]
        asset: Optional[IssueAsset]

    api.answer("countIssues", 1)
    api.answer_pages(
        "issues",
        [
            {
                "id": "issue-1",
                "status": "SOLVED",
                "labelId": None,
                "asset": {"externalId": "image-1.jpg"},
            }
        ],
    )

    issues = kili.issues.list("project-1", view=ReviewIssue)

    assert issues == [
        ReviewIssue(
            id="issue-1",
            status=IssueStatus.SOLVED,
            label_id=None,
            asset=IssueAsset(external_id="image-1.jpg"),
        )
    ]
    assert (
        "    id\n    status\n    labelId\n    asset {\n      externalId\n    }\n"
        in api.documents_of("issues")[0]
    )


def test_list_refuses_fields_with_a_view(kili):
    class OnlyId(IssueView):
        id: str

    with pytest.raises(ValueError, match="`fields` and `view` both given"):
        kili.issues.list("project-1", fields=[IssueFields.id], view=OnlyId)


def test_list_refuses_the_fields_of_another_object(kili):
    with pytest.raises(TypeCheckError):
        kili.issues.list("project-1", fields=[CommentFields.text])


def test_list_refuses_a_field_given_by_its_name(kili):
    with pytest.raises(TypeCheckError):
        kili.issues.list("project-1", fields=["id"])


def test_list_pages_through_the_issues(kili, api):
    api.answer("countIssues", 250)
    api.answer_pages("issues", issue_rows(250))

    issues = kili.issues.list("project-1", fields=[IssueFields.id], skip=20, first=180)

    assert [issue.id for issue in issues] == [f"issue-{index}" for index in range(20, 200)]
    assert [(v["skip"], v["first"]) for v in api.variables_of("issues")] == [(20, 100), (120, 80)]


def test_the_filter_becomes_the_where_of_the_request(kili, api):
    api.answer("countIssues", 0)

    kili.issues.list(
        "project-1",
        filter={
            "asset_id": "asset-1",
            "status": IssueStatus.OPEN,
            "step_id_in": ["step-labeling"],
        },
    )

    assert api.variables_of("countIssues") == [
        {
            "where": {
                "project": {"id": "project-1"},
                "asset": {"id": "asset-1"},
                "status": "OPEN",
                "stepIdIn": ["step-labeling"],
                "type": "ISSUE",
            }
        }
    ]
    assert "issues" not in api.root_fields  # nothing to fetch


def test_step_names_are_looked_up_in_the_project(kili, api):
    api.answer("projects", [{"id": "project-1", "workflowVersion": "V3", "steps": STEPS}])
    api.answer("countIssues", 3)

    count = kili.issues.count("project-1", filter={"step_name_in": ["Review"]})

    assert count == 3
    assert api.variables_of("projects") == [{"where": {"id": "project-1"}}]
    assert api.variables_of("countIssues")[0]["where"]["stepIdIn"] == [
        "step-review-a",
        "step-review-b",
    ]


def test_a_step_name_of_no_step_is_refused(kili, api):
    api.answer("projects", [{"id": "project-1", "workflowVersion": "V2", "steps": STEPS}])

    with pytest.raises(ValueError, match=r"match no current step of the project: \['QA'\]"):
        kili.issues.count("project-1", filter={"step_name_in": ["QA", "Review"]})


def test_step_names_of_a_project_not_found(kili, api):
    api.answer("projects", [])

    with pytest.raises(NotFound, match="project-1"):
        kili.issues.count("project-1", filter={"step_name_in": ["Review"]})


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"asset_id": "a", "asset_id_in": ["b"]}, "both `asset_id` and `asset_id_in`"),
        ({"step_id_in": ["s"], "step_name_in": ["Review"]}, "step_id_in and step_name_in both"),
    ],
)
def test_exclusive_filters_are_refused(kili, options, message):
    with pytest.raises(ValueError, match=message):
        kili.issues.count("project-1", filter=options)


def test_an_unknown_filter_is_refused(kili):
    with pytest.raises(TypeCheckError):
        kili.issues.count("project-1", filter={"statuss": IssueStatus.OPEN})


def test_the_generator_requests_nothing_before_it_is_read_and_does_not_count(kili, api):
    api.answer_pages("issues", issue_rows(150))

    issues = kili.issues.list_as_generator("project-1", fields=[IssueFields.id])

    assert api.requests == []
    assert next(issues).id == "issue-0"
    assert api.root_fields == ["issues"]
    assert len(list(issues)) == 149
    assert api.root_fields == ["issues", "issues"]


def test_list_gives_the_ocr_metadata_of_the_asset_of_an_issue(kili, api, mocker):
    url = "https://storage.test/projects/project-1/assets/asset-1/ocr?sig=1"
    answer = requests.Response()
    answer.status_code = 200
    answer.raw = io.BytesIO(json.dumps({"textAnnotations": [{"description": "hello"}]}).encode())
    kili.http_client = mocker.Mock(spec=HttpClient)
    kili.http_client.get.return_value = answer
    api.answer("countIssues", 2)
    api.answer_pages(
        "issues",
        [
            {"id": "issue-1", "asset": {"id": "asset-1", "ocrMetadata": url}},
            {"id": "issue-2", "asset": {"id": "asset-2", "ocrMetadata": None}},
        ],
    )

    issues = kili.issues.list(
        "project-1",
        fields=[
            IssueFields.id,
            IssueFields.asset().fields(AssetFields.id, AssetFields.ocr_metadata),
        ],
    )

    assert [issue.asset.ocr_metadata for issue in issues] == [
        {"textAnnotations": [{"description": "hello"}]},
        None,
    ]


def test_create_sends_the_issues_in_batches_and_keeps_their_order(kili, api):
    api.answer(
        "createIssues",
        lambda variables: [{"id": f"issue-of-{item['labelID']}"} for item in variables["issues"]],
    )
    labels = [f"label-{index}" for index in range(150)]

    created = kili.issues.create(
        project_id="project-1", label_id_array=labels, text_array=["Wrong category"] * 150
    )

    assert [issue.id for issue in created] == [f"issue-of-{label}" for label in labels]
    first, second = api.variables_of("createIssues")
    assert (len(first["issues"]), len(second["issues"])) == (100, 50)
    assert first["where"] == {"project": {"id": "project-1"}}
    assert first["issues"][0] == {"labelID": "label-0", "text": "Wrong category", "type": "ISSUE"}


def test_create_one_issue(kili, api):
    api.answer("createIssues", [{"id": "issue-1"}])

    created = kili.issues.create(project_id="project-1", label_id="label-1", object_mid="mid-1")

    assert [issue.id for issue in created] == ["issue-1"]
    assert api.variables_of("createIssues")[0]["issues"] == [
        {"labelID": "label-1", "objectMid": "mid-1", "type": "ISSUE"}
    ]


def test_create_refuses_arrays_of_different_lengths(kili):
    with pytest.raises(ValueError, match="same length"):
        kili.issues.create(project_id="project-1", label_id_array=["a", "b"], text_array=["one"])


def test_create_refuses_the_arguments_of_one_issue_with_arrays(kili):
    with pytest.raises(ValueError, match="not both"):
        kili.issues.create(project_id="project-1", label_id_array=["a", "b"], text="for which?")
    with pytest.raises(ValueError, match="not both"):
        kili.issues.create(project_id="project-1", label_id="a", text_array=["one"])


def test_create_needs_a_label(kili):
    with pytest.raises(ValueError, match="`label_id` or `label_id_array`"):
        kili.issues.create(project_id="project-1", text="alone")


def test_create_locates_a_batch_whose_outcome_is_unknown(kili, api):
    calls = []

    def answer(variables):
        calls.append(len(variables["issues"]))
        if len(calls) == 2:
            raise MutationOutcomeUnknownError("createIssues", requests.ConnectionError("reset"))
        return [{"id": "issue"} for _ in variables["issues"]]

    api.answer("createIssues", answer)

    with pytest.raises(MutationOutcomeUnknownError) as raised:
        kili.issues.create(
            project_id="project-1", label_id_array=[f"label-{i}" for i in range(250)]
        )

    assert raised.value.index == 100
    assert calls == [100, 100]


@pytest.mark.parametrize(
    ("method", "status"),
    [("cancel", "CANCELLED"), ("open", "OPEN"), ("solve", "SOLVED")],
)
def test_a_status_change_is_one_request_per_issue(kili, api, method, status):
    api.answer(
        "updatePropertiesInIssue",
        lambda variables: {"id": variables["where"]["id"], "status": variables["data"]["status"]},
    )

    issues = getattr(kili.issues, method)(issue_ids=["issue-1", "issue-2"])

    assert [(issue.id, issue.status) for issue in issues] == [
        ("issue-1", IssueStatus(status)),
        ("issue-2", IssueStatus(status)),
    ]
    assert api.variables_of("updatePropertiesInIssue") == [
        {"data": {"status": status}, "where": {"id": "issue-1"}},
        {"data": {"status": status}, "where": {"id": "issue-2"}},
    ]


def test_a_status_change_of_one_issue(kili, api):
    api.answer("updatePropertiesInIssue", {"id": "issue-1", "status": "SOLVED"})

    assert kili.issues.solve(issue_id="issue-1")[0].status == IssueStatus.SOLVED


def test_a_status_change_needs_an_issue(kili):
    with pytest.raises(ValueError, match="`issue_id` or `issue_ids`"):
        kili.issues.solve()


def test_a_call_is_named_in_the_headers_of_its_requests(kili, api):
    api.answer("countIssues", 0)

    kili.issues.count("project-1")

    assert LogContext()["kili-client-method-name"] == "issues.count"


def test_calling_the_namespace_lists_its_methods(kili):
    with pytest.raises(TypeError, match=r"kili\.issues\.list\(\)"):
        kili.issues("project-1")
