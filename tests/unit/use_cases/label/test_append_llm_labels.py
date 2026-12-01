"""Labels appended in `kili.llm.export`'s shape on an LLM static project."""

import pytest

from kili.use_cases.label import LabelUseCases
from kili.use_cases.label.llm import to_llm_annotations
from kili.use_cases.label.types import LabelToCreateUseCaseInput


def classification(level, categories, input_type="radio"):
    return {
        "mlTask": "CLASSIFICATION",
        "level": level,
        "content": {"input": input_type, "categories": {name: {} for name in categories}},
    }


JOBS = {
    "VERDICT": classification("conversation", ["GOOD", "BAD"]),
    "WHY": {"mlTask": "TRANSCRIPTION", "level": "conversation"},
    "STEP": classification("completion", ["OK", "WRONG"]),
    "ROUND": classification("round", ["YES", "NO"]),
    "ERRORS": classification("completion", ["MADE_UP", "RUDE"], "checkbox"),
    "TAGS": classification("conversation", ["P", "R"], "checkbox"),
    "ROUND_TAGS": classification("round", ["P", "R"], "checkbox"),
    "NO_LEVEL": {"mlTask": "CLASSIFICATION", "content": {"categories": {"X": {}}}},
}
CHAT_ITEMS = [
    {"id": "id-s", "externalId": "s", "role": "SYSTEM"},
    {"id": "id-u1", "externalId": "u1", "role": "USER"},
    {"id": "id-a1", "externalId": "a1", "role": "ASSISTANT"},
    {"id": "id-u2", "externalId": "u2", "role": "USER"},
    {"id": "id-t2", "externalId": "t2", "role": "TOOL"},
    {"id": "id-a2", "externalId": None, "role": "ASSISTANT"},
]
LABEL = {
    "conversation": {
        "VERDICT": {"categories": ["BAD"]},
        "WHY": {"text": "Wrong rate"},
    },
    "completion": {
        "STEP": {
            "a1": {"categories": ["OK"]},
            "t2": {"categories": ["WRONG"]},
            "id-a2": {"categories": ["WRONG"]},
        },
        "ERRORS": {"a1": {"categories": ["MADE_UP", "RUDE"]}},
    },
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
            (
                "ERRORS",
                "id-a1",
                "CLASSIFICATION",
                {"categories": ["MADE_UP", "RUDE"], "isPrediction": False},
            ),
            ("STEP", "id-a1", "CLASSIFICATION", {"categories": ["OK"], "isPrediction": False}),
            ("STEP", "id-t2", "CLASSIFICATION", {"categories": ["WRONG"], "isPrediction": False}),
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
        ({"round": {"ROUND": {"last": {"categories": ["NO"]}}}}, "no round last"),
        ({"completion": {"STEP": {"u1": {"categories": ["OK"]}}}}, "'u1' is a USER one"),
        ({"completion": {"STEP": {"s": {"categories": ["OK"]}}}}, "'s' is a SYSTEM one"),
        ({"conversation": {"VERDICT": {"categories": ["bad"]}}}, "no category 'bad'"),
        ({"conversation": {"VERDICT": {"categories": "BAD"}}}, "expected an answer"),
        ({"conversation": {"VERDICT": {"categories": ["GOOD", "BAD"]}}}, "takes one category"),
        ({"conversation": {"TAGS": {"categories": ["P", "R"]}}}, "takes one category"),
        ({"round": {"ROUND_TAGS": {"0": {"categories": ["P", "R"]}}}}, "takes one category"),
        ({"round": {"NO_LEVEL": {"0": {"categories": ["X"]}}}}, "is a level-less job"),
        ({"conversation": {"WHY": {"text": 0.8}}}, "expected an answer"),
        ({"conversation": {"WHY": {"text": None}}}, "expected an answer"),
    ],
)
def test_an_answer_with_no_place_is_refused(label, message):
    with pytest.raises(ValueError, match=message):
        to_llm_annotations(label, CHAT_ITEMS, JOBS)


def test_a_level_without_answers_may_be_none():
    label = {
        "completion": None,
        "round": None,
        "conversation": {"VERDICT": {"categories": ["BAD"]}},
    }

    assert len(to_llm_annotations(label, CHAT_ITEMS, JOBS)) == 1


def append(gateway, *json_responses, project_id="project", asset_external_id=None):
    return LabelUseCases(gateway).append_labels(
        labels=[
            LabelToCreateUseCaseInput(
                asset_external_id=asset_external_id,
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
        project_id=project_id,
        fields=("id",),
        disable_tqdm=True,
    )


def sent_label(gateway, index=0):
    return gateway.append_many_labels.call_args.kwargs["data"].labels_data[index]


@pytest.fixture()
def llm_gateway(kili_api_gateway):
    kili_api_gateway.get_project.return_value = {
        "inputType": "LLM_STATIC",
        "jsonInterface": {"jobs": JOBS},
    }
    kili_api_gateway.list_chat_items.return_value = CHAT_ITEMS
    return kili_api_gateway


def test_an_llm_static_label_is_sent_as_its_annotations(llm_gateway):
    append(llm_gateway, {"conversation": {"VERDICT": {"categories": ["BAD"]}}})

    label = sent_label(llm_gateway)
    assert label.json_response == {}
    assert answers(label.annotations) == [
        ("VERDICT", None, "CLASSIFICATION", {"categories": ["BAD"], "isPrediction": False})
    ]


def test_without_a_project_id_the_project_of_the_first_asset_is_read(llm_gateway):
    llm_gateway.get_asset_project_id.return_value = "project-of-asset"

    append(llm_gateway, {"conversation": {"VERDICT": {"categories": ["BAD"]}}}, project_id=None)

    llm_gateway.get_asset_project_id.assert_called_with("asset")
    llm_gateway.get_project.assert_called_once_with(
        "project-of-asset", ("inputType", "jsonInterface")
    )
    assert len(sent_label(llm_gateway).annotations) == 1


def test_a_refused_answer_names_its_asset(llm_gateway):
    with pytest.raises(ValueError, match="Label of asset 'conv-7': .*no category 'bad'"):
        append(
            llm_gateway,
            {"conversation": {"VERDICT": {"categories": ["bad"]}}},
            asset_external_id="conv-7",
        )
    llm_gateway.append_many_labels.assert_not_called()


@pytest.mark.parametrize(
    ("input_type", "json_response"),
    [
        ("LLM_STATIC", {"VERDICT": {"categories": ["BAD"]}}),
        ("TEXT", {"conversation": {"VERDICT": {"categories": ["BAD"]}}}),
    ],
)
def test_any_other_label_is_sent_as_its_json_response(kili_api_gateway, input_type, json_response):
    kili_api_gateway.get_project.return_value = {
        "inputType": input_type,
        "jsonInterface": {"jobs": JOBS},
    }

    append(kili_api_gateway, json_response)

    label = sent_label(kili_api_gateway)
    assert label.json_response == json_response
    assert label.annotations is None


def test_each_label_of_a_mixed_batch_is_sent_in_its_own_shape(llm_gateway):
    append(
        llm_gateway,
        {"conversation": {"VERDICT": {"categories": ["BAD"]}}},
        {},
        {"completion": {"STEP": {"a1": {"categories": ["OK"]}}}},
    )

    assert len(sent_label(llm_gateway, 0).annotations) == 1
    assert sent_label(llm_gateway, 1).annotations is None
    assert sent_label(llm_gateway, 1).json_response == {}
    assert len(sent_label(llm_gateway, 2).annotations) == 1
    # Both LLM labels are on the same asset: its chat items are read once
    llm_gateway.list_chat_items.assert_called_once_with(
        "asset", fields=("id", "externalId", "role")
    )
