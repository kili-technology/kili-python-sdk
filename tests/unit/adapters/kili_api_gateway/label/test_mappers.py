import pytest

from kili.adapters.kili_api_gateway.label.mappers import append_label_data_mapper
from kili.adapters.kili_api_gateway.label.types import AppendLabelData
from kili.domain.asset import AssetId

ANNOTATION = {"chatItemId": "item-1", "job": "STEP", "path": [], "annotationValue": {}}


@pytest.mark.parametrize(
    ("annotations", "expected"),
    [
        ([ANNOTATION], {"annotationChanges": {"creates": [ANNOTATION]}}),
        (None, {}),
    ],
)
def test_annotations_are_sent_only_when_the_label_has_some(annotations, expected):
    data = AppendLabelData(
        asset_id=AssetId("asset-1"),
        author_id=None,
        client_version=None,
        json_response={},
        model_name=None,
        referenced_label_id=None,
        seconds_to_label=None,
        annotations=annotations,
    )

    sent = append_label_data_mapper(data)

    assert {k: v for k, v in sent.items() if k == "annotationChanges"} == expected
