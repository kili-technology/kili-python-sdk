"""The Kili format leaves out an asset without the size its pixel coordinates need."""

import json
import logging
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import pytest
import pytest_mock

from kili.adapters.http_client import HttpClient
from kili.adapters.kili_api_gateway.kili_api_gateway import KiliAPIGateway
from kili.core.graphql.graphql_client import GraphQLClient
from kili.domain_api.exports import ExportNamespace
from kili.presentation.client.label import LabelClientMethods
from kili.services.export.format.base import AbstractExporter
from kili.services.export.format.kili import KiliExporter

BOX_JOB = {
    "content": {"categories": {"A": {"children": [], "name": "A"}}, "input": "radio"},
    "instruction": "Boxes",
    "isChild": False,
    "mlTask": "OBJECT_DETECTION",
    "required": 0,
    "tools": ["rectangle"],
}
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


def _rectangle(x_0: float, y_0: float, x_1: float, y_1: float) -> list[dict]:
    return [{"x": x_0, "y": y_1}, {"x": x_0, "y": y_0}, {"x": x_1, "y": y_0}, {"x": x_1, "y": y_1}]


def _label(json_response: dict) -> dict:
    return {
        "author": {"email": "a@b.c", "firstname": "A", "id": "user", "lastname": "B"},
        "createdAt": "2026-12-04T10:00:00.000Z",
        "isLatestLabelForUser": True,
        "jsonResponse": json_response,
        "labelType": "DEFAULT",
    }


def _pdf_asset(external_id: str, pages: list[int], page_resolutions) -> dict:
    """A PDF asset with one box over `pages`, a ring per page, as the backend stores it."""
    rings = [_rectangle(0.1, 0.2, 0.5, 0.4) for _ in pages]
    box = {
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
    return {
        "content": "https://storage/doc.pdf",
        "externalId": external_id,
        "id": f"id-{external_id}",
        "jsonContent": "",
        "jsonMetadata": {},
        "latestLabel": _label({"BOX_JOB": {"annotations": [box]}}),
        "pageResolutions": page_resolutions,
        "resolution": None,
    }


def _box(**extra) -> dict:
    return {
        "boundingPoly": [{"normalizedVertices": _rectangle(0.1, 0.2, 0.5, 0.4)}],
        "categories": [{"name": "A"}],
        "children": {},
        "mid": "box",
        "type": "rectangle",
        **extra,
    }


def _image_asset(external_id: str, resolution) -> dict:
    return {
        "content": f"https://storage/{external_id}.jpg",
        "externalId": external_id,
        "id": f"id-{external_id}",
        "jsonContent": "",
        "jsonMetadata": {},
        "latestLabel": _label({"BOX_JOB": {"annotations": [_box()]}}),
        "pageResolutions": None,
        "resolution": resolution,
    }


def _video_asset(external_id: str, resolution) -> dict:
    return {
        "content": f"https://storage/{external_id}.mp4",
        "externalId": external_id,
        "id": f"id-{external_id}",
        "jsonContent": "",
        "jsonMetadata": {},
        "latestLabel": _label({"0": {"BOX_JOB": {"annotations": [_box(isKeyFrame=True)]}}}),
        "pageResolutions": None,
        "resolution": resolution,
    }


@pytest.fixture()
def kili(
    kili_api_gateway: KiliAPIGateway, graphql_client: GraphQLClient, http_client: HttpClient
) -> LabelClientMethods:
    """A client on the conftest's gateway and clients."""
    kili = LabelClientMethods()
    kili.api_endpoint = "https://"  # type: ignore
    kili.api_key = ""  # type: ignore
    kili.kili_api_gateway = kili_api_gateway
    kili.graphql_client = graphql_client  # pyright: ignore[reportGeneralTypeIssues]
    kili.http_client = http_client  # pyright: ignore[reportGeneralTypeIssues]
    return kili


def _export(
    mocker: pytest_mock.MockerFixture,
    kili: LabelClientMethods,
    input_type: str,
    assets: list[dict],
    **kwargs,
):
    """The labels of each asset by external id, and the README, of a Kili format export."""
    mocker.patch("kili.services.export.format.base.fetch_assets", return_value=assets)
    mocker.patch.object(AbstractExporter, "_check_and_ensure_asset_access", return_value=None)
    kili.kili_api_gateway.get_project.return_value = {
        "dataConnections": None,
        "description": "",
        "id": "fake_proj_id",
        "inputType": input_type,
        "jsonInterface": {"jobs": {"BOX_JOB": BOX_JOB}},
        "title": "Project",
    }

    with TemporaryDirectory() as export_folder:
        export_filename = str(Path(export_folder) / "export.zip")
        kili.export_labels("fake_proj_id", export_filename, fmt="kili", **kwargs)
        with ZipFile(export_filename) as archive:
            labels = {
                Path(name).stem: json.loads(archive.read(name))
                for name in archive.namelist()
                if name.startswith("labels/") and name.endswith(".json")
            }
            readme = archive.read("README.kili.txt").decode()
    return labels, readme


def _vertices_keys(value) -> set:
    """The keys holding pixel coordinates anywhere in `value`."""
    if isinstance(value, list):
        return set().union(*(_vertices_keys(item) for item in value))
    if isinstance(value, dict):
        return {key for key in value if key == "vertices"}.union(
            *(_vertices_keys(item) for item in value.values())
        )
    return set()


def _pdf_assets() -> list[dict]:
    return [
        _pdf_asset("pdf-sized", [1, 2], [PAGE_1, PAGE_2]),
        _pdf_asset("pdf-unsized", [1], None),
        _pdf_asset("pdf-partial", [2], [PAGE_1]),
    ]


@pytest.mark.parametrize("normalized_coordinates", [None, False])
def test_kili_export_in_pixels_leaves_out_a_pdf_without_its_page_sizes(
    mocker: pytest_mock.MockerFixture,
    kili: LabelClientMethods,
    caplog: pytest.LogCaptureFixture,
    normalized_coordinates,
):
    with caplog.at_level(logging.WARNING, logger="kili.services.export"):
        labels, readme = _export(
            mocker, kili, "PDF", _pdf_assets(), normalized_coordinates=normalized_coordinates
        )

    assert list(labels) == ["pdf-sized"]
    box = labels["pdf-sized"]["latestLabel"]["jsonResponse"]["BOX_JOB"]["annotations"][0]
    # Each ring scaled with its own page's size
    assert box["annotations"][0]["polys"][0]["vertices"] == [
        _rectangle(60, 160, 300, 320),
        _rectangle(100, 400, 500, 800),
    ]
    assert PAGE_SIZES_NOTE in readme
    warnings = [record.getMessage() for record in caplog.records]
    assert any(m.startswith("Asset pdf-unsized left out of the export: ") for m in warnings)
    assert any(m.startswith("Asset pdf-partial left out of the export: ") for m in warnings)


def test_kili_export_in_normalized_coordinates_needs_no_page_size(
    mocker: pytest_mock.MockerFixture, kili: LabelClientMethods
):
    labels, readme = _export(mocker, kili, "PDF", _pdf_assets(), normalized_coordinates=True)

    assert sorted(labels) == ["pdf-partial", "pdf-sized", "pdf-unsized"]
    assert not _vertices_keys(labels)
    assert "Left out" not in readme


@pytest.mark.parametrize(
    ("input_type", "asset"), [("IMAGE", _image_asset), ("VIDEO", _video_asset)]
)
def test_kili_export_in_pixels_leaves_out_an_asset_without_its_resolution(
    mocker: pytest_mock.MockerFixture, kili: LabelClientMethods, input_type, asset
):
    assets = [asset("sized", {"width": 1000, "height": 500}), asset("unsized", None)]

    labels, readme = _export(mocker, kili, input_type, assets)

    assert list(labels) == ["sized"]
    assert _vertices_keys(labels) == {"vertices"}
    assert RESOLUTION_NOTE in readme


@pytest.mark.parametrize(
    ("input_type", "asset"), [("IMAGE", _image_asset), ("VIDEO", _video_asset)]
)
def test_kili_export_in_normalized_coordinates_needs_no_resolution(
    mocker: pytest_mock.MockerFixture, kili: LabelClientMethods, input_type, asset
):
    assets = [asset("sized", {"width": 1000, "height": 500}), asset("unsized", None)]

    labels, _ = _export(mocker, kili, input_type, assets, normalized_coordinates=True)

    assert sorted(labels) == ["sized", "unsized"]
    assert not _vertices_keys(labels)


def test_kili_export_leaves_out_an_asset_whose_labels_it_cannot_read(
    mocker: pytest_mock.MockerFixture,
    kili: LabelClientMethods,
    caplog: pytest.LogCaptureFixture,
):
    """Any conversion error leaves its asset out, as Kili's own export does, not the export."""
    unreadable = _image_asset("unreadable", {"width": 1000, "height": 500})
    box = unreadable["latestLabel"]["jsonResponse"]["BOX_JOB"]["annotations"][0]
    box["boundingPoly"][0]["normalizedVertices"][0] = {"x": 0.1}
    assets = [_image_asset("sized", {"width": 1000, "height": 500}), unreadable]

    with caplog.at_level(logging.WARNING, logger="kili.services.export"):
        labels, readme = _export(mocker, kili, "IMAGE", assets)

    assert list(labels) == ["sized"]
    assert NOT_CONVERTED_NOTE in readme
    warnings = [record.getMessage() for record in caplog.records]
    assert any(m.startswith("Asset unreadable left out of the export: ") for m in warnings)


def _image_exporter(mocker: pytest_mock.MockerFixture, folder: Path) -> KiliExporter:
    """A Kili format exporter of an image project, with its media downloaded into `folder`."""
    mocker.patch.object(KiliExporter, "__init__", return_value=None)
    exporter = KiliExporter()  # type: ignore  # pylint: disable=no-value-for-parameter
    exporter.export_root_folder = folder
    exporter.project_id = "project_id"  # type: ignore
    exporter.with_assets = True
    exporter.normalized_coordinates = None
    exporter.logger = logging.getLogger("kili.services.export")
    exporter.project = {"inputType": "IMAGE", "jsonInterface": {"jobs": {"BOX_JOB": BOX_JOB}}}  # type: ignore
    exporter.images_folder.mkdir(parents=True)
    return exporter


def test_an_asset_left_out_leaves_its_downloaded_media_out_of_the_archive(
    mocker: pytest_mock.MockerFixture, tmp_path
):
    exporter = _image_exporter(mocker, tmp_path)
    outside = tmp_path / "outside.jpg"
    outside.write_bytes(b"not the export's")
    sized, unsized = (
        _image_asset("sized", {"width": 10, "height": 10}),
        _image_asset("unsized", None),
    )
    for asset in (sized, unsized):
        asset["content"] = str(exporter.images_folder / f"{asset['externalId']}.jpg")
        Path(asset["content"]).write_bytes(b"image")
    unsized["jsonContent"] = [str(outside)]

    converted, notes = exporter._convert_coordinates([sized, unsized])  # pylint: disable=protected-access

    assert [asset["externalId"] for asset in converted] == ["sized"]
    assert notes == [RESOLUTION_NOTE.rstrip("\n")]
    assert sorted(path.name for path in exporter.images_folder.iterdir()) == ["sized.jpg"]
    assert outside.is_file()


@pytest.mark.parametrize("left_out_first", [True, False])
def test_an_asset_left_out_keeps_the_media_an_exported_asset_shares(
    mocker: pytest_mock.MockerFixture, tmp_path, left_out_first
):
    """Two assets with one external id share their downloaded media: the one exported keeps it."""
    exporter = _image_exporter(mocker, tmp_path)
    sized, unsized = _image_asset("x", {"width": 10, "height": 10}), _image_asset("x", None)
    shared = exporter.images_folder / "x.jpg"
    shared.write_bytes(b"image")
    for asset in (sized, unsized):
        asset["content"] = str(shared)

    converted, _ = exporter._convert_coordinates(  # pylint: disable=protected-access
        [unsized, sized] if left_out_first else [sized, unsized]
    )

    assert converted == [sized]
    assert shared.is_file()


@pytest.mark.parametrize("normalized_coordinates", [None, True, False])
def test_the_exports_namespace_kili_method_passes_normalized_coordinates(
    mocker: pytest_mock.MockerFixture, kili_api_gateway: KiliAPIGateway, normalized_coordinates
):
    """`kili.exports.kili()` exports pixel coordinates unless asked otherwise, as export_labels."""
    client = mocker.MagicMock(spec=LabelClientMethods)
    kili_api_gateway.get_project.return_value = {"workflowVersion": "V2"}
    kwargs = (
        {} if normalized_coordinates is None else {"normalized_coordinates": normalized_coordinates}
    )

    ExportNamespace(client, kili_api_gateway).kili(  # pyright: ignore[reportGeneralTypeIssues]
        project_id="project_id", output_path="export.zip", **kwargs
    )

    assert client.export_labels.call_args.kwargs["normalized_coordinates"] is normalized_coordinates
