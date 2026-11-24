"""Use cases of the steps of a project workflow, for the domain client."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Optional, Union

from kili.adapters.kili_api_gateway.project_workflow.common import find_step, find_step_group
from kili.adapters.kili_api_gateway.project_workflow.types import (
    AddReviewStepInput,
    ProjectWorkflowDataKiliAPIGatewayInput,
    StepToUpdate,
)
from kili.domain.project import ProjectId, WorkflowStepDesignation
from kili.domain.types import ListOrTuple
from kili.exceptions import NotFound
from kili.use_cases.base import BaseUseCases
from kili.use_cases.project_workflow.helpers import (
    assignee_ids_of,
    check_consensus_change,
    check_percentage,
    conditional_routing_required,
    emails_by_id_of,
    fields_under,
    find_by_id,
    with_assignee_emails,
)

# What the domain client answers for a step, as the method client's get_steps does by default.
STEP_FIELDS = (
    "steps.type",
    "steps.name",
    "steps.id",
    "steps.stepGroupId",
    "steps.assignees.email",
    "steps.assignees.id",
)
# The same, asked of a mutation: the server fails to load the assignees' emails there, so they
# are filled in from what the use case already loaded.
STEP_MUTATION_FIELDS = tuple(field for field in STEP_FIELDS if field != "steps.assignees.email")
# What steps.list answers by default: also the properties create and update set.
STEP_LIST_FIELDS = (
    *STEP_FIELDS,
    "steps.sendBackStepId",
    "steps.useHoneypot",
    "steps.consensusCoverage",
    "steps.numberOfExpectedLabelsForConsensus",
)


class WorkflowStepUseCases(BaseUseCases):
    """Step use cases of the domain client."""

    def list_steps(
        self, project_id: ProjectId, fields: Optional[ListOrTuple[str]] = None
    ) -> list[dict[str, object]]:
        """List the steps of a project workflow, with the given fields of each."""
        asked = (
            fields_under("steps", fields, "steps.list") if fields is not None else STEP_LIST_FIELDS
        )
        return self._kili_api_gateway.get_steps(project_id, asked)

    def create_step(
        self,
        project_id: ProjectId,
        name: str,
        assignees: list[str],
        sample_percentage: int,
        group: Optional[str] = None,
        send_back_to_step: Optional[Union[str, WorkflowStepDesignation]] = None,
        use_honeypot: Optional[bool] = None,
        send_back_to_previous_step: Optional[bool] = None,
    ) -> dict[str, object]:
        """Create a review at the end of its group, through addReviewStep.

        addReviewStep is the only input taking a honeypot at creation. A labeling step is only
        created with its group.
        """
        check_percentage("sample_percentage", sample_percentage)
        _check_send_back(send_back_to_step, send_back_to_previous_step)
        context = self._kili_api_gateway.get_project_workflow_context(project_id)
        group_id = _group_id_for_new_step(context, group)
        send_back_step_id = (
            find_step(context, send_back_to_step)["id"] if send_back_to_step is not None else None
        )
        members = self._kili_api_gateway.list_activated_project_users(project_id)
        with _previous_step_required(send_back_to_previous_step):
            result = self._kili_api_gateway.create_review_step(
                AddReviewStepInput(
                    project_id=project_id,
                    step_name=name,
                    assignees=assignee_ids_of(members, assignees, "REVIEW", name),
                    step_coverage=sample_percentage,
                    use_honeypot=use_honeypot,
                    send_back_to_step=send_back_step_id,
                    step_group_id=group_id,
                    send_back_to_previous_step=send_back_to_previous_step,
                ),
                fields=STEP_MUTATION_FIELDS,
            )
        return with_assignee_emails(_new_step(result, name, group_id), emails_by_id_of(members))

    def update_step(
        self,
        project_id: ProjectId,
        step: Union[str, WorkflowStepDesignation],
        name: Optional[str] = None,
        consensus_coverage: Optional[int] = None,
        number_of_expected_labels_for_consensus: Optional[int] = None,
        use_honeypot: Optional[bool] = None,
        send_back_to_step: Optional[Union[str, WorkflowStepDesignation]] = None,
        disable_consensus: bool = False,
        send_back_to_previous_step: Optional[bool] = None,
    ) -> dict[str, object]:
        """Update the properties of a step, refusing those that do not fit its type."""
        context = self._kili_api_gateway.get_project_workflow_context(
            project_id, include_assignee_emails=True
        )
        target = find_step(context, step)
        has_consensus = (
            disable_consensus
            or consensus_coverage is not None
            or number_of_expected_labels_for_consensus is not None
        )
        if target.get("type") == "DEFAULT":
            for parameter, value in (
                ("send_back_to_step", send_back_to_step),
                ("send_back_to_previous_step", send_back_to_previous_step),
            ):
                if value is not None:
                    raise ValueError(
                        f"{parameter} is set on a review: step '{target['name']}' is a labeling"
                        " step"
                    )
        _check_send_back(send_back_to_step, send_back_to_previous_step)
        if target.get("type") == "REVIEW" and has_consensus:
            raise ValueError(
                f"Consensus is set on a labeling step: step '{target['name']}' is a review"
            )
        check_consensus_change(
            disable_consensus, consensus_coverage, number_of_expected_labels_for_consensus
        )
        if (
            name is None
            and not has_consensus
            and use_honeypot is None
            and send_back_to_step is None
            and send_back_to_previous_step is None
        ):
            raise ValueError("Give at least one property of the step to change")

        update: StepToUpdate = {
            "id": target["id"],
            "name": name,
            "consensus_coverage": consensus_coverage,
            "number_of_expected_labels_for_consensus": number_of_expected_labels_for_consensus,
            "use_honeypot": use_honeypot,
            "disable_consensus": disable_consensus or None,
            "send_back_step_id": (
                find_step(context, send_back_to_step)["id"]
                if send_back_to_step is not None
                else None
            ),
            "send_back_to_previous_step": send_back_to_previous_step,
        }
        with _previous_step_required(send_back_to_previous_step):
            result = self._kili_api_gateway.update_project_workflow(
                project_id,
                ProjectWorkflowDataKiliAPIGatewayInput(
                    enforce_step_separation=None,
                    create_steps=None,
                    update_steps=[update],
                    delete_steps=None,
                ),
                fields=STEP_MUTATION_FIELDS,
            )
        # The step keeps its assignees: their emails are those the context answered.
        return with_assignee_emails(
            find_by_id(result.get("steps"), target["id"], "step"),
            {assignee["id"]: assignee["email"] for assignee in target.get("assignees") or []},
        )

    def delete_step(
        self, project_id: ProjectId, step: Union[str, WorkflowStepDesignation]
    ) -> dict[str, str]:
        """Delete a step, whichever its place in its group."""
        context = self._kili_api_gateway.get_project_workflow_context(project_id)
        step_id = find_step(context, step)["id"]
        self._kili_api_gateway.update_project_workflow(
            project_id,
            ProjectWorkflowDataKiliAPIGatewayInput(
                enforce_step_separation=None,
                create_steps=None,
                update_steps=None,
                delete_steps=[step_id],
            ),
            fields=["steps{id}"],
        )
        return {"id": step_id}

    def add_reviewers(
        self, project_id: ProjectId, step: Union[str, WorkflowStepDesignation], emails: list[str]
    ) -> list[str]:
        """Add reviewers to a review step, answering the emails added."""
        return self._kili_api_gateway.add_reviewers_to_step(
            project_id, None, emails, step_id=self._step_id(project_id, step)
        )

    def remove_reviewers(
        self, project_id: ProjectId, step: Union[str, WorkflowStepDesignation], emails: list[str]
    ) -> list[str]:
        """Remove reviewers from a review step, answering the emails removed."""
        return self._kili_api_gateway.remove_reviewers_from_step(
            project_id, None, emails, step_id=self._step_id(project_id, step)
        )

    def add_labelers(
        self, project_id: ProjectId, step: Union[str, WorkflowStepDesignation], emails: list[str]
    ) -> list[str]:
        """Add labelers to a labeling step, answering the emails added."""
        return self._kili_api_gateway.add_labelers_to_step(
            project_id, None, emails, step_id=self._step_id(project_id, step)
        )

    def remove_labelers(
        self, project_id: ProjectId, step: Union[str, WorkflowStepDesignation], emails: list[str]
    ) -> list[str]:
        """Remove labelers from a labeling step, answering the emails removed."""
        return self._kili_api_gateway.remove_labelers_from_step(
            project_id, None, emails, step_id=self._step_id(project_id, step)
        )

    # The step's id, for the gateway's assignee methods, which take a step by id or by name and
    # group only; they read the workflow again to check the step's type.
    def _step_id(self, project_id: ProjectId, step: Union[str, WorkflowStepDesignation]) -> str:
        context = self._kili_api_gateway.get_project_workflow_context(project_id)
        return str(find_step(context, step)["id"])


def _check_send_back(
    send_back_to_step: Optional[Union[str, WorkflowStepDesignation]],
    send_back_to_previous_step: Optional[bool],
) -> None:
    if send_back_to_previous_step and send_back_to_step is not None:
        raise ValueError(
            "A review sends back to the step given in send_back_to_step, or to the step the asset"
            " came from with send_back_to_previous_step: not both"
        )


@contextmanager
def _previous_step_required(send_back_to_previous_step: Optional[bool]) -> Iterator[None]:
    if send_back_to_previous_step is None:
        yield
        return
    with conditional_routing_required("send_back_to_previous_step"):
        yield


def _group_id_for_new_step(context: dict, group: Optional[str]) -> Optional[str]:
    """The id of the group a new step goes to: the one given, else the project's only one."""
    if group is not None:
        return find_step_group(context, group)["id"]
    if context.get("workflowVersion") != "V3":
        return None
    groups = context.get("stepGroups") or []
    if len(groups) != 1:
        raise ValueError("The project has several groups: give the group of the new step")
    return groups[0]["id"]


def _new_step(result: dict, name: str, group_id: Optional[str]) -> dict[str, object]:
    # addReviewStep takes no id: the new step is the one of that name in its group.
    step = next(
        (
            step
            for step in result.get("steps") or []
            if step.get("name") == name and group_id in (None, step.get("stepGroupId"))
        ),
        None,
    )
    if step is None:
        raise NotFound(f"step {name}")
    return step
