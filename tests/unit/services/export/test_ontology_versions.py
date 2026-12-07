"""Tests of the ontology versions of an export: each label's, their ontologies and manifest."""

import json
from pathlib import Path
from zipfile import ZipFile

import pytest
import pytest_mock

from kili.exceptions import GraphQLError
from kili.presentation.client.label import LabelClientMethods
from kili.services.export import AbstractExporter, export_labels
from kili.services.export.exceptions import NotCompatibleOptions
from tests.fakes.fake_kili import FakeKili, mocked_kili_api_gateway_get_project

ONTOLOGIES = {1: {"jobs": {"OLD_JOB": {}}}, 2: {"jobs": {"JOB_0": {}}}}


def _label(version):
    return {
        "author": {"id": "u", "email": "a@kili.test", "firstname": "Ada", "lastname": "L"},
        "createdAt": "2026-01-01T10:00:00Z",
        "isLastForStep": True,
        "isLatestLabelForUser": True,
        "isSentBackToQueue": False,
        "jsonResponse": {"JOB_0": {"annotations": []}},
        "labelType": "DEFAULT",
        "modelName": None,
        "recordedOntologyVersion": version,
    }


def _assets(_filters, fields, _options):
    """An asset labeled on version 1, one on version 2, one before versioning.

    Each holds its label in the field the export type asks for; the label on version 1 was sent
    back.
    """
    labels_field = next(
        field.split(".")[0] for field in fields if field.endswith(".isSentBackToQueue")
    )
    assets = []
    for external_id, version in (("on-1", 1), ("on-2", 2), ("before", None)):
        label = {**_label(version), "isSentBackToQueue": version == 1}
        if f"{labels_field}.recordedOntologyVersion" not in fields:
            del label["recordedOntologyVersion"]
        assets.append(
            {
                "content": "https://example.com/image.jpg",
                "externalId": external_id,
                "id": external_id,
                "jsonContent": "",
                "jsonMetadata": {},
                "resolution": {"height": 100, "width": 100},
                labels_field: label if labels_field == "latestLabel" else [label],
            }
        )
    return assets


@pytest.fixture(name="kili")
def fixture_kili(mocker: pytest_mock.MockerFixture):
    mocker.patch.object(AbstractExporter, "_check_and_ensure_asset_access", return_value=None)
    kili = FakeKili()
    kili.kili_api_gateway.list_assets.side_effect = _assets
    kili.kili_api_gateway.count_assets.return_value = 3
    # The fake's gateway outlives a test
    kili.kili_api_gateway.list_ontology_version_snapshots.reset_mock()
    kili.kili_api_gateway.list_ontology_version_snapshots.side_effect = (
        lambda _project_id, numbers: [
            {"jsonInterface": json.dumps(ONTOLOGIES[number]), "number": number}
            for number in numbers
        ]
    )
    return kili


def _on_version(kili, current, snapshots_error=None):
    """Put the project on ontology version `current`.

    None is ontology versioning off; an error is raised, as a Kili version without ontology
    versions answers. `snapshots_error` is what a Kili version that knows the project's version but
    does not export the versions answers.
    """

    def get_project(project_id, fields):
        if list(fields) == ["ontologyVersionNumber"]:
            if isinstance(current, Exception):
                raise current
            return {"ontologyVersionNumber": current}
        return mocked_kili_api_gateway_get_project(project_id, fields)

    kili.kili_api_gateway.get_project.side_effect = get_project
    if snapshots_error is not None:
        kili.kili_api_gateway.list_ontology_version_snapshots.side_effect = snapshots_error


def _export(kili, folder: Path, **options) -> Path:
    archive = folder / "export.zip"
    export_labels(
        kili,
        asset_ids=[],
        project_id="object_detection",
        export_type=options.pop("export_type", "latest_from_last_step"),
        label_format=options.pop("label_format", "kili"),
        split_option=options.pop("split_option", "merged"),
        single_file=options.pop("single_file", True),
        output_file=str(archive),
        disable_tqdm=True,
        log_level="WARNING",
        with_assets=options.pop("with_assets", False),
        annotation_modifier=None,
        asset_filter_kwargs=None,
        normalized_coordinates=None,
        label_type_in=None,
        include_sent_back_labels=options.pop("include_sent_back_labels", None),
        **options,
    )
    extracted = folder / "extracted"
    with ZipFile(archive, "r") as zip_file:
        zip_file.extractall(extracted)
    return extracted


def _versions(extracted: Path) -> dict:
    """The ontology version of each asset's labels, whichever field holds them."""

    def labels(asset):
        held = asset.get("latestLabels") or asset.get("labels") or [asset.get("latestLabel")]
        return [label.get("ontologyVersion", "absent") for label in held if label]

    return {
        asset["externalId"]: labels(asset)
        for asset in json.loads((extracted / "data.json").read_text())
    }


def test_an_export_writes_each_label_s_version_the_ontologies_used_and_their_manifest(
    kili, tmp_path
):
    # Given
    _on_version(kili, 2)

    # When
    extracted = _export(kili, tmp_path)

    # Then
    assert _versions(extracted) == {"on-1": [1], "on-2": [2], "before": [None]}
    ontologies = sorted(path.name for path in (extracted / "ontologies").iterdir())
    assert ontologies == ["manifest.json", "ontology_v1.json", "ontology_v2.json"]
    assert json.loads((extracted / "ontologies/ontology_v1.json").read_text()) == ONTOLOGIES[1]
    assert json.loads((extracted / "ontologies/manifest.json").read_text()) == {
        "currentVersion": 2,
        "ontologyVersionFilter": "all",
        "versions": [
            {"version": 1, "labels": 1, "ontology": "ontologies/ontology_v1.json"},
            {"version": 2, "labels": 1, "ontology": "ontologies/ontology_v2.json"},
        ],
        "preVersioningLabels": 1,
    }


def test_an_export_of_the_current_version_leaves_the_other_labels_out(kili, tmp_path):
    # Given
    _on_version(kili, 2)

    # When
    extracted = _export(kili, tmp_path, ontology_version="current")

    # Then
    assert _versions(extracted) == {"on-2": [2]}
    ontologies = sorted(path.name for path in (extracted / "ontologies").iterdir())
    assert ontologies == ["manifest.json", "ontology_v2.json"]
    manifest = json.loads((extracted / "ontologies/manifest.json").read_text())
    assert manifest["ontologyVersionFilter"] == "current"
    assert manifest["preVersioningLabels"] == 0
    # After the call that checks Kili exports the versions, the one version used
    kili.kili_api_gateway.list_ontology_version_snapshots.assert_called_with(
        "object_detection", [2]
    )


@pytest.mark.parametrize(
    "current", [None, GraphQLError('Cannot query field "ontologyVersionNumber" on type "Project".')]
)
def test_an_export_without_ontology_versioning_is_written_as_before(kili, tmp_path, current):
    # Given: ontology versioning off for the organization, or a Kili version without it
    _on_version(kili, current)

    # When
    extracted = _export(kili, tmp_path)

    # Then
    assert _versions(extracted) == {"on-1": ["absent"], "on-2": ["absent"], "before": ["absent"]}
    assert not (extracted / "ontologies").exists()
    fields = kili.kili_api_gateway.list_assets.call_args.args[1]
    assert not any("OntologyVersion" in field for field in fields)
    kili.kili_api_gateway.list_ontology_version_snapshots.assert_not_called()


def _yolo_assets(extracted: Path) -> list:
    return sorted(path.stem for path in extracted.rglob("labels/*.txt"))


def _coco_assets(extracted: Path) -> list:
    labels = json.loads(next(extracted.rglob("labels.json")).read_text())
    return sorted(Path(image["file_name"]).stem for image in labels["images"])


@pytest.mark.parametrize(
    ("label_format", "assets_written"), [("yolo", _yolo_assets), ("coco", _coco_assets)]
)
def test_another_format_gets_the_ontologies_beside_its_files(
    kili, tmp_path, label_format, assets_written
):
    # Given
    _on_version(kili, 2)

    # When
    extracted = _export(
        kili, tmp_path, label_format=label_format, ontology_version="current", single_file=False
    )

    # Then
    assert json.loads((extracted / "ontologies/manifest.json").read_text())["versions"] == [
        {"version": 2, "labels": 1, "ontology": "ontologies/ontology_v2.json"}
    ]
    assert assets_written(extracted) == ["on-2"]


def test_an_export_of_the_current_version_downloads_the_media_it_exports_only(
    kili, tmp_path, mocker: pytest_mock.MockerFixture
):
    # Given
    _on_version(kili, 2)
    downloaded = []

    def download(assets):
        downloaded.extend(asset["externalId"] for asset in assets)
        return assets

    mocker.patch(
        "kili.services.export.tools.get_download_assets_function",
        side_effect=lambda _gateway, _download, fields, *_: (download, fields),
    )

    # When
    _export(kili, tmp_path, ontology_version="current", with_assets=True)

    # Then
    assert downloaded == ["on-2"]


def test_the_client_passes_the_ontology_versions_to_export(mocker: pytest_mock.MockerFixture):
    # Given
    service = mocker.patch("kili.presentation.client.label.export_labels")
    kili = LabelClientMethods()
    kili.kili_api_gateway = mocker.MagicMock()

    # When
    kili.export_labels("project", "export.zip", fmt="kili", ontology_version="current")

    # Then
    assert service.call_args.kwargs["ontology_version"] == "current"


def test_the_current_version_is_refused_without_ontology_versioning(kili, tmp_path):
    # Given
    _on_version(kili, None)

    # Then
    with pytest.raises(NotCompatibleOptions, match="needs ontology versioning"):
        _export(kili, tmp_path, ontology_version="current")


def test_an_unknown_choice_of_ontology_version_is_refused(kili, tmp_path):
    with pytest.raises(ValueError, match='ontology_version="latest" is none of all, current'):
        _export(kili, tmp_path, ontology_version="latest")


def test_a_kili_version_with_ontology_versions_but_not_their_export_exports_as_before(
    kili, tmp_path
):
    # Given: the project's version is answered, the query that came with the export is not
    _on_version(
        kili, 2, snapshots_error=GraphQLError('Cannot query field "ontologyVersionSnapshots".')
    )

    # When
    extracted = _export(kili, tmp_path)

    # Then: no label is asked for a version that Kili would refuse
    assert _versions(extracted) == {"on-1": ["absent"], "on-2": ["absent"], "before": ["absent"]}
    assert not (extracted / "ontologies").exists()
    fields = kili.kili_api_gateway.list_assets.call_args.args[1]
    assert not any("OntologyVersion" in field for field in fields)


def test_another_failure_while_reading_the_version_is_raised(kili, tmp_path):
    # Given
    _on_version(kili, GraphQLError("Too many requests"))

    # Then: not taken for ontology versioning being off
    with pytest.raises(GraphQLError, match="Too many requests"):
        _export(kili, tmp_path)


@pytest.mark.parametrize(
    ("export_type", "labels_field"),
    [("latest", "latestLabel"), ("latest_from_all_steps", "labels"), ("normal", "labels")],
)
def test_each_export_type_asks_its_labels_for_their_version(
    kili, tmp_path, export_type, labels_field
):
    # Given
    _on_version(kili, 2)

    # When
    extracted = _export(kili, tmp_path, export_type=export_type)

    # Then
    fields = kili.kili_api_gateway.list_assets.call_args.args[1]
    assert f"{labels_field}.recordedOntologyVersion" in fields
    assert _versions(extracted) == {"on-1": [1], "on-2": [2], "before": [None]}


def test_a_sent_back_label_left_out_is_not_counted_and_its_version_has_no_file(kili, tmp_path):
    # Given: the only label on version 1 was sent back
    _on_version(kili, 2)

    # When
    extracted = _export(kili, tmp_path, include_sent_back_labels=False)

    # Then
    assert _versions(extracted) == {"on-2": [2], "before": [None]}
    ontologies = sorted(path.name for path in (extracted / "ontologies").iterdir())
    assert ontologies == ["manifest.json", "ontology_v2.json"]
    manifest = json.loads((extracted / "ontologies/manifest.json").read_text())
    assert [version["version"] for version in manifest["versions"]] == [2]


@pytest.mark.parametrize(
    "export_type, written, counted",
    [
        ("latest_from_last_step", ["before.geojson", "on-1.geojson", "on-2.geojson"], [1, 2]),
        # The GeoJson format writes the latest labels only: a "normal" export fetches the others
        ("normal", [], []),
    ],
)
def test_a_geojson_export_counts_the_labels_it_writes_only(
    kili, tmp_path, mocker: pytest_mock.MockerFixture, export_type, written, counted
):
    # Given
    _on_version(kili, 2)
    mocker.patch(
        "kili.services.export.format.geojson.is_geotiff_asset_with_lat_lon_coords",
        return_value=True,
    )

    # When
    extracted = _export(
        kili, tmp_path, label_format="geojson", export_type=export_type, single_file=False
    )

    # Then
    assert sorted(path.name for path in extracted.rglob("labels/*.geojson")) == written
    manifest = json.loads((extracted / "ontologies/manifest.json").read_text())
    assert [version["version"] for version in manifest["versions"]] == counted
    assert manifest["preVersioningLabels"] == (1 if written else 0)
    ontologies = sorted(path.name for path in (extracted / "ontologies").iterdir())
    assert ontologies == ["manifest.json", *(f"ontology_v{number}.json" for number in counted)]


@pytest.mark.parametrize("label_format", ["yolo", "pascal_voc"])
def test_a_video_export_does_not_count_a_label_it_writes_no_file_for(
    kili, tmp_path, mocker: pytest_mock.MockerFixture, label_format
):
    # Given: a video project on version 2, an asset with a box on version 1 and one on version 2
    # whose label holds a classification only
    _on_version(kili, 2)
    get_project = kili.kili_api_gateway.get_project.side_effect
    kili.kili_api_gateway.get_project.side_effect = lambda project_id, fields: {
        **get_project(project_id, fields),
        **({"inputType": "VIDEO"} if "inputType" in fields else {}),
    }
    frame = tmp_path / "frame.jpg"
    frame.touch()
    mocker.patch("kili.services.export.format.voc.get_frame_dimensions", return_value=(1920, 1080))
    corners = [
        {"x": 0.1, "y": 0.4},
        {"x": 0.1, "y": 0.1},
        {"x": 0.3, "y": 0.1},
        {"x": 0.3, "y": 0.4},
    ]
    box = {
        "boundingPoly": [{"normalizedVertices": corners}],
        "categories": [{"name": "OBJECT_A"}],
        "isKeyFrame": True,
        "mid": "box",
        "type": "rectangle",
    }
    responses = {
        "with-box": (1, {"0": {"JOB_0": {"annotations": [box]}}}),
        "classified": (2, {"0": {"WEATHER": {"categories": [{"name": "SUNNY"}]}}}),
    }
    kili.kili_api_gateway.list_assets.side_effect = lambda *_: [
        {
            "content": "",
            "externalId": external_id,
            "id": external_id,
            "jsonContent": [str(frame)],
            "jsonMetadata": {},
            "latestLabels": [{**_label(version), "jsonResponse": response}],
        }
        for external_id, (version, response) in responses.items()
    ]

    # When
    extracted = _export(kili, tmp_path, label_format=label_format, single_file=False)

    # Then: no label file comes from the classified asset, and version 2 is not in the export
    label_files = sorted(path.stem for path in extracted.rglob("labels/*") if path.is_file())
    assert label_files == ["with-box_1"]
    manifest = json.loads((extracted / "ontologies/manifest.json").read_text())
    assert manifest["versions"] == [
        {"version": 1, "labels": 1, "ontology": "ontologies/ontology_v1.json"}
    ]
    ontologies = sorted(path.name for path in (extracted / "ontologies").iterdir())
    assert ontologies == ["manifest.json", "ontology_v1.json"]


def test_a_version_whose_ontology_is_not_found_fails_the_export_saying_which(kili, tmp_path):
    # Given
    _on_version(kili, 2)
    kili.kili_api_gateway.list_ontology_version_snapshots.side_effect = lambda _id, numbers: [
        {"jsonInterface": "{}", "number": number} for number in numbers if number != 1
    ]

    # Then
    with pytest.raises(ValueError, match=r"No ontology found for the versions \[1\]"):
        _export(kili, tmp_path)


_BOXES = {"on-1": (1, "OBJECT_Z"), "on-2": (2, "OBJECT_A"), "before": (None, "OBJECT_Z")}


def _with_a_removed_category(kili, boxes=None):
    """Put the project on version 2, JOB_0 having held OBJECT_Z on version 1.

    `boxes` are its assets, each with the version of its label and the category of its box: by
    default a box of OBJECT_Z made on version 1, a box of OBJECT_A made on version 2, and a box of
    OBJECT_Z made before versioning.
    """
    boxes = _BOXES if boxes is None else boxes
    _on_version(kili, 2)
    first = {
        "jobs": {
            "JOB_0": {
                "mlTask": "OBJECT_DETECTION",
                "tools": ["rectangle"],
                "content": {"categories": {"OBJECT_Z": {"name": "Z"}, "OBJECT_A": {"name": "A"}}},
            }
        }
    }
    kili.kili_api_gateway.list_ontology_version_snapshots.side_effect = lambda _id, numbers: [
        {"jsonInterface": json.dumps(first if number == 1 else {"jobs": {}}), "number": number}
        for number in numbers
    ]
    corners = [
        {"x": 0.1, "y": 0.4},
        {"x": 0.1, "y": 0.1},
        {"x": 0.3, "y": 0.1},
        {"x": 0.3, "y": 0.4},
    ]
    kili.kili_api_gateway.list_assets.side_effect = lambda *_: [
        {
            "content": "https://example.com/image.jpg",
            "externalId": external_id,
            "id": external_id,
            "jsonContent": "",
            "jsonMetadata": {},
            "resolution": {"height": 100, "width": 100},
            "latestLabels": [
                {
                    **_label(version),
                    "jsonResponse": {
                        "JOB_0": {
                            "annotations": [
                                {
                                    "boundingPoly": [{"normalizedVertices": corners}],
                                    "categories": [{"name": category}],
                                    "mid": "box",
                                    "type": "rectangle",
                                }
                            ]
                        }
                    },
                }
            ],
        }
        for external_id, (version, category) in boxes.items()
    ]


@pytest.mark.parametrize(("split_option", "job"), [("merged", "JOB_0/"), ("split", "")])
def test_a_coco_export_writes_an_annotation_on_a_category_a_later_version_removed(
    kili, tmp_path, split_option, job
):
    # Given
    _with_a_removed_category(kili)
    options = {"label_format": "coco", "single_file": False, "split_option": split_option}

    def labels_of(extracted: Path) -> dict:
        files = sorted(extracted.rglob("labels.json"))
        return json.loads(
            next(file for file in files if job or file.parent.name == "JOB_0").read_text()
        )

    # When
    current_labels = labels_of(
        _export(kili, tmp_path / "current", ontology_version="current", **options)
    )
    labels = labels_of(_export(kili, tmp_path / "all", **options))

    # Then: OBJECT_Z is a category after every current one, which keep their ids, and the
    # annotations made with it carry it; a label made before versioning is read with version 1
    categories = [(category["id"], category["name"]) for category in labels["categories"]]
    assert categories == [
        *((category["id"], category["name"]) for category in current_labels["categories"]),
        (len(current_labels["categories"]), f"{job}OBJECT_Z"),
    ]
    ids = {name: category_id for category_id, name in categories}
    images = {image["id"]: Path(image["file_name"]).stem for image in labels["images"]}
    assert {
        images[annotation["image_id"]]: annotation["category_id"]
        for annotation in labels["annotations"]
    } == {
        "on-1": ids[f"{job}OBJECT_Z"],
        "on-2": ids[f"{job}OBJECT_A"],
        "before": ids[f"{job}OBJECT_Z"],
    }


def test_a_yolo_export_writes_a_shape_of_a_category_a_later_version_removed(kili, tmp_path):
    # Given
    _with_a_removed_category(kili)

    # When
    current = _export(
        kili,
        tmp_path / "current",
        label_format="yolo",
        single_file=False,
        ontology_version="current",
    )
    extracted = _export(kili, tmp_path / "all", label_format="yolo", single_file=False)

    # Then: OBJECT_Z is a class after every current one, and the label files made with it hold it
    names = next(extracted.rglob("data.yaml")).read_text().splitlines()[-1]
    current_names = next(current.rglob("data.yaml")).read_text().splitlines()[-1]
    assert names == current_names[:-1] + ', "JOB_0/OBJECT_Z"]'
    classes = json.loads(names.removeprefix("names: "))
    assert {
        path.stem: [classes[int(line.split()[0])] for line in path.read_text().splitlines()]
        for path in extracted.rglob("labels/*.txt")
    } == {"on-1": ["JOB_0/OBJECT_Z"], "on-2": ["JOB_0/OBJECT_A"], "before": ["JOB_0/OBJECT_Z"]}


@pytest.mark.parametrize("label_format", ["coco", "yolo"])
def test_the_ontologies_are_fetched_once_for_the_categories_and_the_files(
    kili, tmp_path, label_format
):
    # Given
    _with_a_removed_category(kili)

    # When
    _export(kili, tmp_path, label_format=label_format, single_file=False)

    # Then: after the call that checks Kili exports the versions, one call for the versions read
    calls = kili.kili_api_gateway.list_ontology_version_snapshots.call_args_list
    assert [call.args[1] for call in calls] == [[], [1, 2]]


@pytest.mark.parametrize(
    ("label_format", "listing"), [("coco", "labels.json"), ("yolo", "data.yaml")]
)
def test_a_label_made_before_versioning_is_read_with_the_first_version(
    kili, tmp_path, label_format, listing
):
    # Given: no label made on version 1, one made before versioning holding a box of OBJECT_Z
    _with_a_removed_category(kili, {"on-2": _BOXES["on-2"], "before": _BOXES["before"]})

    # When
    extracted = _export(kili, tmp_path, label_format=label_format, single_file=False)

    # Then: version 1 is fetched for its categories, and gets no file
    assert "JOB_0/OBJECT_Z" in next(extracted.rglob(listing)).read_text()
    calls = kili.kili_api_gateway.list_ontology_version_snapshots.call_args_list
    assert calls[-1].args[1] == [1, 2]
    assert sorted(path.name for path in extracted.rglob("ontologies/*")) == [
        "manifest.json",
        "ontology_v2.json",
    ]
