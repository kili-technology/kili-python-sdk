"""The assets namespace."""

import io
import json
import threading
from pathlib import Path
from typing import Optional

import pytest
import requests
from typeguard import TypeCheckError

from kili.adapters.http_client import HttpClient
from kili.domain_api.assets import (
    AssetFileDownloadError,
    AssetMedia,
    DownloadNotAllowedError,
)
from kili.domain_api.enums import IssueStatus, IssueType, LabelType, Status, StepStatus
from kili.domain_api.fields import (
    AssetFields,
    AssetWorkflowStepFields,
    IssueFields,
    LabelFields,
)
from kili.domain_api.graphql.partial import FieldNotSelectedError
from kili.domain_api.models import Asset, AssetActionOutput
from kili.domain_api.views import AssetView, LabelView
from kili.exceptions import (
    GraphQLError,
    IncompatibleArgumentsError,
    MissingArgumentError,
    MutationOutcomeUnknownError,
    NotFound,
)
from kili.utils.logcontext import LogContext

STEPS = [
    {"id": "step-labeling", "name": "Labeling"},
    {"id": "step-review-a", "name": "Review"},
    {"id": "step-review-b", "name": "Review"},
]

ACTIONS = [
    ("delete", "deleteAssets"),
    ("invalidate", "sendAssetsBackToQueue"),
    ("move_to_next_step", "addAssetsToReview"),
]


def asset_rows(count):
    return [{"id": f"asset-{index}", "externalId": f"image-{index}"} for index in range(count)]


def project(api, input_type="IMAGE", data_connections=None, **properties):
    """Answer the queries that read the project."""
    api.answer(
        "projects",
        [
            {
                "id": "project-1",
                "inputType": input_type,
                "jsonInterface": '{"jobs": {"JOB_0": {}}}',
                "dataConnections": data_connections,
                **properties,
            }
        ],
    )


def stored_assets(api, assets):
    """Answer the queries on assets from the ones stored: `{id: (external id, metadata)}`."""

    def answer(variables):
        where = variables["where"]
        rows = [
            {"id": asset_id, "externalId": external_id, "jsonMetadata": json.dumps(metadata)}
            for asset_id, (external_id, metadata) in assets.items()
            if asset_id in where.get("idIn", [asset_id])
            and external_id in where.get("externalIdStrictlyIn", [external_id])
        ]
        return rows[variables["skip"] : variables["skip"] + variables["first"]]

    api.answer("assets", answer)


def updated_assets(api):
    """Answer the updates of assets as the API does: the assets, with their id."""
    api.answer(
        "updatePropertiesInAssets",
        lambda variables: [{"id": where["id"]} for where in variables["where"]],
    )


def acted_on(variables):
    """What the API answers an action on assets when it applies it to all of them."""
    return {
        "succeeded": [
            {"assetId": asset_id, "externalId": f"external-{asset_id}"}
            for asset_id in variables["where"]["idIn"]
        ],
        "declined": [],
        "failed": [],
    }


class Storage:
    """Stands in for the storage the files are downloaded from: `{url: (content type, body)}`."""

    def __init__(self, mocker, files, head_status=200):
        self.files = files
        self.head_status = head_status
        self.requests = []
        self.http_client = mocker.Mock(spec=HttpClient)
        self.http_client.get.side_effect = lambda url, **_: self._answer("GET", url)
        self.http_client.head.side_effect = lambda url, **_: self._answer("HEAD", url)

    def _answer(self, method, url):
        self.requests.append((method, url))
        answer = self.files[url]
        if isinstance(answer, BaseException):
            raise answer
        content_type, body = answer
        response = requests.Response()
        response.url = url
        response.status_code = 200 if method == "GET" else self.head_status
        response.headers["content-type"] = content_type
        response.raw = io.BytesIO(body if method == "GET" else b"")
        return response

    def urls(self, method):
        return [url for sent, url in self.requests if sent == method]


def refused(url):
    """The answer of a storage that refuses a link."""
    response = requests.Response()
    response.status_code = 403
    response.url = url
    return requests.HTTPError(f"403 Client Error: Forbidden for url: {url}", response=response)


def test_list_returns_the_assets_with_the_default_fields(kili, api):
    project(api)
    api.answer("countAssets", 1)
    api.answer_pages(
        "assets",
        [
            {
                "content": "https://storage.test/image-1.jpg",
                "createdAt": "2026-12-01T10:00:00.000Z",
                "externalId": "image-1",
                "id": "asset-1",
                "isHoneypot": False,
                "jsonMetadata": '{"country": "FR"}',
                "labels": [
                    {
                        "author": {"id": "user-1", "email": "ann@kili.test"},
                        "createdAt": "2026-12-02T10:00:00.000Z",
                        "id": "label-1",
                        "jsonResponse": '{"JOB_0": {"categories": [{"name": "A"}]}}',
                        "jsonResponseUrl": None,
                    }
                ],
                "skipped": False,
                "currentStep": {"name": "Labeling", "status": "TO_DO", "stepGroupName": "Team 1"},
            }
        ],
    )

    assets = kili.assets.list("project-1")

    assert len(assets) == 1
    asset = assets[0]
    assert isinstance(asset, Asset)
    assert (asset.id, asset.external_id, asset.skipped) == ("asset-1", "image-1", False)
    assert asset.created_at.year == 2026
    assert asset.json_metadata == {"country": "FR"}
    assert asset.current_step.status == StepStatus.TO_DO
    assert asset.current_step.step_group_name == "Team 1"
    assert asset.labels[0].author.email == "ann@kili.test"
    assert asset.labels[0].json_response == {"JOB_0": {"categories": [{"name": "A"}]}}
    with pytest.raises(FieldNotSelectedError, match="AssetFields.status"):
        _ = asset.status
    assert api.documents_of("assets") == [
        "query assets($where_0: AssetWhere!, $first_0: PageSize!, $skip_0: Int!) {\n"
        "  assets(where: $where_0, first: $first_0, skip: $skip_0) {\n"
        "    content\n"
        "    createdAt\n"
        "    externalId\n"
        "    id\n"
        "    isHoneypot\n"
        "    jsonMetadata\n"
        "    labels {\n"
        "      author {\n"
        "        id\n"
        "        email\n"
        "      }\n"
        "      createdAt\n"
        "      id\n"
        "      jsonResponse\n"
        "      jsonResponseUrl\n"
        "    }\n"
        "    skipped\n"
        "    currentStep {\n"
        "      name\n"
        "      status\n"
        "      stepGroupName\n"
        "    }\n"
        "  }\n"
        "}"
    ]
    assert api.variables_of("assets") == [
        {"where": {"project": {"id": "project-1"}}, "first": 1, "skip": 0}
    ]
    assert api.variables_of("countAssets") == [{"where": {"project": {"id": "project-1"}}}]


def test_list_asks_for_the_same_document_each_time(kili, api):
    """Reading the labels adds a field to the request, not to the default fields."""
    project(api)
    api.answer("countAssets", 1)
    api.answer_pages("assets", [{"id": "asset-1", "labels": []}])

    kili.assets.list("project-1")
    kili.assets.list("project-1")

    first, second = api.documents_of("assets")
    assert first == second


def test_list_fetches_the_fields_asked_for(kili, api):
    api.answer("countAssets", 1)
    api.answer_pages(
        "assets",
        [{"id": "asset-1", "status": "LABELED", "currentStep": {"name": "Review"}}],
    )

    assets = kili.assets.list(
        "project-1",
        fields=[
            AssetFields.id,
            AssetFields.status,
            AssetFields.current_step().fields(AssetWorkflowStepFields.name),
        ],
    )

    assert (assets[0].status, assets[0].current_step.name) == (Status.LABELED, "Review")
    document = api.documents_of("assets")[0]
    assert "    id\n    status\n    currentStep {\n      name\n    }\n" in document
    # no label is read: the project is not either
    assert api.root_fields == ["countAssets", "assets"]


def test_list_with_a_view_fetches_its_fields_and_returns_it(kili, api):
    class LatestLabel(LabelView):
        id: str
        json_response: dict

    class LabeledAsset(AssetView):
        external_id: Optional[str]
        labels: list[LatestLabel]

    project(api)
    api.answer("countAssets", 1)
    api.answer_pages(
        "assets",
        [
            {
                "externalId": "image-1",
                "labels": [
                    {"id": "label-1", "jsonResponse": '{"JOB_0": {}}', "jsonResponseUrl": None}
                ],
            }
        ],
    )

    assets = kili.assets.list("project-1", view=LabeledAsset)

    assert isinstance(assets[0], LabeledAsset)
    assert assets[0].labels[0].json_response == {"JOB_0": {}}
    document = api.documents_of("assets")[0]
    assert "    externalId\n    labels {\n      id\n      jsonResponse\n" in document


def test_list_refuses_fields_with_a_view(kili):
    class OneAsset(AssetView):
        id: str

    with pytest.raises(ValueError, match="`fields` and `view` both given"):
        kili.assets.list("project-1", fields=[AssetFields.id], view=OneAsset)


def test_list_refuses_the_fields_of_another_object(kili):
    with pytest.raises(TypeCheckError):
        kili.assets.list("project-1", fields=[IssueFields.id])


def test_list_refuses_a_field_given_by_its_name(kili):
    with pytest.raises(TypeCheckError):
        kili.assets.list("project-1", fields=["id"])


def test_list_pages_through_the_assets(kili, api):
    api.answer("countAssets", 250)
    api.answer_pages("assets", asset_rows(250))

    assets = kili.assets.list("project-1", fields=[AssetFields.id])

    assert [asset.id for asset in assets] == [f"asset-{index}" for index in range(250)]
    assert [(page["first"], page["skip"]) for page in api.variables_of("assets")] == [
        (100, 0),
        (100, 100),
        (50, 200),
    ]


def test_list_returns_a_part_of_the_assets(kili, api):
    api.answer("countAssets", 250)
    api.answer_pages("assets", asset_rows(250))

    assets = kili.assets.list("project-1", fields=[AssetFields.id], first=120, skip=30)

    assert [assets[0].id, assets[-1].id, len(assets)] == ["asset-30", "asset-149", 120]
    assert [(page["first"], page["skip"]) for page in api.variables_of("assets")] == [
        (100, 30),
        (20, 130),
    ]


@pytest.mark.parametrize(("input_type", "page_size"), [("IMAGE", 50), ("VIDEO", 10)])
def test_pages_are_smaller_when_the_labels_are_read(kili, api, input_type, page_size):
    project(api, input_type=input_type)
    api.answer("countAssets", 60)
    api.answer_pages("assets", [{"id": f"asset-{index}", "labels": []} for index in range(60)])

    assets = kili.assets.list(
        "project-1",
        fields=[AssetFields.id, AssetFields.labels().fields(LabelFields.json_response)],
    )

    assert len(assets) == 60
    assert api.variables_of("assets")[0]["first"] == page_size


def test_the_json_response_of_the_labels_is_downloaded(kili, api, mocker):
    url = "https://storage.test/projects/project-1/assets/asset-1/labels/label-1.json?sig=1"
    storage = Storage(mocker, {url: ("application/json", b'{"JOB_0": {"text": "stored"}}')})
    kili.http_client = storage.http_client
    project(api)
    api.answer("countAssets", 1)
    api.answer_pages(
        "assets",
        [{"latestLabel": {"id": "label-1", "jsonResponse": "{}", "jsonResponseUrl": url}}],
    )

    assets = kili.assets.list(
        "project-1",
        fields=[AssetFields.latest_label().fields(LabelFields.id, LabelFields.json_response)],
    )

    assert assets[0].latest_label.json_response == {"JOB_0": {"text": "stored"}}
    assert storage.urls("GET") == [url]


def test_the_ocr_metadata_is_downloaded_from_its_url(kili, api, mocker):
    url = "https://storage.test/projects/project-1/assets/asset-1/ocr?sig=1"
    ocr = {"fullTextAnnotation": {"pages": []}, "textAnnotations": [{"description": "hello"}]}
    storage = Storage(mocker, {url: ("application/json", json.dumps(ocr).encode())})
    kili.http_client = storage.http_client
    api.answer("countAssets", 3)
    api.answer_pages(
        "assets",
        [
            {"id": "asset-1", "ocrMetadata": url},
            {"id": "asset-2", "ocrMetadata": None},
            {"id": "asset-3", "ocrMetadata": '{"textAnnotations": []}'},
        ],
    )

    assets = kili.assets.list("project-1", fields=[AssetFields.id, AssetFields.ocr_metadata])

    assert [asset.ocr_metadata for asset in assets] == [ocr, None, {"textAnnotations": []}]
    assert storage.requests == [("GET", url)]


def test_the_ocr_metadata_is_not_downloaded_when_it_is_not_selected(kili, api, mocker):
    kili.http_client = mocker.Mock(spec=HttpClient)
    api.answer("countAssets", 1)
    api.answer_pages("assets", asset_rows(1))

    kili.assets.list("project-1", fields=[AssetFields.id])

    kili.http_client.get.assert_not_called()


def test_an_ocr_download_is_tried_again_on_an_error_that_may_not_last(kili, api, mocker):
    mocker.patch("tenacity.nap.time.sleep")
    url = "https://storage.test/ocr?sig=1"
    answer = requests.Response()
    answer.status_code = 200
    answer.raw = io.BytesIO(b'{"textAnnotations": []}')
    kili.http_client = mocker.Mock(spec=HttpClient)
    kili.http_client.get.side_effect = [requests.ConnectionError("reset"), answer]
    api.answer_pages("assets", [{"id": "asset-1", "ocrMetadata": url}])

    assets = list(kili.assets.list_as_generator("project-1", fields=[AssetFields.ocr_metadata]))

    assert assets[0].ocr_metadata == {"textAnnotations": []}
    assert kili.http_client.get.call_count == 2


def test_an_ocr_download_that_fails_names_its_asset_and_hides_the_signature(kili, api, mocker):
    url = "https://storage.test/ocr?sig=1"
    storage = Storage(mocker, {url: refused(url)})
    kili.http_client = storage.http_client
    api.answer("countAssets", 1)
    api.answer_pages("assets", [{"id": "asset-1", "ocrMetadata": url}])

    with pytest.raises(AssetFileDownloadError) as raised:
        kili.assets.list("project-1", fields=[AssetFields.id, AssetFields.ocr_metadata])

    error = raised.value
    assert (error.asset_id, error.file, error.attempts) == ("asset-1", "OCR metadata", 1)
    assert isinstance(error, requests.RequestException)
    assert "https://storage.test/ocr" in str(error)
    assert "sig=1" not in str(error)


def test_the_filter_becomes_the_where_of_the_request(kili, api):
    api.answer("countAssets", 2)

    count = kili.assets.count(
        "project-1",
        filter={
            "asset_id_in": ["asset-1"],
            "asset_id_not_in": ["asset-2"],
            "assignee_in": ["user-1"],
            "assignee_not_in": ["user-2"],
            "consensus_mark_gte": 0.1,
            "consensus_mark_lte": 0.9,
            "created_at_gte": "2026-01-01",
            "created_at_lte": "2026-12-31",
            "external_id_in": ["image"],
            "external_id_strictly_in": ["image-1"],
            "honeypot_mark_gte": 0.2,
            "honeypot_mark_lte": 0.8,
            "inference_mark_gte": 0.3,
            "inference_mark_lte": 0.7,
            "issue_status": IssueStatus.OPEN,
            "issue_type": IssueType.QUESTION,
            "label_author_in": ["Ann"],
            "label_category_search": "JOB_0.A.count > 0",
            "label_consensus_mark_gte": 0.4,
            "label_consensus_mark_lte": 0.6,
            "label_created_at": "2026-06-01",
            "label_created_at_gte": "2026-05-01",
            "label_created_at_lte": "2026-07-01",
            "label_honeypot_mark_gte": 0.45,
            "label_honeypot_mark_lte": 0.55,
            "label_labeler_in": ["user-3"],
            "label_labeler_not_in": ["user-4"],
            "label_reviewer_in": ["user-5"],
            "label_reviewer_not_in": ["user-6"],
            "label_type_in": [LabelType.DEFAULT, LabelType.REVIEW],
            "metadata_where": {"country": "FR"},
            "step_id_in": ["step-1"],
            "step_id_not_in": ["step-2"],
            "step_id_and_status_in": [("step-1", StepStatus.TO_DO)],
            "step_id_and_status_not_in": [("step-2", StepStatus.DONE)],
            "step_status_in": [StepStatus.TO_DO, StepStatus.IN_PROGRESS],
            "step_status_not_in": [StepStatus.SKIPPED],
            "updated_at_gte": "2026-02-01",
            "updated_at_lte": "2026-11-30",
        },
    )

    assert count == 2
    assert api.variables_of("countAssets") == [
        {
            "where": {
                "project": {"id": "project-1"},
                "idIn": ["asset-1"],
                "idNotIn": ["asset-2"],
                "assigneeIn": ["user-1"],
                "assigneeNotIn": ["user-2"],
                "consensusMarkGte": 0.1,
                "consensusMarkLte": 0.9,
                "createdAtGte": "2026-01-01",
                "createdAtLte": "2026-12-31",
                "externalIdIn": ["image"],
                "externalIdStrictlyIn": ["image-1"],
                "honeypotMarkGte": 0.2,
                "honeypotMarkLte": 0.8,
                "inferenceMarkGte": 0.3,
                "inferenceMarkLte": 0.7,
                "issue": {"status": "OPEN", "type": "QUESTION"},
                "label": {
                    "authorIn": ["Ann"],
                    "search": "JOB_0.A.count > 0",
                    "consensusMarkGte": 0.4,
                    "consensusMarkLte": 0.6,
                    "createdAt": "2026-06-01",
                    "createdAtGte": "2026-05-01",
                    "createdAtLte": "2026-07-01",
                    "honeypotMarkGte": 0.45,
                    "honeypotMarkLte": 0.55,
                    "labelerIn": ["user-3"],
                    "labelerNotIn": ["user-4"],
                    "reviewerIn": ["user-5"],
                    "reviewerNotIn": ["user-6"],
                    "typeIn": ["DEFAULT", "REVIEW"],
                },
                "metadata": {"country": "FR"},
                "stepIdIn": ["step-1"],
                "stepIdNotIn": ["step-2"],
                "stepIdAndStatusIn": [{"stepId": "step-1", "status": "TO_DO"}],
                "stepIdAndStatusNotIn": [{"stepId": "step-2", "status": "DONE"}],
                "stepStatusIn": ["TO_DO", "IN_PROGRESS"],
                "stepStatusNotIn": ["SKIPPED"],
                "updatedAtGte": "2026-02-01",
                "updatedAtLte": "2026-11-30",
            }
        }
    ]
    # the filter names no step: the project is not read
    assert api.root_fields == ["countAssets"]


def test_a_filter_not_given_is_not_sent_and_an_empty_list_is(kili, api):
    api.answer("countAssets", 0)

    kili.assets.count(
        "project-1",
        filter={"asset_id_in": [], "external_id_strictly_in": None, "label_type_in": None},
    )

    assert api.variables_of("countAssets") == [
        {"where": {"project": {"id": "project-1"}, "idIn": []}}
    ]


def test_step_names_are_looked_up_in_the_project(kili, api):
    api.answer("projects", [{"id": "project-1", "workflowVersion": "V2", "steps": STEPS}])
    api.answer("countAssets", 3)

    count = kili.assets.count(
        "project-1",
        filter={
            "step_name_in": ["Review"],
            "step_name_not_in": ["Labeling"],
            "step_name_and_status_in": [("Review", StepStatus.TO_DO)],
            "step_name_and_status_not_in": [("Labeling", StepStatus.DONE)],
        },
    )

    assert count == 3
    assert api.variables_of("projects") == [{"where": {"id": "project-1"}}]
    where = api.variables_of("countAssets")[0]["where"]
    assert where["stepIdIn"] == ["step-review-a", "step-review-b"]
    assert where["stepIdNotIn"] == ["step-labeling"]
    assert where["stepIdAndStatusIn"] == [
        {"stepId": "step-review-a", "status": "TO_DO"},
        {"stepId": "step-review-b", "status": "TO_DO"},
    ]
    assert where["stepIdAndStatusNotIn"] == [{"stepId": "step-labeling", "status": "DONE"}]


@pytest.mark.parametrize(
    "options",
    [
        {"step_name_in": ["QA", "Review"]},
        {"step_name_not_in": ["QA"]},
        {"step_name_and_status_in": [("QA", StepStatus.TO_DO)]},
        {"step_name_and_status_not_in": [("QA", StepStatus.TO_DO)]},
    ],
)
def test_a_step_name_of_no_step_is_refused(kili, api, options):
    api.answer("projects", [{"id": "project-1", "workflowVersion": "V2", "steps": STEPS}])

    with pytest.raises(ValueError, match=r"match no current step of the project: \['QA'\]"):
        kili.assets.count("project-1", filter=options)


def test_step_names_of_a_project_not_found(kili, api):
    api.answer("projects", [])

    with pytest.raises(NotFound, match="project-1"):
        kili.assets.count("project-1", filter={"step_name_in": ["Review"]})


def test_step_groups_filter_the_assets_of_a_multi_group_workflow(kili, api):
    api.answer("projects", [{"id": "project-1", "workflowVersion": "V3", "steps": STEPS}])
    api.answer("countAssets", 1)

    kili.assets.count(
        "project-1", filter={"group_name_in": ["Team 1"], "group_name_not_in": ["Team 2"]}
    )

    where = api.variables_of("countAssets")[0]["where"]
    assert (where["groupNameIn"], where["groupNameNotIn"]) == (["Team 1"], ["Team 2"])


@pytest.mark.parametrize("options", [{"group_name_in": ["Team 1"]}, {"group_name_not_in": ["A"]}])
def test_step_groups_are_refused_for_another_workflow(kili, api, options):
    api.answer("projects", [{"id": "project-1", "workflowVersion": "V2", "steps": STEPS}])

    with pytest.raises(ValueError, match="only applicable to the multi-group workflow"):
        kili.assets.count("project-1", filter=options)


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"step_id_in": ["s"], "step_name_in": ["Review"]}, "step_id_in and step_name_in both"),
        (
            {"step_id_not_in": ["s"], "step_name_not_in": ["Review"]},
            "step_id_not_in and step_name_not_in both",
        ),
        (
            {
                "step_id_and_status_in": [("s", StepStatus.TO_DO)],
                "step_name_and_status_in": [("Review", StepStatus.TO_DO)],
            },
            "step_id_and_status_in and step_name_and_status_in both",
        ),
        (
            {"status_in": [Status.TODO], "step_status_in": [StepStatus.TO_DO]},
            "Filters step_status_in and status_in both given",
        ),
        (
            {"status_in": [Status.TODO], "step_id_in": ["s"]},
            "Filters by step id and status_in both given",
        ),
        (
            {"status_in": [Status.TODO], "step_name_in": ["Review"]},
            "Filters step_name_in and status_in both given",
        ),
        ({"label_category_search": "nonsense"}, "Invalid category search query"),
    ],
)
def test_filters_that_do_not_go_together_are_refused(kili, api, options, message):
    with pytest.raises(ValueError, match=message):
        kili.assets.count("project-1", filter=options)

    assert api.requests == []


@pytest.mark.parametrize(
    ("options", "category", "message", "where"),
    [
        (
            {"status_in": [Status.TODO, Status.ONGOING]},
            UserWarning,
            "Filter status_in given : use filters step_status_in and step_name_in instead",
            {"statusIn": ["TODO", "ONGOING"]},
        ),
        (
            {"skipped": True},
            UserWarning,
            "Filter skipped given : only use filter step_status_in with the SKIPPED step status",
            {"skipped": True},
        ),
        (
            {"step_status_in": [StepStatus.DOING]},
            DeprecationWarning,
            "Step status 'DOING' is deprecated, use 'IN_PROGRESS' instead",
            {"stepStatusIn": ["DOING"]},
        ),
        (
            {"step_id_and_status_not_in": [("step-1", StepStatus.REDO)]},
            DeprecationWarning,
            "Step status 'REDO' is deprecated, use 'REWORK' instead",
            {"stepIdAndStatusNotIn": [{"stepId": "step-1", "status": "REDO"}]},
        ),
        (
            {"external_id_in": [str(index) for index in range(11)]},
            UserWarning,
            "Requesting more than 10 partial external IDs in a single query is deprecated",
            {"externalIdIn": [str(index) for index in range(11)]},
        ),
    ],
)
def test_a_filter_to_replace_is_sent_with_a_warning(kili, api, options, category, message, where):
    api.answer("countAssets", 1)

    with pytest.warns(category, match=message) as caught:
        kili.assets.count("project-1", filter=options)

    # the warning points to the line of the call
    assert [warning.filename for warning in caught] == [__file__]
    assert api.variables_of("countAssets") == [{"where": {"project": {"id": "project-1"}, **where}}]


def test_an_unknown_filter_is_refused(kili):
    with pytest.raises(TypeCheckError):
        kili.assets.count("project-1", filter={"statuss_in": [Status.TODO]})


def test_a_filter_takes_the_enums_not_their_names(kili):
    with pytest.raises(TypeCheckError):
        kili.assets.count("project-1", filter={"step_status_in": ["TO_DO"]})


def test_the_generator_requests_nothing_before_it_is_read_and_does_not_count(kili, api):
    api.answer_pages("assets", asset_rows(150))

    assets = kili.assets.list_as_generator("project-1", fields=[AssetFields.id])

    assert api.requests == []
    assert next(assets).id == "asset-0"
    assert api.root_fields == ["assets"]
    assert len(list(assets)) == 149
    assert api.root_fields == ["assets", "assets"]


def test_the_generator_reads_the_project_with_its_first_asset(kili, api):
    project(api)
    api.answer_pages("assets", [{"id": "asset-1", "labels": []}])

    assets = kili.assets.list_as_generator("project-1")

    assert api.requests == []
    assert [asset.id for asset in assets] == ["asset-1"]
    assert api.root_fields == ["projects", "assets"]


def test_the_generator_returns_a_view(kili, api):
    class OneAsset(AssetView):
        id: str

    api.answer_pages("assets", asset_rows(2))

    assets = list(
        kili.assets.list_as_generator(
            "project-1", view=OneAsset, first=1, skip=1, filter={"asset_id_not_in": ["asset-9"]}
        )
    )

    assert [(type(asset), asset.id) for asset in assets] == [(OneAsset, "asset-1")]
    assert api.variables_of("assets") == [
        {
            "where": {"project": {"id": "project-1"}, "idNotIn": ["asset-9"]},
            "first": 1,
            "skip": 1,
        }
    ]


def test_a_selection_the_objects_cannot_be_read_from_is_refused(kili, api):
    class NoField(AssetView):
        pass

    with pytest.raises(ValueError, match="`labels` is selected without any of its fields"):
        kili.assets.list("project-1", fields=[AssetFields.id, AssetFields.labels()])
    with pytest.raises(ValueError, match="`authorId` is given the alias `who`"):
        kili.assets.list(
            "project-1", fields=[AssetFields.labels().fields(LabelFields.author_id.alias("who"))]
        )
    with pytest.raises(ValueError, match="The view `NoField` has no field"):
        kili.assets.list("project-1", view=NoField)
    assert api.requests == []


def test_the_generator_refuses_fields_with_a_view_when_called(kili):
    class OneAsset(AssetView):
        id: str

    with pytest.raises(ValueError, match="`fields` and `view` both given"):
        kili.assets.list_as_generator("project-1", fields=[AssetFields.id], view=OneAsset)


def test_download_media_writes_the_file_of_each_asset(kili, api, mocker, tmp_path):
    files = {
        "https://storage.test/1?sig=1": ("image/jpeg", b"jpeg bytes"),
        "https://storage.test/2?sig=1": ("image/png", b"png bytes"),
    }
    storage = Storage(mocker, files)
    kili.http_client = storage.http_client
    project(api, input_type="IMAGE", data_connections=[])
    api.answer("countAssets", 2)
    api.answer_pages(
        "assets",
        [
            {"id": "asset-1", "externalId": "image-1", "content": "https://storage.test/1?sig=1"},
            {
                "id": "asset-2",
                "externalId": "set/image 2",
                "content": "https://storage.test/2?sig=1",
            },
        ],
    )

    media = kili.assets.download_media(
        "project-1", local_media_dir=str(tmp_path), filter={"external_id_in": ["image"]}
    )

    folder = tmp_path.resolve()
    assert media == [
        AssetMedia("asset-1", "image-1", folder / "image-1.jpg", None, ()),
        AssetMedia("asset-2", "set/image 2", folder / "set" / "image 2.png", None, ()),
    ]
    assert media[0].content_path.read_bytes() == b"jpeg bytes"
    assert media[1].content_path.read_bytes() == b"png bytes"
    assert sorted(path.name for path in folder.rglob("*") if path.is_file()) == [
        "image 2.png",
        "image-1.jpg",
    ]
    assert api.variables_of("projects") == [{"where": {"id": "project-1"}}]
    assert api.variables_of("assets") == [
        {
            "where": {"project": {"id": "project-1"}, "externalIdIn": ["image"]},
            "first": 2,
            "skip": 0,
        }
    ]
    assert "    id\n    externalId\n    content\n  }" in api.documents_of("assets")[0]


def test_download_media_does_not_download_a_file_again(kili, api, mocker, tmp_path):
    url = "https://storage.test/1?sig=1"
    storage = Storage(mocker, {url: ("image/jpeg", b"new bytes")})
    kili.http_client = storage.http_client
    (tmp_path / "image-1.jpg").write_bytes(b"old bytes")
    project(api)
    api.answer("countAssets", 1)
    api.answer_pages("assets", [{"id": "asset-1", "externalId": "image-1", "content": url}])

    media = kili.assets.download_media("project-1", local_media_dir=tmp_path)

    assert media[0].content_path.read_bytes() == b"old bytes"
    assert storage.requests == [("HEAD", url)]


class ReadTogether(io.BytesIO):
    """The body of a download, read once the other download of the test reads its own."""

    def __init__(self, body: bytes, both_reading: threading.Barrier) -> None:
        super().__init__(body)
        self._both_reading = both_reading

    def read(self, *args):
        if self.tell() == 0:
            self._both_reading.wait()
        return super().read(*args)


def test_download_media_of_two_assets_whose_files_get_one_name(kili, api, mocker, tmp_path):
    urls = ["https://storage.test/1?sig=1", "https://storage.test/2?sig=1"]
    storage = Storage(mocker, {url: ("image/jpeg", b"jpeg bytes") for url in urls})
    both_reading = threading.Barrier(2, timeout=10)

    def get(url, **_):
        response = storage._answer("GET", url)  # pylint: disable=protected-access
        response.raw = ReadTogether(b"jpeg bytes", both_reading)
        return response

    storage.http_client.get.side_effect = get
    kili.http_client = storage.http_client
    put_in_place = mocker.spy(Path, "replace")
    project(api)
    api.answer("countAssets", 2)
    api.answer_pages(
        "assets",
        [
            {"id": "asset-1", "externalId": "image", "content": urls[0]},
            {"id": "asset-2", "externalId": "image.jpg", "content": urls[1]},
        ],
    )

    media = kili.assets.download_media("project-1", local_media_dir=tmp_path)

    # as the file of the second asset is the one of the first, both are given it
    assert [asset.content_path for asset in media] == [tmp_path.resolve() / "image.jpg"] * 2
    assert [path.name for path in tmp_path.iterdir()] == ["image.jpg"]
    # the file is put in place once: Windows refuses two downloads that replace one file
    assert put_in_place.call_count == 1


def test_download_media_names_a_file_after_the_id_of_an_asset_without_external_id(
    kili, api, mocker, tmp_path
):
    url = "https://storage.test/1?sig=1"
    storage = Storage(mocker, {url: ("application/pdf", b"pdf bytes")}, head_status=403)
    kili.http_client = storage.http_client
    project(api, input_type="PDF")
    api.answer("countAssets", 1)
    api.answer_pages("assets", [{"id": "asset-1", "externalId": None, "content": url}])

    media = kili.assets.download_media("project-1", local_media_dir=tmp_path)

    assert media == [AssetMedia("asset-1", None, tmp_path.resolve() / "asset-1.pdf", None, ())]
    # the storage refuses HEAD: the type of the file is read from a GET
    assert storage.requests == [("HEAD", url), ("GET", url), ("GET", url)]


def test_download_media_writes_to_the_cache_by_default(kili, api, mocker, tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    url = "https://storage.test/1?sig=1"
    kili.http_client = Storage(mocker, {url: ("image/jpeg", b"jpeg bytes")}).http_client
    project(api)
    api.answer("countAssets", 1)
    api.answer_pages("assets", [{"id": "asset-1", "externalId": "image-1", "content": url}])

    media = kili.assets.download_media("project-1")

    cache = tmp_path.resolve() / ".cache" / "kili" / "projects" / "project-1" / "assets"
    assert media[0].content_path == cache / "image-1.jpg"


def test_download_media_downloads_the_frames_of_a_video_not_the_video(kili, api, mocker, tmp_path):
    frames = {str(index): f"https://storage.test/frame-{index}?sig=1" for index in range(2)}
    files = {
        "https://storage.test/frames.json?sig=1": ("application/json", json.dumps(frames).encode()),
        "https://storage.test/frame-0?sig=1": ("image/jpeg", b"frame 0"),
        "https://storage.test/frame-1?sig=1": ("image/jpeg", b"frame 1"),
        "https://storage.test/native.mp4?sig=1": ("video/mp4", b"video bytes"),
    }
    storage = Storage(mocker, files)
    kili.http_client = storage.http_client
    project(api, input_type="VIDEO")
    api.answer("countAssets", 2)
    api.answer_pages(
        "assets",
        [
            {
                "id": "asset-1",
                "externalId": "frames",
                "content": "https://storage.test/unused.mp4?sig=1",
                "jsonContent": "https://storage.test/frames.json?sig=1",
            },
            {
                "id": "asset-2",
                "externalId": "native",
                "content": "https://storage.test/native.mp4?sig=1",
                "jsonContent": "",
            },
        ],
    )

    media = kili.assets.download_media("project-1", local_media_dir=tmp_path)

    folder = tmp_path.resolve()
    assert media == [
        AssetMedia(
            "asset-1", "frames", None, None, (folder / "frames_1.jpg", folder / "frames_2.jpg")
        ),
        AssetMedia("asset-2", "native", folder / "native.mp4", None, ()),
    ]
    assert [path.read_bytes() for path in media[0].frame_paths] == [b"frame 0", b"frame 1"]
    # the type of a frame is not asked for: it is an image
    assert storage.urls("HEAD") == ["https://storage.test/native.mp4?sig=1"]
    assert "    content\n    jsonContent\n" in api.documents_of("assets")[0]


def test_download_media_downloads_the_rich_text_of_a_text(kili, api, mocker, tmp_path):
    files = {
        "https://storage.test/rich?sig=1": ("application/json", b'{"children": []}'),
        "https://storage.test/plain?sig=1": ("text/plain; charset=utf-8", b"A text"),
    }
    kili.http_client = Storage(mocker, files).http_client
    project(api, input_type="TEXT")
    api.answer("countAssets", 3)
    api.answer_pages(
        "assets",
        [
            {
                "id": "asset-1",
                "externalId": "rich",
                "content": "",
                "jsonContent": "https://storage.test/rich?sig=1",
            },
            {
                "id": "asset-2",
                "externalId": "plain",
                "content": "https://storage.test/plain?sig=1",
                "jsonContent": None,
            },
            {"id": "asset-3", "externalId": "inline", "content": "A text", "jsonContent": None},
        ],
    )

    media = kili.assets.download_media("project-1", local_media_dir=tmp_path)

    folder = tmp_path.resolve()
    assert media == [
        AssetMedia("asset-1", "rich", None, folder / "rich.json", ()),
        AssetMedia("asset-2", "plain", folder / "plain.txt", None, ()),
        AssetMedia("asset-3", "inline", None, None, ()),
    ]
    assert media[1].content_path.read_text() == "A text"


def test_download_media_is_refused_for_a_project_connected_to_a_cloud_storage(kili, api):
    project(api, data_connections=[{"id": "connection-1"}])

    with pytest.raises(DownloadNotAllowedError, match="connected to a cloud storage"):
        kili.assets.download_media("project-1")

    assert api.root_fields == ["projects"]


def test_download_media_of_a_project_not_found(kili, api):
    api.answer("projects", [])

    with pytest.raises(NotFound, match="project-1"):
        kili.assets.download_media("project-1")


def test_a_media_download_that_fails_leaves_no_file(kili, api, mocker, tmp_path):
    url = "https://storage.test/1?sig=1"
    storage = Storage(mocker, {url: refused(url)})
    kili.http_client = storage.http_client
    project(api)
    api.answer("countAssets", 1)
    api.answer_pages("assets", [{"id": "asset-1", "externalId": "image-1", "content": url}])

    with pytest.raises(AssetFileDownloadError) as raised:
        kili.assets.download_media("project-1", local_media_dir=tmp_path)

    assert (raised.value.asset_id, raised.value.file) == ("asset-1", "content")
    assert "sig=1" not in str(raised.value)
    assert list(tmp_path.iterdir()) == []


def test_a_media_download_cut_short_is_tried_again(kili, api, mocker, tmp_path):
    mocker.patch("tenacity.nap.time.sleep")
    url = "https://storage.test/1?sig=1"

    class CutShort(io.BytesIO):
        def read(self, *_):
            raise requests.exceptions.ChunkedEncodingError("cut")

    storage = Storage(mocker, {url: ("image/jpeg", b"jpeg bytes")})
    whole = storage.http_client.get.side_effect
    cut = requests.Response()
    cut.status_code = 200
    cut.raw = CutShort()
    storage.http_client.get.side_effect = [cut, whole(url)]
    kili.http_client = storage.http_client
    project(api)
    api.answer("countAssets", 1)
    api.answer_pages("assets", [{"id": "asset-1", "externalId": "image-1", "content": url}])

    media = kili.assets.download_media("project-1", local_media_dir=tmp_path)

    assert media[0].content_path.read_bytes() == b"jpeg bytes"
    assert [path.name for path in tmp_path.iterdir()] == ["image-1.jpg"]


@pytest.mark.parametrize(("method", "root_field"), ACTIONS)
def test_an_action_is_sent_in_batches_and_tells_what_became_of_each_asset(
    kili, api, method, root_field
):
    def answer(variables):
        ids = variables["where"]["idIn"]
        return {
            "succeeded": [{"assetId": asset_id, "externalId": None} for asset_id in ids[:-2]],
            "declined": [{"assetId": ids[-2], "externalId": "declined"}],
            "failed": [{"assetId": ids[-1], "externalId": None, "details": "locked"}],
        }

    api.answer(root_field, answer)
    asset_ids = [f"asset-{index}" for index in range(250)]

    outcome = getattr(kili.assets, method)(asset_ids=asset_ids)

    assert isinstance(outcome, AssetActionOutput)
    assert [len(variables["where"]["idIn"]) for variables in api.variables_of(root_field)] == [
        100,
        100,
        50,
    ]
    assert api.variables_of(root_field)[2] == {"where": {"idIn": asset_ids[200:]}}
    assert len(outcome.succeeded) == 244
    assert outcome.succeeded[0].asset_id == "asset-0"
    assert [(asset.asset_id, asset.external_id) for asset in outcome.declined] == [
        ("asset-98", "declined"),
        ("asset-198", "declined"),
        ("asset-248", "declined"),
    ]
    assert [(asset.asset_id, asset.details) for asset in outcome.failed] == [
        ("asset-99", "locked"),
        ("asset-199", "locked"),
        ("asset-249", "locked"),
    ]


@pytest.mark.parametrize(("method", "root_field"), ACTIONS)
def test_an_action_on_one_asset(kili, api, method, root_field):
    api.answer(root_field, acted_on)

    outcome = getattr(kili.assets, method)(asset_id="asset-1")

    assert [asset.asset_id for asset in outcome.succeeded] == ["asset-1"]
    assert api.variables_of(root_field) == [{"where": {"idIn": ["asset-1"]}}]


@pytest.mark.parametrize(("method", "root_field"), ACTIONS)
def test_an_action_on_assets_given_by_external_id(kili, api, method, root_field):
    stored_assets(api, {"asset-1": ("image-1", {}), "asset-2": ("image-2", {})})
    api.answer(root_field, acted_on)

    outcome = getattr(kili.assets, method)(
        project_id="project-1", external_ids=["image-2", "image-1"]
    )

    assert [asset.asset_id for asset in outcome.succeeded] == ["asset-2", "asset-1"]
    assert api.variables_of("assets")[0]["where"] == {
        "project": {"id": "project-1"},
        "externalIdStrictlyIn": ["image-2", "image-1"],
    }
    assert api.variables_of(root_field) == [{"where": {"idIn": ["asset-2", "asset-1"]}}]


def test_an_action_on_one_asset_given_by_external_id(kili, api):
    stored_assets(api, {"asset-1": ("image-1", {})})
    api.answer("deleteAssets", acted_on)

    kili.assets.delete(project_id="project-1", external_id="image-1")

    assert api.variables_of("deleteAssets") == [{"where": {"idIn": ["asset-1"]}}]


def test_an_action_on_an_external_id_of_no_asset(kili, api):
    stored_assets(api, {"asset-1": ("image-1", {})})

    with pytest.raises(NotFound, match=r"external_id are: \['image-9'\]"):
        kili.assets.delete(project_id="project-1", external_ids=["image-1", "image-9"])

    assert "deleteAssets" not in api.root_fields


@pytest.mark.parametrize("method", ["delete", "invalidate", "move_to_next_step"])
@pytest.mark.parametrize("argument", ["asset_ids", "external_ids"])
def test_an_action_on_no_asset_warns_and_does_nothing(kili, api, method, argument):
    with pytest.warns(UserWarning, match=f"'{method}' did nothing .* is empty: {argument}"):
        outcome = getattr(kili.assets, method)(project_id="project-1", **{argument: []})

    assert (outcome.succeeded, outcome.declined, outcome.failed) == ([], [], [])
    assert api.requests == []


@pytest.mark.parametrize("method", ["delete", "invalidate", "move_to_next_step"])
def test_an_action_needs_the_assets_one_way_only(kili, method):
    with pytest.raises(IncompatibleArgumentsError, match="Not both at the same time"):
        getattr(kili.assets, method)(asset_ids=["asset-1"], external_ids=["image-1"])
    with pytest.raises(MissingArgumentError, match="asset IDs or project ID with asset external"):
        getattr(kili.assets, method)()
    with pytest.raises(MissingArgumentError, match="asset IDs or project ID with asset external"):
        getattr(kili.assets, method)(external_ids=["image-1"])


@pytest.mark.parametrize(("method", "root_field"), ACTIONS)
def test_an_action_locates_a_batch_whose_outcome_is_unknown(kili, api, method, root_field):
    calls = []

    def answer(variables):
        calls.append(len(variables["where"]["idIn"]))
        if len(calls) == 2:
            raise MutationOutcomeUnknownError(root_field, requests.ConnectionError("reset"))
        return acted_on(variables)

    api.answer(root_field, answer)

    with pytest.raises(MutationOutcomeUnknownError) as raised:
        getattr(kili.assets, method)(asset_ids=[f"asset-{index}" for index in range(250)])

    assert raised.value.index == 100
    assert calls == [100, 100]


@pytest.mark.parametrize(("method", "root_field"), ACTIONS)
def test_an_action_locates_a_batch_the_api_refuses(kili, api, method, root_field):
    calls = []

    def answer(variables):
        calls.append(len(variables["where"]["idIn"]))
        if len(calls) == 2:
            raise GraphQLError("Refused")
        return acted_on(variables)

    api.answer(root_field, answer)

    with pytest.raises(GraphQLError, match='at index 100: "Refused"'):
        getattr(kili.assets, method)(asset_ids=[f"asset-{index}" for index in range(250)])

    assert calls == [100, 100]


def test_set_priority_gives_the_assets_one_priority(kili, api):
    api.answer("setAssetsPriority", acted_on)

    outcome = kili.assets.set_priority(asset_ids=["asset-1", "asset-2"], priority=5)

    assert [asset.external_id for asset in outcome.succeeded] == [
        "external-asset-1",
        "external-asset-2",
    ]
    assert api.variables_of("setAssetsPriority") == [
        {"where": {"idIn": ["asset-1", "asset-2"]}, "priority": 5}
    ]


def test_set_priority_of_assets_given_by_external_id(kili, api):
    stored_assets(api, {"asset-1": ("image-1", {})})
    api.answer("setAssetsPriority", acted_on)

    kili.assets.set_priority(project_id="project-1", external_id="image-1", priority=2)

    assert api.variables_of("setAssetsPriority") == [
        {"where": {"idIn": ["asset-1"]}, "priority": 2}
    ]


def test_set_priority_of_no_asset_warns_and_does_nothing(kili, api):
    with pytest.warns(UserWarning, match="'set_priority' did nothing"):
        outcome = kili.assets.set_priority(asset_ids=[], priority=1)

    assert outcome.succeeded == []
    assert api.requests == []


def test_assign_sends_the_assets_given_the_same_users_together(kili, api):
    api.answer("assignAssets", acted_on)

    outcome = kili.assets.assign(
        asset_ids=["asset-1", "asset-2", "asset-3", "asset-4"],
        to_be_labeled_by_array=[["user-1"], ["user-1", "user-2"], ["user-1"], []],
    )

    assert api.variables_of("assignAssets") == [
        {"where": {"idIn": ["asset-1", "asset-3"]}, "userIds": ["user-1"]},
        {"where": {"idIn": ["asset-2"]}, "userIds": ["user-1", "user-2"]},
        {"where": {"idIn": ["asset-4"]}, "userIds": []},
    ]
    assert [asset.asset_id for asset in outcome.succeeded] == [
        "asset-1",
        "asset-3",
        "asset-2",
        "asset-4",
    ]


def test_assign_one_asset(kili, api):
    api.answer("assignAssets", acted_on)

    kili.assets.assign(asset_id="asset-1", to_be_labeled_by=["user-1"])

    assert api.variables_of("assignAssets") == [
        {"where": {"idIn": ["asset-1"]}, "userIds": ["user-1"]}
    ]


def test_assign_assets_given_by_external_id(kili, api):
    stored_assets(api, {"asset-1": ("image-1", {}), "asset-2": ("image-2", {})})
    api.answer("assignAssets", acted_on)

    kili.assets.assign(
        project_id="project-1",
        external_ids=["image-1", "image-2"],
        to_be_labeled_by_array=[["user-1"], ["user-1"]],
    )

    assert api.variables_of("assignAssets") == [
        {"where": {"idIn": ["asset-1", "asset-2"]}, "userIds": ["user-1"]}
    ]


def test_assign_refuses_arrays_of_different_lengths(kili, api):
    with pytest.raises(ValueError, match="as many assets as there are lists of labelers"):
        kili.assets.assign(asset_ids=["asset-1", "asset-2"], to_be_labeled_by_array=[["user-1"]])

    assert api.requests == []


def test_assign_needs_users_and_assets(kili):
    with pytest.raises(ValueError, match="`to_be_labeled_by` or `to_be_labeled_by_array`"):
        kili.assets.assign(asset_id="asset-1")
    with pytest.raises(MissingArgumentError):
        kili.assets.assign(to_be_labeled_by=["user-1"])
    with pytest.raises(IncompatibleArgumentsError):
        kili.assets.assign(asset_id="asset-1", external_id="image-1", to_be_labeled_by=["user-1"])


def test_assign_locates_a_batch_whose_outcome_is_unknown(kili, api):
    def answer(variables):
        if variables["userIds"] == ["user-2"] and variables["where"]["idIn"][0] == "asset-201":
            raise MutationOutcomeUnknownError("assignAssets", requests.ConnectionError("reset"))
        return acted_on(variables)

    api.answer("assignAssets", answer)
    # the assets of user-2 are the odd ones: their second batch starts with the 101st of them,
    # the 202nd of the assets given
    users = [["user-1"] if index % 2 == 0 else ["user-2"] for index in range(300)]

    with pytest.raises(MutationOutcomeUnknownError) as raised:
        kili.assets.assign(
            asset_ids=[f"asset-{index}" for index in range(300)], to_be_labeled_by_array=users
        )

    assert raised.value.index == 201


def test_update_external_id_sends_the_changes_in_batches(kili, api):
    updated_assets(api)
    asset_ids = [f"asset-{index}" for index in range(150)]

    assets = kili.assets.update_external_id(
        asset_ids=asset_ids, new_external_ids=[f"new-{index}" for index in range(150)]
    )

    assert [asset.id for asset in assets] == asset_ids
    assert all(isinstance(asset, Asset) for asset in assets)
    first, second = api.variables_of("updatePropertiesInAssets")
    assert (len(first["where"]), len(second["where"])) == (100, 50)
    assert second["where"][0] == {"id": "asset-100"}
    assert second["data"][0] == {"externalId": "new-100"}


def test_update_external_id_of_one_asset_given_by_external_id(kili, api):
    stored_assets(api, {"asset-1": ("image-1", {})})
    updated_assets(api)

    assets = kili.assets.update_external_id(
        project_id="project-1", external_id="image-1", new_external_id="renamed"
    )

    assert [asset.id for asset in assets] == ["asset-1"]
    assert api.variables_of("updatePropertiesInAssets") == [
        {"where": [{"id": "asset-1"}], "data": [{"externalId": "renamed"}]}
    ]


def test_update_external_id_refuses_arrays_of_different_lengths(kili, api):
    with pytest.raises(ValueError, match=r"1 value\(s\) given for 2 asset\(s\)"):
        kili.assets.update_external_id(asset_ids=["asset-1", "asset-2"], new_external_ids=["a"])

    assert api.requests == []


def test_update_external_id_needs_the_new_ids_and_the_assets(kili):
    with pytest.raises(ValueError, match="`new_external_id` or `new_external_ids`"):
        kili.assets.update_external_id(asset_id="asset-1")
    with pytest.raises(MissingArgumentError):
        kili.assets.update_external_id(new_external_id="renamed")
    with pytest.warns(UserWarning, match="did nothing"):
        assert kili.assets.update_external_id(asset_ids=[], new_external_ids=[]) == []


def test_an_update_the_api_refuses_tells_where_it_stopped(kili, api):
    calls = []

    def answer(variables):
        calls.append(len(variables["where"]))
        if len(calls) == 2:
            raise GraphQLError(error=[{"message": "[duplicatedExternalId] already assigned"}])
        return [{"id": where["id"]} for where in variables["where"]]

    api.answer("updatePropertiesInAssets", answer)

    with pytest.raises(GraphQLError, match="at index 100.*duplicatedExternalId"):
        kili.assets.update_external_id(
            asset_ids=[f"asset-{index}" for index in range(250)],
            new_external_ids=[f"new-{index}" for index in range(250)],
        )

    assert calls == [100, 100]


def test_an_update_locates_a_batch_whose_outcome_is_unknown(kili, api):
    calls = []

    def answer(variables):
        calls.append(len(variables["where"]))
        if len(calls) == 3:
            raise MutationOutcomeUnknownError(
                "updatePropertiesInAssets", requests.ConnectionError("reset")
            )
        return [{"id": where["id"]} for where in variables["where"]]

    api.answer("updatePropertiesInAssets", answer)

    with pytest.raises(MutationOutcomeUnknownError) as raised:
        kili.assets.update_external_id(
            asset_ids=[f"asset-{index}" for index in range(250)],
            new_external_ids=[f"new-{index}" for index in range(250)],
        )

    assert raised.value.index == 200
    assert calls == [100, 100, 50]


def test_update_priority_is_deprecated_and_changes_the_priorities(kili, api):
    updated_assets(api)

    with pytest.warns(DeprecationWarning, match="kili.assets.set_priority") as caught:
        assets = kili.assets.update_priority(asset_ids=["asset-1", "asset-2"], priorities=[1, 9])

    assert caught[0].filename == __file__
    assert [asset.id for asset in assets] == ["asset-1", "asset-2"]
    assert api.variables_of("updatePropertiesInAssets") == [
        {
            "where": [{"id": "asset-1"}, {"id": "asset-2"}],
            "data": [{"priority": 1}, {"priority": 9}],
        }
    ]


def test_update_priority_of_one_asset_given_by_external_id(kili, api):
    stored_assets(api, {"asset-1": ("image-1", {})})
    updated_assets(api)

    with pytest.warns(DeprecationWarning):
        kili.assets.update_priority(project_id="project-1", external_id="image-1", priority=0)

    assert api.variables_of("updatePropertiesInAssets") == [
        {"where": [{"id": "asset-1"}], "data": [{"priority": 0}]}
    ]


def test_update_priority_needs_the_priorities(kili):
    with pytest.warns(DeprecationWarning), pytest.raises(ValueError, match="`priority` or"):
        kili.assets.update_priority(asset_id="asset-1")
    with pytest.warns(DeprecationWarning), pytest.raises(ValueError, match="2 asset"):
        kili.assets.update_priority(asset_ids=["asset-1", "asset-2"], priorities=[1])


def sent_metadata(api):
    """The metadata each update gave each asset: `[(asset id, metadata)]`."""
    return [
        (where["id"], json.loads(data["jsonMetadata"]))
        for variables in api.variables_of("updatePropertiesInAssets")
        for where, data in zip(variables["where"], variables["data"], strict=False)
    ]


def test_add_metadata_merges_into_the_metadata_of_each_asset(kili, api):
    stored_assets(
        api,
        {
            "asset-1": ("image-1", {"country": "FR", "rank": 1, "ocrMetadata": "stale"}),
            "asset-2": ("image-2", {}),
        },
    )
    updated_assets(api)

    assets = kili.assets.add_metadata(
        project_id="project-1",
        asset_ids=["asset-1", "asset-2"],
        json_metadata=[{"rank": 2, "city": "Paris"}, {"country": "DE"}],
    )

    assert [asset.id for asset in assets] == ["asset-1", "asset-2"]
    assert sent_metadata(api) == [
        ("asset-1", {"country": "FR", "rank": 2, "city": "Paris"}),
        ("asset-2", {"country": "DE"}),
    ]
    assert api.variables_of("assets")[0]["where"] == {
        "project": {"id": "project-1"},
        "idIn": ["asset-1", "asset-2"],
    }
    assert "    id\n    jsonMetadata\n" in api.documents_of("assets")[0]


def test_add_metadata_to_one_asset_given_by_external_id(kili, api):
    stored_assets(api, {"asset-1": ("image-1", {"country": "FR"})})
    updated_assets(api)

    kili.assets.add_metadata(
        project_id="project-1", external_id="image-1", json_metadata={"city": "Paris"}
    )

    assert sent_metadata(api) == [("asset-1", {"country": "FR", "city": "Paris"})]


def test_add_metadata_to_an_asset_whose_stored_metadata_is_null(kili, api):
    stored_assets(api, {"asset-1": ("image-1", None)})
    updated_assets(api)

    kili.assets.add_metadata(
        project_id="project-1", asset_id="asset-1", json_metadata={"city": "Paris"}
    )

    assert sent_metadata(api) == [("asset-1", {"city": "Paris"})]


def test_add_metadata_to_an_asset_given_twice_adds_both(kili, api):
    stored_assets(api, {"asset-1": ("image-1", {"country": "FR"})})
    updated_assets(api)

    kili.assets.add_metadata(
        project_id="project-1",
        external_ids=["image-1", "image-1"],
        json_metadata=[{"city": "Paris"}, {"rank": 1}],
    )

    assert sent_metadata(api) == [("asset-1", {"country": "FR", "city": "Paris", "rank": 1})]


def test_set_metadata_replaces_the_metadata_but_what_kili_reads(kili, api):
    stored = {
        "country": "FR",
        "text": "a text",
        "imageUrl": "https://image",
        "url": "https://page",
        "processingParameters": {"framesPlayedPerSecond": 25},
    }
    stored_assets(api, {"asset-1": ("image-1", stored), "asset-2": ("image-2", {"text": "kept"})})
    updated_assets(api)

    assets = kili.assets.set_metadata(
        project_id="project-1",
        asset_ids=["asset-1", "asset-2"],
        json_metadata=[{"city": "Paris"}, {"text": "replaced"}],
    )

    assert [asset.id for asset in assets] == ["asset-1", "asset-2"]
    assert sent_metadata(api) == [
        (
            "asset-1",
            {
                "text": "a text",
                "imageUrl": "https://image",
                "url": "https://page",
                "processingParameters": {"framesPlayedPerSecond": 25},
                "city": "Paris",
            },
        ),
        ("asset-2", {"text": "replaced"}),
    ]


def test_set_metadata_of_one_asset_given_by_external_id(kili, api):
    stored_assets(api, {"asset-1": ("image-1", {"country": "FR"})})
    updated_assets(api)

    kili.assets.set_metadata(
        project_id="project-1", external_id="image-1", json_metadata={"city": "Paris"}
    )

    assert sent_metadata(api) == [("asset-1", {"city": "Paris"})]


def test_remove_metadata_removes_the_keys_of_each_asset(kili, api):
    stored_assets(
        api,
        {
            "asset-1": ("image-1", {"country": "FR", "city": "Paris", "rank": 1}),
            "asset-2": ("image-2", {"rank": 2}),
        },
    )
    updated_assets(api)

    assets = kili.assets.remove_metadata(
        project_id="project-1", external_ids=["image-1", "image-2"], keys=["rank", "city", "none"]
    )

    assert [asset.id for asset in assets] == ["asset-1", "asset-2"]
    assert sent_metadata(api) == [("asset-1", {"country": "FR"}), ("asset-2", {})]


def test_remove_metadata_of_one_asset(kili, api):
    stored_assets(api, {"asset-1": ("image-1", {"country": "FR", "rank": 1})})
    updated_assets(api)

    kili.assets.remove_metadata(project_id="project-1", asset_id="asset-1", keys=["rank"])

    assert sent_metadata(api) == [("asset-1", {"country": "FR"})]


def test_remove_metadata_keeps_the_processing_parameters(kili, api):
    with pytest.raises(ValueError, match="`processingParameters` cannot be removed"):
        kili.assets.remove_metadata(
            project_id="project-1", asset_id="asset-1", keys=["rank", "processingParameters"]
        )

    assert api.requests == []


@pytest.mark.parametrize(
    "arguments",
    [{"keys": [], "asset_ids": ["asset-1"]}, {"keys": ["rank"], "asset_ids": []}],
)
def test_remove_metadata_of_nothing_warns_and_does_nothing(kili, api, arguments):
    with pytest.warns(UserWarning, match="'remove_metadata' did nothing"):
        assert kili.assets.remove_metadata(project_id="project-1", **arguments) == []

    assert api.requests == []


@pytest.mark.parametrize("method", ["add_metadata", "set_metadata"])
def test_metadata_of_no_asset_warns_and_does_nothing(kili, api, method):
    with pytest.warns(UserWarning, match=f"'{method}' did nothing"):
        changed = getattr(kili.assets, method)(
            project_id="project-1", asset_ids=[], json_metadata=[]
        )

    assert changed == []
    assert api.requests == []


@pytest.mark.parametrize("method", ["add_metadata", "set_metadata"])
def test_metadata_needs_the_assets_one_way_only(kili, api, method):
    change = getattr(kili.assets, method)

    with pytest.raises(MissingArgumentError, match="either `asset_ids` or `external_ids`"):
        change(project_id="project-1", json_metadata={"city": "Paris"})
    with pytest.raises(MissingArgumentError, match="either `asset_ids` or `external_ids`"):
        change(
            project_id="project-1",
            asset_id="asset-1",
            external_id="image-1",
            json_metadata={"city": "Paris"},
        )
    with pytest.raises(IncompatibleArgumentsError, match="`json_metadata` has 1 item"):
        change(project_id="project-1", asset_ids=["asset-1", "asset-2"], json_metadata=[{"a": 1}])
    assert api.requests == []


@pytest.mark.parametrize("method", ["add_metadata", "set_metadata"])
def test_metadata_of_an_asset_that_is_not_found(kili, api, method):
    stored_assets(api, {"asset-1": ("image-1", {})})

    with pytest.raises(NotFound, match=r"id are: \['asset-9'\] have not been found in the project"):
        getattr(kili.assets, method)(
            project_id="project-1",
            asset_ids=["asset-1", "asset-9"],
            json_metadata=[{"a": 1}, {"a": 2}],
        )

    assert "updatePropertiesInAssets" not in api.root_fields


def test_metadata_of_an_external_id_several_assets_have(kili, api):
    stored_assets(api, {"asset-1": ("image-1", {}), "asset-2": ("image-1", {})})

    with pytest.raises(NotFound, match="Several assets .* 'image-1': use their asset ids"):
        kili.assets.add_metadata(
            project_id="project-1", external_id="image-1", json_metadata={"city": "Paris"}
        )

    assert "updatePropertiesInAssets" not in api.root_fields


def test_update_processing_parameter_keeps_the_rest_of_the_metadata(kili, api):
    stored_assets(
        api,
        {
            "asset-1": ("video-1", {"country": "FR", "processingParameters": {"codec": "h264"}}),
            "asset-2": ("video-2", {}),
        },
    )
    updated_assets(api)

    assets = kili.assets.update_processing_parameter(
        asset_ids=["asset-1", "asset-2"],
        processing_parameters=[
            {"frames_played_per_second": 25, "should_use_native_video": True},
            {
                "codec": "h264",
                "delay_due_to_min_pts": 0.5,
                "number_of_frames": 10,
                "should_keep_native_frame_rate": False,
                "start_time": 1.5,
            },
        ],
    )

    assert [asset.id for asset in assets] == ["asset-1", "asset-2"]
    assert sent_metadata(api) == [
        (
            "asset-1",
            {
                "country": "FR",
                "processingParameters": {"framesPlayedPerSecond": 25, "shouldUseNativeVideo": True},
            },
        ),
        (
            "asset-2",
            {
                "processingParameters": {
                    "codec": "h264",
                    "delayDueToMinPts": 0.5,
                    "numberOfFrames": 10,
                    "shouldKeepNativeFrameRate": False,
                    "startTime": 1.5,
                }
            },
        ),
    ]
    # the assets are given by id: they are read without their project
    assert api.variables_of("assets")[0]["where"] == {"idIn": ["asset-1", "asset-2"]}


def test_update_processing_parameter_of_one_asset_given_by_external_id(kili, api):
    stored_assets(api, {"asset-1": ("video-1", {"country": "FR"})})
    updated_assets(api)

    kili.assets.update_processing_parameter(
        project_id="project-1", external_id="video-1", processing_parameter={"start_time": 2.0}
    )

    assert sent_metadata(api) == [
        ("asset-1", {"country": "FR", "processingParameters": {"startTime": 2.0}})
    ]


def test_update_processing_parameter_checks_its_arguments(kili, api):
    update = kili.assets.update_processing_parameter

    with pytest.raises(ValueError, match="`processing_parameter` or `processing_parameters`"):
        update(asset_id="asset-1")
    with pytest.raises(TypeCheckError):
        update(asset_id="asset-1", processing_parameter={"framesPlayedPerSecond": 25})
    with pytest.raises(IncompatibleArgumentsError, match="`processing_parameters` has 1 item"):
        update(asset_ids=["asset-1", "asset-2"], processing_parameters=[{"start_time": 1.0}])
    with pytest.raises(MissingArgumentError, match="project ID with asset external IDs"):
        update(external_id="video-1", processing_parameter={"start_time": 1.0})
    with pytest.raises(MissingArgumentError, match="either `asset_ids` or `external_ids`"):
        update(processing_parameter={"start_time": 1.0})
    with pytest.warns(UserWarning, match="did nothing"):
        assert update(asset_ids=[], processing_parameters=[]) == []
    assert api.requests == []


def test_skip_returns_the_asset(kili, api):
    api.answer("skipAsset", {"id": "asset-1"})

    asset = kili.assets.skip(asset_id="asset-1", project_id="project-1", reason="Blurry")

    assert isinstance(asset, Asset)
    assert asset.id == "asset-1"
    assert api.variables_of("skipAsset") == [
        {"where": {"id": "asset-1", "project": {"id": "project-1"}}, "reason": "Blurry"}
    ]


def test_skip_returns_the_asset_when_the_api_returns_none(kili, api):
    api.answer("skipAsset", None)

    asset = kili.assets.skip(asset_id="asset-1", project_id="project-1", reason="Blurry")

    assert asset.id == "asset-1"


def test_unskip_returns_the_asset(kili, api):
    api.answer("unskipAsset", True)

    asset = kili.assets.unskip(asset_id="asset-1", project_id="project-1")

    assert isinstance(asset, Asset)
    assert asset.id == "asset-1"
    assert api.variables_of("unskipAsset") == [{"projectId": "project-1", "assetId": "asset-1"}]


@pytest.mark.parametrize(
    ("target", "sent"),
    [
        ({"asset_id": "asset-1"}, {"assetId": "asset-1"}),
        ({"external_id": "image-1"}, {"externalId": "image-1"}),
        (
            {"asset_id": "asset-1", "external_id": "image-1"},
            {"assetId": "asset-1", "externalId": "image-1"},
        ),
    ],
)
def test_update_consensus_returns_what_the_api_does(kili, api, target, sent):
    api.answer("setAssetConsensus", lambda variables: variables["isConsensus"])

    assert kili.assets.update_consensus(project_id="project-1", is_consensus=True, **target)
    assert not kili.assets.update_consensus(project_id="project-1", is_consensus=False, **target)
    assert api.variables_of("setAssetConsensus") == [
        {"projectId": "project-1", "isConsensus": True, **sent},
        {"projectId": "project-1", "isConsensus": False, **sent},
    ]


def test_update_consensus_needs_an_asset(kili, api):
    with pytest.raises(ValueError, match="At least one of asset_id or external_id"):
        kili.assets.update_consensus(project_id="project-1", is_consensus=True)

    assert api.requests == []


def test_a_call_is_named_in_the_headers_of_its_requests(kili, api):
    api.answer("countAssets", 0)

    kili.assets.count("project-1")

    assert LogContext()["kili-client-method-name"] == "assets.count"


@pytest.mark.parametrize(
    ("call", "refused"),
    [
        (
            lambda kili: kili.assets.delete(asset_id="asset-1", asset_ids=["asset-2"]),
            "Give `asset_id` or `asset_ids`: not both.",
        ),
        (
            lambda kili: kili.assets.delete(
                external_id="a", external_ids=["b"], project_id="project-1"
            ),
            "Give `external_id` or `external_ids`: not both.",
        ),
        (
            lambda kili: kili.assets.update_external_id(
                asset_ids=["asset-1"], new_external_id="a", new_external_ids=["b"]
            ),
            "Give `new_external_id` or `new_external_ids`: not both.",
        ),
        (
            lambda kili: kili.assets.update_priority(
                asset_ids=["asset-1"], priority=0, priorities=[1]
            ),
            "Give `priority` or `priorities`: not both.",
        ),
    ],
)
def test_one_item_given_with_several_is_refused(kili, api, call, refused):
    with pytest.raises(ValueError, match=refused):
        call(kili)

    assert api.requests == []
