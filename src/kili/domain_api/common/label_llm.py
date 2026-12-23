"""Labels of LLM static projects, which Kili stores as annotations on the chat items."""

from collections.abc import Sequence
from typing import Any, Optional
from uuid import uuid4

from kili.domain_api.graphql.generated.asset_chat_items import AssetChatItemsChatItems
from kili.domain_api.graphql.generated.enums import ChatItemRole
from kili.domain_api.graphql.generated.input_types import (
    AnnotationCreateInput,
    AnnotationValueCreateInput,
)

LLM_LABEL_LEVELS = {"completion", "round", "conversation"}
SINGLE_CHOICE_INPUTS = {"radio", "singleDropdown"}
# the chat items the labeling interface shows the answer of a completion job on
COMPLETION_ROLES = {ChatItemRole.ASSISTANT, ChatItemRole.TOOL}


def is_llm_label(json_response: dict[str, Any]) -> bool:
    """Whether a label groups its answers by level, as the labels of LLM projects do."""
    return bool(json_response) and set(json_response) <= LLM_LABEL_LEVELS


def _chat_item_id(level: str, key: str, chat_items: Sequence[AssetChatItemsChatItems]) -> str:
    """The chat item an answer of a completion or of a round job is given on."""
    if level == "completion":
        by_key = {item.id: item for item in chat_items}
        by_key.update({item.external_id: item for item in chat_items if item.external_id})
        if key not in by_key:
            raise ValueError(f"The conversation has no chat item '{key}'.")
        if by_key[key].role not in COMPLETION_ROLES:
            raise ValueError(
                f"Chat item '{key}' is a {by_key[key].role.value} one: a completion job answers"
                " an ASSISTANT or TOOL chat item."
            )
        return by_key[key].id
    user_chat_item_ids = [item.id for item in chat_items if item.role == ChatItemRole.USER]
    index = int(key) if str(key).isdigit() else -1
    if not 0 <= index < len(user_chat_item_ids):
        raise ValueError(f"The conversation has no round {key}.")
    return user_chat_item_ids[index]


def _value(
    annotation_id: str, job_name: str, job: dict[str, Any], answer: Any
) -> AnnotationValueCreateInput:
    """The value of the annotation that holds the answer to a job."""
    ml_task = job["mlTask"]
    text = answer.get("text") if isinstance(answer, dict) else None
    categories = answer.get("categories") if isinstance(answer, dict) else None
    if ml_task == "TRANSCRIPTION" and isinstance(text, str):
        return AnnotationValueCreateInput(
            id=annotation_id, annotation_id=annotation_id, is_prediction=False, value=text
        )
    if ml_task != "CLASSIFICATION" or not isinstance(categories, list):
        raise ValueError(
            f"Job '{job_name}' ({ml_task}): expected an answer {{'categories': [...]}} for a"
            f" classification or {{'text': '...'}} for a transcription, got {answer!r}."
        )
    # the labeling interface shows the categories of the job only, and one of them on a
    # single-choice job or on a round or conversation job, which it renders as radios
    content = job.get("content", {})
    known = content.get("categories", {})
    for category in categories:
        if category not in known:
            raise ValueError(
                f"Job '{job_name}' has no category {category!r}: its categories are"
                f" {sorted(known)}."
            )
    single_choice = content.get("input") in SINGLE_CHOICE_INPUTS or job["level"] != "completion"
    if single_choice and len(categories) > 1:
        raise ValueError(f"Job '{job_name}' takes one category, got {categories!r}.")
    return AnnotationValueCreateInput(
        id=annotation_id, annotation_id=annotation_id, is_prediction=False, categories=categories
    )


def to_llm_annotations(
    json_response: dict[str, Any],
    chat_items: Sequence[AssetChatItemsChatItems],
    jobs: dict[str, Any],
) -> list[AnnotationCreateInput]:
    """The annotations to create for a label that groups its answers by level.

    `completion[job][chat item]` answers on the chat item of that id or external id,
    `round[job][index]` on the user chat item of the round, and `conversation[job]` on the
    conversation as a whole.

    Raises:
        ValueError: an answer names a job, a chat item, a round or a category that does not
            exist, or does not have the shape its job takes.
    """
    annotations: list[AnnotationCreateInput] = []
    for level, answers in json_response.items():
        for job_name, answer in (answers or {}).items():
            if job_name not in jobs:
                raise ValueError(f"The project has no job '{job_name}'.")
            job = jobs[job_name]
            # the labeling interface shows no job without a level
            if job.get("level") != level:
                raise ValueError(
                    f"Job '{job_name}' is a {job.get('level') or 'level-less'} job, not a"
                    f" {level} one."
                )
            placed: list[tuple[Optional[str], Any]]
            if level == "conversation":
                placed = [(None, answer)]
            elif isinstance(answer, dict):
                placed = [
                    (_chat_item_id(level, str(key), chat_items), value)
                    for key, value in answer.items()
                ]
            else:
                raise ValueError(
                    f"Job '{job_name}': expected one answer per"
                    f" {'chat item' if level == 'completion' else 'round'}, got {answer!r}."
                )
            for chat_item_id, value in placed:
                annotation_id = uuid4().hex
                annotations.append(
                    AnnotationCreateInput(
                        id=annotation_id,
                        chat_item_id=chat_item_id,
                        job=job_name,
                        path=[],
                        task=job["mlTask"],
                        values=[_value(annotation_id, job_name, job, value)],
                    )
                )
    return annotations
