"""The jsonResponse of the labels a query returns."""

import json
from pathlib import Path

import pytest
import requests
import toml

from kili.adapters.http_client import HttpClient
from kili.domain_api.common import label_json
from kili.domain_api.common.label_json import LabelJsonReader
from kili.domain_api.fields import AssetFields, LabelFields
from kili.domain_api.graphql.generated.custom_queries import Query
from kili.domain_api.graphql.generated.input_types import AssetWhere, LabelWhere, ProjectWhere
from kili.domain_api.graphql.selection import build_query
from kili.exceptions import JsonResponseDownloadError

PROJECT = ProjectWhere(id="project-1")


class Storage:
    """Stands in for the bucket the files are downloaded from."""

    def __init__(self, mocker, files):
        self.files = files
        self.urls = []
        self.http_client = mocker.Mock(spec=HttpClient)
        self.http_client.get.side_effect = self._get

    def _get(self, url, **_):
        self.urls.append(url)
        answer = self.files[url]
        if isinstance(answer, BaseException):
            raise answer
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps(answer).encode()  # pylint: disable=protected-access
        return response


def labels_root(*fields):
    return Query.labels(where=LabelWhere(project=PROJECT), first=0, skip=0).fields(*fields)


def assets_root(*fields):
    return Query.assets(where=AssetWhere(project=PROJECT), first=0, skip=0).fields(*fields)


def project(api, input_type="IMAGE", json_interface='{"jobs": {"JOB_0": {}}}'):
    api.answer(
        "projects", [{"id": "project-1", "inputType": input_type, "jsonInterface": json_interface}]
    )


def url(label_id):
    return f"https://storage.test/projects/project-1/assets/asset-1/labels/{label_id}.json?sig=1"


def test_a_query_without_json_response_asks_nothing_more(kili, api, mocker):
    root = labels_root(LabelFields.id)

    reader = LabelJsonReader(kili.graphql, mocker.Mock(spec=HttpClient), "project-1", root)

    assert reader.root is root
    assert api.requests == []
    assert list(reader.read([{"id": "label-1"}])) == [{"id": "label-1"}]
    assert reader.assets_per_page(100) == 100


def test_the_json_response_is_downloaded_from_its_url(kili, api, mocker):
    project(api)
    storage = Storage(mocker, {url("label-1"): {"JOB_0": {"categories": [{"name": "A"}]}}})
    root = labels_root(LabelFields.id, LabelFields.json_response)

    reader = LabelJsonReader(kili.graphql, storage.http_client, "project-1", root)
    rows = list(
        reader.read([{"id": "label-1", "jsonResponse": "{}", "jsonResponseUrl": url("label-1")}])
    )

    assert rows == [{"id": "label-1", "jsonResponse": {"JOB_0": {"categories": [{"name": "A"}]}}}]
    assert "jsonResponseUrl" in build_query(reader.root, "labels").document
    # the selection the caller holds is left as it was
    assert "jsonResponseUrl" not in build_query(root, "labels").document


def test_a_url_the_caller_selected_stays_in_the_label(kili, api, mocker):
    project(api)
    storage = Storage(mocker, {url("label-1"): {"JOB_0": {}}})
    root = labels_root(LabelFields.json_response, LabelFields.json_response_url)

    reader = LabelJsonReader(kili.graphql, storage.http_client, "project-1", root)
    rows = list(reader.read([{"jsonResponse": "{}", "jsonResponseUrl": url("label-1")}]))

    assert rows == [{"jsonResponse": {"JOB_0": {}}, "jsonResponseUrl": url("label-1")}]


def test_a_label_without_url_keeps_the_json_response_of_the_api(kili, api, mocker):
    project(api)
    storage = Storage(mocker, {})
    reader = LabelJsonReader(
        kili.graphql, storage.http_client, "project-1", labels_root(LabelFields.json_response)
    )

    rows = list(
        reader.read(
            [
                {"jsonResponse": '{"JOB_0": {"text": "kept"}}', "jsonResponseUrl": None},
                {"jsonResponse": "", "jsonResponseUrl": None},
                {"jsonResponse": "not json", "jsonResponseUrl": None},
            ]
        )
    )

    assert rows == [
        {"jsonResponse": {"JOB_0": {"text": "kept"}}},
        {"jsonResponse": {}},
        {"jsonResponse": {}},
    ]
    assert storage.urls == []


def test_the_labels_of_assets_are_read_wherever_they_are_selected(kili, api, mocker):
    project(api)
    storage = Storage(
        mocker, {url(label): {"JOB_0": {"text": label}} for label in ("a", "b", "latest")}
    )
    root = assets_root(
        AssetFields.id,
        AssetFields.labels().fields(LabelFields.id, LabelFields.json_response),
        AssetFields.latest_label().fields(LabelFields.json_response),
        AssetFields.latest_labels().fields(LabelFields.id),
    )

    reader = LabelJsonReader(kili.graphql, storage.http_client, "project-1", root)
    rows = list(
        reader.read(
            [
                {
                    "id": "asset-1",
                    "labels": [
                        {"id": "a", "jsonResponse": "{}", "jsonResponseUrl": url("a")},
                        {"id": "b", "jsonResponse": "{}", "jsonResponseUrl": url("b")},
                    ],
                    "latestLabel": {"jsonResponse": "{}", "jsonResponseUrl": url("latest")},
                    "latestLabels": [{"id": "b"}],
                },
                {"id": "asset-2", "labels": [], "latestLabel": None, "latestLabels": []},
            ]
        )
    )

    assert rows[0]["labels"] == [
        {"id": "a", "jsonResponse": {"JOB_0": {"text": "a"}}},
        {"id": "b", "jsonResponse": {"JOB_0": {"text": "b"}}},
    ]
    assert rows[0]["latestLabel"] == {"jsonResponse": {"JOB_0": {"text": "latest"}}}
    assert rows[0]["latestLabels"] == [{"id": "b"}]
    assert rows[1] == {"id": "asset-2", "labels": [], "latestLabel": None, "latestLabels": []}
    assert sorted(storage.urls) == sorted(url(label) for label in ("a", "b", "latest"))


def test_pages_are_smaller_when_the_json_response_is_selected(kili, api, mocker):
    project(api, input_type="VIDEO")
    http_client = mocker.Mock(spec=HttpClient)

    labels = LabelJsonReader(
        kili.graphql, http_client, "project-1", labels_root(LabelFields.json_response)
    )
    assets = LabelJsonReader(
        kili.graphql,
        http_client,
        "project-1",
        assets_root(AssetFields.labels().fields(LabelFields.json_response)),
    )

    assert labels.labels_per_page(100) == 20
    assert assets.assets_per_page(100) == 10


def test_a_download_is_tried_again_on_an_error_that_may_not_last(kili, api, mocker):
    project(api)
    mocker.patch("tenacity.nap.time.sleep")
    http_client = mocker.Mock(spec=HttpClient)
    answer = requests.Response()
    answer.status_code = 200
    answer._content = b'{"JOB_0": {}}'  # pylint: disable=protected-access
    http_client.get.side_effect = [requests.ConnectionError("reset"), answer]
    reader = LabelJsonReader(
        kili.graphql, http_client, "project-1", labels_root(LabelFields.json_response)
    )

    rows = list(reader.read([{"jsonResponse": "{}", "jsonResponseUrl": url("label-1")}]))

    assert rows == [{"jsonResponse": {"JOB_0": {}}}]
    assert http_client.get.call_count == 2


def test_a_download_that_fails_names_its_label_and_hides_the_signature(kili, api, mocker):
    project(api)
    refused = requests.Response()
    refused.status_code = 403
    storage = Storage(mocker, {url("label-1"): requests.HTTPError("403", response=refused)})
    reader = LabelJsonReader(
        kili.graphql, storage.http_client, "project-1", labels_root(LabelFields.json_response)
    )

    with pytest.raises(JsonResponseDownloadError) as raised:
        list(reader.read([{"jsonResponse": "{}", "jsonResponseUrl": url("label-1")}]))

    assert (raised.value.label_id, raised.value.asset_id) == ("label-1", "asset-1")
    assert raised.value.attempts == 1
    assert "sig=1" not in str(raised.value)


def llm_annotation(**fields):
    """An annotation as the API gives it in the JSON of a label's annotations."""
    return {
        "__typename": "ClassificationAnnotation",
        "id": "annotation-1",
        "job": "CLASSIFICATION_JOB",
        "path": [],
        "labelId": "label-1",
        "annotationValue": {
            "__typename": "ClassificationAnnotationValue",
            "id": "annotation-1",
            "isPrediction": False,
            "categories": ["GOOD"],
        },
        **fields,
    }


@pytest.mark.parametrize("input_type", ["LLM_STATIC", "LLM_INSTR_FOLLOWING"])
def test_the_json_response_of_an_llm_label_is_built_from_its_annotations(
    kili, api, mocker, input_type
):
    project(api, input_type=input_type, json_interface='{"jobs": {"CLASSIFICATION_JOB": {}}}')
    http_client = mocker.Mock(spec=HttpClient)
    root = labels_root(
        LabelFields.author_id, LabelFields.json_response, LabelFields.json_response_url
    )

    reader = LabelJsonReader(kili.graphql, http_client, "project-1", root)
    rows = list(
        reader.read(
            [{"authorId": "user-1", "jsonResponse": "{}", "annotationsScalar": [llm_annotation()]}]
        )
    )

    # the annotations come with the labels, and the API refuses the URL on such a project
    document = build_query(reader.root, "labels").document
    assert "annotationsScalar" in document
    assert "jsonResponseUrl" not in document
    assert rows == [
        {
            "authorId": "user-1",
            "jsonResponse": {"CLASSIFICATION_JOB": {"categories": [{"name": "GOOD"}]}},
        }
    ]
    assert "annotations" not in [request.root_field for request in api.requests]
    http_client.get.assert_not_called()


@pytest.mark.parametrize("input_type", ["LLM_STATIC", "LLM_INSTR_FOLLOWING"])
def test_an_llm_label_without_annotation_keeps_its_stored_json_response(
    kili, api, mocker, input_type
):
    project(api, input_type=input_type, json_interface='{"jobs": {"TRANSCRIPTION_JOB": {}}}')
    stored = {"TRANSCRIPTION_JOB": {"text": "stored"}}
    reader = LabelJsonReader(
        kili.graphql,
        mocker.Mock(spec=HttpClient),
        "project-1",
        labels_root(LabelFields.json_response),
    )

    rows = list(
        reader.read(
            [
                {"jsonResponse": json.dumps(stored), "annotationsScalar": []},
                {"jsonResponse": "{}", "annotationsScalar": []},
                {"jsonResponse": "not JSON", "annotationsScalar": []},
            ]
        )
    )

    assert rows == [{"jsonResponse": stored}, {"jsonResponse": {}}, {"jsonResponse": {}}]


def test_the_field_the_reader_adds_for_llm_labels_is_one_the_generation_checks():
    catalog = toml.load(Path(__file__).parents[3] / "codegen" / "catalog.toml")

    assert label_json.ANNOTATIONS in catalog["added_fields"]["Label"]


def test_the_objects_are_downloaded_by_rounds(kili, api, mocker):
    project(api)
    mocker.patch.object(label_json, "OBJECTS_PER_DOWNLOAD_ROUND", 2)
    storage = Storage(mocker, {url(f"label-{index}"): {"n": index} for index in range(5)})
    reader = LabelJsonReader(
        kili.graphql, storage.http_client, "project-1", labels_root(LabelFields.json_response)
    )
    rows = ({"jsonResponse": "{}", "jsonResponseUrl": url(f"label-{index}")} for index in range(5))

    read = reader.read(rows)

    assert next(read) == {"jsonResponse": {"n": 0}}
    assert len(storage.urls) == 2  # the first round only
    assert [row["jsonResponse"]["n"] for row in read] == [1, 2, 3, 4]
