"""Labels appended in `kili.llm.export`'s shape on an LLM static project."""

from unittest.mock import MagicMock

import pytest

from kili.use_cases.label import LabelUseCases
from kili.use_cases.label.llm import to_llm_annotations
from kili.use_cases.label.types import LabelToCreateUseCaseInput

JOBS = {
    "VERDICT": {"mlTask": "CLASSIFICATION", "level": "conversation"},
    "WHY": {"mlTask": "TRANSCRIPTION", "level": "conversation"},
    "STEP": {"mlTask": "CLASSIFICATION", "level": "completion"},
    "ROUND": {"mlTask": "CLASSIFICATION", "level": "round"},
}
CHAT_ITEMS = [
    {"id": "id-u1", "externalId": "u1", "role": "USER"},
    {"id": "id-a1", "externalId": "a1", "role": "ASSISTANT"},
    {"id": "id-u2", "externalId": "u2", "role": "USER"},
    {"id": "id-a2", "externalId": None, "role": "ASSISTANT"},
]
LABEL = {
    "conversation": {"VERDICT": {"categories": ["BAD"]}, "WHY": {"text": "Wrong rate"}},
    "completion": {"STEP": {"a1": {"categories": ["OK"]}, "id-a2": {"categories": ["WRONG"]}}},
    "round": {"ROUND": {"1": {"categories": ["NO"]}}},
}


def answers(annotations):
    return sorted(
        (
            a["job"],
            a["chatItemId"],
            a["task"],
            {k: v for k, v in a["values"][0].items() if k not in {"id", "annotationId"}},
        )
        for a in annotations
    )


def test_each_answer_lands_on_its_chat_item():
    annotations = to_llm_annotations(LABEL, CHAT_ITEMS, JOBS)

    assert answers(annotations) == sorted(
        [
            ("VERDICT", None, "CLASSIFICATION", {"categories": ["BAD"], "isPrediction": False}),
            ("WHY", None, "TRANSCRIPTION", {"value": "Wrong rate", "isPrediction": False}),
            ("STEP", "id-a1", "CLASSIFICATION", {"categories": ["OK"], "isPrediction": False}),
            ("STEP", "id-a2", "CLASSIFICATION", {"categories": ["WRONG"], "isPrediction": False}),
            ("ROUND", "id-u2", "CLASSIFICATION", {"categories": ["NO"], "isPrediction": False}),
        ]
    )
    for annotation in annotations:
        assert annotation["values"][0]["annotationId"] == annotation["id"]


@pytest.mark.parametrize(
    ("label", "message"),
    [
        ({"completion": {"STEP": {"nope": {"categories": ["OK"]}}}}, "no chat item 'nope'"),
        ({"round": {"ROUND": {"2": {"categories": ["NO"]}}}}, "no round 2"),
        ({"conversation": {"OTHER": {"categories": ["X"]}}}, "no job 'OTHER'"),
        ({"conversation": {"VERDICT": {"code": "A_1"}}}, "expected an answer"),
        ({"conversation": {"VERDICT": {"text": "Bad"}}}, "expected an answer"),
        ({"completion": {"STEP": {"a1": "OK"}}}, "expected an answer"),
        ({"completion": {"VERDICT": {"a1": {"categories": ["BAD"]}}}}, "is a conversation job"),
    ],
)
def test_an_answer_with_no_place_is_refused(label, message):
    with pytest.raises(ValueError, match=message):
        to_llm_annotations(label, CHAT_ITEMS, JOBS)


def append(gateway, *json_responses):
    return LabelUseCases(gateway).append_labels(
        labels=[
            LabelToCreateUseCaseInput(
                asset_external_id=None,
                asset_id="asset",
                author_id=None,
                json_response=json_response,
                label_type="INFERENCE",
                model_name="judge",
                referenced_label_id=None,
                seconds_to_label=None,
            )
            for json_response in json_responses
        ],
        label_type="INFERENCE",
        overwrite=None,
        project_id="project",
        fields=("id",),
        disable_tqdm=True,
    )


def sent_label(gateway, index=0):
    return gateway.append_many_labels.call_args.kwargs["data"].labels_data[index]


def test_an_llm_static_label_is_sent_as_its_annotations():
    gateway = MagicMock()
    gateway.get_project.return_value = {"inputType": "LLM_STATIC", "jsonInterface": {"jobs": JOBS}}
    gateway.list_chat_items.return_value = CHAT_ITEMS

    append(gateway, {"conversation": {"VERDICT": {"categories": ["BAD"]}}})

    label = sent_label(gateway)
    assert label.json_response == {}
    assert answers(label.annotations) == [
        ("VERDICT", None, "CLASSIFICATION", {"categories": ["BAD"], "isPrediction": False})
    ]


@pytest.mark.parametrize(
    ("input_type", "json_response"),
    [
        ("LLM_STATIC", {"VERDICT": {"categories": ["BAD"]}}),
        ("TEXT", {"conversation": {"VERDICT": {"categories": ["BAD"]}}}),
    ],
)
def test_any_other_label_is_sent_as_its_json_response(input_type, json_response):
    gateway = MagicMock()
    gateway.get_project.return_value = {"inputType": input_type, "jsonInterface": {"jobs": JOBS}}

    append(gateway, json_response)

    label = sent_label(gateway)
    assert label.json_response == json_response
    assert label.annotations is None


def test_each_label_of_a_mixed_batch_is_sent_in_its_own_shape():
    gateway = MagicMock()
    gateway.get_project.return_value = {"inputType": "LLM_STATIC", "jsonInterface": {"jobs": JOBS}}
    gateway.list_chat_items.return_value = CHAT_ITEMS

    append(
        gateway,
        {"conversation": {"VERDICT": {"categories": ["BAD"]}}},
        {},
        {"completion": {"STEP": {"a1": {"categories": ["OK"]}}}},
    )

    assert len(sent_label(gateway, 0).annotations) == 1
    assert sent_label(gateway, 1).annotations is None
    assert sent_label(gateway, 1).json_response == {}
    assert len(sent_label(gateway, 2).annotations) == 1
    # Both LLM labels are on the same asset: its chat items are read once
    gateway.list_chat_items.assert_called_once_with("asset", fields=("id", "externalId", "role"))
