"""The questions namespace."""

import pytest
import requests
from typeguard import TypeCheckError

from kili.domain_api.enums import IssueStatus, IssueType
from kili.domain_api.fields import IssueFields, UserFields
from kili.domain_api.graphql.partial import FieldNotSelectedError
from kili.domain_api.models import Issue
from kili.domain_api.questions import QuestionFilter
from kili.domain_api.views import IssueView
from kili.exceptions import MutationOutcomeUnknownError, NotFound
from kili.utils.logcontext import LogContext

STEPS = [
    {"id": "step-labeling", "name": "Labeling"},
    {"id": "step-review", "name": "Review"},
]


def question_rows(count):
    return [{"id": f"question-{index}", "status": "OPEN"} for index in range(count)]


def questions_of_the_assets(variables):
    return [{"id": f"question-of-{item['assetId']}"} for item in variables["issues"]]


def test_list_returns_the_questions_with_the_default_fields(kili, api):
    api.answer("countIssues", 1)
    api.answer_pages(
        "issues",
        [
            {
                "id": "question-1",
                "createdAt": "2026-12-01T10:00:00.000Z",
                "status": "OPEN",
                "type": "QUESTION",
                "assetId": "asset-1",
                "comments": [
                    {
                        "id": "comment-1",
                        "text": "Is it a car?",
                        "authorIdUser": "user-1",
                        "createdAt": "2026-12-01T10:00:00.000Z",
                    }
                ],
            }
        ],
    )

    questions = kili.questions.list("project-1")

    assert len(questions) == 1
    question = questions[0]
    assert isinstance(question, Issue)
    assert (question.id, question.status, question.type_) == (
        "question-1",
        IssueStatus.OPEN,
        IssueType.QUESTION,
    )
    assert question.comments[0].text == "Is it a car?"
    with pytest.raises(FieldNotSelectedError, match="IssueFields.label_id"):
        _ = question.label_id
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
        {"where": {"project": {"id": "project-1"}, "type": "QUESTION"}, "first": 1, "skip": 0}
    ]


def test_list_fetches_the_fields_asked_for(kili, api):
    api.answer("countIssues", 1)
    api.answer_pages("issues", [{"id": "question-1", "authorUser": {"email": "ann@kili.test"}}])

    questions = kili.questions.list(
        "project-1",
        fields=[IssueFields.id, IssueFields.author_user().fields(UserFields.email)],
    )

    assert questions[0].author_user.email == "ann@kili.test"
    assert "    id\n    authorUser {\n      email\n    }\n" in api.documents_of("issues")[0]


def test_list_with_a_view_fetches_its_fields_and_returns_it(kili, api):
    class Question(IssueView):
        id: str
        status: IssueStatus
        asset_id: str

    api.answer("countIssues", 1)
    api.answer_pages("issues", [{"id": "question-1", "status": "SOLVED", "assetId": "asset-1"}])

    questions = kili.questions.list("project-1", view=Question)

    assert questions == [Question(id="question-1", status=IssueStatus.SOLVED, asset_id="asset-1")]
    assert "    id\n    status\n    assetId\n" in api.documents_of("issues")[0]


def test_list_refuses_fields_with_a_view(kili):
    class OnlyId(IssueView):
        id: str

    with pytest.raises(ValueError, match="`fields` and `view` both given"):
        kili.questions.list("project-1", fields=[IssueFields.id], view=OnlyId)


def test_list_refuses_the_fields_of_another_object(kili):
    with pytest.raises(TypeCheckError):
        kili.questions.list("project-1", fields=[UserFields.email])


def test_list_pages_through_the_questions(kili, api):
    api.answer("countIssues", 250)
    api.answer_pages("issues", question_rows(250))

    questions = kili.questions.list("project-1", fields=[IssueFields.id], skip=20, first=180)

    assert [question.id for question in questions] == [
        f"question-{index}" for index in range(20, 200)
    ]
    assert [(v["skip"], v["first"]) for v in api.variables_of("issues")] == [(20, 100), (120, 80)]


def test_the_filter_becomes_the_where_of_the_request(kili, api):
    api.answer("countIssues", 0)
    options: QuestionFilter = {
        "asset_id_in": ["asset-1", "asset-2"],
        "status": IssueStatus.OPEN,
        "step_id_in": ["step-labeling"],
    }

    kili.questions.list("project-1", filter=options)

    assert api.variables_of("countIssues") == [
        {
            "where": {
                "project": {"id": "project-1"},
                "assetIn": ["asset-1", "asset-2"],
                "status": "OPEN",
                "stepIdIn": ["step-labeling"],
                "type": "QUESTION",
            }
        }
    ]
    assert "issues" not in api.root_fields  # nothing to fetch


def test_step_names_are_looked_up_in_the_project(kili, api):
    api.answer("projects", [{"id": "project-1", "workflowVersion": "V3", "steps": STEPS}])
    api.answer("countIssues", 3)

    count = kili.questions.count("project-1", filter={"step_name_in": ["Labeling"]})

    assert count == 3
    assert api.variables_of("countIssues")[0]["where"] == {
        "project": {"id": "project-1"},
        "stepIdIn": ["step-labeling"],
        "type": "QUESTION",
    }


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"asset_id": "a", "asset_id_in": ["b"]}, "both `asset_id` and `asset_id_in`"),
        ({"step_id_in": ["s"], "step_name_in": ["Review"]}, "step_id_in and step_name_in both"),
    ],
)
def test_exclusive_filters_are_refused(kili, options, message):
    with pytest.raises(ValueError, match=message):
        kili.questions.count("project-1", filter=options)


def test_an_unknown_filter_is_refused(kili):
    with pytest.raises(TypeCheckError):
        kili.questions.count("project-1", filter={"statuss": IssueStatus.OPEN})


def test_the_generator_requests_nothing_before_it_is_read_and_does_not_count(kili, api):
    api.answer_pages("issues", question_rows(150))

    questions = kili.questions.list_as_generator("project-1", fields=[IssueFields.id])

    assert api.requests == []
    assert next(questions).id == "question-0"
    assert api.root_fields == ["issues"]
    assert len(list(questions)) == 149
    assert api.root_fields == ["issues", "issues"]
    assert api.variables_of("issues")[0]["where"]["type"] == "QUESTION"


def test_create_sends_the_questions_in_batches_and_keeps_their_order(kili, api):
    api.answer("createIssues", questions_of_the_assets)
    assets = [f"asset-{index}" for index in range(150)]

    created = kili.questions.create(
        project_id="project-1", asset_id_array=assets, text_array=["Is it a car?"] * 150
    )

    assert [question.id for question in created] == [f"question-of-{asset}" for asset in assets]
    assert all(isinstance(question, Issue) for question in created)
    first, second = api.variables_of("createIssues")
    assert (len(first["issues"]), len(second["issues"])) == (100, 50)
    assert first["where"] == {"project": {"id": "project-1"}}
    assert first["issues"][0] == {"assetId": "asset-0", "text": "Is it a car?", "type": "QUESTION"}
    assert api.root_fields == ["createIssues", "createIssues"]  # ids are not looked up


def test_create_one_question(kili, api):
    api.answer("createIssues", [{"id": "question-1"}])

    created = kili.questions.create(project_id="project-1", asset_id="asset-1")

    assert [question.id for question in created] == ["question-1"]
    assert api.variables_of("createIssues")[0]["issues"] == [
        {"assetId": "asset-1", "type": "QUESTION"}
    ]


def test_create_finds_the_assets_given_by_external_id(kili, api):
    api.answer_pages(
        "assets",
        [
            {"id": "asset-b", "externalId": "b.jpg"},
            {"id": "asset-a", "externalId": "a.jpg"},
        ],
    )
    api.answer("createIssues", questions_of_the_assets)

    created = kili.questions.create(
        project_id="project-1",
        asset_external_id_array=["a.jpg", "b.jpg", "a.jpg"],
        text_array=["one", None, "three"],
    )

    assert [question.id for question in created] == [
        "question-of-asset-a",
        "question-of-asset-b",
        "question-of-asset-a",
    ]
    assert api.variables_of("assets")[0]["where"] == {
        "project": {"id": "project-1"},
        "externalIdStrictlyIn": ["a.jpg", "b.jpg"],
    }
    assert api.variables_of("createIssues")[0]["issues"] == [
        {"assetId": "asset-a", "text": "one", "type": "QUESTION"},
        {"assetId": "asset-b", "type": "QUESTION"},
        {"assetId": "asset-a", "text": "three", "type": "QUESTION"},
    ]


def test_create_one_question_by_external_id(kili, api):
    api.answer_pages("assets", [{"id": "asset-a", "externalId": "a.jpg"}])
    api.answer("createIssues", questions_of_the_assets)

    created = kili.questions.create(
        project_id="project-1", asset_external_id="a.jpg", text="Is it a car?"
    )

    assert [question.id for question in created] == ["question-of-asset-a"]


def test_create_names_the_external_ids_of_no_asset(kili, api):
    api.answer_pages("assets", [{"id": "asset-a", "externalId": "a.jpg"}])

    with pytest.raises(NotFound, match=r"\['missing.jpg'\]"):
        kili.questions.create(
            project_id="project-1", asset_external_id_array=["a.jpg", "missing.jpg"]
        )

    assert "createIssues" not in api.root_fields


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({"text": "alone"}, "Give the assets to ask questions on"),
        ({}, "Give the assets to ask questions on"),
        ({"asset_id_array": []}, "Give the assets to ask questions on"),
        ({"asset_external_id_array": []}, "Give the assets to ask questions on"),
        (
            {"asset_id_array": ["a"], "asset_external_id_array": ["a.jpg"]},
            "by their ids or by their external ids, not both",
        ),
        (
            {"asset_id": "a", "asset_external_id": "a.jpg"},
            "by their ids or by their external ids, not both",
        ),
        ({"asset_id": "a", "asset_id_array": ["b"]}, "or several, with the `_array` arguments"),
        ({"asset_id_array": ["a"], "text": "one"}, "or several, with the `_array` arguments"),
        ({"asset_id": "a", "text_array": ["one"]}, "or several, with the `_array` arguments"),
        ({"asset_id_array": ["a", "b"], "text_array": ["one"]}, "same length"),
        ({"asset_external_id_array": ["a.jpg"], "text_array": ["one", "two"]}, "same length"),
    ],
)
def test_create_refuses_unclear_arguments_before_any_request(kili, api, arguments, message):
    with pytest.raises(ValueError, match=message):
        kili.questions.create(project_id="project-1", **arguments)

    assert api.requests == []


def test_create_locates_a_batch_whose_outcome_is_unknown(kili, api):
    calls = []

    def answer(variables):
        calls.append(len(variables["issues"]))
        if len(calls) == 2:
            raise MutationOutcomeUnknownError("createIssues", requests.ConnectionError("reset"))
        return [{"id": "question"} for _ in variables["issues"]]

    api.answer("createIssues", answer)

    with pytest.raises(MutationOutcomeUnknownError) as raised:
        kili.questions.create(
            project_id="project-1", asset_id_array=[f"asset-{i}" for i in range(250)]
        )

    assert raised.value.index == 100
    assert calls == [100, 100]


@pytest.mark.parametrize(
    ("method", "status"),
    [("cancel", "CANCELLED"), ("open", "OPEN"), ("solve", "SOLVED")],
)
def test_a_status_change_is_one_request_per_question(kili, api, method, status):
    api.answer(
        "updatePropertiesInIssue",
        lambda variables: {"id": variables["where"]["id"], "status": variables["data"]["status"]},
    )

    questions = getattr(kili.questions, method)(question_ids=["question-1", "question-2"])

    assert [(question.id, question.status) for question in questions] == [
        ("question-1", IssueStatus(status)),
        ("question-2", IssueStatus(status)),
    ]
    assert api.variables_of("updatePropertiesInIssue") == [
        {"data": {"status": status}, "where": {"id": "question-1"}},
        {"data": {"status": status}, "where": {"id": "question-2"}},
    ]


def test_a_status_change_of_one_question(kili, api):
    api.answer("updatePropertiesInIssue", {"id": "question-1", "status": "SOLVED"})

    solved = kili.questions.solve(question_id="question-1", disable_tqdm=True)

    assert solved[0].status == IssueStatus.SOLVED


def test_a_status_change_needs_a_question(kili):
    with pytest.raises(ValueError, match="`question_id` or `question_ids`"):
        kili.questions.solve()


def test_a_call_is_named_in_the_headers_of_its_requests(kili, api):
    api.answer("countIssues", 0)

    kili.questions.count("project-1")

    assert LogContext()["kili-client-method-name"] == "questions.count"


def test_calling_the_namespace_lists_its_methods(kili):
    with pytest.raises(TypeError, match=r"kili\.questions\.list\(\)"):
        kili.questions("project-1")
