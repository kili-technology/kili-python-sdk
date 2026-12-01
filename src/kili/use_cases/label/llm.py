"""Labels of LLM static projects, which Kili stores as annotations on the chat items."""

from uuid import uuid4

LLM_LABEL_LEVELS = {"completion", "round", "conversation"}
# A job with no level is a round job, as kili_formats reads it
DEFAULT_LEVEL = "round"
ANSWER_KEYS = {"CLASSIFICATION": "categories", "TRANSCRIPTION": "text"}


def is_llm_label(json_response: dict) -> bool:
    """A label in the shape `kili.llm.export` returns: its answers grouped by level."""
    return bool(json_response) and set(json_response) <= LLM_LABEL_LEVELS


def to_llm_annotations(label: dict, chat_items: list[dict], jobs: dict) -> list[dict]:
    """The annotations to create for a label in the shape `kili.llm.export` returns.

    `completion[job][chat item externalId]` answers on that chat item, `round[job][index]` on the
    round's user chat item, and `conversation[job]` on the conversation as a whole.
    """
    chat_item_ids = {item["id"]: item["id"] for item in chat_items}
    chat_item_ids.update(
        {item["externalId"]: item["id"] for item in chat_items if item.get("externalId")}
    )
    user_chat_item_ids = [item["id"] for item in chat_items if item["role"] == "USER"]

    def place(level: str, key: str) -> str:
        if level == "completion":
            if key not in chat_item_ids:
                raise ValueError(f"The conversation has no chat item '{key}'.")
            return chat_item_ids[key]
        index = int(key)
        if not 0 <= index < len(user_chat_item_ids):
            raise ValueError(f"The conversation has no round {key}.")
        return user_chat_item_ids[index]

    def answer_of(job_name: str, value) -> dict:
        key = ANSWER_KEYS.get(jobs[job_name]["mlTask"])
        if key is None or not isinstance(value, dict) or key not in value:
            raise ValueError(
                f"Job '{job_name}' ({jobs[job_name]['mlTask']}): expected an answer"
                f" {{'categories': [...]}} for a classification or {{'text': ...}} for a"
                f" transcription, got {value!r}."
            )
        return (
            {"categories": value["categories"]} if key == "categories" else {"value": value["text"]}
        )

    annotations = []
    for level, answers in label.items():
        for job_name, answer in answers.items():
            if job_name not in jobs:
                raise ValueError(f"The project has no job '{job_name}'.")
            job_level = jobs[job_name].get("level", DEFAULT_LEVEL)
            if job_level != level:
                raise ValueError(f"Job '{job_name}' is a {job_level} job, not a {level} one.")
            placed = (
                [(None, answer)]
                if level == "conversation"
                else [(place(level, key), value) for key, value in answer.items()]
            )
            for chat_item_id, value in placed:
                annotation_id = uuid4().hex
                annotations.append(
                    {
                        "id": annotation_id,
                        "chatItemId": chat_item_id,
                        "job": job_name,
                        "path": [],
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
                )
    return annotations
