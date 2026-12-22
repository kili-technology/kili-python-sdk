"""Helpers shared by the project workflow use cases."""

from typing import Optional, TypeVar

from kili.adapters.kili_api_gateway.project_workflow.common import get_assignees_to_add_ids
from kili.domain.types import ListOrTuple
from kili.exceptions import NotFound

T = TypeVar("T")


def required(value: Optional[T], name: str) -> T:
    """The value of an argument that only has a default so that the one before it can have one."""
    if value is None:
        raise ValueError(f"{name} is required")
    return value


def check_percentage(name: str, value: int) -> None:
    """Refuse a percentage out of 0 to 100."""
    if not 0 <= value <= 100:
        raise ValueError(f"The parameter {name} must be between 0 and 100 (included).")


def assignee_ids_of(
    members: list[dict], emails: list[str], step_type: str, step_name: str
) -> list[str]:
    """The ids of the members to assign to a step, each once: a review takes those who review."""
    ids = list(
        dict.fromkeys(
            get_assignees_to_add_ids(members, emails, exclude_labelers=step_type == "REVIEW")
        )
    )
    if not ids:
        raise ValueError(
            f"None of the assignees given can be assigned to step '{step_name}': a step needs"
            " at least one activated member of the project"
            + (", who is not a labeler" if step_type == "REVIEW" else "")
        )
    return ids


def fields_under(prefix: str, fields: ListOrTuple[str], method: str) -> tuple[str, ...]:
    """The fields asked of each step or group, under the prefix the workflow query nests it in.

    A review's percentage is refused: it belongs to the Sampling transition into the review.
    """
    if any(field.rsplit(".", 1)[-1] == "stepCoverage" for field in fields):
        raise ValueError(
            f"{method} does not answer stepCoverage: a review's percentage belongs to the Sampling"
            " transition into it, not to the step. The method client's get_steps still reads it,"
            " as steps.stepCoverage."
        )
    return tuple(f"{prefix}.{field}" for field in fields)


def find_by_id(items: Optional[list[dict]], item_id: str, kind: str) -> dict[str, object]:
    """The item of `items` that has the given id."""
    item = next((item for item in items or [] if item.get("id") == item_id), None)
    if item is None:
        raise NotFound(f"{kind} {item_id}")
    return item
