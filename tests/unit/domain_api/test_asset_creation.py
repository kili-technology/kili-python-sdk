"""The `create_*` methods of the assets namespace."""

import json
import re
import struct
import zlib
from unittest.mock import call

import pytest
import requests
from typeguard import TypeCheckError

from kili.adapters.http_client import HttpClient
from kili.domain_api.assets import (
    BatchImportError,
    ImportValidationError,
    MimeTypeError,
    UploadFromLocalDataForbiddenError,
)
from kili.domain_api.common import asset_import_checks
from kili.domain_api.models import Asset
from kili.exceptions import GraphQLError, MutationOutcomeUnknownError, NotFound

PROJECT = "project-1"
FOLDER = f"projects/{PROJECT}/assets"
STORAGE = "https://storage.test/"
FILES = "http://kili.test/api/label/v2/files"

ARRAY_OF = {
    "create_image": "content_array",
    "create_layered_image": "layers_array",
    "create_video_native": "content_array",
    "create_video_frame": "json_content_array",
    "create_geospatial": "layer_arrays",
    "create_pdf": "content_array",
    "create_text": "content_array",
    "create_rich_text": "json_content_array",
    "create_audio": "content_array",
}

RICH_TEXT = [
    {"children": [{"id": "1", "text": "Hello ", "bold": True}, {"id": "2", "text": "you"}]}
]
TILES = "https://tiles.test/{z}/{x}/{y}.png"


@pytest.fixture(autouse=True)
def no_storage(kili, mocker):
    """No test reaches a real storage: an upload a test did not prepare fails."""
    kili.http_client = mocker.Mock(spec=HttpClient)
    kili.http_client.put.side_effect = AssertionError("The test did not prepare the storage.")


class Bucket:
    """Stands in for the storage the files of the assets are uploaded to.

    It keeps what it is sent, by path, and answers 200, or what the test said, in order: a
    status, or an error to raise.
    """

    def __init__(self, mocker, kili, answers=()):
        self.files = {}
        self.headers = {}
        self.urls = []
        self._answers = list(answers)
        self.http_client = mocker.Mock(spec=HttpClient)
        self.http_client.put.side_effect = self._put
        kili.http_client = self.http_client

    def _put(self, url, data=None, headers=None, **_):
        self.urls.append(url)
        answer = self._answers.pop(0) if self._answers else 200
        if isinstance(answer, BaseException):
            raise answer
        response = requests.Response()
        response.status_code = answer
        if answer == 200:
            path = url[len(STORAGE) :].split("?")[0]
            self.files[path] = data
            self.headers[path] = headers
        return response


def signed_url(path):
    return f"{STORAGE}{path}?signature=s&id={path}"


def backend(api, input_type, *, licensed=True, in_project=()):
    """A project of the given type, in an API that creates every asset it is sent."""
    api.answer("projects", [{"id": PROJECT, "inputType": input_type}])
    api.answer(
        "viewer",
        {
            "id": "user-1",
            "organization": {"id": "organization-1", "license": {"uploadLocalData": licensed}},
        },
    )
    api.answer(
        "filterExistingAssets",
        lambda variables: [
            external_id for external_id in variables["externalIds"] if external_id in in_project
        ],
    )
    api.answer(
        "createUploadBucketSignedUrls",
        lambda variables: [signed_url(path) for path in variables["filePaths"]],
    )
    api.answer(
        "appendManyAssets",
        lambda variables: [
            {"id": asset_id, "externalId": external_id}
            for asset_id, external_id in zip(
                variables["data"]["idArray"], variables["data"]["externalIDArray"], strict=False
            )
        ],
    )
    api.answer("appendManyAssetsAsynchronously", {"id": "notification-1"})
    api.answer("notifications", [{"id": "notification-1", "status": "SUCCESS"}])


def sent(api, root_field="appendManyAssets"):
    """The data of the only mutation sent."""
    (variables,) = api.variables_of(root_field)
    assert variables["where"] == {"id": PROJECT}
    return variables["data"]


def local_file(tmp_path, name, data=b"data"):
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return str(path)


def png(width=4, height=4):
    def chunk(kind, data):
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    rows = b"".join(b"\x00" + bytes((width + 7) // 8) for _ in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 1, 0, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


def test_images_given_by_url_are_created_in_one_mutation(kili, api, mocker):
    backend(api, "IMAGE")
    bucket = Bucket(mocker, kili)

    assets = kili.assets.create_image(
        project_id=PROJECT,
        content_array=["https://example.com/1.png", "https://example.com/2.png"],
        external_id_array=["image-1", "image-2"],
        json_metadata_array=[{"camera": "front"}, {}],
        is_honeypot_array=[False, True],
    )

    assert all(isinstance(asset, Asset) for asset in assets)
    assert [asset.external_id for asset in assets] == ["image-1", "image-2"]
    assert sent(api) == {
        "contentArray": ["https://example.com/1.png", "https://example.com/2.png"],
        "externalIDArray": ["image-1", "image-2"],
        "idArray": [asset.id for asset in assets],
        "isHoneypotArray": [False, True],
        "jsonContentArray": ["", ""],
        "jsonMetadataArray": ['{"camera": "front"}', "{}"],
    }
    assert len(set(sent(api)["idArray"])) == 2
    # no file of this machine is sent: the license is not asked, nothing is uploaded
    assert api.root_fields == ["projects", "filterExistingAssets", "appendManyAssets"]
    assert bucket.urls == []


def test_one_asset_is_given_without_arrays(kili, api):
    backend(api, "IMAGE")

    (asset,) = kili.assets.create_image(
        project_id=PROJECT,
        content="https://example.com/1.png",
        external_id="image-1",
        json_metadata={"camera": "front"},
        is_honeypot=True,
    )

    assert asset.external_id == "image-1"
    assert sent(api)["contentArray"] == ["https://example.com/1.png"]
    assert sent(api)["jsonMetadataArray"] == ['{"camera": "front"}']
    assert sent(api)["isHoneypotArray"] == [True]


def test_an_asset_without_external_id_gets_a_random_one(kili, api):
    backend(api, "IMAGE")

    first, second = kili.assets.create_image(
        project_id=PROJECT, content_array=["https://example.com/1.png"] * 2
    )

    assert first.external_id and second.external_id and first.external_id != second.external_id
    assert sent(api)["externalIDArray"] == [first.external_id, second.external_id]
    # an external id the caller did not choose cannot be the one of another asset
    assert "filterExistingAssets" not in api.root_fields


@pytest.mark.parametrize("method", ARRAY_OF)
def test_a_call_that_gives_no_asset_is_refused(kili, api, method):
    with pytest.raises(ValueError, match=f"`{ARRAY_OF[method]}`|layer_arrays"):
        getattr(kili.assets, method)(project_id=PROJECT)

    assert api.requests == []


@pytest.mark.parametrize("method", ARRAY_OF)
def test_an_empty_array_does_nothing_and_warns(kili, api, method):
    argument = ARRAY_OF[method]

    with pytest.warns(UserWarning, match=f"'{method}' did nothing .* is empty: {argument}"):
        assets = getattr(kili.assets, method)(project_id=PROJECT, **{argument: []})

    assert assets == []
    assert api.requests == []


@pytest.mark.parametrize(
    ("method", "arguments"),
    [
        ("create_image", {"content": "https://example.com/1.png", "external_id_array": ["a"]}),
        ("create_image", {"is_honeypot": True, "content_array": ["https://example.com/1.png"]}),
        ("create_layered_image", {"layers": [{"path": "a.png"}], "layers_array": []}),
        (
            "create_video_native",
            {"content": "https://example.com/1.mp4", "processing_parameters_array": [{}]},
        ),
        ("create_video_frame", {"external_id": "a", "json_content_array": [["f.png"]]}),
        ("create_geospatial", {"layer_array": [{"path": TILES}], "json_metadata_array": [{}]}),
        ("create_pdf", {"json_metadata": {}, "content_array": ["https://example.com/1.pdf"]}),
        ("create_text", {"content": "a", "content_array": ["b"]}),
        ("create_rich_text", {"json_content": RICH_TEXT, "external_id_array": ["a"]}),
        ("create_audio", {"content": "https://example.com/1.mp3", "is_honeypot_array": [True]}),
    ],
)
def test_one_asset_given_with_arrays_is_refused(kili, api, method, arguments):
    with pytest.raises(ValueError, match="not both"):
        getattr(kili.assets, method)(project_id=PROJECT, **arguments)

    assert api.requests == []


@pytest.mark.parametrize(
    ("argument", "values"),
    [
        ("external_id_array", ["a"]),
        ("json_metadata_array", [{}, {}, {}]),
        ("is_honeypot_array", [True]),
    ],
)
def test_an_array_that_does_not_have_one_item_per_asset_is_refused(kili, api, argument, values):
    with pytest.raises(ValueError, match=f"`{argument}` has {len(values)} item.* 2"):
        kili.assets.create_image(
            project_id=PROJECT,
            content_array=["https://example.com/1.png", "https://example.com/2.png"],
            **{argument: values},
        )

    assert api.requests == []


def test_a_metadata_that_is_not_json_is_refused_before_any_request(kili, api):
    with pytest.raises(ValueError, match="Invalid json_metadata"):
        kili.assets.create_pdf(
            project_id=PROJECT,
            content="https://example.com/1.pdf",
            json_metadata={"score": float("nan")},
        )

    assert api.requests == []


@pytest.mark.parametrize(
    ("method", "arguments"),
    [
        ("create_image", {"content": {"url": "https://example.com/1.png"}}),
        ("create_image", {"content_array": "https://example.com/1.png"}),
        ("create_layered_image", {"layers": [{"name": "a layer without path"}]}),
        ("create_video_native", {"content": "a.mp4", "processing_parameters": {"fps": 25}}),
        ("create_video_frame", {"json_content": "https://example.com/1.png"}),
        ("create_geospatial", {"layer_array": [{"path": TILES, "epsg": "EPSG2154"}]}),
        ("create_rich_text", {"json_content": "Hello"}),
        ("create_pdf", {"content": "https://example.com/1.pdf", "id_array": ["an-id"]}),
    ],
)
def test_an_argument_of_another_type_is_refused(kili, method, arguments):
    with pytest.raises((TypeCheckError, TypeError)):
        getattr(kili.assets, method)(project_id=PROJECT, **arguments)


def test_a_project_that_is_not_found_is_told(kili, api):
    api.answer("projects", [])

    with pytest.raises(NotFound, match="project-1"):
        kili.assets.create_image(project_id=PROJECT, content="https://example.com/1.png")

    assert api.root_fields == ["projects"]


@pytest.mark.parametrize(
    ("method", "arguments", "input_type", "advice"),
    [
        ("create_image", {"content": "https://example.com/1.png"}, "PDF", "assets.create_pdf`"),
        ("create_layered_image", {"layers": [{"path": "a.tif"}]}, "VIDEO", "create_video_native`"),
        ("create_video_native", {"content": "https://example.com/1.mp4"}, "IMAGE", "create_image`"),
        ("create_video_frame", {"json_content": ["f.png"]}, "TEXT", "create_rich_text`"),
        ("create_geospatial", {"layer_array": [{"path": TILES}]}, "AUDIO", "create_audio`"),
        ("create_pdf", {"content": "https://example.com/1.pdf"}, "GEOSPATIAL", "geospatial`"),
        ("create_text", {"content": "Hello"}, "VIDEO", "create_video_frame`"),
        ("create_rich_text", {"json_content": RICH_TEXT}, "PDF", "assets.create_pdf`"),
        ("create_audio", {"content": "https://example.com/1.mp3"}, "LLM_RLHF", "No `create_"),
    ],
)
def test_a_project_of_another_type_is_refused(kili, api, method, arguments, input_type, advice):
    backend(api, input_type)

    with pytest.raises(ImportValidationError) as raised:
        getattr(kili.assets, method)(project_id=PROJECT, **arguments)

    message = str(raised.value)
    assert f"`kili.assets.{method}` creates assets in" in message
    assert f"the type of project {PROJECT} is {input_type}" in message
    assert advice in message
    assert api.root_fields == ["projects"]


def test_an_empty_content_is_refused(kili, api):
    backend(api, "IMAGE")

    with pytest.raises(ImportValidationError, match="empty content .*number 1.*'image-2'"):
        kili.assets.create_image(
            project_id=PROJECT,
            content_array=["https://example.com/1.png", ""],
            external_id_array=["image-1", "image-2"],
        )

    assert api.root_fields == ["projects"]


def test_urls_and_local_files_in_one_call_are_refused(kili, api, tmp_path):
    backend(api, "IMAGE")

    with pytest.raises(ImportValidationError, match="hosted data and local files"):
        kili.assets.create_image(
            project_id=PROJECT,
            content_array=["https://example.com/1.png", local_file(tmp_path, "2.png", png())],
        )

    assert api.root_fields == ["projects"]


@pytest.mark.parametrize(
    "content", ["https://example.com/document.pdf?version=2", "./document.PDF"]
)
def test_an_extension_the_project_does_not_take_is_refused(kili, api, content):
    backend(api, "IMAGE")

    with pytest.raises(ImportValidationError) as raised:
        kili.assets.create_image(project_id=PROJECT, content=content, external_id="image-1")

    assert "File extension '.pdf' is not allowed for IMAGE projects" in str(raised.value)
    assert "(asset external_id='image-1'). Allowed extensions: .bmp, .gif" in str(raised.value)
    assert api.root_fields == ["projects"]


def test_a_local_file_that_does_not_exist_is_refused_before_anything_is_sent(
    kili, api, mocker, tmp_path
):
    backend(api, "IMAGE")
    bucket = Bucket(mocker, kili)
    missing = str(tmp_path / "missing.png")

    with pytest.raises(FileNotFoundError, match=re.escape(f"file {missing} does not exist")):
        kili.assets.create_image(
            project_id=PROJECT, content_array=[local_file(tmp_path, "1.png", png()), missing]
        )

    assert api.root_fields == ["projects"]
    assert bucket.urls == []


def test_a_local_file_of_unknown_type_is_refused(kili, api, tmp_path):
    backend(api, "PDF")

    with pytest.raises(MimeTypeError, match="mime type of the asset .* has not been found"):
        kili.assets.create_pdf(project_id=PROJECT, content=local_file(tmp_path, "document"))

    assert api.root_fields == ["projects"]


def test_a_local_file_of_a_type_the_project_does_not_take_is_refused(kili, api, tmp_path):
    backend(api, "TEXT")

    with pytest.raises(MimeTypeError, match="is text/csv and does not correspond"):
        kili.assets.create_text(project_id=PROJECT, content=local_file(tmp_path, "table.csv"))

    assert api.root_fields == ["projects"]


def test_local_files_are_refused_when_the_license_forbids_uploads(kili, api, mocker, tmp_path):
    backend(api, "IMAGE", licensed=False)
    bucket = Bucket(mocker, kili)

    with pytest.raises(UploadFromLocalDataForbiddenError, match="Cannot upload content"):
        kili.assets.create_image(project_id=PROJECT, content=local_file(tmp_path, "1.png", png()))

    assert api.root_fields == ["projects", "viewer"]
    assert bucket.urls == []


def test_a_user_without_organization_cannot_upload_local_files(kili, api, tmp_path):
    backend(api, "TEXT")
    api.answer("viewer", {"id": "user-1", "organization": None})

    with pytest.raises(UploadFromLocalDataForbiddenError):
        kili.assets.create_text(project_id=PROJECT, content="Hello")


def test_external_ids_given_twice_or_already_in_the_project_are_left_out(kili, api):
    backend(api, "IMAGE", in_project=["known"])

    with pytest.warns(UserWarning) as caught:
        assets = kili.assets.create_image(
            project_id=PROJECT,
            content_array=[f"https://example.com/{index}.png" for index in range(5)],
            external_id_array=["twice", "known", "new-1", "twice", "new-2"],
        )

    messages = [str(warning.message) for warning in caught]
    assert (
        "The following input assets have been ignored because of duplicated external_id: twice"
        in messages
    )
    assert (
        "The following assets were not imported because their external_id are already in the"
        " project: known" in messages
    )
    # both are reported at the call of the method, several calls above the code that warns
    assert {warning.filename for warning in caught} == {__file__}
    assert [asset.external_id for asset in assets] == ["new-1", "new-2"]
    assert api.variables_of("filterExistingAssets") == [
        {"projectId": PROJECT, "externalIds": ["known", "new-1", "new-2"]}
    ]
    assert sent(api)["contentArray"] == ["https://example.com/2.png", "https://example.com/4.png"]


def test_many_external_ids_already_in_the_project_are_counted(kili, api):
    known = [f"known-{index}" for index in range(21)]
    backend(api, "IMAGE", in_project=known)

    with pytest.warns(UserWarning, match="21 assets were not imported because their external_id"):
        assets = kili.assets.create_image(
            project_id=PROJECT,
            content_array=["https://example.com/1.png"] * 22,
            external_id_array=[*known, "new"],
        )

    assert [asset.external_id for asset in assets] == ["new"]


def test_assets_whose_external_ids_are_all_in_the_project_are_refused(kili, api):
    backend(api, "IMAGE", in_project=["a", "b"])

    with pytest.raises(ImportValidationError, match="all given external_ids already exist"):
        kili.assets.create_image(
            project_id=PROJECT,
            content_array=["https://example.com/1.png", "https://example.com/2.png"],
            external_id_array=["a", "b"],
        )

    assert "appendManyAssets" not in api.root_fields


def test_the_external_ids_in_the_project_are_asked_a_thousand_at_a_time(kili, api):
    backend(api, "IMAGE")
    external_ids = [f"image-{index}" for index in range(1001)]

    assets = kili.assets.create_image(
        project_id=PROJECT,
        content_array=["https://example.com/1.png"] * 1001,
        external_id_array=external_ids,
    )

    asked = [variables["externalIds"] for variables in api.variables_of("filterExistingAssets")]
    assert asked == [external_ids[:1000], external_ids[1000:]]
    assert [asset.external_id for asset in assets] == external_ids


def test_assets_are_created_a_hundred_at_a_time_in_the_order_given(kili, api):
    backend(api, "IMAGE")
    external_ids = [f"image-{index}" for index in range(250)]

    assets = kili.assets.create_image(
        project_id=PROJECT,
        content_array=[f"https://example.com/{index}.png" for index in range(250)],
        external_id_array=external_ids,
    )

    batches = [variables["data"] for variables in api.variables_of("appendManyAssets")]
    assert [len(batch["contentArray"]) for batch in batches] == [100, 100, 50]
    assert [external_id for batch in batches for external_id in batch["externalIDArray"]] == (
        external_ids
    )
    assert batches[2]["contentArray"][0] == "https://example.com/200.png"
    assert [asset.external_id for asset in assets] == external_ids
    assert [asset.id for asset in assets] == [
        asset_id for batch in batches for asset_id in batch["idArray"]
    ]


def test_a_batch_whose_outcome_is_unknown_stops_the_import_and_names_its_assets(kili, api):
    backend(api, "IMAGE")

    def fail_on_second_batch(variables):
        if len(api.variables_of("appendManyAssets")) == 2:
            raise MutationOutcomeUnknownError("appendManyAssets", requests.ConnectionError("reset"))
        return [{"id": asset_id, "externalId": None} for asset_id in variables["data"]["idArray"]]

    api.answer("appendManyAssets", fail_on_second_batch)
    external_ids = [f"image-{index}" for index in range(250)]

    with pytest.raises(MutationOutcomeUnknownError) as raised:
        kili.assets.create_image(
            project_id=PROJECT,
            content_array=["https://example.com/1.png"] * 250,
            external_id_array=external_ids,
        )

    assert raised.value.external_ids == external_ids[100:200]
    assert raised.value.index is None
    assert isinstance(raised.value.__cause__, requests.ConnectionError)
    assert len(api.variables_of("appendManyAssets")) == 2


def test_an_asset_the_api_did_not_create_is_left_out_with_a_warning(kili, api):
    backend(api, "IMAGE")
    api.answer(
        "appendManyAssets",
        lambda variables: [{"id": variables["data"]["idArray"][1], "externalId": "image-2"}],
    )

    with pytest.warns(UserWarning, match="already in the project: image-1$"):
        assets = kili.assets.create_image(
            project_id=PROJECT,
            content_array=["https://example.com/1.png", "https://example.com/2.png"],
            external_id_array=["image-1", "image-2"],
        )

    assert [asset.external_id for asset in assets] == ["image-2"]


def test_a_batch_the_api_refuses_for_its_external_ids_creates_nothing(kili, api):
    backend(api, "IMAGE")
    api.raise_on(
        "appendManyAssets",
        GraphQLError({"message": "[duplicatedExternalId] All the external ids already exist"}),
    )

    with pytest.warns(UserWarning, match="already in the project: image-1"):
        assets = kili.assets.create_image(
            project_id=PROJECT, content="https://example.com/1.png", external_id="image-1"
        )

    assert assets == []


def test_another_error_of_the_api_is_raised(kili, api):
    backend(api, "IMAGE")
    api.raise_on("appendManyAssets", GraphQLError({"message": "[forbidden] Not a member"}))

    with pytest.raises(GraphQLError, match="forbidden"):
        kili.assets.create_image(project_id=PROJECT, content="https://example.com/1.png")


def test_a_batch_the_api_refuses_is_located(kili, api):
    backend(api, "IMAGE")
    calls = []

    def answer(variables):
        data = variables["data"]
        calls.append(len(data["idArray"]))
        if len(calls) == 2:
            raise GraphQLError({"message": "[forbidden] Not a member"})
        return [{"id": asset_id, "externalId": asset_id} for asset_id in data["idArray"]]

    api.answer("appendManyAssets", answer)

    with pytest.raises(GraphQLError, match="at index 100: .*forbidden"):
        kili.assets.create_image(
            project_id=PROJECT,
            content_array=[f"https://example.com/{index}.png" for index in range(150)],
        )

    assert calls == [100, 50]


def test_an_upload_the_api_gives_no_url_for_is_refused(kili, api, mocker, tmp_path):
    backend(api, "IMAGE")
    bucket = Bucket(mocker, kili)
    api.answer("createUploadBucketSignedUrls", [])

    with pytest.raises(GraphQLError, match=r"0 upload URL\(s\) for 1 file\(s\)"):
        kili.assets.create_image(project_id=PROJECT, content=local_file(tmp_path, "1.png", png()))

    assert bucket.urls == []
    assert "appendManyAssets" not in api.root_fields


def test_a_small_local_image_is_uploaded_then_created(kili, api, mocker, tmp_path):
    backend(api, "IMAGE")
    bucket = Bucket(mocker, kili)
    image = png()

    (asset,) = kili.assets.create_image(
        project_id=PROJECT,
        content=local_file(tmp_path, "1.png", image),
        external_id="image-1",
        is_honeypot=True,
    )

    path = f"{FOLDER}/{asset.id}/content"
    assert bucket.files == {path: image}
    assert bucket.headers[path] == {"Content-type": "image/png"}
    assert bucket.urls == [f"{STORAGE}{path}?signature=s"]
    assert sent(api)["contentArray"] == [signed_url(path)]
    assert sent(api)["isHoneypotArray"] == [True]
    assert api.root_fields == [
        "projects",
        "viewer",
        "filterExistingAssets",
        "createUploadBucketSignedUrls",
        "appendManyAssets",
    ]


def test_an_image_kili_processes_is_handed_over_and_awaited(kili, api, mocker, tmp_path):
    backend(api, "IMAGE")
    bucket = Bucket(mocker, kili)
    statuses = iter(["PENDING", "PENDING", "SUCCESS"])
    api.answer("notifications", lambda _: [{"id": "notification-1", "status": next(statuses)}])
    sleep = mocker.patch("kili.domain_api.common.asset_import_session.time.sleep")

    (asset,) = kili.assets.create_image(
        project_id=PROJECT,
        content=local_file(tmp_path, "scan.tif"),
        external_id="scan",
        json_metadata={"site": 3},
    )

    path = f"{FOLDER}/{asset.id}/content"
    assert bucket.headers[path] == {"Content-type": "image/tiff"}
    assert sent(api, "appendManyAssetsAsynchronously") == {
        "contentArray": [signed_url(path)],
        "externalIDArray": ["scan"],
        "idArray": [asset.id],
        "jsonMetadataArray": ['{"site": 3}'],
        "uploadType": "TILED_IMAGE",
    }
    assert asset.external_id == "scan"
    assert api.variables_of("notifications") == [{"where": {"id": "notification-1"}}] * 3
    assert sleep.call_args_list == [call(1), call(2)]
    assert "appendManyAssets" not in api.root_fields


def test_the_end_of_a_processing_is_asked_less_and_less_often(kili, api, mocker, tmp_path):
    backend(api, "IMAGE")
    Bucket(mocker, kili)
    statuses = iter(["PENDING"] * 7 + ["SUCCESS"])
    api.answer("notifications", lambda _: [{"id": "notification-1", "status": next(statuses)}])
    sleep = mocker.patch("kili.domain_api.common.asset_import_session.time.sleep")

    kili.assets.create_image(project_id=PROJECT, content=local_file(tmp_path, "scan.tif"))

    assert [waited.args[0] for waited in sleep.call_args_list] == [1, 2, 4, 8, 16, 16, 16]


def test_the_processing_is_not_awaited_when_asked_not_to(kili, api, mocker, tmp_path):
    backend(api, "IMAGE")
    Bucket(mocker, kili)

    (asset,) = kili.assets.create_image(
        project_id=PROJECT,
        content=local_file(tmp_path, "scan.jp2"),
        wait_until_availability=False,
    )

    assert sent(api, "appendManyAssetsAsynchronously")["idArray"] == [asset.id]
    assert "notifications" not in api.root_fields


@pytest.mark.parametrize(
    ("notifications", "message"),
    [
        ([{"id": "notification-1", "status": "FAILURE"}], "Some assets were not imported"),
        ([], "notification-1, is not found"),
    ],
)
def test_a_processing_that_fails_is_told(kili, api, mocker, tmp_path, notifications, message):
    backend(api, "IMAGE")
    Bucket(mocker, kili)
    api.answer("notifications", notifications)

    with pytest.raises(BatchImportError, match=message):
        kili.assets.create_image(project_id=PROJECT, content=local_file(tmp_path, "scan.tif"))


def test_every_processing_is_awaited_once_all_the_batches_are_sent(kili, api, mocker, tmp_path):
    backend(api, "IMAGE")
    Bucket(mocker, kili)
    handed_over = iter(range(1, 3))
    api.answer(
        "appendManyAssetsAsynchronously", lambda _: {"id": f"notification-{next(handed_over)}"}
    )
    api.answer(
        "notifications",
        lambda variables: [{"id": variables["where"]["id"], "status": "SUCCESS"}],
    )
    scans = [local_file(tmp_path, f"{index}.tif") for index in range(101)]

    assets = kili.assets.create_image(project_id=PROJECT, content_array=scans)

    assert len(assets) == 101
    assert api.root_fields.count("appendManyAssetsAsynchronously") == 2
    assert api.root_fields[-3:] == [
        "appendManyAssetsAsynchronously",
        "notifications",
        "notifications",
    ]
    assert api.variables_of("notifications") == [
        {"where": {"id": "notification-1"}},
        {"where": {"id": "notification-2"}},
    ]


def test_small_images_are_created_and_the_others_handed_over_in_one_call(
    kili, api, mocker, tmp_path
):
    backend(api, "IMAGE")
    Bucket(mocker, kili)
    contents = [
        local_file(tmp_path, "small.png", png()),
        local_file(tmp_path, "wide.png", png(width=10_000, height=1)),
        local_file(tmp_path, "unreadable.png", b"not an image"),
        local_file(tmp_path, "scan.tiff"),
        local_file(tmp_path, "other.png", png()),
    ]

    assets = kili.assets.create_image(
        project_id=PROJECT,
        content_array=contents,
        external_id_array=["small", "wide", "unreadable", "scan", "other"],
    )

    assert sent(api)["externalIDArray"] == ["small", "other"]
    assert sent(api, "appendManyAssetsAsynchronously")["externalIDArray"] == [
        "wide",
        "unreadable",
        "scan",
    ]
    assert [asset.external_id for asset in assets] == [
        "small",
        "wide",
        "unreadable",
        "scan",
        "other",
    ]
    assert [asset.id for asset in assets] == [
        sent(api)["idArray"][0],
        *sent(api, "appendManyAssetsAsynchronously")["idArray"],
        sent(api)["idArray"][1],
    ]


def test_a_heavy_image_is_handed_over(kili, api, mocker, tmp_path, monkeypatch):
    backend(api, "IMAGE")
    Bucket(mocker, kili)
    monkeypatch.setattr(asset_import_checks, "LARGE_IMAGE_BYTES", 10)

    kili.assets.create_image(project_id=PROJECT, content=local_file(tmp_path, "1.png", png()))

    assert sent(api, "appendManyAssetsAsynchronously")["uploadType"] == "TILED_IMAGE"


def test_an_image_kili_processes_cannot_be_a_honeypot(kili, api, mocker, tmp_path):
    backend(api, "IMAGE")
    bucket = Bucket(mocker, kili)

    with pytest.raises(ImportValidationError, match="'scan' cannot be created as a honeypot"):
        kili.assets.create_image(
            project_id=PROJECT,
            content_array=[local_file(tmp_path, "1.png", png()), local_file(tmp_path, "2.tif")],
            external_id_array=["small", "scan"],
            is_honeypot_array=[False, True],
        )

    assert bucket.urls == []
    assert "appendManyAssets" not in api.root_fields


def test_an_image_of_a_geospatial_project_is_processed_as_a_geospatial_one(
    kili, api, mocker, tmp_path
):
    backend(api, "GEOSPATIAL")
    bucket = Bucket(mocker, kili)

    (asset,) = kili.assets.create_image(
        project_id=PROJECT, content=local_file(tmp_path, "area.tif")
    )

    path = f"{FOLDER}/{asset.id}/content.tif"
    assert list(bucket.files) == [path]
    data = sent(api, "appendManyAssetsAsynchronously")
    assert (data["contentArray"], data["uploadType"]) == ([signed_url(path)], "GEO_SATELLITE")


def test_the_layers_of_an_image_are_uploaded_and_handed_over(kili, api, mocker, tmp_path):
    backend(api, "IMAGE")
    bucket = Bucket(mocker, kili)

    (asset,) = kili.assets.create_layered_image(
        project_id=PROJECT,
        layers=[
            {"path": local_file(tmp_path, "visible.tif", b"visible"), "name": "Visible"},
            {"path": local_file(tmp_path, "infrared.png", b"infrared")},
        ],
        external_id="scan",
        json_metadata={"site": 3},
    )

    folder = f"{FOLDER}/{asset.id}/content"
    assert bucket.files == {f"{folder}/0": b"visible", f"{folder}/1": b"infrared"}
    assert bucket.headers[f"{folder}/1"] == {"Content-type": "image/png"}
    assert sent(api, "appendManyAssetsAsynchronously") == {
        "multiLayerContentArray": [
            [
                {"url": signed_url(f"{folder}/0"), "name": "Visible"},
                {"url": signed_url(f"{folder}/1")},
            ]
        ],
        "jsonContentArray": [""],
        "externalIDArray": ["scan"],
        "idArray": [asset.id],
        "jsonMetadataArray": ['{"site": 3}'],
        "uploadType": "TILED_IMAGE",
    }
    assert api.root_fields == [
        "projects",
        "viewer",
        "filterExistingAssets",
        "createUploadBucketSignedUrls",
        "appendManyAssetsAsynchronously",
        "notifications",
    ]


def test_several_layered_images_are_handed_over_without_waiting(kili, api, mocker, tmp_path):
    backend(api, "GEOSPATIAL")
    bucket = Bucket(mocker, kili)
    layer = local_file(tmp_path, "layer.tif")

    first, second = kili.assets.create_layered_image(
        project_id=PROJECT,
        layers_array=[[{"path": layer}, {"path": layer}], [{"path": layer}]],
        external_id_array=["first", "second"],
        wait_until_availability=False,
    )

    assert sorted(bucket.files) == sorted(
        [
            f"{FOLDER}/{first.id}/content/0.tif",
            f"{FOLDER}/{first.id}/content/1.tif",
            f"{FOLDER}/{second.id}/content/0.tif",
        ]
    )
    data = sent(api, "appendManyAssetsAsynchronously")
    assert data["uploadType"] == "GEO_SATELLITE"
    assert [[layer["url"] for layer in layers] for layers in data["multiLayerContentArray"]] == [
        [
            signed_url(f"{FOLDER}/{first.id}/content/0.tif"),
            signed_url(f"{FOLDER}/{first.id}/content/1.tif"),
        ],
        [signed_url(f"{FOLDER}/{second.id}/content/0.tif")],
    ]
    assert "notifications" not in api.root_fields


@pytest.mark.parametrize(
    ("layers", "error", "message"),
    [
        ([], ImportValidationError, "empty list of layers"),
        ([{"path": "https://example.com/layer.tif"}], ImportValidationError, "is a URL"),
        ([{"path": "/nowhere/layer.tif"}], FileNotFoundError, "file /nowhere/layer.tif does not"),
        ([{"path": "/nowhere/layer.mp4"}], ImportValidationError, "File extension '.mp4'"),
    ],
)
def test_the_layers_of_an_image_are_checked_before_anything_is_sent(
    kili, api, layers, error, message
):
    backend(api, "IMAGE")

    with pytest.raises(error, match=message):
        kili.assets.create_layered_image(project_id=PROJECT, layers=layers)

    assert api.root_fields == ["projects"]


def test_a_geospatial_asset_served_by_tile_servers_is_created_at_once(kili, api, mocker):
    backend(api, "GEOSPATIAL", licensed=False)
    bucket = Bucket(mocker, kili)

    (asset,) = kili.assets.create_geospatial(
        project_id=PROJECT,
        layer_array=[
            {"path": TILES, "name": "Streets"},
            {
                "path": "https://tiles.test/wms",
                "bounds": [[0.0, 1.0], [2.0, 3.0]],
                "epsg": "EPSG4326",
            },
        ],
        external_id="area",
    )

    data = sent(api)
    assert data["contentArray"] == [""]
    assert json.loads(data["jsonContentArray"][0]) == [
        {
            "bounds": None,
            "epsg": "EPSG3857",
            "name": "Streets",
            "tileLayerUrl": TILES,
            "useClassicCoordinates": False,
            "isBaseLayer": False,
        },
        {
            "bounds": [[0.0, 1.0], [2.0, 3.0]],
            "epsg": "EPSG4326",
            "name": None,
            "tileLayerUrl": "https://tiles.test/wms",
            "useClassicCoordinates": False,
            "isBaseLayer": False,
        },
    ]
    assert (asset.id, asset.external_id) == (data["idArray"][0], "area")
    # nothing of this machine is sent
    assert api.root_fields == ["projects", "filterExistingAssets", "appendManyAssets"]
    assert bucket.urls == []


def test_the_local_layers_of_a_geospatial_asset_are_uploaded_and_handed_over(
    kili, api, mocker, tmp_path
):
    backend(api, "GEOSPATIAL")
    bucket = Bucket(mocker, kili)

    local, mixed, served = kili.assets.create_geospatial(
        project_id=PROJECT,
        layer_arrays=[
            [{"path": local_file(tmp_path, "area.tif"), "name": "Area"}],
            [{"path": local_file(tmp_path, "zone.jp2")}, {"path": TILES, "name": "Streets"}],
            [{"path": TILES}],
        ],
        external_id_array=["local", "mixed", "served"],
    )

    assert sorted(bucket.files) == sorted(
        [f"{FOLDER}/{local.id}/content/0.tif", f"{FOLDER}/{mixed.id}/content/0.tif"]
    )
    processed = sent(api, "appendManyAssetsAsynchronously")
    assert processed["externalIDArray"] == ["local", "mixed"]
    assert processed["uploadType"] == "GEO_SATELLITE"
    assert processed["multiLayerContentArray"] == [
        [{"url": signed_url(f"{FOLDER}/{local.id}/content/0.tif"), "name": "Area"}],
        [{"url": signed_url(f"{FOLDER}/{mixed.id}/content/0.tif")}],
    ]
    assert processed["jsonContentArray"][0] == "[]"
    assert [layer["name"] for layer in json.loads(processed["jsonContentArray"][1])] == ["Streets"]
    assert "contentArray" not in processed
    assert sent(api)["externalIDArray"] == ["served"]
    assert served.id == sent(api)["idArray"][0]


def test_the_bounds_and_projection_of_a_local_layer_are_not_used(kili, api, mocker, tmp_path):
    backend(api, "GEOSPATIAL")
    Bucket(mocker, kili)

    with pytest.warns(UserWarning) as caught:
        kili.assets.create_geospatial(
            project_id=PROJECT,
            layer_array=[
                {
                    "path": local_file(tmp_path, "area.tif"),
                    "bounds": [[0.0, 1.0], [2.0, 3.0]],
                    "epsg": "EPSG4326",
                }
            ],
        )

    messages = [str(warning.message) for warning in caught]
    assert "Custom bounds are not yet supported for local layers." in messages
    assert "Forced epsg are not yet supported for local layers." in messages
    assert {warning.filename for warning in caught} == {__file__}


def test_a_geospatial_asset_without_layer_is_refused(kili, api):
    backend(api, "GEOSPATIAL")

    with pytest.raises(ImportValidationError, match="empty list of layers"):
        kili.assets.create_geospatial(project_id=PROJECT, layer_arrays=[[{"path": TILES}], []])

    assert api.root_fields == ["projects"]


def test_videos_are_handed_over_with_their_processing_parameters(kili, api):
    backend(api, "VIDEO")
    metadata = {"camera": "front", "processingParameters": {"framesPlayedPerSecond": 10}}

    first, second = kili.assets.create_video_native(
        project_id=PROJECT,
        content_array=["https://example.com/1.mp4", "https://example.com/2.mp4"],
        processing_parameters_array=[
            {"number_of_frames": 50, "start_time": 1.5},
            {"frames_played_per_second": 25, "should_keep_native_frame_rate": True},
        ],
        external_id_array=["video-1", "video-2"],
        json_metadata_array=[metadata, {}],
    )

    data = sent(api, "appendManyAssetsAsynchronously")
    assert data["contentArray"] == ["https://example.com/1.mp4", "https://example.com/2.mp4"]
    assert data["uploadType"] == "NATIVE_VIDEO"
    assert data["idArray"] == [first.id, second.id]
    assert [json.loads(item) for item in data["jsonMetadataArray"]] == [
        {
            "camera": "front",
            "processingParameters": {
                "numberOfFrames": 50,
                "startTime": 1.5,
                "shouldUseNativeVideo": True,
            },
        },
        {
            "processingParameters": {
                "framesPlayedPerSecond": 25,
                "shouldKeepNativeFrameRate": True,
                "shouldUseNativeVideo": True,
            }
        },
    ]
    # the metadata given are left as they are
    assert metadata == {"camera": "front", "processingParameters": {"framesPlayedPerSecond": 10}}
    assert "viewer" not in api.root_fields


def test_a_video_without_processing_parameters_keeps_the_ones_of_its_metadata(kili, api):
    backend(api, "VIDEO")

    kili.assets.create_video_native(
        project_id=PROJECT,
        content_array=["https://example.com/1.mp4", "https://example.com/2.mp4"],
        json_metadata_array=[{"processingParameters": {"framesPlayedPerSecond": 10}}, {"a": 1}],
    )

    data = sent(api, "appendManyAssetsAsynchronously")
    assert [json.loads(item) for item in data["jsonMetadataArray"]] == [
        {"processingParameters": {"framesPlayedPerSecond": 10}},
        {"a": 1, "processingParameters": {}},
    ]
    assert data["uploadType"] == "NATIVE_VIDEO"


def test_videos_to_cut_into_frames_are_handed_over_apart(kili, api, mocker, tmp_path):
    backend(api, "VIDEO")
    bucket = Bucket(mocker, kili)
    videos = [local_file(tmp_path, f"{index}.mp4") for index in range(3)]

    assets = kili.assets.create_video_native(
        project_id=PROJECT,
        content_array=videos,
        processing_parameters_array=[
            {},
            {"should_use_native_video": False, "frames_played_per_second": 5},
            {},
        ],
        external_id_array=["native-1", "frames", "native-2"],
    )

    native, frames = (
        variables["data"] for variables in api.variables_of("appendManyAssetsAsynchronously")
    )
    assert (native["uploadType"], native["externalIDArray"]) == (
        "NATIVE_VIDEO",
        ["native-1", "native-2"],
    )
    assert (frames["uploadType"], frames["externalIDArray"]) == ("FRAME_VIDEO", ["frames"])
    assert json.loads(frames["jsonMetadataArray"][0]) == {
        "processingParameters": {
            "shouldUseNativeVideo": False,
            "framesPlayedPerSecond": 5,
            "shouldKeepNativeFrameRate": False,
        }
    }
    assert [asset.external_id for asset in assets] == ["native-1", "frames", "native-2"]
    assert frames["contentArray"] == [signed_url(f"{FOLDER}/{assets[1].id}/content")]
    assert bucket.headers[f"{FOLDER}/{assets[1].id}/content"] == {"Content-type": "video/mp4"}


def test_a_transport_stream_is_created_at_once(kili, api, mocker, tmp_path):
    backend(api, "VIDEO")
    Bucket(mocker, kili)

    stream, video = kili.assets.create_video_native(
        project_id=PROJECT,
        content_array=[local_file(tmp_path, "stream.TS"), local_file(tmp_path, "video.mp4")],
    )

    assert sent(api)["idArray"] == [stream.id]
    assert sent(api)["contentArray"] == [signed_url(f"{FOLDER}/{stream.id}/content")]
    assert json.loads(sent(api)["jsonMetadataArray"][0]) == {"processingParameters": {}}
    assert sent(api, "appendManyAssetsAsynchronously")["idArray"] == [video.id]


@pytest.mark.parametrize(
    "arguments",
    [
        {"processing_parameters": {"should_use_native_video": False}},
        {"json_metadata": {"processingParameters": {"shouldKeepNativeFrameRate": False}}},
    ],
)
def test_a_transport_stream_is_played_as_it_is(kili, api, arguments):
    backend(api, "VIDEO")

    with pytest.raises(ImportValidationError, match="'stream' is a transport stream"):
        kili.assets.create_video_native(
            project_id=PROJECT,
            content="https://example.com/stream.ts?token=1",
            external_id="stream",
            **arguments,
        )

    assert api.root_fields == ["projects"]


@pytest.mark.parametrize(
    "parameters",
    [
        {"frames_played_per_second": 25},
        {"should_keep_native_frame_rate": False},
        {"frames_played_per_second": 25, "should_use_native_video": True},
    ],
)
def test_a_video_played_as_a_video_keeps_its_frame_rate(kili, api, parameters):
    with pytest.raises(ValueError, match="keeps its own frame rate"):
        kili.assets.create_video_native(
            project_id=PROJECT,
            content="https://example.com/1.mp4",
            processing_parameters=parameters,
        )

    assert api.requests == []


def test_a_video_is_created_from_the_urls_of_its_frames(kili, api, mocker):
    backend(api, "VIDEO", licensed=False)
    bucket = Bucket(mocker, kili)
    frames = ["https://example.com/frame-1.png", "https://example.com/frame-2.png"]

    (asset,) = kili.assets.create_video_frame(
        project_id=PROJECT,
        json_content=frames,
        processing_parameters={"frames_played_per_second": 25},
        external_id="video",
        json_metadata={"camera": "front"},
        is_honeypot=True,
    )

    path = f"{FOLDER}/{asset.id}/jsonContent"
    assert list(bucket.files) == [path]
    assert json.loads(bucket.files[path]) == {"0": frames[0], "1": frames[1]}
    assert bucket.headers[path] == {"Content-type": "text/plain; charset=utf-8"}
    data = sent(api)
    assert data["contentArray"] == [""]
    assert data["jsonContentArray"] == [signed_url(path)]
    assert data["isHoneypotArray"] == [True]
    assert json.loads(data["jsonMetadataArray"][0]) == {
        "camera": "front",
        "processingParameters": {
            "framesPlayedPerSecond": 25,
            "shouldUseNativeVideo": False,
            "shouldKeepNativeFrameRate": False,
        },
    }
    assert "viewer" not in api.root_fields


def test_the_local_frames_of_a_video_are_uploaded_one_video_per_mutation(
    kili, api, mocker, tmp_path
):
    backend(api, "VIDEO")
    bucket = Bucket(mocker, kili)
    videos = [
        [
            local_file(tmp_path, f"{video}/{frame}.png", f"{video}-{frame}".encode())
            for frame in (0, 1)
        ]
        for video in ("a", "b")
    ]

    first, second = kili.assets.create_video_frame(
        project_id=PROJECT, json_content_array=videos, external_id_array=["a", "b"]
    )

    assert bucket.files[f"{FOLDER}/{first.id}/frame/1"] == b"a-1"
    assert bucket.headers[f"{FOLDER}/{second.id}/frame/0"] == {"Content-type": "image/png"}
    # the list of the frames names them by the URL Kili serves them at
    assert json.loads(bucket.files[f"{FOLDER}/{second.id}/jsonContent"]) == {
        "0": f"{FILES}?id={FOLDER}/{second.id}/frame/0",
        "1": f"{FILES}?id={FOLDER}/{second.id}/frame/1",
    }
    batches = [variables["data"] for variables in api.variables_of("appendManyAssets")]
    assert [batch["idArray"] for batch in batches] == [[first.id], [second.id]]
    assert batches[0]["jsonContentArray"] == [signed_url(f"{FOLDER}/{first.id}/jsonContent")]
    assert json.loads(batches[0]["jsonMetadataArray"][0]) == {"processingParameters": {}}


@pytest.mark.parametrize(
    ("frames", "error", "message"),
    [
        ([], ImportValidationError, "empty list of frames"),
        (["https://example.com/1.png", "/nowhere/2.png"], ImportValidationError, "one way or"),
        (["/nowhere/1.png"], FileNotFoundError, "file /nowhere/1.png does not exist"),
    ],
)
def test_the_frames_of_a_video_are_checked_before_anything_is_sent(
    kili, api, frames, error, message
):
    backend(api, "VIDEO")

    with pytest.raises(error, match=message):
        kili.assets.create_video_frame(project_id=PROJECT, json_content=frames)

    assert api.root_fields == ["projects"]


def test_a_video_given_by_its_frames_cannot_be_played_as_a_video(kili, api):
    with pytest.raises(ValueError, match="`should_use_native_video` cannot be true"):
        kili.assets.create_video_frame(
            project_id=PROJECT,
            json_content=["https://example.com/1.png"],
            processing_parameters={"should_use_native_video": True},
        )

    assert api.requests == []


def test_pdfs_are_created_from_urls_or_from_local_files(kili, api, mocker, tmp_path):
    backend(api, "PDF")
    bucket = Bucket(mocker, kili)

    (hosted,) = kili.assets.create_pdf(
        project_id=PROJECT, content="https://example.com/document.pdf", is_honeypot=True
    )
    first, second = kili.assets.create_pdf(
        project_id=PROJECT,
        content_array=[
            local_file(tmp_path, "1.pdf", b"one"),
            local_file(tmp_path, "2.pdf", b"two"),
        ],
        json_metadata_array=[{"source": "scan"}, {"source": "export"}],
    )

    created_hosted, created_local = (
        variables["data"] for variables in api.variables_of("appendManyAssets")
    )
    assert created_hosted["contentArray"] == ["https://example.com/document.pdf"]
    assert (created_hosted["idArray"], created_hosted["isHoneypotArray"]) == ([hosted.id], [True])
    assert bucket.files == {
        f"{FOLDER}/{first.id}/content": b"one",
        f"{FOLDER}/{second.id}/content": b"two",
    }
    assert bucket.headers[f"{FOLDER}/{first.id}/content"] == {"Content-type": "application/pdf"}
    assert created_local["contentArray"] == [
        signed_url(f"{FOLDER}/{first.id}/content"),
        signed_url(f"{FOLDER}/{second.id}/content"),
    ]
    assert created_local["jsonMetadataArray"] == ['{"source": "scan"}', '{"source": "export"}']


def test_texts_are_uploaded_as_files(kili, api, mocker):
    backend(api, "TEXT")
    bucket = Bucket(mocker, kili)

    # a dot in a text starts no extension
    first, second = kili.assets.create_text(
        project_id=PROJECT,
        content_array=["Un texte accentué. Fin", "Another one"],
        external_id_array=["text-1", "text-2"],
    )

    path = f"{FOLDER}/{first.id}/content"
    assert bucket.files[path] == "Un texte accentué. Fin".encode()
    assert bucket.headers[path] == {"Content-type": "text/plain; charset=utf-8"}
    assert sent(api)["contentArray"] == [
        signed_url(path),
        signed_url(f"{FOLDER}/{second.id}/content"),
    ]
    assert api.root_fields == [
        "projects",
        "viewer",
        "filterExistingAssets",
        "createUploadBucketSignedUrls",
        "appendManyAssets",
    ]


def test_text_files_are_uploaded_or_read_from_their_url(kili, api, mocker, tmp_path):
    backend(api, "TEXT")
    bucket = Bucket(mocker, kili)

    (local,) = kili.assets.create_text(
        project_id=PROJECT, content=local_file(tmp_path, "1.txt", b"a file")
    )
    (hosted,) = kili.assets.create_text(project_id=PROJECT, content="https://example.com/2.txt")

    assert bucket.files == {f"{FOLDER}/{local.id}/content": b"a file"}
    created_local, created_hosted = (
        variables["data"] for variables in api.variables_of("appendManyAssets")
    )
    assert created_local["contentArray"] == [signed_url(f"{FOLDER}/{local.id}/content")]
    assert created_hosted["contentArray"] == ["https://example.com/2.txt"]
    assert created_hosted["idArray"] == [hosted.id]
    # the license is asked for the file of this machine only
    assert api.root_fields.count("viewer") == 1


@pytest.mark.parametrize(
    ("second", "error", "message"),
    [
        ("https://example.com/2.txt", ImportValidationError, "hosted data and local files"),
        ("A text", FileNotFoundError, "file A text does not exist"),
    ],
)
def test_text_files_are_not_mixed_with_texts_or_urls(kili, api, tmp_path, second, error, message):
    backend(api, "TEXT")

    with pytest.raises(error, match=message):
        kili.assets.create_text(
            project_id=PROJECT, content_array=[local_file(tmp_path, "1.txt"), second]
        )

    assert api.root_fields == ["projects"]


def test_a_text_file_of_another_type_is_refused(kili, api, tmp_path):
    backend(api, "TEXT")

    with pytest.raises(ImportValidationError, match="File extension '.md' is not allowed for TEXT"):
        kili.assets.create_text(project_id=PROJECT, content=local_file(tmp_path, "notes.md"))


def test_rich_texts_are_uploaded_as_json(kili, api, mocker):
    backend(api, "TEXT", licensed=False)
    bucket = Bucket(mocker, kili)
    other = [{"children": [{"id": "1", "text": "Other"}]}]

    first, second = kili.assets.create_rich_text(
        project_id=PROJECT,
        json_content_array=[RICH_TEXT, other],
        external_id_array=["greeting", "other"],
        is_honeypot_array=[True, False],
    )

    assert json.loads(bucket.files[f"{FOLDER}/{first.id}/jsonContent"]) == RICH_TEXT
    assert json.loads(bucket.files[f"{FOLDER}/{second.id}/jsonContent"]) == other
    assert bucket.headers[f"{FOLDER}/{first.id}/jsonContent"] == {
        "Content-type": "text/plain; charset=utf-8"
    }
    data = sent(api)
    assert data["contentArray"] == ["", ""]
    assert data["jsonContentArray"] == [
        signed_url(f"{FOLDER}/{first.id}/jsonContent"),
        signed_url(f"{FOLDER}/{second.id}/jsonContent"),
    ]
    assert data["isHoneypotArray"] == [True, False]
    assert "viewer" not in api.root_fields


def test_one_rich_text_is_given_by_its_nodes(kili, api, mocker):
    backend(api, "TEXT")
    bucket = Bucket(mocker, kili)

    (asset,) = kili.assets.create_rich_text(
        project_id=PROJECT, json_content=RICH_TEXT, external_id="greeting"
    )

    assert json.loads(bucket.files[f"{FOLDER}/{asset.id}/jsonContent"]) == RICH_TEXT
    assert asset.external_id == "greeting"


def test_a_rich_text_without_node_is_refused(kili, api):
    backend(api, "TEXT")

    with pytest.raises(ImportValidationError, match="empty json_content"):
        kili.assets.create_rich_text(project_id=PROJECT, json_content=[])

    assert api.root_fields == ["projects"]


def test_audios_are_created_from_urls_or_from_local_files(kili, api, mocker, tmp_path):
    backend(api, "AUDIO")
    bucket = Bucket(mocker, kili)

    (hosted,) = kili.assets.create_audio(
        project_id=PROJECT, content="https://example.com/sound.mp3", external_id="hosted"
    )
    (local,) = kili.assets.create_audio(
        project_id=PROJECT, content_array=[local_file(tmp_path, "sound.wav", b"wave")]
    )

    created_hosted, created_local = (
        variables["data"] for variables in api.variables_of("appendManyAssets")
    )
    assert created_hosted["contentArray"] == ["https://example.com/sound.mp3"]
    assert (hosted.id, hosted.external_id) == (created_hosted["idArray"][0], "hosted")
    assert bucket.files == {f"{FOLDER}/{local.id}/content": b"wave"}
    # the platform names the type of a WAV file one way or the other: the API takes both
    assert bucket.headers[f"{FOLDER}/{local.id}/content"]["Content-type"] in (
        "audio/x-wav",
        "audio/wav",
    )
    assert created_local["contentArray"] == [signed_url(f"{FOLDER}/{local.id}/content")]


def test_an_audio_that_is_neither_a_url_nor_a_file_is_refused(kili, api):
    backend(api, "AUDIO")

    with pytest.raises(FileNotFoundError, match="file sound.mp3 does not exist"):
        kili.assets.create_audio(project_id=PROJECT, content="sound.mp3")


def test_upload_urls_are_asked_thirty_at_a_time(kili, api, mocker, tmp_path):
    backend(api, "PDF")
    bucket = Bucket(mocker, kili)
    documents = [local_file(tmp_path, f"{index}.pdf", str(index).encode()) for index in range(31)]

    assets = kili.assets.create_pdf(project_id=PROJECT, content_array=documents)

    asked = [
        variables["filePaths"] for variables in api.variables_of("createUploadBucketSignedUrls")
    ]
    assert [len(paths) for paths in asked] == [30, 1]
    assert asked[1] == [f"{FOLDER}/{assets[30].id}/content"]
    assert [bucket.files[f"{FOLDER}/{asset.id}/content"] for asset in assets] == [
        str(index).encode() for index in range(31)
    ]


def test_an_upload_is_tried_again_on_a_failure_that_may_not_last(kili, api, mocker, tmp_path):
    backend(api, "PDF")
    mocker.patch("tenacity.nap.time.sleep")
    bucket = Bucket(mocker, kili, answers=[requests.ConnectionError("reset"), 503, 200])

    (asset,) = kili.assets.create_pdf(project_id=PROJECT, content=local_file(tmp_path, "1.pdf"))

    assert len(bucket.urls) == 3
    assert bucket.files == {f"{FOLDER}/{asset.id}/content": b"data"}
    assert sent(api)["idArray"] == [asset.id]


def test_an_upload_that_keeps_failing_stops_the_import(kili, api, mocker, tmp_path):
    backend(api, "PDF")
    mocker.patch("tenacity.nap.time.sleep")
    bucket = Bucket(mocker, kili, answers=[503, 503, 503])

    with pytest.raises(requests.HTTPError):
        kili.assets.create_pdf(project_id=PROJECT, content=local_file(tmp_path, "1.pdf"))

    assert len(bucket.urls) == 3
    assert "appendManyAssets" not in api.root_fields


def test_an_upload_the_storage_refuses_is_not_tried_again(kili, api, mocker, tmp_path):
    backend(api, "PDF")
    bucket = Bucket(mocker, kili, answers=[403])

    with pytest.raises(requests.HTTPError):
        kili.assets.create_pdf(project_id=PROJECT, content=local_file(tmp_path, "1.pdf"))

    assert len(bucket.urls) == 1
    assert "appendManyAssets" not in api.root_fields


def test_an_upload_to_azure_says_what_kind_of_blob_it_sends(kili, api, mocker, tmp_path):
    backend(api, "PDF")
    api.answer(
        "createUploadBucketSignedUrls",
        lambda variables: [
            f"https://account.blob.core.windows.net/{path}?sig=s&id={path}"
            for path in variables["filePaths"]
        ],
    )
    http_client = mocker.Mock(spec=HttpClient)
    answer = requests.Response()
    answer.status_code = 201
    http_client.put.return_value = answer
    kili.http_client = http_client

    (asset,) = kili.assets.create_pdf(project_id=PROJECT, content=local_file(tmp_path, "1.pdf"))

    http_client.put.assert_called_once_with(
        f"https://account.blob.core.windows.net/{FOLDER}/{asset.id}/content?sig=s",
        data=b"data",
        headers={"Content-type": "application/pdf", "x-ms-blob-type": "BlockBlob"},
    )
