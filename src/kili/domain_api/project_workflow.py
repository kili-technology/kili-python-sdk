"""Workflow namespaces of the projects domain, for the Kili Python SDK."""
# pylint: disable=too-many-lines

from functools import cached_property
from typing import TYPE_CHECKING, Any, List, Optional, Union

from typeguard import typechecked
from typing_extensions import LiteralString, deprecated

from kili.domain.project import (
    ProjectId,
    WorkflowStepDesignation,
    WorkflowStepGroupToCreate,
    WorkflowStepGroupToUpdate,
    WorkflowStepToCreate,
    WorkflowStepToUpdate,
    WorkflowTransitionToCreate,
    WorkflowTransitionToUpdate,
)
from kili.domain.types import ListOrTuple
from kili.use_cases.project_workflow import ProjectWorkflowUseCases
from kili.use_cases.project_workflow.helpers import required
from kili.use_cases.project_workflow.step_groups import WorkflowStepGroupUseCases
from kili.use_cases.project_workflow.steps import WorkflowStepUseCases
from kili.use_cases.project_workflow.transitions import WorkflowTransitionUseCases
from kili.use_cases.project_workflow.workflow_update import WorkflowUpdateUseCases
from kili.utils.logcontext import for_all_methods, log_call_in_namespace

if TYPE_CHECKING:
    from kili.adapters.kili_api_gateway.kili_api_gateway import KiliAPIGateway
    from kili.client import Kili as KiliLegacy

WORKFLOW_LIST_DEPRECATION = (
    "kili.projects.workflow.list() is deprecated and will be removed: use"
    " kili.projects.workflow.steps.list() instead, which answers the same."
)

# The assignee methods kili.projects.workflow.steps replaces, and the message each warns with.
ASSIGNEE_DEPRECATIONS: dict[str, LiteralString] = {
    "add_reviewers": (
        "kili.projects.workflow.add_reviewers() is deprecated and will be removed: use"
        " kili.projects.workflow.steps.add_reviewers() instead, which takes the step as `step`."
    ),
    "remove_reviewers": (
        "kili.projects.workflow.remove_reviewers() is deprecated and will be removed: use"
        " kili.projects.workflow.steps.remove_reviewers() instead, which takes the step as `step`."
    ),
    "add_labelers": (
        "kili.projects.workflow.add_labelers() is deprecated and will be removed: use"
        " kili.projects.workflow.steps.add_labelers() instead, which takes the step as `step`."
    ),
    "remove_labelers": (
        "kili.projects.workflow.remove_labelers() is deprecated and will be removed: use"
        " kili.projects.workflow.steps.remove_labelers() instead, which takes the step as `step`."
    ),
}


@for_all_methods(log_call_in_namespace("projects.workflow.groups"), exclude=["__init__"])
class WorkflowGroupsNamespace:
    """Nested namespace for the step groups of a project workflow.

    Step groups only exist in the multi-group workflow: the server refuses to create, update or
    delete one on any other project. Each group has one labeling step, first, followed by at least
    one review. A group is given by its id or by its name.
    """

    def __init__(self, gateway: "KiliAPIGateway") -> None:
        """Initialize the step groups namespace.

        Args:
            gateway: The KiliAPIGateway instance for API operations
        """
        self._gateway = gateway

    @typechecked
    def list(
        self, project_id: str, fields: Optional[ListOrTuple[str]] = None
    ) -> list[dict[str, Any]]:
        """List the step groups of a project workflow.

        Args:
            project_id: Id of the project.
            fields: The fields of each group to answer, its steps' as `steps.<field>`. By
                default: `id`, `name`, `order`, `allowedJobNames`, and `steps.id`, `steps.name`
                and `steps.type`. A review's percentage, `steps.stepCoverage`, is refused: it
                belongs to the Sampling transition into the review. Of the steps' assignees, only
                `steps.assignees.id` is answered: `steps.list()` answers their other fields.

        Returns:
            One dict per group, with the fields asked.

        Examples:
            >>> kili.projects.workflow.groups.list(
            ...     project_id="my_project", fields=["name", "steps.name", "steps.assignees.id"]
            ... )
        """
        return WorkflowStepGroupUseCases(self._gateway).list_step_groups(
            ProjectId(project_id), fields
        )

    @typechecked
    def create(
        self,
        project_id: str,
        name: str,
        labeling_step_name: str,
        labelers: List[str],
        review_step_name: str,
        reviewers: List[str],
        sample_percentage: int,
        allowed_job_names: Optional[List[str]] = None,
    ) -> dict[str, Any]:
        """Create a step group after the last one, with its labeling step and its first review.

        The server saves a group only with its labeling step and at least one review, so both are
        created in the same call. Add other reviews with `kili.projects.workflow.steps.create()`.
        Multi-group workflow only.

        Args:
            project_id: Id of the project.
            name: Name of the group, unique in the project.
            labeling_step_name: Name of the labeling step of the group.
            labelers: Emails of the project members to assign to the labeling step.
            review_step_name: Name of the review step of the group.
            reviewers: Emails of the project members to assign to the review. Labelers cannot
                review: they are left out, with a warning.
            sample_percentage: Percentage of the assets labeled in the group that the review
                samples, from 0 to 100.
            allowed_job_names: Names of the jobs the steps of the group annotate. Every job when
                not given.

        Returns:
            The created group: its `id`, `name`, `order`, `allowedJobNames`, and its `steps`, each
                with its `id`, `name` and `type`.

        Examples:
            >>> kili.projects.workflow.groups.create(
            ...     project_id="my_project",
            ...     name="Experts",
            ...     labeling_step_name="Expert labeling",
            ...     labelers=["expert@acme.com"],
            ...     review_step_name="Expert review",
            ...     reviewers=["lead@acme.com"],
            ...     sample_percentage=100,
            ... )
        """
        return WorkflowStepGroupUseCases(self._gateway).create_step_group(
            ProjectId(project_id),
            name=name,
            labeling_step_name=labeling_step_name,
            labelers=labelers,
            review_step_name=review_step_name,
            reviewers=reviewers,
            sample_percentage=sample_percentage,
            allowed_job_names=allowed_job_names,
        )

    @typechecked
    def update(
        self,
        project_id: str,
        group: str,
        name: Optional[str] = None,
        allowed_job_names: Optional[List[str]] = None,
    ) -> dict[str, Any]:
        """Rename a step group, or change the jobs its steps annotate.

        Multi-group workflow only.

        Args:
            project_id: Id of the project.
            group: Id or name of the group.
            name: New name of the group, unique in the project.
            allowed_job_names: Names of the jobs the steps of the group annotate. An empty list
                allows every job.

        Returns:
            The updated group: its `id`, `name`, `order`, `allowedJobNames`, and its `steps`, each
                with its `id`, `name` and `type`.

        Examples:
            >>> kili.projects.workflow.groups.update(
            ...     project_id="my_project", group="Experts", allowed_job_names=["CLASSIFICATION"]
            ... )
        """
        return WorkflowStepGroupUseCases(self._gateway).update_step_group(
            ProjectId(project_id), group, name=name, allowed_job_names=allowed_job_names
        )

    @typechecked
    def delete(self, project_id: str, group: str) -> dict[str, str]:
        """Delete a step group with its steps.

        A project keeps at least one group. Multi-group workflow only.

        Args:
            project_id: Id of the project.
            group: Id or name of the group.

        Returns:
            A dict with the `id` of the deleted group.

        Examples:
            >>> kili.projects.workflow.groups.delete(project_id="my_project", group="Experts")
        """
        return WorkflowStepGroupUseCases(self._gateway).delete_step_group(
            ProjectId(project_id), group
        )


@for_all_methods(log_call_in_namespace("projects.workflow.steps"), exclude=["__init__"])
class WorkflowStepsNamespace:
    """Nested namespace for the steps of a project workflow.

    A step is given by its id, by its name when no other step of the project has it, or as
    `{"name": ..., "group_name": ...}`. `create()` creates reviews only: a labeling step is created
    with its group, by `kili.projects.workflow.groups.create()`. A step's assignees are changed with
    `add_reviewers()`, `add_labelers()` and their `remove_` pairs.
    """

    def __init__(self, gateway: "KiliAPIGateway") -> None:
        """Initialize the steps namespace.

        Args:
            gateway: The KiliAPIGateway instance for API operations
        """
        self._gateway = gateway

    @typechecked
    def list(
        self, project_id: str, fields: Optional[ListOrTuple[str]] = None
    ) -> list[dict[str, Any]]:
        """List the steps of a project workflow.

        Args:
            project_id: Id of the project.
            fields: The fields of each step to answer. By default: `id`, `name`, `type`
                (`DEFAULT` for a labeling step, or `REVIEW`), `stepGroupId`, `assignees.id`,
                `assignees.email`, `sendBackStepId`, `useHoneypot`, `consensusCoverage` and
                `numberOfExpectedLabelsForConsensus`. A review's percentage, `stepCoverage`, is
                refused: it belongs to the Sampling transition into the review.

        Returns:
            One dict per step, with the fields asked.

        Examples:
            >>> kili.projects.workflow.steps.list(
            ...     project_id="my_project", fields=["name", "type", "sendBackStepId"]
            ... )
        """
        return WorkflowStepUseCases(self._gateway).list_steps(ProjectId(project_id), fields)

    @typechecked
    def create(
        self,
        project_id: str,
        name: str,
        assignees: List[str],
        sample_percentage: int,
        group: Optional[str] = None,
        send_back_to_step: Optional[Union[str, WorkflowStepDesignation]] = None,
        use_honeypot: Optional[bool] = None,
        send_back_to_previous_step: Optional[bool] = None,
    ) -> dict[str, Any]:
        """Create a review at the end of its group.

        The review samples `sample_percentage` % of the assets completing the last step of its
        group; the others go on as before. This method creates reviews only: a labeling step is
        created with its group, by `kili.projects.workflow.groups.create()`.

        Args:
            project_id: Id of the project.
            name: Name of the review, unique in its group.
            assignees: Emails of the project members to assign to the review. Labelers cannot
                review: they are left out, with a warning.
            sample_percentage: Percentage of the assets the review samples, from 0 to 100.
            group: Id or name of the group to add the review to, in the multi-group workflow.
                Required when the project has several groups.
            send_back_to_step: The step to send the review's rejected assets back to, by id, by
                name, or as `{"name": ..., "group_name": ...}`: a step of its group from which the
                transitions lead to it, or the labeling step of another group from which they lead
                to its group.
            use_honeypot: Whether the review uses honeypot. One step of the project at most does.
            send_back_to_previous_step: Whether the review sends its rejected assets back to the
                step each came from, which differs per asset where several steps lead to it. Not
                with `send_back_to_step`.

        Returns:
            The created review: its `id`, `name`, `type`, `stepGroupId` and `assignees`, each
                with its `id` and `email`.

        Examples:
            >>> kili.projects.workflow.steps.create(
            ...     project_id="my_project",
            ...     name="Second review",
            ...     assignees=["reviewer@acme.com"],
            ...     sample_percentage=20,
            ...     group="Experts",
            ... )
        """
        return WorkflowStepUseCases(self._gateway).create_step(
            ProjectId(project_id),
            name=name,
            assignees=assignees,
            sample_percentage=sample_percentage,
            group=group,
            send_back_to_step=send_back_to_step,
            use_honeypot=use_honeypot,
            send_back_to_previous_step=send_back_to_previous_step,
        )

    @typechecked
    def update(
        self,
        project_id: str,
        step: Union[str, WorkflowStepDesignation],
        name: Optional[str] = None,
        consensus_coverage: Optional[int] = None,
        number_of_expected_labels_for_consensus: Optional[int] = None,
        use_honeypot: Optional[bool] = None,
        send_back_to_step: Optional[Union[str, WorkflowStepDesignation]] = None,
        disable_consensus: bool = False,
        send_back_to_previous_step: Optional[bool] = None,
    ) -> dict[str, Any]:
        """Update the properties of a step, in one call.

        A property that does not fit the step's type is refused. Two are changed elsewhere: the
        assignees, by `add_reviewers()`, `add_labelers()` and their `remove_` pairs, and a
        review's percentage, by `kili.projects.workflow.transitions.update()` on the `SAMPLE`
        transition leading to it.

        Args:
            project_id: Id of the project.
            step: The step, by id, by name, or as `{"name": ..., "group_name": ...}`.
            name: New name of the step, unique in its group.
            consensus_coverage: For a labeling step: percentage of the assets labeled for
                consensus, from 0 to 100. Only on the labeling step of the first group. At 0, no
                asset is picked automatically, but assets can still be added to consensus by
                hand: to turn consensus off, use `disable_consensus`.
            number_of_expected_labels_for_consensus: For a labeling step: the number of labels
                each consensus asset gets. Consensus is on once the step has both a coverage and
                more than one expected label: a coverage set alone, on a step without them, leaves
                it off.
            use_honeypot: Whether the step uses honeypot. One step of the project at most does.
            send_back_to_step: For a review: the step to send its rejected assets back to, by
                id, by name, or as `{"name": ..., "group_name": ...}`: a step of its group from
                which the transitions lead to it, or the labeling step of another group from which
                they lead to its group.
            disable_consensus: For a labeling step: `True` turns consensus off, clearing its
                coverage and number of expected labels; set both again to turn it back on. Not
                with `consensus_coverage` or `number_of_expected_labels_for_consensus`. The
                assets already in consensus stay in it.
            send_back_to_previous_step: For a review: whether it sends its rejected assets back
                to the step each came from, which differs per asset where several steps lead to
                it. Naming a step in `send_back_to_step` turns it off. Not `True` with
                `send_back_to_step`.

        Returns:
            The updated step: its `id`, `name`, `type`, `stepGroupId` and `assignees`, each with
                its `id` and `email`.

        Examples:
            >>> kili.projects.workflow.steps.update(
            ...     project_id="my_project",
            ...     step={"name": "Review", "group_name": "Experts"},
            ...     name="Expert review",
            ...     send_back_to_step={"name": "Labeling", "group_name": "Experts"},
            ... )
        """
        return WorkflowStepUseCases(self._gateway).update_step(
            ProjectId(project_id),
            step,
            name=name,
            consensus_coverage=consensus_coverage,
            number_of_expected_labels_for_consensus=number_of_expected_labels_for_consensus,
            use_honeypot=use_honeypot,
            send_back_to_step=send_back_to_step,
            disable_consensus=disable_consensus,
            send_back_to_previous_step=send_back_to_previous_step,
        )

    @typechecked
    def delete(self, project_id: str, step: Union[str, WorkflowStepDesignation]) -> dict[str, str]:
        """Delete a step, wherever it is in its group.

        The server refuses a deletion that leaves a group without its labeling step or without a
        review: delete the group with `kili.projects.workflow.groups.delete()` instead.

        Args:
            project_id: Id of the project.
            step: The step, by id, by name, or as `{"name": ..., "group_name": ...}`.

        Returns:
            A dict with the `id` of the deleted step.

        Examples:
            >>> kili.projects.workflow.steps.delete(project_id="my_project", step="Second review")
        """
        return WorkflowStepUseCases(self._gateway).delete_step(ProjectId(project_id), step)

    @typechecked
    def add_reviewers(
        self, project_id: str, step: Union[str, WorkflowStepDesignation], emails: List[str]
    ) -> List[str]:
        """Add reviewers to a review step.

        An email that is not an activated member of the project, or a labeler's, is not added, with
        a warning.

        Args:
            project_id: Id of the project.
            step: The review, by id, by name, or as `{"name": ..., "group_name": ...}`.
            emails: Emails of the reviewers to add.

        Returns:
            The emails added.

        Examples:
            >>> kili.projects.workflow.steps.add_reviewers(
            ...     project_id="my_project", step="Audit", emails=["lead@acme.com"]
            ... )
        """
        return WorkflowStepUseCases(self._gateway).add_reviewers(
            ProjectId(project_id), step, emails
        )

    @typechecked
    def remove_reviewers(
        self, project_id: str, step: Union[str, WorkflowStepDesignation], emails: List[str]
    ) -> List[str]:
        """Remove reviewers from a review step.

        Args:
            project_id: Id of the project.
            step: The review, by id, by name, or as `{"name": ..., "group_name": ...}`.
            emails: Emails of the reviewers to remove.

        Returns:
            The emails removed.

        Examples:
            >>> kili.projects.workflow.steps.remove_reviewers(
            ...     project_id="my_project", step="Audit", emails=["lead@acme.com"]
            ... )
        """
        return WorkflowStepUseCases(self._gateway).remove_reviewers(
            ProjectId(project_id), step, emails
        )

    @typechecked
    def add_labelers(
        self, project_id: str, step: Union[str, WorkflowStepDesignation], emails: List[str]
    ) -> List[str]:
        """Add labelers to a labeling step, in the multi-group workflow.

        An email that is not an activated member of the project is not added, with a warning.

        Args:
            project_id: Id of the project.
            step: The labeling step, by id, by name, or as `{"name": ..., "group_name": ...}`.
            emails: Emails of the labelers to add.

        Returns:
            The emails added.

        Examples:
            >>> kili.projects.workflow.steps.add_labelers(
            ...     project_id="my_project",
            ...     step={"name": "Labeling", "group_name": "Experts"},
            ...     emails=["expert@acme.com"],
            ... )
        """
        return WorkflowStepUseCases(self._gateway).add_labelers(ProjectId(project_id), step, emails)

    @typechecked
    def remove_labelers(
        self, project_id: str, step: Union[str, WorkflowStepDesignation], emails: List[str]
    ) -> List[str]:
        """Remove labelers from a labeling step, in the multi-group workflow.

        Removing a labeler also clears their assignments and queue on that step.

        Args:
            project_id: Id of the project.
            step: The labeling step, by id, by name, or as `{"name": ..., "group_name": ...}`.
            emails: Emails of the labelers to remove.

        Returns:
            The emails removed.

        Examples:
            >>> kili.projects.workflow.steps.remove_labelers(
            ...     project_id="my_project",
            ...     step={"name": "Labeling", "group_name": "Experts"},
            ...     emails=["expert@acme.com"],
            ... )
        """
        return WorkflowStepUseCases(self._gateway).remove_labelers(
            ProjectId(project_id), step, emails
        )


@for_all_methods(log_call_in_namespace("projects.workflow.transitions"), exclude=["__init__"])
class WorkflowTransitionsNamespace:
    """Nested namespace for the transitions of a project workflow.

    A transition says where an asset goes when a step completes, or when it reaches the end of a
    group: the transitions leaving a step are tried by priority, and the first whose condition
    holds is taken. Saving transitions that route by conditions requires the organization's
    conditional routing feature (`lab_conditional_routing`); those keeping a chain of steps per
    group, such as a `SAMPLE` percentage changed, need nothing.

    Each method here sends every transition of the workflow: see `kili.projects.workflow.update()`.
    On a multi-group workflow project, the server saves them as given. On a multi-step workflow
    project, only a `SAMPLE` percentage can change: the server wires the steps and refuses any
    other change.
    """

    def __init__(self, gateway: "KiliAPIGateway") -> None:
        """Initialize the transitions namespace.

        Args:
            gateway: The KiliAPIGateway instance for API operations
        """
        self._gateway = gateway

    @typechecked
    def list(self, project_id: str) -> list[dict[str, Any]]:
        """List the transitions of a project workflow.

        Args:
            project_id: Id of the project.

        Returns:
            One dict per transition: its `id`, the step it leaves (`fromStepId`) or the group
                whose end it leaves (`fromStepGroupId`), the step it leads to (`toStepId`, null
                when the asset leaves the workflow), its `priority`, and its `condition`: `type`,
                `percentage`, `jobName`, `categories`, `quantifier`, `value`.

        Examples:
            >>> kili.projects.workflow.transitions.list(project_id="my_project")
        """
        return WorkflowTransitionUseCases(self._gateway).list_transitions(ProjectId(project_id))

    @typechecked
    def create(
        self, project_id: str, transitions: List[WorkflowTransitionToCreate]
    ) -> dict[str, Any]:
        """Create transitions, keeping the stored ones.

        Args:
            project_id: Id of the project.
            transitions: The transitions to create, each from a step (`from_step`) or from the
                end of a group (`from_step_group`), to a step (`to_step`, or none to leave the
                workflow), with its `priority` and its `condition`, in snake_case (`type`,
                `percentage`, `job_name`, `categories`, `quantifier`, `value`). A step is given by
                id, by name, or as `{"name": ..., "group_name": ...}`; a group by id or name.

        Returns:
            A dict with the `transitions` of the workflow after the call, and the `warnings` of
                the server: what the change did beyond what it asked for.

        Examples:
            >>> # Review 2 also gets the assets with more than 1000 annotations: priority 2, behind
            >>> # the SAMPLE into Review 2 that Review 1 has at priority 1
            >>> kili.projects.workflow.transitions.create(
            ...     project_id="my_project",
            ...     transitions=[
            ...         {
            ...             "from_step": {"name": "Review 1", "group_name": "Team 1"},
            ...             "to_step": {"name": "Review 2", "group_name": "Team 1"},
            ...             "priority": 2,
            ...             "condition": {"type": "ANNOTATION_COUNT_GREATER_THAN", "value": 1000},
            ...         }
            ...     ],
            ... )
        """
        return WorkflowUpdateUseCases(self._gateway).update_workflow(
            ProjectId(project_id), create_transitions=transitions
        )

    @typechecked
    def update(
        self, project_id: str, transitions: List[WorkflowTransitionToUpdate]
    ) -> dict[str, Any]:
        """Change the priority or the condition of stored transitions.

        A transition keeps its source and target: to change them, delete it and create another.
        It keeps its id too, and with it the outcomes of its samplings: an asset already drawn is
        not drawn again. A review's percentage is changed here, on the `SAMPLE` transition leading
        to it.

        Args:
            project_id: Id of the project.
            transitions: The transitions to change, each given by its `id`, with its new
                `priority` or `condition`.

        Returns:
            A dict with the `transitions` of the workflow after the call, and the `warnings` of
                the server: what the change did beyond what it asked for.

        Examples:
            >>> # Review 2 samples 50% of the assets completing Review 1. sample_id: the id of the
            >>> # SAMPLE from Review 1 to Review 2, read with transitions.list()
            >>> kili.projects.workflow.transitions.update(
            ...     project_id="my_project",
            ...     transitions=[
            ...         {"id": sample_id, "condition": {"type": "SAMPLE", "percentage": 50}}
            ...     ],
            ... )
        """
        return WorkflowUpdateUseCases(self._gateway).update_workflow(
            ProjectId(project_id), update_transitions=transitions
        )

    @typechecked
    def delete(self, project_id: str, transition_ids: List[str]) -> dict[str, Any]:
        """Delete transitions, keeping the others.

        Args:
            project_id: Id of the project.
            transition_ids: Ids of the transitions to delete.

        Returns:
            A dict with the `transitions` of the workflow after the call, and the `warnings` of
                the server: what the change did beyond what it asked for.

        Examples:
            >>> # Review 1 leads to Review 2 by a SAMPLE (sample_id, read with transitions.list())
            >>> # and by the annotation count of the transitions.create() example. Without the
            >>> # SAMPLE, Review 2 gets only the assets with more than 1000 annotations: the others
            >>> # go on by the end of their group.
            >>> kili.projects.workflow.transitions.delete(
            ...     project_id="my_project", transition_ids=[sample_id]
            ... )
        """
        return WorkflowUpdateUseCases(self._gateway).update_workflow(
            ProjectId(project_id), delete_transitions=transition_ids
        )


@for_all_methods(log_call_in_namespace("projects.workflow"), exclude=["__init__"])
class WorkflowNamespace:
    """Nested namespace for project workflow operations."""

    def __init__(self, client: "KiliLegacy", gateway: Optional["KiliAPIGateway"] = None) -> None:
        """Initialize workflow namespace.

        Args:
            client: The Kili client instance
            gateway: The KiliAPIGateway instance for API operations, the client's by default
        """
        self._client = client
        self._gateway = gateway if gateway is not None else client.kili_api_gateway

    @cached_property
    def steps(self) -> WorkflowStepsNamespace:
        """Access the steps of the workflow: `kili.projects.workflow.steps`.

        Returns:
            WorkflowStepsNamespace instance for step operations
        """
        return WorkflowStepsNamespace(self._gateway)

    @cached_property
    def groups(self) -> WorkflowGroupsNamespace:
        """Access the step groups of the workflow: `kili.projects.workflow.groups`.

        Returns:
            WorkflowGroupsNamespace instance for step group operations
        """
        return WorkflowGroupsNamespace(self._gateway)

    @cached_property
    def transitions(self) -> WorkflowTransitionsNamespace:
        """Access the transitions of the workflow: `kili.projects.workflow.transitions`.

        Returns:
            WorkflowTransitionsNamespace instance for transition operations
        """
        return WorkflowTransitionsNamespace(self._gateway)

    @typechecked
    def get(self, project_id: str) -> dict[str, Any]:
        """Get the whole workflow of a project, in one query.

        Args:
            project_id: Id of the project.

        Returns:
            A dict with:

            - `steps`: each with its `id`, `name`, `type` (`DEFAULT` for a labeling step, or
              `REVIEW`), `stepGroupId`, `sendBackStepId`, `sendBackToPreviousStep`,
              `stepCoverage`, `consensusCoverage`, `numberOfExpectedLabelsForConsensus`,
              `useHoneypot` and `assignees`.
            - `stepGroups`: each with its `id`, `name`, `order` and `allowedJobNames`.
            - `workflowTransitions`: where an asset goes when a step completes, or when it
              reaches the end of a group. Each has its `id`, the step it leaves (`fromStepId`) or
              the group whose end it leaves (`fromStepGroupId`), the step it leads to
              (`toStepId`, null when the asset leaves the workflow), its `priority`, and its
              `condition`: `type`, `percentage`, `jobName`, `categories`, `quantifier`, `value`.
            - `usesConditionalRouting`: whether the project routes its assets otherwise than a
              chain of steps per group, which only a user who `canEditTransitions` edits.
            - `canEditTransitions`: whether you can save transitions that route by conditions.
            - `enforceStepSeparation`.
            - `keepPathAfterSendBack`: whether an asset sent back goes again through the steps
              it went through, whatever its new label.

        Examples:
            >>> workflow = kili.projects.workflow.get(project_id="my_project")
            >>> workflow["workflowTransitions"]
        """
        return WorkflowTransitionUseCases(self._gateway).get_workflow(ProjectId(project_id))

    @typechecked
    def update(
        self,
        project_id: str,
        enforce_step_separation: Optional[bool] = None,
        create_steps: Optional[list[WorkflowStepToCreate]] = None,
        update_steps: Optional[list[WorkflowStepToUpdate]] = None,
        delete_steps: Optional[list[Union[str, WorkflowStepDesignation]]] = None,
        create_step_groups: Optional[list[WorkflowStepGroupToCreate]] = None,
        update_step_groups: Optional[list[WorkflowStepGroupToUpdate]] = None,
        delete_step_groups: Optional[list[str]] = None,
        create_transitions: Optional[list[WorkflowTransitionToCreate]] = None,
        update_transitions: Optional[list[WorkflowTransitionToUpdate]] = None,
        delete_transitions: Optional[list[str]] = None,
        keep_path_after_send_back: Optional[bool] = None,
    ) -> dict[str, Any]:
        """Change steps, step groups and transitions of a project workflow, all in one save.

        Each change takes what the method making it alone takes: `steps.create()`,
        `steps.update()`, `steps.delete()`, `groups.create()`, `groups.update()`,
        `groups.delete()`, `transitions.create()`, `transitions.update()` and
        `transitions.delete()`. Use this method when changes must be saved together: the server
        checks the whole workflow at each save, and refuses a state that one change alone would
        leave, such as a group without its labeling step. It applies them in this order: step
        deletions, group deletions, group updates, step updates, group creations with their
        steps, step creations, then the transitions, and saves them all or none. The labeling
        interface settings of the workflow (navigation, skip, automatic assignment) are changed
        with `kili.projects.update_workflow_settings()`.

        A call is in one of two modes:

        - Without any transition list, the server wires every step and group change itself: a
          new review is sampled after the last step of its group, a new group is reached after
          the last one, what followed a deleted step follows what preceded it.
        - With one, even empty, the SDK sends every transition of the workflow: the stored ones
          with their ids, less those deleted and those leaving or entering a step or group
          deleted, with their updates, and the created ones. On a multi-group workflow project,
          the call is then explicit for all its changes: the server wires nothing, and saves the
          transitions as given. The call gives the transition into each review it creates, the
          entry and the default (`ALWAYS`) transition of each group it creates, and reconnects
          what followed a step it deletes. A `sample_percentage` or a `step_coverage` on a step
          of the call is refused: a review's percentage is the `SAMPLE` transition into it. On
          a multi-step workflow project, only a `SAMPLE` percentage can change: the server wires
          the steps and refuses any other change.

        Saving transitions that route by conditions requires the organization's conditional
        routing feature (`lab_conditional_routing`); those keeping a chain of steps per group,
        such as a `SAMPLE` percentage changed, need nothing.

        Args:
            project_id: Id of the project.
            enforce_step_separation: Prevents the same user from being assigned to
                multiple steps in the workflow for a same asset,
                ensuring independent review and labeling processes
            create_steps: Steps to create, each with its `name`, `type` (`DEFAULT` or `REVIEW`),
                `assignees` (emails), and its `group`, `sample_percentage`, `send_back_to_step`,
                `send_back_to_previous_step` or consensus. A `group` or a `send_back_to_step` can
                name one the call creates. In the multi-group workflow, `group` is required, even
                on a project with one.
            update_steps: Steps to update, each given by its `step` (id, name, or
                `{"name": ..., "group_name": ...}`), with the properties to change: `name` is its
                new name, and `disable_consensus` turns a labeling step's consensus off, as in
                `steps.update()`. Its `step_coverage`, a review's percentage, is deprecated: change
                the `SAMPLE` transition leading to the review, with `update_transitions`.
            delete_steps: Steps to delete, each given by its id, by its name, or as
                `{"name": ..., "group_name": ...}`.
            create_step_groups: Step groups to create after the last one, in the multi-group
                workflow, each with its `name`, its `steps` (its labeling step, then at least one
                review with its `sample_percentage`, as in `create_steps` without a group), and
                optionally its `allowed_job_names`. With transitions in the call, a review takes
                its percentage from the `SAMPLE` transition the call leads into it instead, and a
                `sample_percentage` given there is refused.
            update_step_groups: Step groups to update, each given by its `group` (id or name),
                with its new `name` or `allowed_job_names`.
            delete_step_groups: Step groups to delete with their steps, each given by its id or
                its name.
            create_transitions: Transitions to create, as in
                `kili.projects.workflow.transitions.create()`. A step or a group created in the
                same call is named by its name, or by the `id` chosen for it.
            update_transitions: Stored transitions to change, as in
                `kili.projects.workflow.transitions.update()`.
            delete_transitions: Ids of the stored transitions to delete.
            keep_path_after_send_back: Whether an asset sent back goes again through the steps
                it went through, whatever its new label. On, an asset completing a step it was
                sent back through goes where it went from there last time, while a transition of
                the step or of its group still leads there. Off, the default of a project, the
                transitions decide again; a `SAMPLE` replays its draw either way.

        A key the change does not take is refused. The keys of `create_steps` and `update_steps`
        that the method client takes still work, with a deprecation warning: see
        `WorkflowStepToCreate` and `WorkflowStepToUpdate`.

        Returns:
            A dict with the changed properties which indicates if the mutation was successful,
                else an error message. With a transition list, it also has the `transitions` of
                the workflow after the call, and the `warnings` of the server: what the change
                did beyond what it asked for.

        Examples:
            >>> # Without transitions: the server wires the changes
            >>> kili.projects.workflow.update(
            ...     project_id="my_project",
            ...     create_step_groups=[
            ...         {
            ...             "name": "Experts",
            ...             "steps": [
            ...                 {
            ...                     "type": "DEFAULT",
            ...                     "name": "Expert labeling",
            ...                     "assignees": ["expert@acme.com"],
            ...                 },
            ...                 {
            ...                     "type": "REVIEW",
            ...                     "name": "Expert review",
            ...                     "assignees": ["lead@acme.com"],
            ...                     "sample_percentage": 100,
            ...                 },
            ...             ],
            ...         }
            ...     ],
            ...     create_steps=[
            ...         {
            ...             "type": "REVIEW",
            ...             "name": "Audit",
            ...             "assignees": ["lead@acme.com"],
            ...             "group": "Experts",
            ...             "sample_percentage": 10,
            ...             "send_back_to_step": {
            ...                 "name": "Expert labeling",
            ...                 "group_name": "Experts",
            ...             },
            ...         }
            ...     ],
            ... )
            >>> # With them. team_1_default_id: the id of the ALWAYS leaving the end of Team 1, to
            >>> # Team 2, read with kili.projects.workflow.transitions.list()
            >>> # The end of Team 1 sends the assets classified TEAM3 to Team 3, the others still
            >>> # to Team 2: its ALWAYS moves behind, in the same call, an ALWAYS being tried last
            >>> kili.projects.workflow.update(
            ...     project_id="my_project",
            ...     update_transitions=[{"id": team_1_default_id, "priority": 2}],
            ...     create_transitions=[
            ...         {
            ...             "from_step_group": "Team 1",
            ...             "to_step": {"name": "Labeling", "group_name": "Team 3"},
            ...             "priority": 1,
            ...             "condition": {
            ...                 "type": "CLASSIFICATION_INCLUDES",
            ...                 "job_name": "ToBeAnnotatedByTeams",
            ...                 "categories": ["TEAM3"],
            ...             },
            ...         }
            ...     ],
            ... )
            >>> # Or it sends those classified TEAM2 to Team 2, TEAM3 to Team 3, and the others out
            >>> # of the workflow: its ALWAYS is replaced in the same call, the server refusing a
            >>> # group's end without one or with two
            >>> kili.projects.workflow.update(
            ...     project_id="my_project",
            ...     delete_transitions=[team_1_default_id],
            ...     create_transitions=[
            ...         {
            ...             "from_step_group": "Team 1",
            ...             "to_step": {"name": "Labeling", "group_name": "Team 2"},
            ...             "priority": 1,
            ...             "condition": {
            ...                 "type": "CLASSIFICATION_INCLUDES",
            ...                 "job_name": "ToBeAnnotatedByTeams",
            ...                 "categories": ["TEAM2"],
            ...             },
            ...         },
            ...         {
            ...             "from_step_group": "Team 1",
            ...             "to_step": {"name": "Labeling", "group_name": "Team 3"},
            ...             "priority": 2,
            ...             "condition": {
            ...                 "type": "CLASSIFICATION_INCLUDES",
            ...                 "job_name": "ToBeAnnotatedByTeams",
            ...                 "categories": ["TEAM3"],
            ...             },
            ...         },
            ...         {
            ...             "from_step_group": "Team 1",
            ...             "priority": 3,
            ...             "condition": {"type": "ALWAYS"},
            ...         },
            ...     ],
            ... )
        """
        return WorkflowUpdateUseCases(self._gateway).update_workflow(
            project_id=ProjectId(project_id),
            enforce_step_separation=enforce_step_separation,
            create_steps=create_steps,
            update_steps=update_steps,
            delete_steps=delete_steps,
            create_step_groups=create_step_groups,
            update_step_groups=update_step_groups,
            delete_step_groups=delete_step_groups,
            create_transitions=create_transitions,
            update_transitions=update_transitions,
            delete_transitions=delete_transitions,
            keep_path_after_send_back=keep_path_after_send_back,
        )

    @deprecated(WORKFLOW_LIST_DEPRECATION)
    @typechecked
    def list(self, project_id: str) -> list[dict[str, Any]]:
        """Get steps in a project workflow.

        Deprecated: use `kili.projects.workflow.steps.list()`, which answers the same.

        Args:
            project_id: Id of the project.

        Returns:
            A list with the steps of the project workflow.
        """
        return WorkflowStepUseCases(self._gateway).list_steps(ProjectId(project_id))

    @deprecated(ASSIGNEE_DEPRECATIONS["add_reviewers"])
    @typechecked
    def add_reviewers(
        self,
        project_id: str,
        step_name: Optional[str] = None,
        emails: Optional[List[str]] = None,
        group_name: Optional[str] = None,
        step_id: Optional[str] = None,
    ) -> List[str]:
        """Add reviewers to a specific step.

        Deprecated: use `kili.projects.workflow.steps.add_reviewers()`, which takes the
        step as `step`.

        Args:
            project_id: Id of the project.
            step_name: Name of the step. Exclusive with `step_id`.
            emails: List of emails to add.
            group_name: Name of the group containing the step named `step_name`, in the multi-group
                workflow.
                Required when several groups have a step with the same name.
            step_id: Id of the step. Exclusive with `step_name` and `group_name`.

        Returns:
            A list with emails added to the step.
        """
        return ProjectWorkflowUseCases(self._gateway).add_reviewers_to_step(
            project_id=project_id,
            step_name=step_name,
            emails=required(emails, "emails"),
            group_name=group_name,
            step_id=step_id,
        )

    @deprecated(ASSIGNEE_DEPRECATIONS["remove_reviewers"])
    @typechecked
    def remove_reviewers(
        self,
        project_id: str,
        step_name: Optional[str] = None,
        emails: Optional[List[str]] = None,
        group_name: Optional[str] = None,
        step_id: Optional[str] = None,
    ) -> List[str]:
        """Remove reviewers from a specific step.

        Deprecated: use `kili.projects.workflow.steps.remove_reviewers()`, which takes the
        step as `step`.

        Args:
            project_id: Id of the project.
            step_name: Name of the step. Exclusive with `step_id`.
            emails: List of emails to remove.
            group_name: Name of the group containing the step named `step_name`, in the multi-group
                workflow.
                Required when several groups have a step with the same name.
            step_id: Id of the step. Exclusive with `step_name` and `group_name`.

        Returns:
            A list with emails removed from the step.
        """
        return ProjectWorkflowUseCases(self._gateway).remove_reviewers_from_step(
            project_id=project_id,
            step_name=step_name,
            emails=required(emails, "emails"),
            group_name=group_name,
            step_id=step_id,
        )

    @deprecated(ASSIGNEE_DEPRECATIONS["add_labelers"])
    @typechecked
    def add_labelers(
        self,
        project_id: str,
        step_name: Optional[str] = None,
        emails: Optional[List[str]] = None,
        group_name: Optional[str] = None,
        step_id: Optional[str] = None,
    ) -> List[str]:
        """Add labelers to a specific labeling step.

        Deprecated: use `kili.projects.workflow.steps.add_labelers()`, which takes the
        step as `step`.

        Only the multi-group workflow supports assigning labelers to a step, and the target step
        must be a labeling step.

        Args:
            project_id: Id of the project.
            step_name: Name of the labeling step. Exclusive with `step_id`.
            emails: List of emails to add.
            group_name: Name of the group containing the step named `step_name`, in the multi-group
                workflow.
                Required when several groups have a step with the same name.
            step_id: Id of the step. Exclusive with `step_name` and `group_name`.

        Returns:
            A list with emails added to the step.
        """
        return ProjectWorkflowUseCases(self._gateway).add_labelers_to_step(
            project_id=project_id,
            step_name=step_name,
            emails=required(emails, "emails"),
            group_name=group_name,
            step_id=step_id,
        )

    @deprecated(ASSIGNEE_DEPRECATIONS["remove_labelers"])
    @typechecked
    def remove_labelers(
        self,
        project_id: str,
        step_name: Optional[str] = None,
        emails: Optional[List[str]] = None,
        group_name: Optional[str] = None,
        step_id: Optional[str] = None,
    ) -> List[str]:
        """Remove labelers from a specific labeling step.

        Deprecated: use `kili.projects.workflow.steps.remove_labelers()`, which takes the
        step as `step`.

        Only the multi-group workflow supports removing labelers from a step, and the target step
        must be a labeling step. Removing a labeler also clears their asset-step assignments and
        step queue for that step.

        Args:
            project_id: Id of the project.
            step_name: Name of the labeling step. Exclusive with `step_id`.
            emails: List of emails to remove.
            group_name: Name of the group containing the step named `step_name`, in the multi-group
                workflow.
                Required when several groups have a step with the same name.
            step_id: Id of the step. Exclusive with `step_name` and `group_name`.

        Returns:
            A list with emails removed from the step.
        """
        return ProjectWorkflowUseCases(self._gateway).remove_labelers_from_step(
            project_id=project_id,
            step_name=step_name,
            emails=required(emails, "emails"),
            group_name=group_name,
            step_id=step_id,
        )

    @typechecked
    def copy_from_project(
        self,
        destination_project_id: str,
        source_project_id: str,
    ) -> dict[str, Any]:
        """Copy the workflow from a source project to a destination project.

        Copies all workflow steps with their configurations (consensus, coverage,
        sendBackStepId) from the source project. Assignees are not copied.

        The destination project must have no labels. Existing workflow steps in the
        destination project will be deleted and replaced by the source workflow.

        Args:
            destination_project_id: Id of the destination project to copy the workflow to.
            source_project_id: Id of the source project to copy the workflow from.

        Returns:
            A dict with the workflow data which indicates if the mutation was successful,
                else an error message.

        Raises:
            ValueError: If the source project has no workflow steps, routes its assets by
                conditions, or if the destination project already has labels.

        Examples:
            >>> kili.projects.workflow.copy_from_project(
            ...     destination_project_id="destination_project_id",
            ...     source_project_id="source_project_id",
            ... )
        """
        return ProjectWorkflowUseCases(self._gateway).copy_workflow_from_project(
            source_project_id=ProjectId(source_project_id),
            destination_project_id=ProjectId(destination_project_id),
        )
