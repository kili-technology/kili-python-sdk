"""Assets whose files would share a name, exported with their media: each gets files of its own."""

import copy
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional
from zipfile import ZipFile

import pytest
import pytest_mock
from kili_formats.layout import NAMED_APART, README_FILE

from kili.presentation.client.label import LabelClientMethods

PROJECT = {
    "jsonInterface": {
        "jobs": {
            "JOB": {
                "content": {"categories": {"A": {"children": [], "name": "A"}}, "input": "radio"},
                "instruction": "box",
                "mlTask": "OBJECT_DETECTION",
                "required": 0,
                "tools": ["rectangle"],
                "isChild": False,
            }
        }
    },
    "inputType": "IMAGE",
    "title": "Names apart",
    "description": "",
    "id": "project",
    "dataConnections": None,
}

# `photo`, a JPEG with no extension, and `photo.jpg` are both downloaded as photo.jpg; YOLO's
# label file drops the image extension, which `photo.png` shares; macOS and Windows extract
# `case.jpg` and `case.JPG` as one file
EXTERNAL_IDS = ["photo", "photo.jpg", "photo.png", "case.jpg", "case.JPG"]
SIZE = 100


def _asset(index: int, external_id: str, label_count: Optional[int] = None) -> dict:
    """An asset whose image's bytes are its external id, with a box at x = index * 10 px.

    The box is its latest label's, or each of `label_count` latest labels' of its last step.
    """
    x = index / 10
    vertices = [{"x": x, "y": 0.1}, {"x": x, "y": 0.0}, {"x": x + 0.05, "y": 0.0}]
    label = {
        "author": {"firstname": "A", "lastname": "B"},
        "labelType": "DEFAULT",
        "isSentBackToQueue": False,
        "jsonResponse": {
            "JOB": {
                "annotations": [
                    {
                        "boundingPoly": [
                            {"normalizedVertices": [*vertices, {"x": x + 0.05, "y": 0.1}]}
                        ],
                        "categories": [{"name": "A"}],
                        "mid": f"box-{index}",
                        "type": "rectangle",
                    }
                ]
            }
        },
    }
    return {
        "id": f"asset-{index}",
        "externalId": external_id,
        "content": f"https://media/{index}",
        "jsonContent": "",
        "resolution": {"width": SIZE, "height": SIZE},
        **(
            {"latestLabel": label}
            if label_count is None
            else {"latestLabels": [copy.deepcopy(label) for _ in range(label_count)]}
        ),
    }


class _Response:
    """A media's response: its content type from its external id, its bytes the external id."""

    status_code = 200

    def __init__(self, external_id: str) -> None:
        self.external_id = external_id
        self.headers = {
            "content-type": "image/png" if external_id.endswith(".png") else "image/jpeg"
        }

    def __enter__(self) -> "_Response":
        return self

    def __exit__(self, *_) -> None:
        return None

    def raise_for_status(self) -> None:
        return None

    def iter_content(self, chunk_size: int):
        del chunk_size
        yield self.external_id.encode()


class _Media:
    """The media of `assets`, by URL."""

    def __init__(self, assets: list[dict]) -> None:
        self.external_ids = {asset["content"]: asset["externalId"] for asset in assets}

    def head(self, url: str, timeout: int) -> _Response:
        del timeout
        return _Response(self.external_ids[url])

    def get(self, url: str, stream: bool = False, timeout: int = 0) -> _Response:
        del stream, timeout
        return _Response(self.external_ids[url])


def _export(
    mocker: pytest_mock.MockerFixture,
    folder: Path,
    fmt: str,
    assets: list[dict],
    with_assets: bool = True,
    export_type: str = "latest",
    include_sent_back_labels: Optional[bool] = None,
) -> Path:
    """Export `assets` as the API pages them, and extract the archive into `folder`.

    Their media are downloaded unless not `with_assets`.
    """
    kili = LabelClientMethods()
    kili.api_endpoint = "https://"  # type: ignore
    kili.api_key = ""  # type: ignore
    kili.graphql_client = mocker.MagicMock()  # pyright: ignore[reportGeneralTypeIssues]
    kili.http_client = mocker.MagicMock()  # pyright: ignore[reportGeneralTypeIssues]
    kili.kili_api_gateway = mocker.MagicMock()
    kili.kili_api_gateway.get_project.return_value = copy.deepcopy(PROJECT)
    kili.kili_api_gateway.count_assets.return_value = len(assets)
    kili.kili_api_gateway.list_assets.side_effect = lambda *_: iter(copy.deepcopy(assets))
    kili.kili_api_gateway.http_client = _Media(assets)

    archive = folder / "export.zip"
    kili.export_labels(
        "project",
        filename=str(archive),
        fmt=fmt,  # type: ignore
        layout="merged",
        with_assets=with_assets,
        export_type=export_type,  # type: ignore
        include_sent_back_labels=include_sent_back_labels,
    )
    with ZipFile(archive) as zip_file:
        names = zip_file.namelist()
        # No two entries extract as one file on macOS or Windows
        assert len({name.casefold() for name in names}) == len(names)
        zip_file.extractall(folder / "extracted")
    return folder / "extracted"


def _index(x: float) -> int:
    """The index of the asset a box at `x` px belongs to."""
    return round(x / 10)


def _named_apart(folder: Path) -> list[str]:
    """The README's lines on the files named apart."""
    readme = (folder / README_FILE).read_text()
    if NAMED_APART not in readme:
        return []
    return readme.split(NAMED_APART)[1].strip().split("\n")


IMAGES_NAMED_APART = [
    "- case.jpg: case.jpg",
    "- case_2.JPG: case.JPG",
    "- photo.jpg: photo",
    "- photo_2.jpg: photo.jpg",
]


def test_coco_names_each_asset_s_image_apart(mocker: pytest_mock.MockerFixture, tmp_path: Path):
    assets = [_asset(index, external_id) for index, external_id in enumerate(EXTERNAL_IDS)]

    folder = _export(mocker, tmp_path, "coco", assets)

    coco = json.loads((folder / "labels.json").read_text())
    file_names = {image["id"]: image["file_name"] for image in coco["images"]}
    held = {
        _index(annotation["bbox"][0]): (folder / file_names[annotation["image_id"]]).read_bytes()
        for annotation in coco["annotations"]
    }
    assert held == {index: external_id.encode() for index, external_id in enumerate(EXTERNAL_IDS)}
    assert sorted(file_names.values()) == [
        "data/case.jpg",
        "data/case_2.JPG",
        "data/photo.jpg",
        "data/photo.png",
        "data/photo_2.jpg",
    ]
    assert _named_apart(folder) == IMAGES_NAMED_APART


def test_coco_names_an_image_left_at_its_url_apart(
    mocker: pytest_mock.MockerFixture, tmp_path: Path
):
    assets = [_asset(index, external_id) for index, external_id in enumerate(EXTERNAL_IDS)]

    folder = _export(mocker, tmp_path, "coco", assets, with_assets=False)

    coco = json.loads((folder / "labels.json").read_text())
    assert [image["file_name"] for image in coco["images"]] == [
        "data/photo",
        "data/photo.jpg",
        "data/photo.png",
        "data/case.jpg",
        "data/case_2.JPG",
    ]
    assert _named_apart(folder) == ["- case.jpg: case.jpg", "- case_2.JPG: case.JPG"]


def test_pascal_voc_names_each_asset_s_image_and_xml_apart(
    mocker: pytest_mock.MockerFixture, tmp_path: Path
):
    assets = [_asset(index, external_id) for index, external_id in enumerate(EXTERNAL_IDS)]

    folder = _export(mocker, tmp_path, "pascal_voc", assets)

    held = {}
    for xml in (folder / "labels").iterdir():
        root = ET.parse(xml).getroot()
        index = _index(float(root.findtext("object/bndbox/xmin") or ""))
        held[index] = (folder / "images" / (root.findtext("filename") or "")).read_bytes()
    assert held == {index: external_id.encode() for index, external_id in enumerate(EXTERNAL_IDS)}
    # An XML is named after its image once that is numbered
    assert sorted(xml.name for xml in (folder / "labels").iterdir()) == [
        "case.jpg.xml",
        "case_2.JPG.xml",
        "photo.png.xml",
        "photo.xml",
        "photo_2.jpg.xml",
    ]
    assert _named_apart(folder) == IMAGES_NAMED_APART


def test_no_pascal_voc_xml_has_the_name_of_another_asset_s_image(
    mocker: pytest_mock.MockerFixture, tmp_path: Path
):
    # photo.jpg's image numbered photo_2.jpg, the name the asset photo_2's would have had
    external_ids = ["photo", "photo.jpg", "photo_2"]
    assets = [_asset(index, external_id) for index, external_id in enumerate(external_ids)]

    folder = _export(mocker, tmp_path, "pascal_voc", assets)

    images = {path.name for path in (folder / "images").iterdir()}
    xmls = {
        xml.name.removesuffix(".xml"): ET.parse(xml).getroot().findtext("filename")
        for xml in (folder / "labels").iterdir()
    }
    assert len(xmls) == 3
    # Whoever pairs an image and an XML by name pairs an asset's own
    for stem, filename in xmls.items():
        for image in (stem, f"{stem}.jpg"):
            assert image not in images or image == filename, (stem, filename)


def test_pascal_voc_names_an_xml_apart_from_another_asset_s_label_xml(
    mocker: pytest_mock.MockerFixture, tmp_path: Path
):
    # x's two labels write x_label1.xml and x_label2.xml, the XML the asset x_label1 writes
    assets = [_asset(0, "x", label_count=2), _asset(1, "x_label1", label_count=1)]

    folder = _export(mocker, tmp_path, "pascal_voc", assets, export_type="latest_from_last_step")

    xmls = set()
    for xml in (folder / "labels").iterdir():
        root = ET.parse(xml).getroot()
        index = _index(float(root.findtext("object/bndbox/xmin") or ""))
        xmls.add((xml.name, index, root.findtext("filename")))
    assert xmls == {
        ("x_label1.xml", 0, "x.jpg"),
        ("x_label2.xml", 0, "x.jpg"),
        ("x_label1_2.xml", 1, "x_label1.jpg"),
    }
    assert _named_apart(folder) == ["- x_label1.xml: x", "- x_label1_2.xml: x_label1"]


def test_yolo_names_each_asset_s_label_file_and_image_apart(
    mocker: pytest_mock.MockerFixture, tmp_path: Path
):
    assets = [_asset(index, external_id) for index, external_id in enumerate(EXTERNAL_IDS)]

    folder = _export(mocker, tmp_path, "yolo", assets)

    images = {path.stem: path for path in (folder / "images").iterdir()}
    held = {}
    for label_file in (folder / "labels").iterdir():
        left = float(label_file.read_text().split()[1]) * SIZE - 2.5
        # YOLO pairs an image with the label file of its name
        held[_index(left)] = images[label_file.stem].read_bytes()
    assert held == {index: external_id.encode() for index, external_id in enumerate(EXTERNAL_IDS)}
    assert sorted(path.name for path in images.values()) == [
        "case.jpg",
        "case_2.JPG",
        "photo.jpg",
        "photo_2.jpg",
        "photo_3.png",
    ]
    assert _named_apart(folder) == [
        "- case.jpg: case.jpg",
        "- case_2.JPG: case.JPG",
        "- photo: photo",
        "- photo_2.jpg: photo.jpg",
        "- photo_3.png: photo.png",
    ]


@pytest.mark.parametrize("fmt", ["coco", "pascal_voc", "yolo"])
def test_an_asset_a_later_page_returns_again_is_exported_once(
    mocker: pytest_mock.MockerFixture, tmp_path: Path, fmt: str
):
    # Another asset labelled between two pages shifts "photo.jpg" onto the next one
    assets = [_asset(0, "photo.jpg"), _asset(1, "case.jpg"), _asset(0, "photo.jpg")]

    folder = _export(mocker, tmp_path, fmt, assets)

    images = folder / ("data" if fmt == "coco" else "images")
    assert sorted(path.name for path in images.iterdir()) == ["case.jpg", "photo.jpg"]
    assert _named_apart(folder) == []


def _held(archive: Path, fmt: str) -> dict[int, bytes]:
    """Each asset's box, by its index, with the archive's entry its label file names."""
    held = {}
    with ZipFile(archive) as zip_file:
        entries = set(zip_file.namelist())
        pairs = []
        if fmt == "coco":
            coco = json.loads(zip_file.read("labels.json"))
            file_names = {image["id"]: image["file_name"] for image in coco["images"]}
            pairs = [
                (annotation["bbox"][0], file_names[annotation["image_id"]])
                for annotation in coco["annotations"]
            ]
        else:
            for xml in (entry for entry in entries if entry.endswith(".xml")):
                root = ET.fromstring(zip_file.read(xml))
                x = float(root.findtext("object/bndbox/xmin") or "")
                pairs.append((x, f"images/{root.findtext('filename')}"))
        for x, image in pairs:
            assert image in entries, image
            held[_index(x)] = zip_file.read(image)
    return held


@pytest.mark.parametrize("fmt", ["coco", "pascal_voc"])
def test_folders_differing_only_by_case_are_archived_as_one(
    mocker: pytest_mock.MockerFixture, tmp_path: Path, fmt: str
):
    # macOS and Windows write a/photo.jpg into A/: labels.json and the XMLs name each image as
    # archived, whichever system exports
    external_ids = ["A/photo.jpg", "a/photo.jpg", "a/other.jpg"]
    assets = [_asset(index, external_id) for index, external_id in enumerate(external_ids)]

    folder = _export(mocker, tmp_path, fmt, assets)

    assert _held(tmp_path / "export.zip", fmt) == {
        index: external_id.encode() for index, external_id in enumerate(external_ids)
    }
    images = folder / ("data" if fmt == "coco" else "images")
    assert sorted(path.name for path in images.iterdir()) == ["A"]


# An image named like another asset's folder, whichever comes first, case aside, or once numbered
FOLDER_AND_IMAGE = [
    (["photo.jpg/crop.jpg", "photo.jpg"], ["- photo_2.jpg: photo.jpg"]),
    (["photo.jpg", "photo.jpg/crop.jpg"], ["- photo_2.jpg: photo.jpg"]),
    (["Photo.jpg", "photo.jpg/crop.jpg"], ["- Photo_2.jpg: Photo.jpg"]),
    (
        ["photo", "photo.jpg", "photo_2.jpg/crop.jpg"],
        ["- photo.jpg: photo", "- photo_3.jpg: photo.jpg"],
    ),
]


@pytest.mark.parametrize("fmt", ["coco", "pascal_voc"])
@pytest.mark.parametrize(("external_ids", "named_apart"), FOLDER_AND_IMAGE)
def test_an_image_named_like_another_asset_s_folder_is_numbered(
    mocker: pytest_mock.MockerFixture,
    tmp_path: Path,
    fmt: str,
    external_ids: list[str],
    named_apart: list[str],
):
    assets = [_asset(index, external_id) for index, external_id in enumerate(external_ids)]

    folder = _export(mocker, tmp_path, fmt, assets)

    assert _held(tmp_path / "export.zip", fmt) == {
        index: external_id.encode() for index, external_id in enumerate(external_ids)
    }
    assert _named_apart(folder) == named_apart


@pytest.mark.parametrize("external_ids", [external_ids for external_ids, _ in FOLDER_AND_IMAGE])
def test_yolo_refuses_an_image_named_like_another_asset_s_folder(
    mocker: pytest_mock.MockerFixture, tmp_path: Path, external_ids: list[str]
):
    # YOLO pairs an image with the label file of its name: it cannot be numbered alone
    assets = [_asset(index, external_id) for index, external_id in enumerate(external_ids)]

    with pytest.raises(FileExistsError, match="the folder of another asset's external id"):
        _export(mocker, tmp_path, "yolo", assets)


@pytest.mark.parametrize("fmt", ["coco", "pascal_voc", "yolo"])
@pytest.mark.parametrize("sent_back", [False, True])
def test_an_image_keeps_its_name_beside_a_folder_the_export_writes_no_image_in(
    mocker: pytest_mock.MockerFixture, tmp_path: Path, fmt: str, sent_back: bool
):
    # Left at its URL, or its label sent back and left out, photo.jpg/crop.jpg writes no folder
    # photo.jpg
    folder_asset = _asset(1, "photo.jpg/crop.jpg")
    if sent_back:
        folder_asset["latestLabel"]["isSentBackToQueue"] = True
    else:
        folder_asset["content"] = ""

    folder = _export(
        mocker,
        tmp_path,
        fmt,
        [_asset(0, "photo.jpg"), folder_asset],
        include_sent_back_labels=False,
    )

    assert _named_apart(folder) == []


def test_yolo_exports_an_image_left_at_its_url_named_like_another_asset_s_folder(
    mocker: pytest_mock.MockerFixture, tmp_path: Path
):
    # Not downloaded, the big image scene.jpg writes no image scene, the folder of scene/a.jpg
    assets = [_asset(0, "scene/a.jpg"), {**_asset(1, "scene.jpg"), "content": ""}]

    folder = _export(mocker, tmp_path, "yolo", assets)

    assert sorted(
        path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file()
    ) == [
        "README.kili.txt",
        "data.yaml",
        "images/scene/a.jpg",
        "labels/scene.txt",
        "labels/scene/a.txt",
    ]


def test_pascal_voc_names_an_image_left_at_its_url_apart(
    mocker: pytest_mock.MockerFixture, tmp_path: Path
):
    # photo is saved as photo.jpg; the big image photo.jpg, tiled, is not downloaded
    assets = [_asset(0, "photo"), {**_asset(1, "photo.jpg"), "content": ""}]

    folder = _export(mocker, tmp_path, "pascal_voc", assets)

    filenames = {}
    for xml in (folder / "labels").iterdir():
        root = ET.parse(xml).getroot()
        filenames[_index(float(root.findtext("object/bndbox/xmin") or ""))] = (
            xml.name,
            root.findtext("filename"),
        )
    assert filenames == {0: ("photo.xml", "photo.jpg"), 1: ("photo_2.jpg.xml", "photo_2.jpg")}
    assert _named_apart(folder) == ["- photo.jpg: photo", "- photo_2.jpg: photo.jpg"]


def test_pascal_voc_without_assets_names_each_image_apart(
    mocker: pytest_mock.MockerFixture, tmp_path: Path
):
    assets = [_asset(index, external_id) for index, external_id in enumerate(EXTERNAL_IDS)]

    folder = _export(mocker, tmp_path, "pascal_voc", assets, with_assets=False)

    filenames = {}
    for xml in (folder / "labels").iterdir():
        root = ET.parse(xml).getroot()
        filenames[_index(float(root.findtext("object/bndbox/xmin") or ""))] = root.findtext(
            "filename"
        )
    # As labels.json names them in COCO
    assert [filenames[index] for index in range(len(EXTERNAL_IDS))] == [
        "photo",
        "photo.jpg",
        "photo.png",
        "case.jpg",
        "case_2.JPG",
    ]
