"""The labels namespace."""

import json
import re
import struct
import warnings
from unittest.mock import Mock

import pytest
import requests
from typeguard import TypeCheckError

from kili.adapters.http_client import HttpClient
from kili.domain_api.enums import LabelType, Status, StepStatus
from kili.domain_api.fields import IssueFields, LabelFields, UserFields
from kili.domain_api.graphql.partial import FieldNotSelectedError
from kili.domain_api.labels import DEFAULT_LABEL_FIELDS
from kili.domain_api.models import Label
from kili.domain_api.views import LabelView, UserView
from kili.exceptions import (
    GraphQLError,
    IncompatibleArgumentsError,
    MissingArgumentError,
    MutationOutcomeUnknownError,
    NotFound,
)
from kili.utils.labels.parsing import ParsedLabel
from kili.utils.logcontext import LogContext

INTERFACE = {
    "jobs": {
        "CLASSIFICATION_JOB": {
            "mlTask": "CLASSIFICATION",
            "isChild": False,
            "content": {
                "categories": {"CAR": {"name": "Car"}, "BUS": {"name": "Bus"}},
                "input": "radio",
            },
        },
        "POLYGON_JOB": {
            "mlTask": "OBJECT_DETECTION",
            "isChild": False,
            "tools": ["polygon"],
            "content": {"categories": {"BUILDING": {"name": "Building"}}, "input": "radio"},
        },
        "POLYLINE_JOB": {
            "mlTask": "OBJECT_DETECTION",
            "isChild": False,
            "tools": ["polyline"],
            "content": {"categories": {"ROAD": {"name": "Road"}}, "input": "radio"},
        },
        "MARKER_JOB": {
            "mlTask": "OBJECT_DETECTION",
            "isChild": False,
            "tools": ["marker"],
            "content": {"categories": {"TREE": {"name": "Tree"}}, "input": "radio"},
        },
        "SEMANTIC_JOB": {
            "mlTask": "OBJECT_DETECTION",
            "isChild": False,
            "tools": ["semantic"],
            "content": {"categories": {"LAKE": {"name": "Lake"}}, "input": "radio"},
        },
        "RECTANGLE_JOB": {
            "mlTask": "OBJECT_DETECTION",
            "isChild": False,
            "tools": ["rectangle"],
            "content": {"categories": {"FIELD": {"name": "Field"}}, "input": "radio"},
        },
        "TRANSCRIPTION_JOB": {"mlTask": "TRANSCRIPTION", "isChild": False},
    }
}

LLM_JOBS = {
    "QUALITY": {
        "level": "completion",
        "mlTask": "CLASSIFICATION",
        "content": {"categories": {"GOOD": {}, "BAD": {}}, "input": "radio"},
    },
    "TOPICS": {
        "level": "completion",
        "mlTask": "CLASSIFICATION",
        "content": {"categories": {"MATH": {}, "CODE": {}}, "input": "checkbox"},
    },
    "ROUND_COMMENT": {"level": "round", "mlTask": "TRANSCRIPTION"},
    "OVERALL": {
        "level": "conversation",
        "mlTask": "CLASSIFICATION",
        "content": {"categories": {"KEEP": {}, "DROP": {}}, "input": "checkbox"},
    },
}

CHAT_ITEMS = [
    {"id": "chat-1", "externalId": "prompt-1", "role": "USER"},
    {"id": "chat-2", "externalId": "answer-1", "role": "ASSISTANT"},
    {"id": "chat-3", "externalId": "prompt-2", "role": "USER"},
    {"id": "chat-4", "externalId": None, "role": "ASSISTANT"},
]

STEPS = [
    {"id": "step-labeling-a", "name": "Labeling", "stepGroupId": "group-a"},
    {"id": "step-review-a", "name": "Review", "stepGroupId": "group-a"},
    {"id": "step-labeling-b", "name": "Labeling", "stepGroupId": "group-b"},
    {"id": "step-qa-b", "name": "QA", "stepGroupId": "group-b"},
]
STEP_GROUPS = [{"id": "group-a", "name": "Images"}, {"id": "group-b", "name": "Maps"}]

CAR = {"CLASSIFICATION_JOB": {"categories": [{"name": "CAR"}]}}
BUS = {"CLASSIFICATION_JOB": {"categories": [{"name": "BUS"}]}}


def project(
    api, input_type="IMAGE", json_interface=None, workflow_version="V3", steps=None
) -> None:
    """Make the API answer every query on the project."""
    api.answer(
        "projects",
        [
            {
                "id": "project-1",
                "inputType": input_type,
                "jsonInterface": json.dumps(json_interface or INTERFACE),
                "workflowVersion": workflow_version,
                "steps": STEPS if steps is None else steps,
                "stepGroups": STEP_GROUPS,
            }
        ],
    )


def created_labels(api) -> None:
    """Make the API create one label per label it is sent, named after its asset."""
    api.answer(
        "appendManyLabels",
        lambda variables: [
            {"id": f"label-of-{label['assetID']}", "assetId": label["assetID"]}
            for label in variables["data"]["labelsData"]
        ],
    )


def url(label_id):
    return f"https://storage.test/projects/project-1/assets/asset-1/labels/{label_id}.json?sig=1"


def answer_of(status_code=200, body=b""):
    response = requests.Response()
    response.status_code = status_code
    response._content = body  # pylint: disable=protected-access
    return response


@pytest.fixture()
def storage(kili):
    """The files the labels are stored in, by URL: what `kili.http_client` downloads."""
    files = {}
    kili.http_client = Mock(spec=HttpClient)
    kili.http_client.get.side_effect = lambda url, **_: answer_of(
        body=json.dumps(files[url]).encode()
    )
    return files


def label_rows(count):
    return [{"id": f"label-{index}"} for index in range(count)]


def sent_json_response(api):
    """The jsonResponse of the one label the API was sent."""
    (request,) = api.variables_of("appendManyLabels")
    (label,) = request["data"]["labelsData"]
    return json.loads(label["jsonResponse"])


# ------------------------------------------------------------------------------------- list


def test_list_returns_the_labels_with_the_default_fields(kili, api, storage):
    project(api)
    storage[url("label-1")] = CAR
    api.answer("countLabels", 1)
    api.answer_pages(
        "labels",
        [
            {
                "author": {"email": "ann@kili.test", "id": "user-1"},
                "id": "label-1",
                "jsonResponse": "{}",
                "labelType": "DEFAULT",
                "secondsToLabel": 12,
                "isLatestLabelForUser": True,
                "assetId": "asset-1",
                "jsonResponseUrl": url("label-1"),
            }
        ],
    )

    labels = kili.labels.list("project-1")

    assert len(labels) == 1
    label = labels[0]
    assert isinstance(label, Label)
    assert (label.id, label.asset_id, label.label_type) == ("label-1", "asset-1", LabelType.DEFAULT)
    assert (label.author.email, label.author.id) == ("ann@kili.test", "user-1")
    assert (label.seconds_to_label, label.is_latest_label_for_user) == (12, True)
    assert label.json_response == CAR
    with pytest.raises(FieldNotSelectedError, match="LabelFields.created_at"):
        _ = label.created_at
    # the URL the jsonResponse is downloaded from is fetched, and not given
    with pytest.raises(FieldNotSelectedError):
        _ = label.json_response_url
    assert api.documents_of("labels") == [
        "query labels($where_0: LabelWhere!, $first_0: PageSize!, $skip_0: Int!) {\n"
        "  labels(where: $where_0, first: $first_0, skip: $skip_0) {\n"
        "    author {\n"
        "      email\n"
        "      id\n"
        "    }\n"
        "    id\n"
        "    jsonResponse\n"
        "    labelType\n"
        "    secondsToLabel\n"
        "    isLatestLabelForUser\n"
        "    assetId\n"
        "    jsonResponseUrl\n"
        "  }\n"
        "}"
    ]
    assert api.variables_of("labels") == [
        {
            "where": {"project": {"id": "project-1"}, "asset": {"project": {"id": "project-1"}}},
            "first": 1,
            "skip": 0,
        }
    ]


def test_list_asks_for_the_same_document_each_time(kili, api, storage):
    """The page size is remembered per document: the default fields are not altered by a call."""
    project(api)
    storage[url("label-0")] = CAR
    api.answer("countLabels", 1)
    api.answer(
        "labels",
        lambda _: [{"id": "label-0", "jsonResponse": "{}", "jsonResponseUrl": url("label-0")}],
    )

    kili.labels.list("project-1")
    kili.labels.list("project-1")

    first, second = api.documents_of("labels")
    assert first == second
    assert [field.to_ast(0).name.value for field in DEFAULT_LABEL_FIELDS] == [
        "author",
        "id",
        "jsonResponse",
        "labelType",
        "secondsToLabel",
        "isLatestLabelForUser",
        "assetId",
    ]


def test_list_fetches_the_fields_asked_for_and_reads_no_project_without_json_response(kili, api):
    api.answer("countLabels", 1)
    api.answer_pages(
        "labels", [{"id": "label-1", "author": {"email": "ann@kili.test"}, "modelName": None}]
    )

    labels = kili.labels.list(
        "project-1",
        fields=[
            LabelFields.id,
            LabelFields.author().fields(UserFields.email),
            LabelFields.model_name,
        ],
    )

    assert labels[0].author.email == "ann@kili.test"
    assert labels[0].model_name is None
    assert (
        "    id\n    author {\n      email\n    }\n    modelName\n" in api.documents_of("labels")[0]
    )
    assert api.root_fields == ["countLabels", "labels"]


def test_list_with_a_view_fetches_its_fields_and_returns_it(kili, api, storage):
    class Author(UserView):
        email: str

    class ReviewedLabel(LabelView):
        id: str
        label_type: LabelType
        json_response: dict
        author: Author

    project(api)
    storage[url("label-1")] = BUS
    api.answer("countLabels", 1)
    api.answer_pages(
        "labels",
        [
            {
                "id": "label-1",
                "labelType": "REVIEW",
                "jsonResponse": "{}",
                "jsonResponseUrl": url("label-1"),
                "author": {"email": "ann@kili.test"},
            }
        ],
    )

    labels = kili.labels.list("project-1", view=ReviewedLabel)

    assert labels == [
        ReviewedLabel(
            id="label-1",
            label_type=LabelType.REVIEW,
            json_response=BUS,
            author=Author(email="ann@kili.test"),
        )
    ]


def test_list_refuses_fields_with_a_view(kili):
    class OnlyId(LabelView):
        id: str

    with pytest.raises(ValueError, match="`fields` and `view` both given"):
        kili.labels.list("project-1", fields=[LabelFields.id], view=OnlyId)


def test_list_refuses_the_fields_of_another_object(kili):
    with pytest.raises(TypeCheckError):
        kili.labels.list("project-1", fields=[IssueFields.id])


def test_list_refuses_a_field_given_by_its_name(kili):
    with pytest.raises(TypeCheckError):
        kili.labels.list("project-1", fields=["id"])


def test_list_no_longer_takes_an_output_format(kili):
    with pytest.raises(TypeError, match="output_format"):
        kili.labels.list("project-1", output_format="parsed_label")


def test_list_pages_through_the_labels(kili, api):
    api.answer("countLabels", 250)
    api.answer_pages("labels", label_rows(250))

    labels = kili.labels.list("project-1", fields=[LabelFields.id], skip=20, first=180)

    assert [label.id for label in labels] == [f"label-{index}" for index in range(20, 200)]
    assert [(v["skip"], v["first"]) for v in api.variables_of("labels")] == [(20, 100), (120, 80)]


def test_list_asks_for_fewer_labels_per_page_on_a_video_project(kili, api, storage):
    project(api, input_type="VIDEO")
    rows = [
        {"id": f"label-{index}", "jsonResponse": "{}", "jsonResponseUrl": url(f"label-{index}")}
        for index in range(30)
    ]
    storage.update({row["jsonResponseUrl"]: {"0": {}} for row in rows})
    api.answer("countLabels", 30)
    api.answer_pages("labels", rows)

    labels = kili.labels.list("project-1", fields=[LabelFields.id, LabelFields.json_response])

    assert len(labels) == 30
    assert [(v["skip"], v["first"]) for v in api.variables_of("labels")] == [(0, 20), (20, 10)]


def test_list_of_a_project_not_found(kili, api):
    api.answer("projects", [])

    with pytest.raises(NotFound, match="project-1"):
        kili.labels.list("project-1")


# ----------------------------------------------------------------------------------- filter


def test_an_empty_list_of_a_filter_is_sent_as_it_is_and_keeps_no_label(kili, api):
    api.answer("countLabels", 0)

    kili.labels.count(
        "project-1",
        filter={"id_in": [], "author_in": [], "type_in": [], "asset_external_id_strictly_in": []},
    )

    assert api.variables_of("countLabels") == [
        {
            "where": {
                "project": {"id": "project-1"},
                "asset": {"project": {"id": "project-1"}, "externalIdStrictlyIn": []},
                "authorIn": [],
                "idIn": [],
                "typeIn": [],
            }
        }
    ]


def test_the_filter_becomes_the_where_of_the_request(kili, api):
    api.answer("countLabels", 0)

    kili.labels.list(
        "project-1",
        fields=[LabelFields.id],
        filter={
            "asset_external_id_in": ["image-1"],
            "asset_external_id_strictly_in": ["image-1.jpg"],
            "asset_id": "asset-1",
            "asset_step_id_in": ["step-review-a"],
            "author_in": ["Ann"],
            "category_search": "CLASSIFICATION_JOB.CAR.count > 0",
            "created_at": "2026-12-01",
            "created_at_gte": "2026-11-01",
            "created_at_lte": "2026-12-31",
            "honeypot_mark_gte": 0.2,
            "honeypot_mark_lte": 0.8,
            "id_in": ["label-1", "label-2"],
            "label_id": "label-1",
            "type_in": [LabelType.DEFAULT, LabelType.REVIEW],
            "user_id": "user-1",
        },
    )

    assert api.variables_of("countLabels") == [
        {
            "where": {
                "project": {"id": "project-1"},
                "asset": {
                    "project": {"id": "project-1"},
                    "id": "asset-1",
                    "externalIdIn": ["image-1"],
                    "externalIdStrictlyIn": ["image-1.jpg"],
                    "stepIdIn": ["step-review-a"],
                },
                "authorIn": ["Ann"],
                "createdAt": "2026-12-01",
                "createdAtGte": "2026-11-01",
                "createdAtLte": "2026-12-31",
                "honeypotMarkGte": 0.2,
                "honeypotMarkLte": 0.8,
                "id": "label-1",
                "idIn": ["label-1", "label-2"],
                "search": "CLASSIFICATION_JOB.CAR.count > 0",
                "typeIn": ["DEFAULT", "REVIEW"],
                "user": {"id": "user-1"},
            }
        }
    ]
    assert api.root_fields == ["countLabels"]  # no project to read, nothing to fetch


def test_step_names_and_statuses_are_looked_up_in_the_project(kili, api):
    project(api)
    api.answer("countLabels", 3)

    count = kili.labels.count(
        "project-1",
        filter={
            "asset_step_name_in": ["Labeling"],
            "asset_step_status_in": [StepStatus.TO_DO],
            "asset_group_name_in": ["Images"],
            "asset_group_name_not_in": ["Maps"],
        },
    )

    assert count == 3
    assert api.variables_of("projects") == [{"where": {"id": "project-1"}}]
    assert api.variables_of("countLabels")[0]["where"]["asset"] == {
        "project": {"id": "project-1"},
        "stepIdIn": ["step-labeling-a", "step-labeling-b"],
        "stepStatusIn": ["TO_DO"],
        "groupNameIn": ["Images"],
        "groupNameNotIn": ["Maps"],
    }


def test_a_step_name_of_no_step_is_refused(kili, api):
    project(api)

    with pytest.raises(ValueError, match=r"match no current step of the project: \['Audit'\]"):
        kili.labels.count("project-1", filter={"asset_step_name_in": ["Audit", "Review"]})


def test_a_workflow_filter_on_a_project_not_found(kili, api):
    api.answer("projects", [])

    with pytest.raises(NotFound, match="project-1"):
        kili.labels.count("project-1", filter={"asset_step_name_in": ["Review"]})


def test_step_ids_and_step_names_are_exclusive(kili, api):
    with pytest.raises(ValueError, match="asset_step_id_in and asset_step_name_in both given"):
        kili.labels.count(
            "project-1",
            filter={"asset_step_id_in": ["step-review-a"], "asset_step_name_in": ["Review"]},
        )

    assert api.requests == []


@pytest.mark.parametrize("group_filter", ["asset_group_name_in", "asset_group_name_not_in"])
def test_group_filters_need_the_multi_group_workflow(kili, api, group_filter):
    project(api, workflow_version="V2")

    with pytest.raises(ValueError, match="only applicable to the multi-group workflow"):
        kili.labels.count("project-1", filter={group_filter: ["Images"]})


@pytest.mark.parametrize(
    ("step_filter", "message"),
    [
        (
            {"asset_step_status_in": [StepStatus.TO_DO]},
            "asset_step_status_in and asset_status_in both given",
        ),
        ({"asset_step_id_in": ["step-review-a"]}, "asset_step_id_in and asset_status_in both"),
        ({"asset_step_name_in": ["Review"]}, "asset_step_name_in and asset_status_in both"),
    ],
)
def test_the_status_of_the_assets_is_exclusive_with_their_step(kili, api, step_filter, message):
    project(api)

    with pytest.raises(ValueError, match=message):
        kili.labels.count("project-1", filter={"asset_status_in": [Status.LABELED], **step_filter})


def test_the_status_of_the_assets_alone_is_sent_with_a_warning(kili, api):
    project(api)
    api.answer("countLabels", 2)

    with pytest.warns(
        UserWarning, match="use filters asset_step_status_in and asset_step_name_in"
    ) as warned:
        count = kili.labels.count(
            "project-1", filter={"asset_status_in": [Status.LABELED, Status.REVIEWED]}
        )

    assert count == 2
    assert warned[0].filename == __file__  # the warning shows the line of the caller
    assert api.variables_of("countLabels")[0]["where"]["asset"]["statusIn"] == [
        "LABELED",
        "REVIEWED",
    ]


@pytest.mark.parametrize(
    ("status", "replacement"), [(StepStatus.DOING, "IN_PROGRESS"), (StepStatus.REDO, "REWORK")]
)
def test_a_replaced_step_status_is_sent_with_a_warning(kili, api, status, replacement):
    project(api)
    api.answer("countLabels", 0)

    with pytest.warns(DeprecationWarning, match=f"use '{replacement}' instead") as warned:
        kili.labels.count("project-1", filter={"asset_step_status_in": [status]})

    assert warned[0].filename == __file__
    assert api.variables_of("countLabels")[0]["where"]["asset"]["stepStatusIn"] == [status.value]


def test_many_partial_external_ids_are_sent_with_a_warning(kili, api):
    external_ids = [f"image-{index}" for index in range(11)]

    with pytest.warns(UserWarning, match="more than 10 partial external IDs") as warned:
        kili.labels.list_as_generator("project-1", filter={"asset_external_id_in": external_ids})
    api.answer("countLabels", 0)
    with pytest.warns(UserWarning, match="more than 10 partial external IDs") as warned_by_count:
        kili.labels.count("project-1", filter={"asset_external_id_in": external_ids})

    assert warned[0].filename == warned_by_count[0].filename == __file__
    assert api.variables_of("countLabels")[0]["where"]["asset"]["externalIdIn"] == external_ids


def test_an_invalid_category_search_is_refused(kili, api):
    with pytest.raises(ValueError, match="category search"):
        kili.labels.count("project-1", filter={"category_search": "JOB.CAR.count >"})

    assert api.requests == []


def test_an_unknown_filter_is_refused(kili):
    with pytest.raises(TypeCheckError):
        kili.labels.count("project-1", filter={"id_contains": ["label-1"]})


def test_a_filter_value_given_by_its_name_is_refused(kili):
    with pytest.raises(TypeCheckError):
        kili.labels.count("project-1", filter={"type_in": ["DEFAULT"]})


def test_count_without_filter(kili, api):
    api.answer("countLabels", 42)

    assert kili.labels.count("project-1") == 42
    assert api.variables_of("countLabels") == [
        {"where": {"project": {"id": "project-1"}, "asset": {"project": {"id": "project-1"}}}}
    ]


# -------------------------------------------------------------------------------- generator


def test_the_generator_requests_nothing_before_it_is_read_and_does_not_count(kili, api):
    api.answer_pages("labels", label_rows(150))

    labels = kili.labels.list_as_generator("project-1", fields=[LabelFields.id])

    assert api.requests == []
    assert next(labels).id == "label-0"
    assert api.root_fields == ["labels"]
    assert len(list(labels)) == 149
    assert api.root_fields == ["labels", "labels"]


def test_the_generator_reads_the_project_of_the_json_response_at_the_first_label(
    kili, api, storage
):
    project(api)
    storage[url("label-1")] = CAR
    api.answer_pages(
        "labels", [{"id": "label-1", "jsonResponse": "{}", "jsonResponseUrl": url("label-1")}]
    )

    labels = kili.labels.list_as_generator(
        "project-1", fields=[LabelFields.id, LabelFields.json_response]
    )

    assert api.requests == []
    assert next(labels).json_response == CAR
    assert api.root_fields == ["projects", "labels"]


def test_the_generator_checks_its_arguments_when_it_is_called(kili, api):
    project(api)

    with pytest.raises(ValueError, match="match no current step"):
        kili.labels.list_as_generator("project-1", filter={"asset_step_name_in": ["Audit"]})
    with pytest.raises(ValueError, match="`fields` is empty"):
        kili.labels.list_as_generator("project-1", fields=[])


def test_the_generator_gives_the_view(kili, api):
    class OnlyId(LabelView):
        id: str

    api.answer_pages("labels", label_rows(2))

    labels = list(kili.labels.list_as_generator("project-1", view=OnlyId, first=1, skip=1))

    assert labels == [OnlyId(id="label-1")]
    assert api.variables_of("labels")[0]["skip"] == 1


# ------------------------------------------------------------------------------------ parse


def test_parse_gives_the_jobs_of_each_label(kili, api):
    project(api)
    labels = [
        Label.model_validate({"id": "label-1", "jsonResponse": CAR}),
        Label.model_validate({"id": "label-2", "jsonResponse": BUS}),
    ]

    parsed = kili.labels.parse(labels, project_id="project-1")

    assert all(isinstance(label, ParsedLabel) for label in parsed)
    assert [label.jobs["CLASSIFICATION_JOB"].categories[0].name for label in parsed] == [
        "CAR",
        "BUS",
    ]
    assert parsed[0].json_response == CAR
    assert api.root_fields == ["projects"]  # the ontology is read once


def test_parse_takes_the_labels_of_a_view_and_of_a_generator(kili, api):
    class Answer(LabelView):
        json_response: dict

    project(api)

    parsed = kili.labels.parse(
        (Answer(json_response=answer) for answer in (CAR, BUS)), project_id="project-1"
    )

    assert [label.jobs["CLASSIFICATION_JOB"].category.name for label in parsed] == ["CAR", "BUS"]


def test_parse_refuses_a_label_fetched_without_its_json_response(kili, api):
    class OnlyId(LabelView):
        id: str

    with pytest.raises(ValueError, match="does not hold its `json_response`"):
        kili.labels.parse([Label.model_validate({"id": "label-1"})], project_id="project-1")
    with pytest.raises(ValueError, match="does not hold its `json_response`"):
        kili.labels.parse([OnlyId(id="label-1")], project_id="project-1")

    assert api.requests == []


def test_parse_of_a_project_not_found(kili, api):
    api.answer("projects", [])

    with pytest.raises(NotFound, match="project-1"):
        kili.labels.parse([Label.model_validate({"jsonResponse": CAR})], project_id="project-1")


# ----------------------------------------------------------------------------------- create


def test_create_default_creates_one_label(kili, api):
    created_labels(api)

    created = kili.labels.create_default(
        project_id="project-1", asset_id="asset-1", json_response=CAR
    )

    assert [(label.id, label.asset_id) for label in created] == [("label-of-asset-1", "asset-1")]
    assert isinstance(created[0], Label)
    assert api.variables_of("appendManyLabels") == [
        {
            "data": {
                "labelType": "DEFAULT",
                "overwrite": False,
                "labelsData": [{"assetID": "asset-1", "jsonResponse": json.dumps(CAR)}],
            },
            "where": {"idIn": ["asset-1"], "project": {"id": "project-1"}},
        }
    ]
    assert api.root_fields == ["appendManyLabels"]
    assert api.graphql_client.execute.call_args.kwargs["timeout"] == 120


def test_create_default_sends_the_labels_in_batches_and_keeps_their_order(kili, api):
    created_labels(api)
    assets = [f"asset-{index}" for index in range(150)]

    created = kili.labels.create_default(
        project_id="project-1", asset_id_array=assets, json_response_array=[CAR] * 150
    )

    assert [label.asset_id for label in created] == assets
    first, second = api.variables_of("appendManyLabels")
    assert (len(first["data"]["labelsData"]), len(second["data"]["labelsData"])) == (100, 50)
    assert first["where"]["idIn"] == assets[:100]
    assert second["where"] == {"idIn": assets[100:], "project": {"id": "project-1"}}


def test_create_default_finds_the_assets_by_external_id(kili, api):
    api.answer_pages(
        "assets",
        [{"id": "asset-2", "externalId": "b.jpg"}, {"id": "asset-1", "externalId": "a.jpg"}],
    )
    created_labels(api)

    created = kili.labels.create_default(
        project_id="project-1", external_id_array=["a.jpg", "b.jpg"], json_response_array=[CAR, BUS]
    )

    assert [label.asset_id for label in created] == ["asset-1", "asset-2"]
    assert api.variables_of("assets")[0]["where"] == {
        "project": {"id": "project-1"},
        "externalIdStrictlyIn": ["a.jpg", "b.jpg"],
    }
    assert [
        (label["assetID"], label["jsonResponse"])
        for label in api.variables_of("appendManyLabels")[0]["data"]["labelsData"]
    ] == [("asset-1", json.dumps(CAR)), ("asset-2", json.dumps(BUS))]


def test_create_default_of_an_external_id_of_no_asset(kili, api):
    api.answer_pages("assets", [{"id": "asset-1", "externalId": "a.jpg"}])

    with pytest.raises(NotFound, match=r"\['missing.jpg'\]"):
        kili.labels.create_default(
            project_id="project-1",
            external_id_array=["a.jpg", "missing.jpg"],
            json_response_array=[CAR, BUS],
        )

    assert "appendManyLabels" not in api.root_fields


@pytest.mark.parametrize(
    ("method", "arguments", "message"),
    [
        (
            "create_default",
            {"asset_id": "asset-1", "asset_id_array": ["asset-2"], "json_response": CAR},
            "Give `asset_id` or `asset_id_array`: not both.",
        ),
        (
            "create_default",
            {"external_id": "a.jpg", "external_id_array": ["b.jpg"], "json_response": CAR},
            "Give `external_id` or `external_id_array`: not both.",
        ),
        (
            "create_default",
            {"asset_id": "asset-1", "json_response": CAR, "json_response_array": [BUS]},
            "Give `json_response` or `json_response_array`: not both.",
        ),
        (
            "create_review",
            {
                "asset_id": "asset-1",
                "json_response": CAR,
                "reviewed_label_id": "label-1",
                "reviewed_label_id_array": ["label-2"],
            },
            "Give `reviewed_label_id` or `reviewed_label_id_array`: not both.",
        ),
        (
            "create_inference",
            {
                "asset_id": "asset-1",
                "asset_id_array": ["asset-2"],
                "json_response": CAR,
                "model_name": "model",
            },
            "Give `asset_id` or `asset_id_array`: not both.",
        ),
        (
            "create_prediction",
            {
                "asset_id": "asset-1",
                "asset_id_array": ["asset-2"],
                "json_response": CAR,
                "model_name": "model",
            },
            "Give `asset_id` or `asset_id_array`: not both.",
        ),
    ],
)
def test_an_argument_given_with_its_array_is_refused(kili, api, method, arguments, message):
    with pytest.raises(ValueError, match=re.escape(message)):
        getattr(kili.labels, method)(project_id="project-1", **arguments)

    assert api.requests == []


@pytest.mark.parametrize(
    ("arguments", "error", "message"),
    [
        ({"asset_id": "asset-1"}, ValueError, "json_response_array is empty"),
        (
            {"asset_id_array": ["asset-1"], "json_response_array": []},
            ValueError,
            "json_response_array is empty",
        ),
        (
            {"asset_id_array": ["asset-1", "asset-2"], "json_response_array": [CAR]},
            ValueError,
            "All arrays should have the same length",
        ),
        (
            {"external_id_array": ["a.jpg"], "json_response_array": [CAR, BUS]},
            ValueError,
            "All arrays should have the same length",
        ),
        (
            {"asset_id": "asset-1", "external_id": "a.jpg", "json_response": CAR},
            IncompatibleArgumentsError,
            "Either provide asset IDs or asset external IDs",
        ),
        ({"json_response": CAR}, MissingArgumentError, "Either provide asset IDs"),
        (
            {"asset_id": "asset-1", "json_response": CAR, "step_id": "s", "step_name": "Review"},
            ValueError,
            "Provide either step_id, or step_name",
        ),
        (
            {"asset_id": "asset-1", "json_response": CAR, "group_name": "Images"},
            ValueError,
            "Provide either step_id, or step_name",
        ),
        (
            {"asset_id": "asset-1", "json_response": CAR, "step_id": "s", "group_name": "Images"},
            ValueError,
            "group_name goes with step_name only",
        ),
    ],
)
def test_create_default_refuses_arguments_that_do_not_go_together(
    kili, api, arguments, error, message
):
    with pytest.raises(error, match=message):
        kili.labels.create_default(project_id="project-1", **arguments)

    assert api.requests == []


@pytest.mark.parametrize(
    ("step", "step_id"),
    [
        ({"step_id": "step-qa-b"}, "step-qa-b"),
        ({"step_name": "Review"}, "step-review-a"),
        ({"step_name": "Labeling", "group_name": "Maps"}, "step-labeling-b"),
    ],
)
def test_create_default_in_a_step(kili, api, step, step_id):
    project(api)
    created_labels(api)

    kili.labels.create_default(
        project_id="project-1", asset_id="asset-1", json_response=CAR, **step
    )

    assert api.variables_of("projects") == [{"where": {"id": "project-1"}}]
    assert "stepGroupId" in api.documents_of("projects")[0]
    assert api.variables_of("appendManyLabels")[0]["data"]["stepId"] == step_id


@pytest.mark.parametrize(
    ("step", "message"),
    [
        ({"step_id": "step-unknown"}, "Step 'step-unknown' not found in project workflow"),
        ({"step_name": "Audit"}, "Step 'Audit' not found in project workflow"),
        ({"step_name": "Labeling"}, "Multiple steps named 'Labeling' exist across groups"),
        (
            {"step_name": "Review", "group_name": "Texts"},
            "Group 'Texts' not found in project workflow",
        ),
        ({"step_name": "QA", "group_name": "Images"}, "Step 'QA' not found in group 'Images'"),
    ],
)
def test_create_default_in_a_step_that_is_not_found(kili, api, step, message):
    project(api)

    with pytest.raises(ValueError, match=message):
        kili.labels.create_default(
            project_id="project-1", asset_id="asset-1", json_response=CAR, **step
        )

    assert "appendManyLabels" not in api.root_fields


def test_a_group_name_needs_the_multi_group_workflow(kili, api):
    project(api, workflow_version="V2")

    with pytest.raises(ValueError, match="group_name is only supported in the multi-group"):
        kili.labels.create_default(
            project_id="project-1",
            asset_id="asset-1",
            json_response=CAR,
            step_name="Review",
            group_name="Images",
        )


def test_create_default_in_a_step_of_a_project_not_found(kili, api):
    api.answer("projects", [])

    with pytest.raises(NotFound, match="project-1"):
        kili.labels.create_default(
            project_id="project-1", asset_id="asset-1", json_response=CAR, step_name="Review"
        )


def test_create_locates_a_batch_whose_outcome_is_unknown(kili, api):
    calls = []

    def answer(variables):
        calls.append(len(variables["data"]["labelsData"]))
        if len(calls) == 2:
            raise MutationOutcomeUnknownError("appendManyLabels", requests.ConnectionError("reset"))
        return [{"id": "label", "assetId": "asset"} for _ in variables["data"]["labelsData"]]

    api.answer("appendManyLabels", answer)

    with pytest.raises(MutationOutcomeUnknownError) as raised:
        kili.labels.create_default(
            project_id="project-1",
            asset_id_array=[f"asset-{index}" for index in range(250)],
            json_response_array=[CAR] * 250,
        )

    assert raised.value.index == 100
    assert calls == [100, 100]


@pytest.mark.parametrize(
    ("error", "raised", "message"),
    [
        (
            GraphQLError("The label does not fit the ontology"),
            GraphQLError,
            'at index 100: "The label does not fit the ontology"',
        ),
        (
            GraphQLError(
                "Asset cannot be locked",
                context={"reasons": ["NotKnownYet", "AlreadyLocked"]},
            ),
            ValueError,
            "edited by another user. The first 100 labels of the call were created.",
        ),
    ],
)
def test_create_locates_a_batch_the_api_refuses(kili, api, error, raised, message):
    calls = []

    def answer(variables):
        calls.append(len(variables["data"]["labelsData"]))
        if len(calls) == 2:
            raise error
        return [{"id": "label", "assetId": "asset"} for _ in variables["data"]["labelsData"]]

    api.answer("appendManyLabels", answer)

    with pytest.raises(raised, match=message):
        kili.labels.create_default(
            project_id="project-1",
            asset_id_array=[f"asset-{index}" for index in range(250)],
            json_response_array=[CAR] * 250,
        )

    assert calls == [100, 100]


@pytest.mark.parametrize(
    ("context", "message"),
    [
        (
            {
                "assetId": "asset-1",
                "reasons": ["AssetInDoneStepStatus", "AlreadyHaveLabelOnCurrentStep"],
            },
            "This asset is already labeled or reviewed and cannot be edited.",
        ),
        (
            {"reasons": ["NotKnownYet", "AlreadyLocked"]},
            "This asset is currently being edited by another user.",
        ),
        (
            {"reasons": ["LockedInAnotherSession"]},
            "This asset is currently being edited in another tab or device.",
        ),
        (
            {"reason": "NotAssignedWithAssignAction"},
            "you are not assigned to it. To make edits, add yourself as an assignee.",
        ),
    ],
)
def test_an_asset_that_cannot_be_labeled_is_told_in_words(kili, api, context, message):
    api.raise_on("appendManyLabels", GraphQLError("Asset cannot be locked", context=context))

    with pytest.raises(ValueError, match=message) as raised:
        kili.labels.create_default(project_id="project-1", asset_id="asset-1", json_response=CAR)

    assert isinstance(raised.value.__cause__, GraphQLError)


@pytest.mark.parametrize(
    "context",
    [None, {}, {"reason": "SomethingElse"}, {"reasons": ["SomethingElse"]}, {"reasons": None}],
)
def test_another_refusal_of_the_api_is_raised_as_it_is(kili, api, context):
    api.raise_on("appendManyLabels", GraphQLError("Json response not valid", context=context))

    with pytest.raises(GraphQLError, match="Json response not valid"):
        kili.labels.create_default(project_id="project-1", asset_id="asset-1", json_response=CAR)


def test_create_review_names_the_reviewed_labels(kili, api):
    project(api)
    created_labels(api)

    created = kili.labels.create_review(
        project_id="project-1",
        asset_id_array=["asset-1", "asset-2"],
        json_response_array=[CAR, BUS],
        reviewed_label_id_array=["label-1", "label-2"],
        model_name="reviewer-model",
        step_name="Review",
    )

    assert [label.id for label in created] == ["label-of-asset-1", "label-of-asset-2"]
    assert api.variables_of("appendManyLabels")[0]["data"] == {
        "labelType": "REVIEW",
        "overwrite": False,
        "stepId": "step-review-a",
        "labelsData": [
            {
                "assetID": "asset-1",
                "jsonResponse": json.dumps(CAR),
                "modelName": "reviewer-model",
                "referencedLabelId": "label-1",
            },
            {
                "assetID": "asset-2",
                "jsonResponse": json.dumps(BUS),
                "modelName": "reviewer-model",
                "referencedLabelId": "label-2",
            },
        ],
    }


def test_create_review_of_one_label(kili, api):
    created_labels(api)

    kili.labels.create_review(
        project_id="project-1", asset_id="asset-1", json_response=CAR, reviewed_label_id="label-1"
    )

    assert api.variables_of("appendManyLabels")[0]["data"]["labelsData"] == [
        {"assetID": "asset-1", "jsonResponse": json.dumps(CAR), "referencedLabelId": "label-1"}
    ]


def test_create_review_refuses_reviewed_labels_of_another_length(kili, api):
    with pytest.raises(ValueError, match="All arrays should have the same length"):
        kili.labels.create_review(
            project_id="project-1",
            asset_id_array=["asset-1", "asset-2"],
            json_response_array=[CAR, BUS],
            reviewed_label_id_array=["label-1"],
        )

    assert api.requests == []


def test_create_inference(kili, api):
    api.answer_pages("assets", [{"id": "asset-1", "externalId": "a.jpg"}])
    created_labels(api)

    created = kili.labels.create_inference(
        project_id="project-1",
        external_id="a.jpg",
        json_response=CAR,
        model_name="my-model",
        overwrite=True,
    )

    assert [label.id for label in created] == ["label-of-asset-1"]
    assert api.variables_of("appendManyLabels")[0]["data"] == {
        "labelType": "INFERENCE",
        "overwrite": True,
        "labelsData": [
            {"assetID": "asset-1", "jsonResponse": json.dumps(CAR), "modelName": "my-model"}
        ],
    }


@pytest.mark.parametrize("label_type", ["inference", "prediction"])
def test_a_label_of_a_model_needs_the_name_of_the_model(kili, api, label_type):
    create = getattr(kili.labels, f"create_{label_type}")

    with pytest.raises(TypeError, match="model_name"):
        create(project_id="project-1", asset_id="asset-1", json_response=CAR)
    with pytest.raises(
        ValueError,
        match=f"You must provide `model_name` when uploading `{label_type.upper()}` labels.",
    ):
        create(project_id="project-1", asset_id="asset-1", json_response=CAR, model_name="")

    assert api.requests == []


def test_create_inference_takes_no_step(kili):
    with pytest.raises(TypeError, match="step_name"):
        kili.labels.create_inference(
            project_id="project-1",
            asset_id="asset-1",
            json_response=CAR,
            model_name="my-model",
            step_name="Review",
        )


def test_create_prediction(kili, api):
    created_labels(api)

    created = kili.labels.create_prediction(
        project_id="project-1",
        asset_id_array=["asset-1", "asset-2"],
        json_response_array=[CAR, BUS],
        model_name="my-model",
    )

    assert [(label.id, label.asset_id) for label in created] == [
        ("label-of-asset-1", "asset-1"),
        ("label-of-asset-2", "asset-2"),
    ]
    data = api.variables_of("appendManyLabels")[0]["data"]
    assert (data["labelType"], data["overwrite"]) == ("PREDICTION", False)
    assert [label["modelName"] for label in data["labelsData"]] == ["my-model", "my-model"]


def test_create_prediction_refuses_assets_given_both_ways(kili, api):
    with pytest.raises(IncompatibleArgumentsError):
        kili.labels.create_prediction(
            project_id="project-1",
            asset_id_array=["asset-1"],
            external_id_array=["a.jpg"],
            json_response_array=[CAR],
            model_name="my-model",
        )

    assert api.requests == []


# -------------------------------------------------------------------------------- file jobs


def test_a_job_answered_with_a_path_has_its_file_uploaded(kili, api, tmp_path):
    report = tmp_path / "report.pdf"
    report.write_bytes(b"%PDF-1.7 report")
    uploaded = {}

    def put(url, data, headers, timeout):
        uploaded.update(url=url, content=data.read(), headers=headers, timeout=timeout)
        return answer_of(200)

    kili.http_client = Mock(spec=HttpClient)
    kili.http_client.put.side_effect = put
    api.answer(
        "createAnnotationFileUpload",
        {"fileId": "file-1", "uploadUrl": "https://storage.test/upload/file-1?sig=1"},
    )
    created_labels(api)

    kili.labels.create_default(
        project_id="project-1",
        asset_id="asset-1",
        json_response={"FILE_JOB": str(report), **CAR},
    )

    assert uploaded == {
        "url": "https://storage.test/upload/file-1?sig=1",
        "content": b"%PDF-1.7 report",
        "headers": {"Content-Length": "15", "Content-Type": "application/pdf"},
        "timeout": 300,
    }
    assert api.variables_of("createAnnotationFileUpload") == [
        {"projectId": "project-1", "assetId": "asset-1"}
    ]
    assert sent_json_response(api) == {
        "FILE_JOB": {
            "fileId": "file-1",
            "fileName": "report.pdf",
            "fileMimeType": "application/pdf",
        },
        **CAR,
    }


def test_the_file_of_a_video_label_is_in_its_asset_level_jobs(kili, api, tmp_path):
    notes = tmp_path / "notes.unknowntype"
    notes.write_bytes(b"notes")
    kili.http_client = Mock(spec=HttpClient)
    kili.http_client.put.return_value = answer_of(200)
    api.answer("createAnnotationFileUpload", {"fileId": "file-1", "uploadUrl": "https://up.test"})
    created_labels(api)

    kili.labels.create_default(
        project_id="project-1",
        asset_id="asset-1",
        json_response={"0": {"CLASSIFICATION_JOB": {}}, "assetLevel": {"FILE_JOB": str(notes)}},
    )

    # a file of an unknown type is sent without a content type
    assert kili.http_client.put.call_args.kwargs["headers"] == {"Content-Length": "5"}
    assert sent_json_response(api) == {
        "0": {"CLASSIFICATION_JOB": {}},
        "assetLevel": {
            "FILE_JOB": {"fileId": "file-1", "fileName": "notes.unknowntype", "fileMimeType": ""}
        },
    }


def test_a_file_the_storage_refuses_stops_the_creation(kili, api, tmp_path):
    report = tmp_path / "report.pdf"
    report.write_bytes(b"content")
    kili.http_client = Mock(spec=HttpClient)
    kili.http_client.put.return_value = answer_of(403, b"<Error>SignatureDoesNotMatch</Error>")
    api.answer("createAnnotationFileUpload", {"fileId": "file-1", "uploadUrl": "https://up.test"})

    with pytest.raises(
        GraphQLError, match="Uploading report.pdf failed with 403: <Error>SignatureDoesNotMatch"
    ):
        kili.labels.create_default(
            project_id="project-1", asset_id="asset-1", json_response={"FILE_JOB": str(report)}
        )

    assert "appendManyLabels" not in api.root_fields


def test_a_file_that_does_not_exist_asks_for_no_upload(kili, api, tmp_path):
    with pytest.raises(FileNotFoundError):
        kili.labels.create_default(
            project_id="project-1",
            asset_id="asset-1",
            json_response={"FILE_JOB": str(tmp_path / "missing.pdf")},
        )

    assert api.requests == []


# ------------------------------------------------------------------------------- LLM static


def test_a_label_of_an_llm_static_project_becomes_annotations(kili, api):
    project(api, input_type="LLM_STATIC", json_interface={"jobs": LLM_JOBS})
    api.answer("chatItems", CHAT_ITEMS)
    created_labels(api)

    kili.labels.create_default(
        project_id="project-1",
        asset_id="asset-1",
        json_response={
            "completion": {
                "QUALITY": {"answer-1": {"categories": ["GOOD"]}},
                "TOPICS": {"chat-4": {"categories": ["MATH", "CODE"]}},
            },
            "round": {"ROUND_COMMENT": {"1": {"text": "Second round is off topic"}}},
            "conversation": {"OVERALL": {"categories": ["KEEP"]}},
        },
    )

    assert api.variables_of("chatItems") == [{"where": {"assetId": "asset-1"}}]
    label = api.variables_of("appendManyLabels")[0]["data"]["labelsData"][0]
    assert (label["assetID"], label["jsonResponse"]) == ("asset-1", "{}")
    annotations = label["annotationChanges"]["creates"]
    assert [
        (annotation["job"], annotation["chatItemId"] if "chatItemId" in annotation else None)
        for annotation in annotations
    ] == [
        ("QUALITY", "chat-2"),
        ("TOPICS", "chat-4"),
        ("ROUND_COMMENT", "chat-3"),
        ("OVERALL", None),
    ]
    quality, topics, comment, overall = annotations
    assert quality == {
        "id": quality["id"],
        "chatItemId": "chat-2",
        "job": "QUALITY",
        "path": [],
        "task": "CLASSIFICATION",
        "values": [
            {
                "id": quality["id"],
                "annotationId": quality["id"],
                "isPrediction": False,
                "categories": ["GOOD"],
            }
        ],
    }
    assert topics["values"][0]["categories"] == ["MATH", "CODE"]
    assert (comment["task"], comment["values"][0]["value"]) == (
        "TRANSCRIPTION",
        "Second round is off topic",
    )
    assert overall["values"][0]["categories"] == ["KEEP"]
    assert len({annotation["id"] for annotation in annotations}) == 4


def test_the_chat_items_of_an_asset_are_read_once(kili, api):
    project(api, input_type="LLM_STATIC", json_interface={"jobs": LLM_JOBS})
    api.answer("chatItems", CHAT_ITEMS)
    created_labels(api)
    label = {"conversation": {"OVERALL": {"categories": ["KEEP"]}}}

    kili.labels.create_default(
        project_id="project-1",
        asset_id_array=["asset-1", "asset-1", "asset-2"],
        json_response_array=[label, label, label],
    )

    assert api.variables_of("chatItems") == [
        {"where": {"assetId": "asset-1"}},
        {"where": {"assetId": "asset-2"}},
    ]


@pytest.mark.parametrize(
    ("json_response", "message"),
    [
        (
            {"completion": {"QUALITY": {"nope": {"categories": ["GOOD"]}}}},
            "The conversation has no chat item 'nope'.",
        ),
        (
            {"completion": {"QUALITY": {"prompt-1": {"categories": ["GOOD"]}}}},
            "Chat item 'prompt-1' is a USER one",
        ),
        (
            {"round": {"ROUND_COMMENT": {"2": {"text": "third"}}}},
            "The conversation has no round 2.",
        ),
        ({"conversation": {"UNKNOWN": {"text": "x"}}}, "The project has no job 'UNKNOWN'."),
        (
            {"conversation": {"QUALITY": {"categories": ["GOOD"]}}},
            "Job 'QUALITY' is a completion job, not a conversation one.",
        ),
        (
            {"conversation": {"OVERALL": {"text": "x"}}},
            r"Job 'OVERALL' \(CLASSIFICATION\): expected an answer",
        ),
        (
            {"completion": {"QUALITY": {"answer-1": {"categories": ["GREAT"]}}}},
            r"Job 'QUALITY' has no category 'GREAT': its categories are \['BAD', 'GOOD'\].",
        ),
        (
            {"completion": {"QUALITY": {"answer-1": {"categories": ["GOOD", "BAD"]}}}},
            "Job 'QUALITY' takes one category",
        ),
        (
            {"conversation": {"OVERALL": {"categories": ["KEEP", "DROP"]}}},
            "Job 'OVERALL' takes one category",
        ),
        (
            {"completion": {"QUALITY": ["GOOD"]}},
            "Job 'QUALITY': expected one answer per chat item",
        ),
    ],
)
def test_a_label_that_does_not_fit_the_conversation_is_refused(kili, api, json_response, message):
    project(api, input_type="LLM_STATIC", json_interface={"jobs": LLM_JOBS})
    api.answer_pages("assets", [{"id": "asset-1", "externalId": "conversation-1"}])
    api.answer("chatItems", CHAT_ITEMS)

    with pytest.raises(ValueError, match=f"Label of asset 'conversation-1': {message}"):
        kili.labels.create_default(
            project_id="project-1", external_id="conversation-1", json_response=json_response
        )

    assert "appendManyLabels" not in api.root_fields


def test_a_label_grouped_by_level_is_sent_as_it_is_on_another_project(kili, api):
    project(api, input_type="LLM_INSTR_FOLLOWING")
    created_labels(api)
    label = {"conversation": {"OVERALL": {"categories": ["KEEP"]}}}

    kili.labels.create_default(project_id="project-1", asset_id="asset-1", json_response=label)

    assert api.variables_of("appendManyLabels")[0]["data"]["labelsData"] == [
        {"assetID": "asset-1", "jsonResponse": json.dumps(label)}
    ]
    assert "chatItems" not in api.root_fields


# ----------------------------------------------------------------------------------- delete


def test_delete_one_label(kili, api):
    api.answer("deleteLabels", ["label-1"])

    assert kili.labels.delete(id="label-1") == ["label-1"]
    assert api.variables_of("deleteLabels") == [{"ids": ["label-1"]}]


def test_delete_sends_the_labels_in_batches(kili, api):
    api.answer("deleteLabels", lambda variables: variables["ids"])
    labels = [f"label-{index}" for index in range(250)]

    assert kili.labels.delete(ids=labels) == labels
    assert [len(variables["ids"]) for variables in api.variables_of("deleteLabels")] == [
        100,
        100,
        50,
    ]


def test_delete_locates_a_batch_whose_outcome_is_unknown(kili, api):
    calls = []

    def answer(variables):
        calls.append(len(variables["ids"]))
        if len(calls) == 3:
            raise MutationOutcomeUnknownError("deleteLabels", requests.ConnectionError("reset"))
        return variables["ids"]

    api.answer("deleteLabels", answer)

    with pytest.raises(MutationOutcomeUnknownError) as raised:
        kili.labels.delete(ids=[f"label-{index}" for index in range(250)])

    assert raised.value.index == 200


def test_delete_locates_a_batch_the_api_refuses(kili, api):
    calls = []

    def answer(variables):
        calls.append(len(variables["ids"]))
        if len(calls) == 3:
            raise GraphQLError("Only predictions can be deleted")
        return variables["ids"]

    api.answer("deleteLabels", answer)

    with pytest.raises(GraphQLError, match='at index 200: "Only predictions can be deleted"'):
        kili.labels.delete(ids=[f"label-{index}" for index in range(250)])


def test_delete_needs_a_label(kili, api):
    with pytest.raises(ValueError, match="`id` or `ids`"):
        kili.labels.delete()

    assert api.requests == []


def test_delete_of_no_label_does_nothing(kili, api):
    with pytest.warns(UserWarning, match="`ids` is empty") as warned:
        assert kili.labels.delete(ids=[]) == []

    assert warned[0].filename == __file__
    assert api.requests == []


# ---------------------------------------------------------------------------------- geojson


def feature(geometry_type, coordinates, **properties):
    return {
        "type": "Feature",
        "geometry": {"type": geometry_type, "coordinates": coordinates},
        "properties": properties,
    }


def geojson_file(tmp_path, name, *features):
    path = tmp_path / name
    path.write_text(json.dumps({"type": "FeatureCollection", "features": list(features)}))
    return str(path)


SQUARE = [[[0, 0], [0, 1], [1, 1], [1, 0], [0, 0]]]
SQUARE_VERTICES = [{"x": 0, "y": 0}, {"x": 0, "y": 1}, {"x": 1, "y": 1}, {"x": 1, "y": 0}]


def geojson_asset(api):
    project(api, input_type="GEOSPATIAL")
    api.answer_pages("assets", [{"id": "asset-1", "externalId": "city.tif"}])
    created_labels(api)


def test_create_default_from_geojson_places_the_features_by_their_geometry(kili, api, tmp_path):
    geojson_asset(api)
    first = geojson_file(
        tmp_path,
        "first.geojson",
        feature("Point", [1.0, 2.0]),
        feature("Polygon", SQUARE),
        feature(
            "Polygon",
            SQUARE,
            kili={"job": "SEMANTIC_JOB", "type": "semantic", "categories": [{"name": "LAKE"}]},
        ),
    )
    second = geojson_file(tmp_path, "second.geojson", feature("LineString", [[0, 0], [1, 1]]))

    created = kili.labels.create_default_from_geojson(
        project_id="project-1", asset_external_id="city.tif", geojson_file_paths=[first, second]
    )

    assert [(label.id, label.asset_id) for label in created] == [("label-of-asset-1", "asset-1")]
    json_response = sent_json_response(api)
    assert set(json_response) == {"MARKER_JOB", "POLYGON_JOB", "SEMANTIC_JOB", "POLYLINE_JOB"}
    assert json_response["MARKER_JOB"]["annotations"] == [
        {
            "children": {},
            "categories": [{"name": "TREE"}],
            "type": "marker",
            "point": {"x": 1.0, "y": 2.0},
        }
    ]
    assert json_response["POLYGON_JOB"]["annotations"][0]["boundingPoly"] == [
        {"normalizedVertices": SQUARE_VERTICES}
    ]
    assert json_response["SEMANTIC_JOB"]["annotations"][0]["categories"] == [{"name": "LAKE"}]
    assert json_response["POLYLINE_JOB"]["annotations"][0]["polyline"] == [
        {"x": 0, "y": 0},
        {"x": 1, "y": 1},
    ]
    data = api.variables_of("appendManyLabels")[0]["data"]
    assert (data["labelType"], data["overwrite"]) == ("DEFAULT", False)
    assert "stepId" not in data
    assert api.root_fields == ["projects", "assets", "appendManyLabels"]


def test_create_default_from_geojson_gathers_the_files_of_a_job(kili, api, tmp_path):
    geojson_asset(api)
    first = geojson_file(tmp_path, "first.geojson", feature("Polygon", SQUARE))
    second = geojson_file(tmp_path, "second.geojson", feature("Polygon", SQUARE))
    third = geojson_file(tmp_path, "third.geojson", feature("LineString", [[0, 0], [1, 1]]))

    kili.labels.create_default_from_geojson(
        project_id="project-1",
        asset_external_id="city.tif",
        geojson_file_paths=[first, second, third],
        job_names=["POLYGON_JOB", "POLYGON_JOB", "POLYLINE_JOB"],
        category_names=["BUILDING", "BUILDING", "ROAD"],
        step_name="Review",
    )

    json_response = sent_json_response(api)
    assert [
        (job, len(answer["annotations"]), answer["annotations"][0]["categories"])
        for job, answer in json_response.items()
    ] == [("POLYGON_JOB", 2, [{"name": "BUILDING"}]), ("POLYLINE_JOB", 1, [{"name": "ROAD"}])]
    assert api.variables_of("appendManyLabels")[0]["data"]["stepId"] == "step-review-a"


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({"job_names": ["POLYGON_JOB"]}, "Both job_names and category_names must be provided"),
        ({"category_names": ["BUILDING"]}, "Both job_names and category_names must be provided"),
        (
            {"job_names": ["POLYGON_JOB", "POLYGON_JOB"], "category_names": ["BUILDING"]},
            "job_names must have the same length as geojson_file_paths",
        ),
        (
            {"job_names": ["POLYGON_JOB"], "category_names": ["BUILDING", "BUILDING"]},
            "category_names must have the same length as geojson_file_paths",
        ),
        ({"step_id": "step-review-a", "step_name": "Review"}, "Provide either step_id, or"),
    ],
)
def test_create_default_from_geojson_checks_its_arguments_before_any_request(
    kili, api, arguments, message
):
    with pytest.raises(ValueError, match=message):
        kili.labels.create_default_from_geojson(
            project_id="project-1",
            asset_external_id="city.tif",
            geojson_file_paths=["never-read.geojson"],
            **arguments,
        )

    assert api.requests == []


@pytest.mark.parametrize(
    ("job_name", "category_name", "message"),
    [
        ("UNKNOWN_JOB", "BUILDING", "Job 'UNKNOWN_JOB' not found in project"),
        ("CLASSIFICATION_JOB", "CAR", "Job 'CLASSIFICATION_JOB' is not an OBJECT_DETECTION job"),
        ("POLYGON_JOB", "ROAD", "Category 'ROAD' not found in job 'POLYGON_JOB'"),
    ],
)
def test_create_default_from_geojson_of_a_job_or_a_category_not_in_the_project(
    kili, api, tmp_path, job_name, category_name, message
):
    geojson_asset(api)
    path = geojson_file(tmp_path, "first.geojson", feature("Polygon", SQUARE))

    with pytest.raises(ValueError, match=message):
        kili.labels.create_default_from_geojson(
            project_id="project-1",
            asset_external_id="city.tif",
            geojson_file_paths=[path],
            job_names=[job_name],
            category_names=[category_name],
        )

    assert api.root_fields == ["projects"]


def test_create_prediction_from_geojson(kili, api, tmp_path):
    geojson_asset(api)
    path = geojson_file(tmp_path, "first.geojson", feature("Polygon", SQUARE))

    created = kili.labels.create_prediction_from_geojson(
        project_id="project-1",
        asset_external_id="city.tif",
        geojson_file_paths=[path],
        model_name="my-model",
    )

    assert [label.id for label in created] == ["label-of-asset-1"]
    data = api.variables_of("appendManyLabels")[0]["data"]
    assert (data["labelType"], data["labelsData"][0]["modelName"]) == ("PREDICTION", "my-model")


@pytest.mark.parametrize("label_type", ["inference", "prediction"])
def test_a_label_of_a_model_from_geojson_needs_the_name_of_the_model(kili, api, label_type):
    with pytest.raises(ValueError, match=f"when uploading `{label_type.upper()}` labels"):
        getattr(kili.labels, f"create_{label_type}_from_geojson")(
            project_id="project-1",
            asset_external_id="city.tif",
            geojson_file_paths=["never-read.geojson"],
            model_name="",
        )

    assert api.requests == []


def test_create_inference_from_geojson(kili, api, tmp_path):
    geojson_asset(api)
    path = geojson_file(tmp_path, "first.geojson", feature("Polygon", SQUARE))

    kili.labels.create_inference_from_geojson(
        project_id="project-1",
        asset_external_id="city.tif",
        geojson_file_paths=[path],
        job_names=["POLYGON_JOB"],
        category_names=["BUILDING"],
        model_name="my-model",
    )

    data = api.variables_of("appendManyLabels")[0]["data"]
    assert (data["labelType"], data["labelsData"][0]["modelName"]) == ("INFERENCE", "my-model")


def test_create_from_geojson_of_an_asset_not_found(kili, api, tmp_path):
    project(api)
    api.answer_pages("assets", [])
    path = geojson_file(tmp_path, "first.geojson", feature("Polygon", SQUARE))

    with pytest.raises(NotFound, match="city.tif"):
        kili.labels.create_default_from_geojson(
            project_id="project-1", asset_external_id="city.tif", geojson_file_paths=[path]
        )


# -------------------------------------------------------------------------------- shapefile


def point_record(x, y):
    return 1, struct.pack("<dd", x, y)


def parts_record(shape_type, *parts):
    """A polyline (3) or a polygon (5) record, of the points of each of its parts."""
    points = [point for part in parts for point in part]
    starts = [sum(len(part) for part in parts[:index]) for index in range(len(parts))]
    return shape_type, (
        struct.pack("<4d", 0, 0, 0, 0)
        + struct.pack("<ii", len(parts), len(points))
        + struct.pack(f"<{len(parts)}i", *starts)
        + b"".join(struct.pack("<dd", *point) for point in points)
    )


def shapefile(tmp_path, name, *records):
    """Write a `.shp` file: its header, then each record after its own header."""
    content = b"\x00" * 100
    for number, (shape_type, shape) in enumerate(records, start=1):
        record = struct.pack("<i", shape_type) + shape
        content += struct.pack(">ii", number, len(record) // 2) + record
    path = tmp_path / name
    path.write_bytes(content)
    return str(path)


# the exterior ring of a shapefile polygon is clockwise, its holes counter-clockwise
OUTLINE = [(0, 0), (0, 10), (10, 10), (10, 0), (0, 0)]
HOLE = [(2, 2), (4, 2), (4, 4), (2, 4), (2, 2)]
OUTLINE_VERTICES = [{"x": 0, "y": 0}, {"x": 0, "y": 10}, {"x": 10, "y": 10}, {"x": 10, "y": 0}]
HOLE_VERTICES = [{"x": 2, "y": 2}, {"x": 4, "y": 2}, {"x": 4, "y": 4}, {"x": 2, "y": 4}]


def test_create_default_from_shapefile_draws_the_shapes_with_the_tool_of_their_job(
    kili, api, tmp_path
):
    geojson_asset(api)
    points = shapefile(
        tmp_path,
        "trees.shp",
        point_record(1.5, 2.5),
        (11, struct.pack("<4d", 9, 9, 9, 9)),  # a point with an elevation, which is not read
        point_record(3.5, 4.5),
    )
    lines = shapefile(
        tmp_path, "roads.shp", parts_record(3, [(0, 0), (1, 1), (2, 0)], [(5, 5), (6, 6)])
    )
    polygons = shapefile(tmp_path, "buildings.shp", parts_record(5, OUTLINE, HOLE))

    created = kili.labels.create_default_from_shapefile(
        project_id="project-1",
        asset_external_id="city.tif",
        shapefile_paths=[points, lines, polygons, polygons, polygons],
        job_names=["MARKER_JOB", "POLYLINE_JOB", "POLYGON_JOB", "SEMANTIC_JOB", "RECTANGLE_JOB"],
        category_names=["TREE", "ROAD", "BUILDING", "LAKE", "FIELD"],
        step_id="step-review-a",
    )

    assert [(label.id, label.asset_id) for label in created] == [("label-of-asset-1", "asset-1")]
    json_response = sent_json_response(api)
    markers = json_response["MARKER_JOB"]["annotations"]
    assert [marker["point"] for marker in markers] == [{"x": 1.5, "y": 2.5}, {"x": 3.5, "y": 4.5}]
    assert markers[0] == {
        "point": {"x": 1.5, "y": 2.5},
        "categories": [{"name": "TREE"}],
        "type": "marker",
        "mid": markers[0]["mid"],
        "labelVersion": "default",
        "children": {},
    }
    assert markers[0]["mid"] != markers[1]["mid"]
    assert [line["polyline"] for line in json_response["POLYLINE_JOB"]["annotations"]] == [
        [{"x": 0, "y": 0}, {"x": 1, "y": 1}, {"x": 2, "y": 0}],
        [{"x": 5, "y": 5}, {"x": 6, "y": 6}],
    ]
    (polygon,) = json_response["POLYGON_JOB"]["annotations"]
    assert polygon == {
        "boundingPoly": [{"normalizedVertices": OUTLINE_VERTICES}],
        "categories": [{"name": "BUILDING"}],
        "type": "polygon",
        "mid": polygon["mid"],
        "labelVersion": "default",
    }
    (semantic,) = json_response["SEMANTIC_JOB"]["annotations"]
    assert semantic["boundingPoly"] == [
        {"normalizedVertices": OUTLINE_VERTICES},
        {"normalizedVertices": HOLE_VERTICES},
    ]
    (rectangle,) = json_response["RECTANGLE_JOB"]["annotations"]
    assert (rectangle["type"], rectangle["boundingPoly"]) == (
        "rectangle",
        [{"normalizedVertices": OUTLINE_VERTICES}],
    )
    data = api.variables_of("appendManyLabels")[0]["data"]
    assert (data["labelType"], data["stepId"]) == ("DEFAULT", "step-review-a")


def test_the_polygons_of_a_record_are_one_object_and_a_rectangle_has_four_corners(
    kili, api, tmp_path
):
    geojson_asset(api)
    triangle = [(20, 20), (20, 30), (30, 20), (20, 20)]
    path = shapefile(tmp_path, "fields.shp", parts_record(5, OUTLINE, triangle))

    kili.labels.create_default_from_shapefile(
        project_id="project-1",
        asset_external_id="city.tif",
        shapefile_paths=[path],
        job_names=["RECTANGLE_JOB"],
        category_names=["FIELD"],
    )

    first, second = sent_json_response(api)["RECTANGLE_JOB"]["annotations"]
    assert first["mid"] == second["mid"]
    # a shape that is not a rectangle is replaced by the rectangle around it
    assert second["boundingPoly"] == [
        {
            "normalizedVertices": [
                {"x": 20, "y": 20},
                {"x": 20, "y": 30},
                {"x": 30, "y": 30},
                {"x": 30, "y": 20},
            ]
        }
    ]


def test_the_shapes_are_moved_to_the_coordinates_of_kili(kili, api, tmp_path):
    geojson_asset(api)
    # one degree of longitude on the equator, in Web Mercator metres
    path = shapefile(tmp_path, "trees.shp", point_record(111319.49079327357, 0))

    kili.labels.create_default_from_shapefile(
        project_id="project-1",
        asset_external_id="city.tif",
        shapefile_paths=[path, path],
        job_names=["MARKER_JOB", "MARKER_JOB"],
        category_names=["TREE", "TREE"],
        from_epsgs=[3857, 4326],
    )

    moved, kept = sent_json_response(api)["MARKER_JOB"]["annotations"]
    assert moved["point"] == {"x": pytest.approx(1.0), "y": pytest.approx(0.0)}
    assert kept["point"] == {"x": 111319.49079327357, "y": 0}


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({"job_names": ["MARKER_JOB", "MARKER_JOB"]}, "must have the same length"),
        ({"category_names": []}, "must have the same length"),
        ({"from_epsgs": [4326, 4326]}, "from_epsgs must have the same length as shapefile_paths"),
        ({"step_id": "step-review-a", "group_name": "Images"}, "group_name goes with step_name"),
    ],
)
def test_create_default_from_shapefile_checks_its_arguments_before_any_request(
    kili, api, arguments, message
):
    with pytest.raises(ValueError, match=message):
        kili.labels.create_default_from_shapefile(
            **{
                "project_id": "project-1",
                "asset_external_id": "city.tif",
                "shapefile_paths": ["never-read.shp"],
                "job_names": ["MARKER_JOB"],
                "category_names": ["TREE"],
                **arguments,
            }
        )

    assert api.requests == []


@pytest.mark.parametrize(
    ("job_name", "message"),
    [
        ("UNKNOWN_JOB", "Job 'UNKNOWN_JOB' not found in project"),
        ("CLASSIFICATION_JOB", "Job 'CLASSIFICATION_JOB' cannot hold the shapes of a shapefile"),
    ],
)
def test_create_default_from_shapefile_of_a_job_that_cannot_hold_shapes(
    kili, api, tmp_path, job_name, message
):
    geojson_asset(api)
    path = shapefile(tmp_path, "trees.shp", point_record(1, 2))

    with pytest.raises(ValueError, match=message):
        kili.labels.create_default_from_shapefile(
            project_id="project-1",
            asset_external_id="city.tif",
            shapefile_paths=[path],
            job_names=[job_name],
            category_names=["TREE"],
        )

    assert api.root_fields == ["projects"]


def test_create_prediction_from_shapefile(kili, api, tmp_path):
    geojson_asset(api)
    path = shapefile(tmp_path, "trees.shp", point_record(1, 2))

    created = kili.labels.create_prediction_from_shapefile(
        project_id="project-1",
        asset_external_id="city.tif",
        shapefile_paths=[path],
        job_names=["MARKER_JOB"],
        category_names=["TREE"],
        model_name="my-model",
    )

    assert [label.id for label in created] == ["label-of-asset-1"]
    data = api.variables_of("appendManyLabels")[0]["data"]
    assert (data["labelType"], data["labelsData"][0]["modelName"]) == ("PREDICTION", "my-model")


@pytest.mark.parametrize("label_type", ["inference", "prediction"])
def test_a_label_of_a_model_from_a_shapefile_needs_the_name_of_the_model(kili, api, label_type):
    with pytest.raises(ValueError, match=f"when uploading `{label_type.upper()}` labels"):
        getattr(kili.labels, f"create_{label_type}_from_shapefile")(
            project_id="project-1",
            asset_external_id="city.tif",
            shapefile_paths=["never-read.shp"],
            job_names=["MARKER_JOB"],
            category_names=["TREE"],
            model_name="",
        )

    assert api.requests == []


def test_create_inference_from_shapefile(kili, api, tmp_path):
    geojson_asset(api)
    path = shapefile(tmp_path, "trees.shp", point_record(1, 2))

    kili.labels.create_inference_from_shapefile(
        project_id="project-1",
        asset_external_id="city.tif",
        shapefile_paths=[path],
        job_names=["MARKER_JOB"],
        category_names=["TREE"],
        model_name="my-model",
    )

    data = api.variables_of("appendManyLabels")[0]["data"]
    assert (data["labelType"], data["labelsData"][0]["modelName"]) == ("INFERENCE", "my-model")


def test_a_shapefile_needs_the_gis_extra(kili, api, mocker):
    mocker.patch("kili.domain_api.common.label_shapefile.find_spec", return_value=None)

    with pytest.raises(ImportError, match=r"pip install kili\[gis\]"):
        kili.labels.create_default_from_shapefile(
            project_id="project-1",
            asset_external_id="city.tif",
            shapefile_paths=["never-read.shp"],
            job_names=["MARKER_JOB"],
            category_names=["TREE"],
        )

    assert api.requests == []


# ---------------------------------------------------------------------------- the namespace


def test_a_progress_bar_follows_the_choice_of_the_call_then_of_the_client(kili, api, mocker):
    bar = mocker.patch("kili.domain_api.common.label_append.tqdm")
    created_labels(api)

    kili.labels.create_default(project_id="project-1", asset_id="asset-1", json_response=CAR)
    kili.labels.create_default(
        project_id="project-1", asset_id="asset-1", json_response=CAR, disable_tqdm=False
    )

    assert [call.kwargs["disable"] for call in bar.call_args_list] == [True, False]
    assert bar.call_args.kwargs["desc"] == "Adding labels"


def test_a_call_is_named_in_the_headers_of_its_requests(kili, api):
    api.answer("countLabels", 0)

    kili.labels.count("project-1")

    assert LogContext()["kili-client-method-name"] == "labels.count"


def test_calling_the_namespace_lists_its_methods(kili):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        with pytest.raises(TypeError, match=r"kili\.labels\.parse\(\)"):
            kili.labels("project-1")
