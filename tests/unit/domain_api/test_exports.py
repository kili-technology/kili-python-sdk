"""The exports namespace."""

import io
import json
import logging
import sys
import warnings
import zipfile
from pathlib import Path
from typing import Any, Optional

import pandas as pd
import pytest
import requests
from PIL import Image
from typeguard import TypeCheckError

from kili.adapters.http_client import HttpClient
from kili.domain_api.enums import LabelType
from kili.domain_api.exports import (
    AssetFileDownloadError,
    ExportNamespace,
    NoCompatibleJobError,
    NotCompatibleInputType,
    NotCompatibleOptions,
    NotExportableAssetError,
)
from kili.domain_api.fields import AssetFields, LabelFields
from kili.exceptions import GraphQLError, NotFound

BOX_JOB = {
    "content": {"categories": {"A": {"children": [], "name": "A"}}, "input": "radio"},
    "instruction": "Boxes",
    "isChild": False,
    "mlTask": "OBJECT_DETECTION",
    "required": 0,
    "tools": ["rectangle"],
}
POLYGON_JOB = {**BOX_JOB, "instruction": "Polygons", "tools": ["polygon"]}
POINT_JOB = {**BOX_JOB, "instruction": "Points", "tools": ["marker"]}
FILE_JOB = {"instruction": "Report", "isChild": False, "mlTask": "FILE", "required": 0}
AUTHOR = {"id": "user-1", "email": "ada@kili.test", "firstname": "Ada", "lastname": "Lovelace"}
PAGE_1 = {"pageNumber": 1, "width": 600, "height": 800, "rotation": 0}
PAGE_2 = {"pageNumber": 2, "width": 1000, "height": 2000, "rotation": 0}
PAGE_SIZES_NOTE = (
    "Left out, with their page sizes not stored in Kili (2 assets). Kili stores the page sizes of"
    " a PDF when it is first opened: open each of these assets once in Kili, then export again."
    "\n- pdf-unsized\n- pdf-partial\n"
)
RESOLUTION_NOTE = (
    "Left out, with no stored resolution (1 asset). An asset's resolution is stored when it is"
    " first opened in Kili: open these assets, then export again.\n- unsized\n"
)
NOT_CONVERTED_NOTE = (
    "Left out, as Kili could not convert their labels to this format (1 asset). Contact Kili"
    " support with the name of this project and these assets.\n- unreadable\n"
)
KILI_LOGGER = "kili.domain_api.common.export_kili"
DEPRECATED_YOLO_METHODS = ["yolo_v4", "yolo_v5", "yolo_v7", "yolo_v8"]
FILE_EXPORTS = ["kili", "raw", "coco", "yolo", *DEPRECATED_YOLO_METHODS, "pascal_voc", "geojson"]


def png(width: int = 20, height: int = 10) -> tuple[bytes, str]:
    """An image as a storage serves it: its bytes and its content type."""
    content = io.BytesIO()
    Image.new("RGB", (width, height), (200, 30, 30)).save(content, format="PNG")
    return content.getvalue(), "image/png"


class Answers:
    """One of the answers a storage gives in turn to the requests for a URL."""

    def __init__(self, answer: Any) -> None:
        self.answer = answer


def in_turn(*answers: Any) -> list[Answers]:
    """The answers of a storage to the successive requests for a URL, the last one repeated."""
    return [Answers(answer) for answer in answers]


class Storage:
    """Stands in for the storage the files are downloaded from.

    A file is the bytes and the content type of a URL, a value served as JSON, an HTTP status
    that refuses the request, or an error raised in place of a response.
    """

    def __init__(self, mocker, kili, files: Optional[dict[str, Any]] = None) -> None:
        self.files = files or {}
        self.downloads: list[str] = []
        self.heads: list[str] = []
        self.http_client = mocker.Mock(spec=HttpClient)
        self.http_client.get.side_effect = self._get
        self.http_client.head.side_effect = self._head
        kili.http_client = self.http_client

    def _get(self, url, **_):
        self.downloads.append(url)
        return self._response(url)

    def _head(self, url, **_):
        self.heads.append(url)
        return self._response(url)

    def _response(self, url):
        answer = self.files[url]
        if isinstance(answer, list) and answer and isinstance(answer[0], Answers):
            answer = answer.pop(0).answer if len(answer) > 1 else answer[0].answer
        if isinstance(answer, BaseException):
            raise answer
        response = requests.Response()
        response.url = url
        if isinstance(answer, int):
            response.status_code = answer
            content = b""
        else:
            response.status_code = 200
            content, content_type = (
                answer
                if isinstance(answer, tuple)
                else (json.dumps(answer).encode(), "application/json")
            )
            response.headers["content-type"] = content_type
        response._content = content  # pylint: disable=protected-access
        response._content_consumed = True  # pylint: disable=protected-access
        return response


def rectangle(x_0: float, y_0: float, x_1: float, y_1: float) -> list[dict]:
    return [{"x": x_0, "y": y_1}, {"x": x_0, "y": y_0}, {"x": x_1, "y": y_0}, {"x": x_1, "y": y_1}]


def box(**more) -> dict:
    return {
        "boundingPoly": [{"normalizedVertices": rectangle(0.1, 0.2, 0.5, 0.4)}],
        "categories": [{"name": "A"}],
        "children": {},
        "mid": "box",
        "type": "rectangle",
        **more,
    }


def boxes(*annotations: dict) -> dict:
    """A jsonResponse with boxes, one when none is given."""
    return {"BOX_JOB": {"annotations": list(annotations) or [box()]}}


def label(json_response: Optional[dict] = None, label_id: str = "label-1", **more) -> dict:
    """A label as the API returns it."""
    return {
        "id": label_id,
        "author": AUTHOR,
        "jsonResponse": json.dumps(boxes() if json_response is None else json_response),
        "jsonResponseUrl": None,
        "createdAt": "2026-12-04T10:00:00.000Z",
        "isLastForStep": True,
        "isLatestLabelForUser": True,
        "isSentBackToQueue": False,
        "labelType": "DEFAULT",
        "modelName": None,
        **more,
    }


def asset(external_id: str, labels: Any = None, field: str = "latestLabels", **more) -> dict:
    """An asset as the API returns it, with one label of a box when none is given."""
    return {
        "id": f"id-{external_id}",
        "externalId": external_id,
        "content": f"https://storage.test/{external_id}",
        "jsonContent": "",
        "jsonMetadata": "{}",
        "status": "LABELED",
        "pageResolutions": None,
        "resolution": {"width": 1000, "height": 500},
        field: [label()] if labels is None else labels,
        **more,
    }


def video_asset(external_id: str, **more) -> dict:
    frames = {"0": boxes(box(isKeyFrame=True)), "1": {}, "2": boxes(box(isKeyFrame=True))}
    return asset(external_id, [label(frames)], **more)


def pdf_asset(external_id: str, pages: list[int], page_resolutions) -> dict:
    """A PDF asset with one box over `pages`, a ring per page, as Kili stores it."""
    rings = [rectangle(0.1, 0.2, 0.5, 0.4) for _ in pages]
    annotation = {
        "annotations": [
            {
                "boundingPoly": [{"normalizedVertices": rings}],
                "boundingPolyPageNumberArray": pages,
                "pageNumberArray": pages,
                "polys": [{"normalizedVertices": rings}],
            }
        ],
        "categories": [{"name": "A"}],
        "children": {},
        "content": "",
        "mid": f"box-{external_id}",
        "type": "rectangle",
    }
    return asset(
        external_id,
        [label(boxes(annotation))],
        resolution=None,
        pageResolutions=page_resolutions,
    )


def pdf_assets() -> list[dict]:
    return [
        pdf_asset("pdf-sized", [1, 2], [PAGE_1, PAGE_2]),
        pdf_asset("pdf-unsized", [1], None),
        pdf_asset("pdf-partial", [2], [PAGE_1]),
    ]


def backend(api, assets: list[dict], input_type: str = "IMAGE", jobs=None, **project) -> None:
    """Make the API hold one project, with these assets."""
    api.answer(
        "projects",
        [
            {
                "id": "project-1",
                "title": "Project",
                "description": "Its description",
                "inputType": input_type,
                "jsonInterface": json.dumps(
                    {"jobs": {"BOX_JOB": BOX_JOB} if jobs is None else jobs}
                ),
                "geospatialSettings": None,
                "dataConnections": [],
                "ontologyVersionNumber": None,
                **project,
            }
        ],
    )
    api.answer("countAssets", len(assets))
    api.answer_pages("assets", assets)


def members(archive: Path) -> dict[str, bytes]:
    """The files of an archive, by name."""
    with zipfile.ZipFile(archive) as file:
        return {name: file.read(name) for name in file.namelist() if not name.endswith("/")}


def exported(archive: Path) -> dict[str, Any]:
    """The assets of an archive in the Kili format, by the name of their file."""
    return {
        name[len("labels/") : -len(".json")]: json.loads(content)
        for name, content in members(archive).items()
        if name.startswith("labels/") and name.endswith(".json")
    }


def readme(archive: Path) -> str:
    return members(archive)["README.kili.txt"].decode()


def vertices_keys(value) -> set:
    """The keys holding pixel coordinates anywhere in `value`."""
    if isinstance(value, list):
        return set().union(*(vertices_keys(item) for item in value))
    if isinstance(value, dict):
        return {key for key in value if key == "vertices"}.union(
            *(vertices_keys(item) for item in value.values())
        )
    return set()


# The Kili format


def test_an_export_into_a_folder_returns_the_archive_written_in_it(kili, api, mocker, tmp_path):
    backend(api, [asset("image")])
    Storage(mocker, kili)

    archive = kili.exports.kili("project-1", tmp_path)

    assert archive.parent == tmp_path
    assert archive.is_file()
    assert sorted(members(archive)) == ["README.kili.txt", "labels/image.json"]


def test_kili_writes_a_file_per_asset_and_returns_the_archive(kili, api, mocker, tmp_path):
    backend(api, [asset("image 1", jsonMetadata='{"camera": "left"}')])
    Storage(mocker, kili)

    archive = kili.exports.kili("project-1", tmp_path / "out" / "export.zip")

    assert archive == tmp_path / "out" / "export.zip"
    assert sorted(members(archive)) == ["README.kili.txt", "labels/image_1.json"]
    assert exported(archive)["image_1"] == {
        "content": "https://storage.test/image 1",
        "externalId": "image 1",
        "id": "id-image 1",
        "jsonContent": "",
        "jsonMetadata": {"camera": "left"},
        "latestLabels": [
            {
                "author": {**AUTHOR, "name": "Ada Lovelace"},
                "createdAt": "2026-12-04T10:00:00.000Z",
                "isLastForStep": True,
                "isLatestLabelForUser": True,
                "isSentBackToQueue": False,
                "jsonResponse": {
                    "BOX_JOB": {
                        "annotations": [
                            {
                                "boundingPoly": [
                                    {
                                        "normalizedVertices": rectangle(0.1, 0.2, 0.5, 0.4),
                                        "vertices": rectangle(100, 100, 500, 200),
                                    }
                                ],
                                "categories": [{"name": "A"}],
                                "children": {},
                                "mid": "box",
                                "type": "rectangle",
                            }
                        ]
                    }
                },
                "labelType": "DEFAULT",
                "modelName": None,
            }
        ],
        "pageResolutions": None,
        "resolution": {"height": 500, "width": 1000},
        "status": "LABELED",
    }
    assert readme(archive).startswith(
        "Exported Labels from KILI\n=========================\n\n"
        "- Project name: Project\n"
        "- Project identifier: project-1\n"
        "- Project description: Its description\n"
    )
    assert "- Exported format: kili\n- Exported labels: latest_from_last_step\n" in readme(archive)
    assert api.root_fields == ["projects", "projects", "projects", "assets"]
    assert api.variables_of("assets") == [
        {
            "where": {"project": {"id": "project-1"}, "label": {"typeIn": ["DEFAULT", "REVIEW"]}},
            "first": 50,
            "skip": 0,
            "withGeospatialMetadata": False,
            "fromAnnotations": False,
        }
    ]


def test_the_archive_path_may_be_a_string_and_raw_is_the_kili_format(kili, api, mocker, tmp_path):
    backend(api, [asset("image")])
    Storage(mocker, kili)

    archive = kili.exports.raw("project-1", str(tmp_path / "export.zip"))

    assert archive == tmp_path / "export.zip"
    assert sorted(members(archive)) == ["README.kili.txt", "labels/image.json"]
    assert "- Exported format: kili\n" in readme(archive)


def test_kili_writes_all_the_assets_in_one_file(kili, api, mocker, tmp_path):
    backend(api, [asset("a"), asset("b")])
    Storage(mocker, kili)

    archive = kili.exports.kili("project-1", tmp_path / "export.zip", single_file=True)

    assert sorted(members(archive)) == ["README.kili.txt", "data.json"]
    assert [row["externalId"] for row in json.loads(members(archive)["data.json"])] == ["a", "b"]


def test_an_external_id_with_folders_gives_the_folders_of_its_file(kili, api, mocker, tmp_path):
    backend(api, [asset("day/photo 1.png")])
    Storage(mocker, kili)

    archive = kili.exports.kili("project-1", tmp_path / "export.zip")

    assert sorted(members(archive)) == ["README.kili.txt", "labels/day/photo_1.png.json"]


@pytest.mark.parametrize(
    ("normalized_coordinates", "pixels"), [(None, True), (False, True), (True, False)]
)
def test_kili_writes_pixel_coordinates_unless_asked_for_the_normalized_ones_alone(
    kili, api, mocker, tmp_path, normalized_coordinates, pixels
):
    backend(api, [asset("image")])
    Storage(mocker, kili)
    kwargs = (
        {} if normalized_coordinates is None else {"normalized_coordinates": normalized_coordinates}
    )

    archive = kili.exports.kili("project-1", tmp_path / "export.zip", **kwargs)

    ring = exported(archive)["image"]["latestLabels"][0]["jsonResponse"]["BOX_JOB"]["annotations"][
        0
    ]["boundingPoly"][0]
    assert ring["normalizedVertices"] == rectangle(0.1, 0.2, 0.5, 0.4)
    assert ("vertices" in ring) is pixels


@pytest.mark.parametrize("normalized_coordinates", [None, False])
def test_kili_in_pixels_leaves_out_a_pdf_without_its_page_sizes(
    kili, api, mocker, tmp_path, caplog, normalized_coordinates
):
    backend(api, pdf_assets(), input_type="PDF")
    Storage(mocker, kili)

    with caplog.at_level(logging.WARNING, logger=KILI_LOGGER):
        archive = kili.exports.kili(
            "project-1", tmp_path / "export.zip", normalized_coordinates=normalized_coordinates
        )

    labels = exported(archive)
    assert list(labels) == ["pdf-sized"]
    annotation = labels["pdf-sized"]["latestLabels"][0]["jsonResponse"]["BOX_JOB"]["annotations"][0]
    # each ring scaled with the size of its own page
    assert annotation["annotations"][0]["polys"][0]["vertices"] == [
        rectangle(60, 160, 300, 320),
        rectangle(100, 400, 500, 800),
    ]
    assert PAGE_SIZES_NOTE in readme(archive)
    messages = [record.getMessage() for record in caplog.records]
    assert any(m.startswith("Asset pdf-unsized left out of the export: ") for m in messages)
    assert any(m.startswith("Asset pdf-partial left out of the export: ") for m in messages)


def test_kili_in_normalized_coordinates_needs_no_page_size(kili, api, mocker, tmp_path):
    backend(api, pdf_assets(), input_type="PDF")
    Storage(mocker, kili)

    archive = kili.exports.kili("project-1", tmp_path / "export.zip", normalized_coordinates=True)

    assert sorted(exported(archive)) == ["pdf-partial", "pdf-sized", "pdf-unsized"]
    assert not vertices_keys(exported(archive))
    assert "Left out" not in readme(archive)


@pytest.mark.parametrize(("input_type", "an_asset"), [("IMAGE", asset), ("VIDEO", video_asset)])
def test_kili_in_pixels_leaves_out_an_asset_without_its_resolution(
    kili, api, mocker, tmp_path, caplog, input_type, an_asset
):
    backend(api, [an_asset("sized"), an_asset("unsized", resolution=None)], input_type=input_type)
    Storage(mocker, kili)

    with caplog.at_level(logging.WARNING, logger=KILI_LOGGER):
        archive = kili.exports.kili("project-1", tmp_path / "export.zip")

    assert list(exported(archive)) == ["sized"]
    assert vertices_keys(exported(archive)) == {"vertices"}
    assert RESOLUTION_NOTE in readme(archive)
    assert [record.getMessage() for record in caplog.records] == [
        "Asset unsized left out of the export: Image and video labels export with absolute"
        " coordinates requires the asset's resolution, which the asset does not hold. Open the"
        " asset once in Kili, or set its resolution with"
        " `kili.update_properties_in_assets(resolution_array=...)`, then export again."
    ]


@pytest.mark.parametrize(("input_type", "an_asset"), [("IMAGE", asset), ("VIDEO", video_asset)])
def test_kili_in_normalized_coordinates_needs_no_resolution(
    kili, api, mocker, tmp_path, input_type, an_asset
):
    backend(api, [an_asset("sized"), an_asset("unsized", resolution=None)], input_type=input_type)
    Storage(mocker, kili)

    archive = kili.exports.kili("project-1", tmp_path / "export.zip", normalized_coordinates=True)

    assert sorted(exported(archive)) == ["sized", "unsized"]
    assert not vertices_keys(exported(archive))


def test_kili_leaves_out_an_asset_whose_labels_it_cannot_read(kili, api, mocker, tmp_path, caplog):
    broken = box()
    broken["boundingPoly"][0]["normalizedVertices"][0] = {"x": 0.1}
    backend(api, [asset("sized"), asset("unreadable", [label(boxes(broken))])])
    Storage(mocker, kili)

    with caplog.at_level(logging.WARNING, logger=KILI_LOGGER):
        archive = kili.exports.kili("project-1", tmp_path / "export.zip")

    assert list(exported(archive)) == ["sized"]
    assert NOT_CONVERTED_NOTE in readme(archive)
    messages = [record.getMessage() for record in caplog.records]
    assert any(m.startswith("Asset unreadable left out of the export: ") for m in messages)


def test_the_frames_of_a_video_label_are_written_in_their_order(kili, api, mocker, tmp_path):
    frames = {str(index): boxes(box(isKeyFrame=True)) for index in range(11)}
    backend(api, [asset("clip", [label(frames)])], input_type="VIDEO")
    Storage(mocker, kili)

    archive = kili.exports.kili("project-1", tmp_path / "export.zip")

    json_response = exported(archive)["clip"]["latestLabels"][0]["jsonResponse"]
    assert list(json_response) == [str(index) for index in range(11)]


def test_kili_with_assets_archives_the_media_and_names_them_in_the_labels(
    kili, api, mocker, tmp_path
):
    backend(api, [asset("image 1"), asset("day/image 2")])
    storage = Storage(
        mocker,
        kili,
        {
            "https://storage.test/image 1": png(),
            "https://storage.test/day/image 2": (b"jpeg bytes", "image/jpeg"),
        },
    )

    archive = kili.exports.kili("project-1", tmp_path / "export.zip", with_assets=True)

    files = members(archive)
    assert sorted(files) == [
        "README.kili.txt",
        "assets/day/image 2.jpg",
        "assets/image 1.png",
        "labels/day/image_2.json",
        "labels/image_1.json",
    ]
    assert files["assets/image 1.png"] == png()[0]
    assert files["assets/day/image 2.jpg"] == b"jpeg bytes"
    assert exported(archive)["image_1"]["content"] == "assets/image 1.png"
    # with its folder: another asset may hold a media of the same name in another one
    assert exported(archive)["day/image_2"]["content"] == "assets/day/image 2.jpg"
    # the type of a file is asked before the file, once each
    assert sorted(storage.heads) == sorted(storage.downloads) == sorted(storage.files)
    assert api.root_fields.count("countAssets") == 1


def test_kili_with_assets_archives_the_frames_of_a_video_and_not_the_video(
    kili, api, mocker, tmp_path
):
    frames_url = "https://storage.test/clip/frames.json"
    backend(api, [video_asset("clip", jsonContent=frames_url)], input_type="VIDEO")
    storage = Storage(
        mocker,
        kili,
        {
            frames_url: {str(index): f"https://storage.test/frame-{index}" for index in range(3)},
            **{f"https://storage.test/frame-{index}": png() for index in range(3)},
        },
    )

    archive = kili.exports.kili("project-1", tmp_path / "export.zip", with_assets=True)

    assert sorted(members(archive)) == [
        "README.kili.txt",
        "assets/clip_1.jpg",
        "assets/clip_2.jpg",
        "assets/clip_3.jpg",
        "labels/clip.json",
    ]
    assert exported(archive)["clip"]["jsonContent"] == [
        "assets/clip_1.jpg",
        "assets/clip_2.jpg",
        "assets/clip_3.jpg",
    ]
    assert "https://storage.test/clip" not in storage.downloads
    assert api.variables_of("assets")[0]["first"] == 10


def test_a_left_out_asset_leaves_its_media_out_of_the_archive(kili, api, mocker, tmp_path):
    backend(api, [asset("sized"), asset("unsized", resolution=None)])
    Storage(
        mocker,
        kili,
        {"https://storage.test/sized": png(), "https://storage.test/unsized": png()},
    )

    archive = kili.exports.kili("project-1", tmp_path / "export.zip", with_assets=True)

    assert sorted(members(archive)) == ["README.kili.txt", "assets/sized.png", "labels/sized.json"]
    assert RESOLUTION_NOTE in readme(archive)


@pytest.mark.parametrize("left_out_first", [True, False])
def test_a_left_out_asset_keeps_the_media_an_exported_asset_shares(
    kili, api, mocker, tmp_path, left_out_first
):
    """Two assets with one external id share their downloaded media: the exported one keeps it."""
    sized, unsized = asset("x", id="id-sized"), asset("x", id="id-unsized", resolution=None)
    backend(api, [unsized, sized] if left_out_first else [sized, unsized])
    Storage(mocker, kili, {"https://storage.test/x": png()})

    archive = kili.exports.kili(
        "project-1", tmp_path / "export.zip", with_assets=True, single_file=True
    )

    files = members(archive)
    assert sorted(files) == ["README.kili.txt", "assets/x.png", "data.json"]
    assert [row["id"] for row in json.loads(files["data.json"])] == ["id-sized"]


def test_a_file_that_cannot_be_downloaded_fails_the_export_without_its_link(
    kili, api, mocker, tmp_path
):
    url = "https://storage.test/image?signature=secret"
    backend(api, [asset("image", content=url)])
    storage = Storage(mocker, kili, {url: 403})

    with pytest.raises(AssetFileDownloadError) as raised:
        kili.exports.kili("project-1", tmp_path / "export.zip", with_assets=True)

    assert (raised.value.asset_id, raised.value.file) == ("id-image", "content")
    assert "secret" not in str(raised.value)
    # a refusal that lasts is not tried again
    assert len(storage.downloads) == 1
    assert not (tmp_path / "export.zip").exists()


def test_a_download_that_fails_for_a_moment_is_tried_again(kili, api, mocker, tmp_path):
    mocker.patch("tenacity.nap.time.sleep")
    backend(api, [asset("image")])
    storage = Storage(
        mocker,
        kili,
        {"https://storage.test/image": in_turn(503, requests.ConnectionError("reset"), png())},
    )

    archive = kili.exports.kili("project-1", tmp_path / "export.zip", with_assets=True)

    assert members(archive)["assets/image.png"] == png()[0]
    # refused once, cut once, then served: its type, and the file
    assert len(storage.heads + storage.downloads) == 4


def test_a_download_that_keeps_failing_fails_the_export(kili, api, mocker, tmp_path):
    mocker.patch("tenacity.nap.time.sleep")
    backend(api, [asset("image")])
    Storage(mocker, kili, {"https://storage.test/image": 503})

    with pytest.raises(AssetFileDownloadError) as raised:
        kili.exports.kili("project-1", tmp_path / "export.zip", with_assets=True)

    assert raised.value.attempts == 3


def test_the_type_of_a_file_is_read_from_its_download_when_the_storage_refuses_to_tell(
    kili, api, mocker, tmp_path
):
    backend(api, [asset("image")])
    storage = Storage(mocker, kili, {"https://storage.test/image": png()})
    refused = requests.Response()
    refused.status_code = 403
    refused._content = b""  # pylint: disable=protected-access
    refused._content_consumed = True  # pylint: disable=protected-access
    storage.http_client.head.side_effect = lambda url, **_: refused

    archive = kili.exports.kili("project-1", tmp_path / "export.zip", with_assets=True)

    assert sorted(members(archive)) == ["README.kili.txt", "assets/image.png", "labels/image.json"]
    assert storage.downloads == ["https://storage.test/image"] * 2


def test_kili_with_assets_archives_the_file_of_a_rich_text(kili, api, mocker, tmp_path):
    url = "https://storage.test/text.json"
    transcription = {"TRANSCRIPTION": {"text": "Bonjour"}}
    backend(
        api,
        [asset("text", [label(transcription)], content="", jsonContent=url, resolution=None)],
        input_type="TEXT",
        jobs={"TRANSCRIPTION": {"mlTask": "TRANSCRIPTION", "required": 0, "isChild": False}},
    )
    Storage(mocker, kili, {url: {"children": []}})

    archive = kili.exports.kili("project-1", tmp_path / "export.zip", with_assets=True)

    files = members(archive)
    assert sorted(files) == ["README.kili.txt", "assets/text.json", "labels/text.json"]
    assert json.loads(files["assets/text.json"]) == {"children": []}
    assert exported(archive)["text"]["jsonContent"] == "assets/text.json"
    assert exported(archive)["text"]["latestLabels"][0]["jsonResponse"] == transcription


def test_kili_puts_the_files_of_file_jobs_beside_the_labels(kili, api, mocker, tmp_path):
    answer = {"REPORT": {"fileId": "file-1", "fileName": "report.pdf"}, **boxes()}
    backend(api, [asset("image 1", [label(answer)])], jobs={"BOX_JOB": BOX_JOB, "REPORT": FILE_JOB})
    api.answer("annotationFileUrl", "https://storage.test/files/file-1?signature=1")
    Storage(mocker, kili, {"https://storage.test/files/file-1?signature=1": (b"%PDF", "x/pdf")})

    archive = kili.exports.kili("project-1", tmp_path / "export.zip")

    files = members(archive)
    assert sorted(files) == [
        "README.kili.txt",
        "labels/image_1.json",
        "labels/image_1/REPORT_report.pdf",
    ]
    assert files["labels/image_1/REPORT_report.pdf"] == b"%PDF"
    assert exported(archive)["image_1"]["latestLabels"][0]["jsonResponse"]["REPORT"] == {
        "fileId": "file-1",
        "fileName": "report.pdf",
        "filePath": "labels/image_1/REPORT_report.pdf",
    }
    assert api.variables_of("annotationFileUrl") == [
        {"projectId": "project-1", "assetId": "id-image 1", "fileId": "file-1"}
    ]


def test_the_file_of_a_file_job_whose_name_climbs_stays_in_the_folder_of_its_asset(
    kili, api, mocker, tmp_path
):
    answer = {"REPORT": {"fileId": "file-1", "fileName": "../../../../report.pdf"}}
    backend(api, [asset("image", [label(answer)])], jobs={"REPORT": FILE_JOB})
    api.answer("annotationFileUrl", "https://storage.test/files/file-1")
    Storage(mocker, kili, {"https://storage.test/files/file-1": (b"%PDF", "x/pdf")})
    work = tmp_path / "work"
    work.mkdir()
    mocker.patch("tempfile.tempdir", str(work))

    archive = kili.exports.kili("project-1", tmp_path / "export.zip")

    assert members(archive)["labels/image/REPORT_report.pdf"] == b"%PDF"
    file_path = exported(archive)["image"]["latestLabels"][0]["jsonResponse"]["REPORT"]["filePath"]
    assert file_path == "labels/image/REPORT_report.pdf"
    # nothing was written beside the folder the export works in
    assert sorted(path.name for path in tmp_path.iterdir()) == ["export.zip", "work"]


def test_a_file_of_a_file_job_the_storage_does_not_hold_is_not_found(kili, api, mocker, tmp_path):
    answer = {"REPORT": {"fileId": "file-1", "fileName": "report.pdf"}}
    backend(api, [asset("image", [label(answer)])], jobs={"REPORT": FILE_JOB})
    api.answer("annotationFileUrl", "https://storage.test/files/file-1")
    Storage(mocker, kili, {"https://storage.test/files/file-1": 404})

    with pytest.raises(NotFound, match="file file-1 on asset id-image"):
        kili.exports.kili("project-1", tmp_path / "export.zip")


def test_kili_adds_the_pixels_of_a_geospatial_project_labeled_in_its_pixel_grid(
    kili, api, mocker, tmp_path, caplog
):
    layers = [{"width": 2000, "height": 1000}, {"width": 10, "height": 10}]
    backend(
        api,
        [
            asset("tile", geospatialExportMetadata=layers, resolution=None),
            asset("no layer", geospatialExportMetadata=None, resolution=None),
        ],
        input_type="GEOSPATIAL",
        geospatialSettings={"labelingCRSCode": "PIXEL"},
    )
    Storage(mocker, kili)

    with caplog.at_level(logging.WARNING, logger=KILI_LOGGER):
        archive = kili.exports.kili("project-1", tmp_path / "export.zip")

    labels = exported(archive)
    ring = labels["tile"]["latestLabels"][0]["jsonResponse"]["BOX_JOB"]["annotations"][0][
        "boundingPoly"
    ][0]
    # in the grid of the first layer, the one the labels are normalized against
    assert ring["vertices"] == rectangle(200, 200, 1000, 400)
    assert not vertices_keys(labels["no_layer"])
    assert [record.getMessage() for record in caplog.records] == [
        "Asset no layer has no recorded image dimensions: its labels carry no pixel coordinates"
    ]
    assert api.variables_of("assets")[0]["withGeospatialMetadata"] is True


# The labels and the assets an export takes


@pytest.mark.parametrize(
    ("export_type", "field"),
    [
        ("latest_from_last_step", "latestLabels"),
        ("latest", "latestLabel"),
        ("latest_from_all_steps", "labels"),
        ("normal", "labels"),
    ],
)
def test_the_export_type_chooses_the_labels_of_an_asset(
    kili, api, mocker, tmp_path, export_type, field
):
    labels = label() if field == "latestLabel" else [label()]
    backend(api, [asset("image", labels, field=field)])
    Storage(mocker, kili)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        archive = kili.exports.kili("project-1", tmp_path / "export.zip", export_type=export_type)

    assert field in exported(archive)["image"]
    assert f"  {field} {{" in api.documents_of("assets")[0].replace("    ", "  ")
    assert f"- Exported labels: {export_type}\n" in readme(archive)


@pytest.mark.parametrize("method", FILE_EXPORTS)
def test_every_format_exports_the_latest_labels_of_the_last_step_by_default(
    kili, api, mocker, tmp_path, method
):
    backend(api, [asset("image")])
    storage = Storage(mocker, kili, {"https://storage.test/image": png()})

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        archive = getattr(kili.exports, method)("project-1", tmp_path / "export.zip")

    assert "  latestLabels {" in api.documents_of("assets")[0].replace("    ", "  ")
    assert "- Exported labels: latest_from_last_step\n" in readme(archive)
    # the Kili format alone leaves the media where they are, unless asked
    assert bool(storage.downloads) is (method not in ("kili", "raw"))


@pytest.mark.parametrize("method", [name for name in FILE_EXPORTS if name != "geojson"])
@pytest.mark.parametrize(
    ("export_type", "field"),
    [("latest", "latestLabel"), ("latest_from_all_steps", "labels"), ("normal", "labels")],
)
def test_every_format_takes_the_export_types(
    kili, api, mocker, tmp_path, method, export_type, field
):
    labels = label() if field == "latestLabel" else [label()]
    backend(api, [asset("image", labels, field=field)])
    Storage(mocker, kili)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        archive = getattr(kili.exports, method)(
            "project-1", tmp_path / "export.zip", export_type=export_type, with_assets=False
        )

    assert f"  {field} {{" in api.documents_of("assets")[0].replace("    ", "  ")
    assert f"- Exported labels: {export_type}\n" in readme(archive)
    assert len(members(archive)) > 1


def test_the_latest_labels_of_all_the_steps_are_the_last_of_each_step(kili, api, mocker, tmp_path):
    labels = [
        label(label_id="replaced", isLastForStep=False),
        label(label_id="labeling", isLastForStep=True, createdAt="2026-12-05T10:00:00.000Z"),
        label(label_id="review", isLastForStep=True, labelType="REVIEW"),
    ]
    backend(
        api, [asset("image", labels, field="labels"), asset("old", [labels[0]], field="labels")]
    )
    Storage(mocker, kili)

    archive = kili.exports.kili(
        "project-1", tmp_path / "export.zip", export_type="latest_from_all_steps"
    )

    assert list(exported(archive)) == ["image"]
    assert [
        (row["createdAt"], row["labelType"]) for row in exported(archive)["image"]["labels"]
    ] == [("2026-12-05T10:00:00.000Z", "DEFAULT"), ("2026-12-04T10:00:00.000Z", "REVIEW")]


def test_the_labels_of_the_types_asked_are_the_ones_exported(kili, api, mocker, tmp_path):
    labels = [
        label(label_id="default"),
        label(label_id="prediction", labelType="PREDICTION", modelName="model-1"),
        label(label_id="inference", labelType="INFERENCE"),
    ]
    backend(
        api, [asset("image", labels, field="labels"), asset("other", labels[:1], field="labels")]
    )
    Storage(mocker, kili)

    archive = kili.exports.kili(
        "project-1",
        tmp_path / "export.zip",
        export_type="normal",
        label_type_in=[LabelType.PREDICTION, LabelType.INFERENCE],
    )

    # an asset without a label of these types is left out
    assert list(exported(archive)) == ["image"]
    assert [row["labelType"] for row in exported(archive)["image"]["labels"]] == [
        "PREDICTION",
        "INFERENCE",
    ]
    assert api.variables_of("assets")[0]["where"]["label"] == {
        "typeIn": ["PREDICTION", "INFERENCE"]
    }


def test_no_label_type_exports_no_label(kili, api, mocker, tmp_path):
    backend(api, [asset("image")])
    Storage(mocker, kili)

    archive = kili.exports.kili("project-1", tmp_path / "export.zip", label_type_in=[])

    assert sorted(members(archive)) == ["README.kili.txt"]
    assert api.variables_of("assets")[0]["where"]["label"] == {"typeIn": []}


def test_the_labels_sent_back_are_left_out_when_asked(kili, api, mocker, tmp_path):
    sent_back = label(label_id="sent-back", isSentBackToQueue=True)
    backend(api, [asset("kept", [label(), sent_back]), asset("sent back", [sent_back])])
    Storage(mocker, kili)

    with_them = kili.exports.kili("project-1", tmp_path / "with.zip")
    without_them = kili.exports.kili(
        "project-1", tmp_path / "without.zip", include_sent_back_labels=False
    )

    assert {name: len(row["latestLabels"]) for name, row in exported(with_them).items()} == {
        "kept": 2,
        "sent_back": 1,
    }
    assert {name: len(row["latestLabels"]) for name, row in exported(without_them).items()} == {
        "kept": 1
    }


def test_the_latest_label_sent_back_is_left_out_when_asked(kili, api, mocker, tmp_path):
    backend(
        api,
        [
            asset("kept", label(), field="latestLabel"),
            asset("sent back", label(isSentBackToQueue=True), field="latestLabel"),
            asset("no label", None, field="latestLabel", latestLabel=None),
        ],
    )
    Storage(mocker, kili)

    with pytest.warns(DeprecationWarning):
        archive = kili.exports.kili(
            "project-1",
            tmp_path / "export.zip",
            export_type="latest",
            include_sent_back_labels=False,
        )

    assert list(exported(archive)) == ["kept"]


def test_the_labels_of_an_llm_project_are_built_from_their_annotations(kili, api, mocker, tmp_path):
    grade = {
        "__typename": "ClassificationAnnotation",
        "id": "annotation-1",
        "job": "GRADE",
        "path": [],
        "labelId": "label-1",
        "annotationValue": {"categories": ["GOOD"]},
    }
    backend(
        api,
        [
            asset(
                "conversation", [label(jsonResponse="", annotationsScalar=[grade])], resolution=None
            )
        ],
        input_type="LLM_STATIC",
        jobs={"GRADE": {"mlTask": "CLASSIFICATION", "required": 0, "isChild": False}},
    )
    Storage(mocker, kili)

    archive = kili.exports.kili("project-1", tmp_path / "export.zip")

    exported_label = exported(archive)["conversation"]["latestLabels"][0]
    assert exported_label["jsonResponse"] == {"GRADE": {"categories": [{"name": "GOOD"}]}}
    assert "annotationsScalar" not in exported_label
    # the annotations are read in place of the URL, which the API refuses on such a project
    assert api.variables_of("assets")[0]["fromAnnotations"] is True
    assert "jsonResponseUrl @skip(if: $fromAnnotations)" in api.documents_of("assets")[0]


def test_the_pages_of_an_export_are_measured_under_the_name_their_failures_are_recorded_under(
    kili, api, mocker, tmp_path
):
    backend(api, [asset("image")])
    Storage(mocker, kili)
    measured = mocker.patch("kili.domain_api.common.export_fetch.query_page_sizer")
    measured.page_size.return_value = 50
    api.graphql_client.last_response_bytes = 2_000

    kili.exports.kili("project-1", tmp_path / "export.zip")

    (page,) = (
        call for call in api.graphql_client.execute.call_args_list if "assets(" in call.args[0]
    )
    assert page.kwargs["page_key"] == "export_assets_latest_labels"
    measured.page_size.assert_called_once_with("export_assets_latest_labels", 50)
    measured.record_page.assert_called_once_with("export_assets_latest_labels", 2_000, 1)


def test_the_autosaved_labels_are_left_out_of_an_asset_that_has_others(kili, api, mocker, tmp_path):
    autosave = label(label_id="autosave", labelType="AUTOSAVE")
    backend(
        api,
        [
            asset("saved", [autosave, label()], field="labels"),
            asset("only autosaved", [autosave], field="labels"),
        ],
    )
    Storage(mocker, kili)

    archive = kili.exports.kili(
        "project-1",
        tmp_path / "export.zip",
        export_type="normal",
        label_type_in=[LabelType.DEFAULT, LabelType.AUTOSAVE],
    )

    assert {
        name: [row["labelType"] for row in exported_asset["labels"]]
        for name, exported_asset in exported(archive).items()
    } == {"saved": ["DEFAULT"], "only_autosaved": ["AUTOSAVE"]}


def test_the_filter_chooses_the_assets(kili, api, mocker, tmp_path):
    backend(api, [asset("image")])
    Storage(mocker, kili)

    kili.exports.kili(
        "project-1",
        tmp_path / "export.zip",
        filter={"external_id_strictly_in": ["image"], "consensus_mark_gte": 0.5},
    )

    assert api.variables_of("assets")[0]["where"] == {
        "project": {"id": "project-1"},
        "externalIdStrictlyIn": ["image"],
        "consensusMarkGte": 0.5,
        "label": {"typeIn": ["DEFAULT", "REVIEW"]},
    }


def test_the_types_of_the_labels_are_not_given_in_the_filter(kili, api, tmp_path):
    with pytest.raises(ValueError, match="`label_type_in` argument of the export"):
        kili.exports.kili(
            "project-1", tmp_path / "export.zip", filter={"label_type_in": [LabelType.REVIEW]}
        )

    assert api.requests == []


def test_all_the_pages_of_assets_are_read_and_each_asset_is_exported_once(
    kili, api, mocker, tmp_path
):
    rows = [asset(f"image-{index}") for index in range(120)]
    # an asset entered the filter between two pages: the second page starts with the last of
    # the first
    rows.insert(50, rows[49])
    backend(api, rows)
    Storage(mocker, kili)

    archive = kili.exports.kili(
        "project-1", tmp_path / "export.zip", single_file=True, normalized_coordinates=True
    )

    assert [(v["first"], v["skip"]) for v in api.variables_of("assets")] == [
        (50, 0),
        (50, 50),
        (50, 100),
    ]
    written = [row["externalId"] for row in json.loads(members(archive)["data.json"])]
    assert written == [f"image-{index}" for index in range(120)]


def test_the_json_response_stored_apart_is_downloaded(kili, api, mocker, tmp_path):
    url = "https://storage.test/projects/project-1/assets/id-image/labels/label-1.json?signature=1"
    backend(api, [asset("image", [label(jsonResponse="", jsonResponseUrl=url)])])
    storage = Storage(mocker, kili, {url: boxes()})

    archive = kili.exports.kili("project-1", tmp_path / "export.zip")

    exported_label = exported(archive)["image"]["latestLabels"][0]
    assert exported_label["jsonResponse"]["BOX_JOB"]["annotations"][0]["mid"] == "box"
    assert "jsonResponseUrl" not in exported_label
    assert "id" not in exported_label
    assert storage.downloads == [url]


def test_a_project_that_does_not_exist_is_not_found(kili, api, tmp_path):
    api.answer("projects", [])

    with pytest.raises(NotFound, match="project ID: project-1"):
        kili.exports.kili("project-1", tmp_path / "export.zip")

    assert api.root_fields == ["projects"]
    assert not (tmp_path / "export.zip").exists()


# What an export checks before it reads the assets


@pytest.mark.parametrize("method", FILE_EXPORTS)
def test_the_arguments_are_checked_before_any_request(kili, api, tmp_path, method):
    export = getattr(kili.exports, method)

    with pytest.raises(TypeCheckError):
        export("project-1", tmp_path / "export.zip", export_type="last")
    with pytest.raises(TypeCheckError):
        export("project-1", tmp_path / "export.zip", filter={"external_id": "image"})
    with pytest.raises(TypeCheckError):
        export("project-1", tmp_path / "export.zip", label_type_in=["DEFAULT", 1])
    with pytest.raises(TypeError):
        export("project-1", tmp_path / "export.zip", True)

    assert api.requests == []


@pytest.mark.parametrize(
    ("method", "argument"),
    [
        ("coco", {"layout": "single"}),
        ("yolo", {"layout": "single"}),
        ("yolo", {"bbox_as": "rotated"}),
        ("yolo_v8", {"bbox_as": "rotated"}),
        ("yolo", {"ontology_version": "latest"}),
        ("kili", {"ontology_version": "latest"}),
        ("geojson", {"export_type": "normal"}),
        ("geojson", {"export_type": "latest_from_all_steps"}),
    ],
)
def test_an_option_that_is_not_one_of_its_values_is_refused(kili, api, tmp_path, method, argument):
    with pytest.raises(TypeCheckError):
        getattr(kili.exports, method)("project-1", tmp_path / "export.zip", **argument)

    assert api.requests == []


def test_the_latest_export_type_is_deprecated(kili, api, mocker, tmp_path):
    backend(api, [asset("image", label(), field="latestLabel")])
    Storage(mocker, kili)

    with pytest.warns(DeprecationWarning) as caught:
        kili.exports.kili("project-1", tmp_path / "export.zip", export_type="latest")

    assert [str(warning.message) for warning in caught] == [
        "Export type 'latest' is deprecated and will be removed in a future version. Please use"
        " 'latest_from_last_step' instead."
    ]
    assert caught[0].filename == __file__


def test_an_export_of_the_latest_labels_warns_of_nothing(kili, api, mocker, tmp_path):
    backend(api, [asset("image")])
    Storage(mocker, kili)

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        kili.exports.yolo("project-1", tmp_path / "export.zip", with_assets=False)


@pytest.mark.parametrize("method", DEPRECATED_YOLO_METHODS)
def test_a_deprecated_yolo_format_warns_once_and_is_marked(kili, api, mocker, tmp_path, method):
    backend(api, [asset("image")])
    Storage(mocker, kili)

    with pytest.warns(DeprecationWarning) as caught:
        getattr(kili.exports, method)("project-1", tmp_path / "export.zip", with_assets=False)

    assert [str(warning.message) for warning in caught] == [
        f'The "{method}" format is deprecated and will be removed in a future release: export in'
        ' the "yolo" format instead (kili.exports.yolo(), fmt="yolo" or --output-format yolo),'
        " the YOLO dataset the Kili app exports."
    ]
    assert caught[0].filename == __file__
    assert "kili.exports.yolo()" in getattr(ExportNamespace, method).__deprecated__


@pytest.mark.parametrize("method", [name for name in FILE_EXPORTS if "_v" not in name])
def test_the_other_formats_are_not_marked_deprecated(method):
    assert not hasattr(getattr(ExportNamespace, method), "__deprecated__")


def test_the_media_of_a_project_connected_to_a_cloud_storage_are_not_downloaded(
    kili, api, mocker, tmp_path
):
    backend(api, [asset("image")], dataConnections=[{"id": "connection-1"}])
    Storage(mocker, kili)

    with pytest.raises(NotCompatibleOptions) as raised:
        kili.exports.yolo("project-1", tmp_path / "export.zip")

    assert str(raised.value) == (
        "Export with download of assets is not allowed on projects with data connections. Please"
        " disable the download of assets by setting `with_assets=False`."
    )
    assert "assets" not in api.root_fields
    archive = kili.exports.yolo("project-1", tmp_path / "export.zip", with_assets=False)
    assert "BOX_JOB/labels/image.txt" in members(archive)


def test_a_long_download_is_announced(kili, api, mocker, tmp_path):
    backend(api, [])
    api.answer("countAssets", 1001)
    Storage(mocker, kili)

    with pytest.warns(UserWarning) as caught:
        kili.exports.kili("project-1", tmp_path / "export.zip", with_assets=True)

    assert [str(warning.message) for warning in caught] == [
        "Downloading many assets (1001). This might take a while. Consider disabling assets"
        " download in the options."
    ]
    assert caught[0].filename == __file__


def test_the_assets_are_counted_for_the_progress_bar_only(kili, api, mocker, tmp_path):
    backend(api, [asset("image")])
    Storage(mocker, kili)

    kili.exports.kili("project-1", tmp_path / "hidden.zip")
    assert "countAssets" not in api.root_fields

    kili.exports.kili("project-1", tmp_path / "shown.zip", disable_tqdm=False)
    assert api.root_fields.count("countAssets") == 1


# The versions of the ontology


def versioned(api, snapshots: dict[int, dict]) -> None:
    """Make the API version the ontology of the project."""
    api.answer(
        "ontologyVersionSnapshots",
        lambda variables: [
            {"number": number, "jsonInterface": json.dumps(snapshots[number])}
            for number in variables["numbers"]
        ],
    )


def test_the_current_ontology_version_needs_ontology_versioning(kili, api, mocker, tmp_path):
    backend(api, [asset("image")])
    Storage(mocker, kili)

    with pytest.raises(NotCompatibleOptions) as raised:
        kili.exports.kili("project-1", tmp_path / "export.zip", ontology_version="current")

    assert str(raised.value) == (
        'ontology_version="current" needs ontology versioning, which is not activated for your'
        " organization: export without it."
    )
    assert "assets" not in api.root_fields


@pytest.mark.parametrize("method", ["coco", "yolo", "pascal_voc", "geojson"])
def test_the_formats_take_the_ontology_versions_to_export(kili, api, mocker, tmp_path, method):
    backend(api, [asset("image")])
    Storage(mocker, kili)

    with pytest.raises(NotCompatibleOptions, match="needs ontology versioning"):
        getattr(kili.exports, method)(
            "project-1", tmp_path / "export.zip", ontology_version="current", with_assets=False
        )


def test_a_kili_that_does_not_version_ontologies_exports_without_them(kili, api, mocker, tmp_path):
    backend(api, [asset("image")], ontologyVersionNumber=3)
    api.raise_on(
        "ontologyVersionSnapshots",
        GraphQLError('Cannot query field "ontologyVersionSnapshots" on type "Query".'),
    )
    Storage(mocker, kili)

    archive = kili.exports.kili("project-1", tmp_path / "export.zip")

    assert sorted(members(archive)) == ["README.kili.txt", "labels/image.json"]
    assert "recordedOntologyVersion" not in api.documents_of("assets")[0]


def test_another_error_of_the_api_on_the_ontology_versions_is_raised(kili, api, mocker, tmp_path):
    backend(api, [asset("image")], ontologyVersionNumber=3)
    api.raise_on("ontologyVersionSnapshots", GraphQLError("[forbidden] No access"))
    Storage(mocker, kili)

    with pytest.raises(GraphQLError, match="No access"):
        kili.exports.kili("project-1", tmp_path / "export.zip")


def test_a_versioned_ontology_is_exported_with_the_versions_of_the_labels(
    kili, api, mocker, tmp_path
):
    labels = [
        label(label_id="old", recordedOntologyVersion=1),
        label(label_id="current", recordedOntologyVersion=2),
        label(label_id="before-versioning", recordedOntologyVersion=None),
    ]
    backend(api, [asset("image", labels), asset("old", labels[:1])], ontologyVersionNumber=2)
    versioned(api, {1: {"jobs": {"OLD": BOX_JOB}}, 2: {"jobs": {"BOX_JOB": BOX_JOB}}})
    Storage(mocker, kili)

    archive = kili.exports.kili("project-1", tmp_path / "all.zip")
    current = kili.exports.kili("project-1", tmp_path / "current.zip", ontology_version="current")

    files = members(archive)
    assert sorted(files) == [
        "README.kili.txt",
        "labels/image.json",
        "labels/old.json",
        "ontologies/manifest.json",
        "ontologies/ontology_v1.json",
        "ontologies/ontology_v2.json",
    ]
    assert json.loads(files["ontologies/ontology_v1.json"]) == {"jobs": {"OLD": BOX_JOB}}
    assert [row["ontologyVersion"] for row in exported(archive)["image"]["latestLabels"]] == [
        1,
        2,
        None,
    ]
    assert "recordedOntologyVersion" in api.documents_of("assets")[0]
    # the labels of the current version alone, and the assets that have one
    assert sorted(members(current)) == [
        "README.kili.txt",
        "labels/image.json",
        "ontologies/manifest.json",
        "ontologies/ontology_v2.json",
    ]
    assert [row["ontologyVersion"] for row in exported(current)["image"]["latestLabels"]] == [2]


# The GeoTIFFs, labeled in latitudes and longitudes


def geotiff(external_id: str) -> dict:
    layers = [{"epsg": "EPSG:4326", "useClassicCoordinates": False, "imageUrl": "https://x"}]
    return asset(
        external_id, jsonContent=f"https://storage.test/{external_id}.json", resolution=None
    ), {f"https://storage.test/{external_id}.json": layers}


def test_a_format_in_pixels_refuses_the_geotiffs(kili, api, mocker, tmp_path):
    row, files = geotiff("tiff")
    backend(api, [row])
    Storage(mocker, kili, files)

    with pytest.raises(NotCompatibleOptions) as raised:
        kili.exports.coco("project-1", tmp_path / "export.zip", with_assets=False)

    assert str(raised.value) == (
        "Cannot export geotiff assets with geospatial coordinates in coco format. Please use"
        " 'kili', 'raw' or 'geojson' formats instead."
    )


@pytest.mark.parametrize("normalized_coordinates", [True, False])
def test_kili_refuses_to_move_the_coordinates_of_the_geotiffs(
    kili, api, mocker, tmp_path, normalized_coordinates
):
    row, files = geotiff("tiff")
    backend(api, [row])
    Storage(mocker, kili, files)

    with pytest.raises(NotCompatibleOptions) as raised:
        kili.exports.kili(
            "project-1", tmp_path / "export.zip", normalized_coordinates=normalized_coordinates
        )

    assert str(raised.value) == (
        "Cannot export geotiff assets with geospatial latitude and longitude coordinates with"
        f" normalized_coordinates={normalized_coordinates}. Please use"
        " `normalized_coordinates=None` instead."
    )


# COCO


def test_coco_writes_the_labels_of_each_job_and_the_images(kili, api, mocker, tmp_path):
    polygon = {**box(), "type": "polygon", "mid": "polygon"}
    json_response = {**boxes(), "POLYGON_JOB": {"annotations": [polygon]}}
    backend(
        api,
        [asset("day/image 1", [label(json_response)])],
        jobs={"BOX_JOB": BOX_JOB, "POLYGON_JOB": POLYGON_JOB, "POINT_JOB": POINT_JOB},
    )
    Storage(mocker, kili, {"https://storage.test/day/image 1": png()})

    archive = kili.exports.coco("project-1", tmp_path / "export.zip")

    files = members(archive)
    assert sorted(files) == [
        "BOX_JOB/labels.json",
        "POLYGON_JOB/labels.json",
        "README.kili.txt",
        "data/day/image 1.png",
    ]
    labels = json.loads(files["BOX_JOB/labels.json"])
    images = [(image["file_name"], image["width"], image["height"]) for image in labels["images"]]
    assert images == [("data/day/image 1.png", 1000, 500)]
    assert [annotation["bbox"] for annotation in labels["annotations"]] == [[100, 100, 400, 100]]
    assert [category["name"] for category in labels["categories"]] == ["A"]
    assert "- Exported format: coco\n" in readme(archive)


def test_coco_merges_the_jobs_and_applies_the_modifier(kili, api, mocker, tmp_path):
    backend(api, [asset("image")])
    Storage(mocker, kili)

    def with_mid(coco_annotation, coco_image, kili_annotation):
        return {**coco_annotation, "mid": kili_annotation["mid"], "image": coco_image["file_name"]}

    archive = kili.exports.coco(
        "project-1",
        tmp_path / "export.zip",
        layout="merged",
        with_assets=False,
        annotation_modifier=with_mid,
    )

    files = members(archive)
    assert sorted(files) == ["README.kili.txt", "labels.json"]
    annotations = json.loads(files["labels.json"])["annotations"]
    assert [(annotation["mid"], annotation["image"]) for annotation in annotations] == [
        ("box", "data/image")
    ]


def test_coco_without_the_media_needs_the_size_kili_holds(kili, api, mocker, tmp_path):
    backend(api, [asset("image", resolution=None)])
    Storage(mocker, kili)

    with pytest.raises(NotExportableAssetError, match="Could not find dimensions for asset"):
        kili.exports.coco("project-1", tmp_path / "export.zip", with_assets=False)


@pytest.mark.parametrize(
    ("method", "format_name"),
    [("coco", "COCO"), ("yolo", "YOLO"), ("yolo_v4", "YOLO"), ("pascal_voc", "Pascal VOC")],
)
def test_a_format_of_images_refuses_the_other_assets(
    kili, api, mocker, tmp_path, method, format_name
):
    backend(api, [], input_type="TEXT")
    Storage(mocker, kili)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        with pytest.raises(NotCompatibleInputType) as raised:
            getattr(kili.exports, method)("project-1", tmp_path / "export.zip")

    assert str(raised.value) == (
        f"Project with input type 'TEXT' not compatible with {format_name} export format."
    )
    assert "assets" not in api.root_fields


@pytest.mark.parametrize(
    ("method", "message"),
    [
        (
            "coco",
            "Project needs at least one OBJECT_DETECTION task with bounding boxes or"
            " segmentations.",
        ),
        ("yolo", "Project needs at least one compatible job."),
        ("pascal_voc", "Project needs at least one OBJECT_DETECTION task with bounding boxes."),
    ],
)
def test_a_format_refuses_a_project_without_a_job_it_exports(
    kili, api, mocker, tmp_path, method, message
):
    backend(api, [], jobs={"POINT_JOB": POINT_JOB})
    Storage(mocker, kili)

    with pytest.raises(NoCompatibleJobError) as raised:
        getattr(kili.exports, method)("project-1", tmp_path / "export.zip")

    assert str(raised.value) == message
    assert "assets" not in api.root_fields
    assert not (tmp_path / "export.zip").exists()


# YOLO


def test_yolo_writes_a_dataset_per_job_and_the_images(kili, api, mocker, tmp_path):
    backend(api, [asset("day/image 1"), asset("no label", [])])
    Storage(
        mocker,
        kili,
        {"https://storage.test/day/image 1": png(), "https://storage.test/no label": png()},
    )

    archive = kili.exports.yolo("project-1", tmp_path / "export.zip")

    files = members(archive)
    assert sorted(files) == [
        "BOX_JOB/data.yaml",
        "BOX_JOB/labels/day/image 1.txt",
        "README.kili.txt",
        "images/day/image 1.png",
    ]
    # a class, then the center and the size of the box
    assert files["BOX_JOB/labels/day/image 1.txt"].decode().split() == [
        "0",
        "0.3",
        "0.30000000000000004",
        "0.4",
        "0.2",
    ]
    assert "- Exported format: yolo\n" in readme(archive)


def test_yolo_without_the_media_lists_their_links(kili, api, mocker, tmp_path):
    backend(api, [asset("image")])
    Storage(mocker, kili)

    archive = kili.exports.yolo("project-1", tmp_path / "export.zip", with_assets=False)

    files = members(archive)
    assert sorted(files) == [
        "BOX_JOB/data.yaml",
        "BOX_JOB/labels/image.txt",
        "README.kili.txt",
        "images/remote_assets.csv",
    ]
    assert "https://storage.test/image" in files["images/remote_assets.csv"].decode()


def test_yolo_merges_the_jobs_and_writes_the_boxes_as_asked(kili, api, mocker, tmp_path):
    backend(api, [asset("image")])
    Storage(mocker, kili)

    archive = kili.exports.yolo(
        "project-1", tmp_path / "export.zip", with_assets=False, layout="merged", bbox_as="obb"
    )

    files = members(archive)
    assert sorted(files) == [
        "README.kili.txt",
        "data.yaml",
        "images/remote_assets.csv",
        "labels/image.txt",
    ]
    # a class, then the four corners of the box
    assert len(files["labels/image.txt"].decode().split()) == 9


def test_yolo_v4_writes_its_classes_file(kili, api, mocker, tmp_path):
    backend(api, [asset("image")])
    Storage(mocker, kili)

    with pytest.warns(DeprecationWarning):
        archive = kili.exports.yolo_v4("project-1", tmp_path / "export.zip", with_assets=False)

    assert sorted(members(archive)) == [
        "BOX_JOB/classes.txt",
        "BOX_JOB/labels/image.txt",
        "README.kili.txt",
        "images/remote_assets.csv",
    ]
    assert "- Exported format: yolo_v4\n" in readme(archive)


@pytest.mark.parametrize("method", ["yolo_v5", "yolo_v7", "yolo_v8"])
def test_the_yolo_formats_after_v4_take_the_way_the_boxes_are_written(
    kili, api, mocker, tmp_path, method
):
    backend(api, [asset("image")])
    Storage(mocker, kili)

    with pytest.warns(DeprecationWarning):
        archive = getattr(kili.exports, method)(
            "project-1", tmp_path / "export.zip", with_assets=False, bbox_as="polygon"
        )

    files = members(archive)
    assert len(files["BOX_JOB/labels/image.txt"].decode().split()) == 9
    assert f"- Exported format: {method}\n" in readme(archive)


def test_yolo_writes_the_labeled_frames_of_a_video(kili, api, mocker, tmp_path):
    frames_url = "https://storage.test/clip/frames.json"
    backend(api, [video_asset("clip", jsonContent=frames_url)], input_type="VIDEO")
    Storage(
        mocker,
        kili,
        {
            frames_url: {str(index): f"https://storage.test/frame-{index}" for index in range(3)},
            **{f"https://storage.test/frame-{index}": png() for index in range(3)},
        },
    )

    archive = kili.exports.yolo("project-1", tmp_path / "export.zip")

    assert sorted(members(archive)) == [
        "BOX_JOB/data.yaml",
        "BOX_JOB/labels/clip_1.txt",
        "BOX_JOB/labels/clip_3.txt",
        "BOX_JOB/video_meta.json",
        "README.kili.txt",
        "images/clip_1.jpg",
        "images/clip_3.jpg",
    ]


# Pascal VOC


def test_pascal_voc_writes_a_file_per_label_and_the_images(kili, api, mocker, tmp_path):
    backend(api, [asset("image")])
    Storage(mocker, kili, {"https://storage.test/image": png()})

    archive = kili.exports.pascal_voc("project-1", tmp_path / "export.zip")

    files = members(archive)
    assert sorted(files) == ["README.kili.txt", "images/image.png", "labels/image.xml"]
    xml = files["labels/image.xml"].decode()
    assert "<width>1000</width>" in xml
    assert "<xmin>100</xmin>" in xml
    assert "<ymax>200</ymax>" in xml
    assert "- Exported format: pascal_voc\n" in readme(archive)


def test_pascal_voc_without_the_media_needs_the_size_kili_holds(kili, api, mocker, tmp_path):
    backend(api, [asset("image", resolution=None)])
    Storage(mocker, kili)

    with pytest.raises(NotExportableAssetError, match="Could not find dimensions for asset"):
        kili.exports.pascal_voc("project-1", tmp_path / "export.zip", with_assets=False)


# GeoJSON


def point(latitude: float, longitude: float) -> dict:
    return {
        "POINT_JOB": {
            "annotations": [
                {
                    "categories": [{"name": "A"}],
                    "children": {},
                    "mid": "point",
                    "point": {"x": longitude, "y": latitude},
                    "type": "marker",
                }
            ]
        }
    }


def test_the_label_file_of_an_external_id_that_climbs_stays_in_the_export(
    kili, api, mocker, tmp_path
):
    backend(
        api,
        [asset("../../../climbed", [label(point(1, 2))], geospatialExportMetadata=None)],
        input_type="GEOSPATIAL",
        jobs={"POINT_JOB": POINT_JOB},
    )
    Storage(mocker, kili)
    work = tmp_path / "work"
    work.mkdir()
    mocker.patch("tempfile.tempdir", str(work))

    kili_archive = kili.exports.kili("project-1", tmp_path / "kili.zip", with_assets=False)
    geojson_archive = kili.exports.geojson("project-1", tmp_path / "geojson.zip", with_assets=False)

    assert "labels/climbed.json" in members(kili_archive)
    assert "labels/climbed.geojson" in members(geojson_archive)
    # nothing was written beside the folder the export works in
    assert sorted(path.name for path in tmp_path.iterdir()) == ["geojson.zip", "kili.zip", "work"]


def test_geojson_writes_a_file_per_label_of_a_geospatial_asset(kili, api, mocker, tmp_path):
    layers = [{"width": 2000, "height": 1000}]
    backend(
        api,
        [
            asset("tile", [label(point(48.85, 2.35))], geospatialExportMetadata=layers),
            asset(
                "two labels",
                [label(point(1, 2)), label(point(3, 4), label_id="label-2")],
                geospatialExportMetadata=None,
            ),
        ],
        input_type="GEOSPATIAL",
        jobs={"POINT_JOB": POINT_JOB},
    )
    Storage(mocker, kili)

    archive = kili.exports.geojson("project-1", tmp_path / "export.zip", with_assets=False)

    files = members(archive)
    assert sorted(files) == [
        "README.kili.txt",
        "labels/tile.geojson",
        "labels/two labels_label1.geojson",
        "labels/two labels_label2.geojson",
    ]
    collection = json.loads(files["labels/tile.geojson"])
    assert collection["type"] == "FeatureCollection"
    assert [feature["geometry"] for feature in collection["features"]] == [
        {"type": "Point", "coordinates": [2.35, 48.85]}
    ]
    kili_properties = collection["properties"]["kili"]
    assert kili_properties.pop("exportDate").endswith("Z")
    assert kili_properties == {
        "assetId": "id-tile",
        "author": "ada@kili.test",
        "geospatialExportMetadata": layers,
    }
    other = json.loads(files["labels/two labels_label1.geojson"])
    assert "geospatialExportMetadata" not in other["properties"]["kili"]
    assert api.variables_of("assets")[0]["withGeospatialMetadata"] is True


def test_geojson_exports_the_geotiffs_of_an_image_project(kili, api, mocker, tmp_path, caplog):
    row, files = geotiff("tiff")
    row["latestLabels"] = [label(point(48.85, 2.35))]
    backend(api, [row, asset("photo")], jobs={"POINT_JOB": POINT_JOB})
    Storage(mocker, kili, files)

    with caplog.at_level(logging.WARNING, logger="kili.domain_api.common.export_geojson"):
        archive = kili.exports.geojson("project-1", tmp_path / "export.zip", with_assets=False)

    assert sorted(members(archive)) == ["README.kili.txt", "labels/tiff.geojson"]
    assert [record.getMessage() for record in caplog.records] == [
        "Among 2 assets, only 1 are geotiff assets and will be exported."
    ]


def test_geojson_refuses_the_assets_without_geographic_coordinates(kili, api, mocker, tmp_path):
    backend(api, [], input_type="VIDEO")
    Storage(mocker, kili)

    with pytest.raises(NotCompatibleInputType) as raised:
        kili.exports.geojson("project-1", tmp_path / "export.zip")

    assert str(raised.value) == (
        "Project with input type 'VIDEO' not compatible with GeoJson export format."
    )


def test_geojson_refuses_a_project_labeled_in_its_pixel_grid(kili, api, mocker, tmp_path):
    backend(api, [], input_type="GEOSPATIAL", geospatialSettings={"labelingCRSCode": "PIXEL"})
    Storage(mocker, kili)

    with pytest.raises(NotCompatibleInputType) as raised:
        kili.exports.geojson("project-1", tmp_path / "export.zip")

    assert str(raised.value) == (
        "GeoJson export is not available for projects labeled in image pixel coordinates. Use"
        " the Kili format, which exports pixel coordinates."
    )


# The labels as a DataFrame


def test_dataframe_gives_a_row_per_label_with_the_default_fields(kili, api, mocker):
    api.answer("countAssets", 2)
    api.answer_pages(
        "assets",
        [
            {
                "externalId": "image 1",
                "labels": [
                    {
                        "author": {"email": "ada@kili.test", "id": "user-1"},
                        "createdAt": "2026-12-04T10:00:00.000Z",
                        "id": "label-1",
                        "labelType": "DEFAULT",
                    },
                    {
                        "author": {"email": "bob@kili.test", "id": "user-2"},
                        "createdAt": "2026-12-05T10:00:00.000Z",
                        "id": "label-2",
                        "labelType": "REVIEW",
                    },
                ],
            },
            {"externalId": "image 2", "labels": []},
        ],
    )
    Storage(mocker, kili)

    dataframe = kili.exports.dataframe("project-1")

    assert isinstance(dataframe, pd.DataFrame)
    assert list(dataframe.columns) == [
        "author",
        "created_at",
        "id",
        "label_type",
        "asset_external_id",
    ]
    assert dataframe.to_dict("records") == [
        {
            "author": {"email": "ada@kili.test", "id": "user-1"},
            "created_at": pd.Timestamp("2026-12-04T10:00:00Z"),
            "id": "label-1",
            "label_type": "DEFAULT",
            "asset_external_id": "image 1",
        },
        {
            "author": {"email": "bob@kili.test", "id": "user-2"},
            "created_at": pd.Timestamp("2026-12-05T10:00:00Z"),
            "id": "label-2",
            "label_type": "REVIEW",
            "asset_external_id": "image 1",
        },
    ]
    assert type(dataframe["label_type"][0]) is str
    assert api.variables_of("assets")[0]["where"] == {"project": {"id": "project-1"}}
    assert api.documents_of("assets")[0] == (
        "query assets($where_0: AssetWhere!, $first_0: PageSize!, $skip_0: Int!) {\n"
        "  assets(where: $where_0, first: $first_0, skip: $skip_0) {\n"
        "    externalId\n"
        "    labels {\n"
        "      author {\n"
        "        email\n"
        "        id\n"
        "      }\n"
        "      createdAt\n"
        "      id\n"
        "      labelType\n"
        "    }\n"
        "  }\n"
        "}"
    )


def test_dataframe_takes_the_fields_asked_in_their_order(kili, api, mocker):
    api.answer("countAssets", 1)
    api.answer_pages(
        "assets",
        [
            {
                "id": "asset-1",
                "externalId": "image 1",
                "labels": [
                    {"labelType": "DEFAULT", "id": "label-1", "jsonResponse": "{}"},
                    {"labelType": "REVIEW", "id": "label-2", "jsonResponse": "{}"},
                ],
            }
        ],
    )
    Storage(mocker, kili)

    dataframe = kili.exports.dataframe(
        "project-1",
        label_fields=[LabelFields.label_type, LabelFields.id],
        asset_fields=[AssetFields.external_id, AssetFields.id],
    )

    assert list(dataframe.columns) == ["label_type", "id", "asset_external_id", "asset_id"]
    assert dataframe["asset_id"].tolist() == ["asset-1", "asset-1"]
    assert dataframe["id"].tolist() == ["label-1", "label-2"]


def test_dataframe_gives_the_content_of_the_labels(kili, api, mocker):
    url = "https://storage.test/projects/project-1/assets/asset-1/labels/label-1.json?signature=1"
    api.answer("projects", [{"id": "project-1", "inputType": "IMAGE", "jsonInterface": "{}"}])
    api.answer("countAssets", 1)
    api.answer_pages(
        "assets",
        [{"labels": [{"id": "label-1", "jsonResponse": "", "jsonResponseUrl": url}]}],
    )
    Storage(mocker, kili, {url: boxes()})

    dataframe = kili.exports.dataframe(
        "project-1", label_fields=[LabelFields.id, LabelFields.json_response], asset_fields=[]
    )

    assert list(dataframe.columns) == ["id", "json_response"]
    assert dataframe["json_response"][0] == boxes()


def test_dataframe_of_a_project_without_labels_is_empty(kili, api, mocker):
    api.answer("countAssets", 0)
    api.answer_pages("assets", [])
    Storage(mocker, kili)

    dataframe = kili.exports.dataframe("project-1")

    assert dataframe.empty
    assert "asset_external_id" in dataframe.columns


def test_dataframe_needs_fields_of_the_labels_and_takes_the_labels_from_them(kili, api):
    with pytest.raises(ValueError, match="`label_fields` is empty"):
        kili.exports.dataframe("project-1", label_fields=[])
    with pytest.raises(ValueError, match="`asset_fields` selects the labels"):
        kili.exports.dataframe(
            "project-1", asset_fields=[AssetFields.labels().fields(LabelFields.id)]
        )
    with pytest.raises(TypeCheckError):
        kili.exports.dataframe("project-1", label_fields=["id"])

    assert api.requests == []


def test_dataframe_needs_pandas(kili, api, monkeypatch):
    monkeypatch.setitem(sys.modules, "pandas", None)

    with pytest.raises(ImportError) as raised:
        kili.exports.dataframe("project-1")

    assert str(raised.value) == "Install with `pip install kili[pandas]` to use this feature."
    assert api.requests == []
