"""Labels of LLM static projects, which Kili stores as annotations on the chat items."""

from typing import Optional
from uuid import uuid4

LLM_LABEL_LEVELS = {"completion", "round", "conversation"}
# The key of a job's answer, and the type of its value
ANSWER_KEYS = {"CLASSIFICATION": ("categories", list), "TRANSCRIPTION": ("text", str)}
# The labeling interface shows a job with any other input, or none, as a single choice
MULTIPLE_CHOICE_INPUTS = {"checkbox", "multipleDropdown"}
# The chat items the labeling interface shows a completion job's answer on
COMPLETION_ROLES = {"ASSISTANT", "TOOL"}


def is_llm_label(json_response: dict) -> bool:
    """A label in the shape `kili.llm.export` returns: its answers grouped by level."""
    return bool(json_response) and set(json_response) <= LLM_LABEL_LEVELS


def to_llm_annotations(label: dict, chat_items: list[dict], jobs: dict) -> list[dict]:
    """The annotations to create for a label in the shape `kili.llm.export` returns.

    `completion[job][chat item externalId]` answers on that chat item, `round[job][index]` on the
    round's user chat item, and `conversation[job]` on the conversation as a whole. The answers to
    the sub-jobs an answer opens are nested in it, under `children` by job, or under
    `childrenByCategory` by picked category then job, which wins for a job that is in both.
    """
    chat_items_by_key = {item["id"]: item for item in chat_items}
    chat_items_by_key.update(
        {item["externalId"]: item for item in chat_items if item.get("externalId")}
    )
    user_chat_item_ids = [item["id"] for item in chat_items if item["role"] == "USER"]

    def place(level: str, key: str) -> str:
        if level == "completion":
            if key not in chat_items_by_key:
                raise ValueError(f"The conversation has no chat item '{key}'.")
            if chat_items_by_key[key]["role"] not in COMPLETION_ROLES:
                raise ValueError(
                    f"Chat item '{key}' is a {chat_items_by_key[key]['role']} one: a completion"
                    " job answers an ASSISTANT or TOOL chat item."
                )
            return chat_items_by_key[key]["id"]
        index = int(key) if str(key).isdigit() else -1
        if not 0 <= index < len(user_chat_item_ids):
            raise ValueError(f"The conversation has no round {key}.")
        return user_chat_item_ids[index]

    def answer_of(job_name: str, value) -> dict:
        job = jobs[job_name]
        key, value_type = ANSWER_KEYS.get(job["mlTask"], (None, None))
        if key is None or not isinstance(value, dict) or not isinstance(value.get(key), value_type):
            raise ValueError(
                f"Job '{job_name}' ({job['mlTask']}): expected an answer"
                f" {{'categories': [...]}} for a classification or {{'text': '...'}} for a"
                f" transcription, got {value!r}."
            )
        if key == "text":
            return {"value": value["text"]}
        # The labeling interface shows only its job's categories, and one on a single-choice job
        content = job.get("content", {})
        known = content.get("categories", {})
        for category in value["categories"]:
            if category not in known:
                raise ValueError(
                    f"Job '{job_name}' has no category {category!r}: its categories are"
                    f" {sorted(known)}."
                )
        if content.get("input") not in MULTIPLE_CHOICE_INPUTS and len(value["categories"]) > 1:
            raise ValueError(f"Job '{job_name}' takes one category, got {value['categories']!r}.")
        return {"categories": list(dict.fromkeys(value["categories"]))}

    def sub_answers_of(job_name: str, value: dict) -> list[tuple[str, str, dict]]:
        """The answers nested in one: the category that opens each, its sub-job and its value."""
        children = value.get("children") or {}
        by_category = value.get("childrenByCategory") or {}
        if not (
            isinstance(children, dict)
            and isinstance(by_category, dict)
            and all(isinstance(answers, dict) for answers in by_category.values())
        ):
            raise ValueError(
                f"Job '{job_name}': expected 'children' to be {{sub-job: answer}} and"
                " 'childrenByCategory' to be {category: {sub-job: answer}}."
            )
        nested: list[tuple[Optional[str], str, dict]] = [
            (category, sub_job, answer)
            for category, answers in by_category.items()
            for sub_job, answer in answers.items()
        ]
        placed_jobs = {sub_job for _, sub_job, _ in nested}
        nested += [
            (None, sub_job, answer)
            for sub_job, answer in children.items()
            if sub_job not in placed_jobs
        ]
        categories = jobs[job_name].get("content", {}).get("categories", {})
        opened = []
        for category, sub_job, answer in nested:
            if sub_job not in jobs:
                raise ValueError(f"The project has no job '{sub_job}'.")
            opening = [
                pick
                for pick in dict.fromkeys(value.get("categories", []))
                if category in (None, pick) and sub_job in (categories[pick].get("children") or [])
            ]
            if not opening:
                raise ValueError(f"The answer to job '{job_name}' does not open job '{sub_job}'.")
            opened += [(pick, sub_job, answer) for pick in opening]
        return opened

    def annotations_of(job_name: str, value, chat_item_id: Optional[str], path: list) -> list[dict]:
        annotation_id = uuid4().hex
        annotation = {
            "id": annotation_id,
            "chatItemId": chat_item_id,
            "job": job_name,
            "path": path,
            "task": jobs[job_name]["mlTask"],
            "values": [
                {
                    "id": annotation_id,
                    "annotationId": annotation_id,
                    "isPrediction": False,
                    **answer_of(job_name, value),
                }
            ],
        }
        return [annotation] + [
            sub_annotation
            for category, sub_job, answer in sub_answers_of(job_name, value)
            for sub_annotation in annotations_of(
                sub_job, answer, chat_item_id, [*path, [annotation_id, category]]
            )
        ]

    annotations = []
    for level, answers in label.items():
        for job_name, answer in (answers or {}).items():
            if job_name not in jobs:
                raise ValueError(f"The project has no job '{job_name}'.")
            # The labeling interface shows no job without a level
            job_level = jobs[job_name].get("level")
            if job_level != level:
                raise ValueError(
                    f"Job '{job_name}' is a {job_level or 'level-less'} job, not a {level} one."
                )
            placed = (
                [(None, answer)]
                if level == "conversation"
                else [(place(level, key), value) for key, value in answer.items()]
            )
            for chat_item_id, value in placed:
                annotations += annotations_of(job_name, value, chat_item_id, [])
    return annotations
