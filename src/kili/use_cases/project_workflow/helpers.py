"""Helpers shared by the project workflow use cases."""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Optional, TypeVar, cast

from kili.adapters.kili_api_gateway.project_workflow.common import get_assignees_to_add_ids
from kili.domain.types import ListOrTuple
from kili.exceptions import GraphQLError, NotFound

# How a GraphQL server refuses a field, an argument or an input field it does not know.
_UNKNOWN_TO_THE_SERVER = ("Cannot query field", "Unknown argument", "is not defined by type")


@contextmanager
def conditional_routing_required(method: str) -> Iterator[None]:
    """Explain the refusal of a Kili server that predates the conditional routing workflow."""
    try:
        yield
    except GraphQLError as error:
        if any(marker in str(error) for marker in _UNKNOWN_TO_THE_SERVER):
            raise GraphQLError(
                f"{method} needs a version of Kili that serves the conditional routing workflow,"
                " which this Kili server does not: upgrade it, or ask your administrator to:"
                f" {error}"
            ) from error
        raise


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


def check_consensus_change(
    disable_consensus: Optional[bool],
    consensus_coverage: Optional[int],
    number_of_expected_labels_for_consensus: Optional[int],
) -> None:
    """Refuse a consensus turned off and set in the same change, and a coverage out of range."""
    if disable_consensus and (
        consensus_coverage is not None or number_of_expected_labels_for_consensus is not None
    ):
        raise ValueError(
            "The parameter disable_consensus cannot be used with consensus_coverage or"
            " number_of_expected_labels_for_consensus."
        )
    if consensus_coverage is not None:
        check_percentage("consensus_coverage", consensus_coverage)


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


def emails_by_id_of(members: list[dict]) -> dict[str, str]:
    """The email of each project member, by user id."""
    return {member["user"]["id"]: member["user"]["email"] for member in members}


def with_assignee_emails(step: dict[str, object], emails_by_id: Mapping[str, str]) -> dict:
    """The step a mutation answered, each of its assignees given its email.

    A mutation is asked for the ids of the assignees only: the server answers their emails to a
    query, but fails to load them in a mutation's answer.
    """
    assignees = cast(list[dict], step.get("assignees") or [])
    return {
        **step,
        "assignees": [
            {"id": assignee["id"], "email": emails_by_id.get(assignee["id"])}
            for assignee in assignees
        ],
    }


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
