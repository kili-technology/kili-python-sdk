"""Client presentation methods for project workflow."""

from typing import Any, Optional, TypeVar

from typeguard import typechecked
from typing_extensions import LiteralString, deprecated

from kili.domain.project import (
    ProjectId,
    WorkflowStepCreate,
    WorkflowStepDesignation,
    WorkflowStepUpdate,
)
from kili.use_cases.project_workflow import ProjectWorkflowUseCases
from kili.utils.logcontext import for_all_methods, log_call

from ...domain.types import ListOrTuple
from .base import BaseClientMethods

T = TypeVar("T")


# The workflow methods the domain client replaces, and the message each warns with.
WORKFLOW_DEPRECATIONS: dict[str, LiteralString] = {
    "update_project_workflow": (
        "update_project_workflow is deprecated and will be removed: use"
        " kili.projects.workflow.update() of kili.client_domain.Kili instead, which takes the same"
        " changes, with steps and groups given by id or name."
    ),
    "add_reviewers_to_step": (
        "add_reviewers_to_step is deprecated and will be removed: use"
        " kili.projects.workflow.steps.add_reviewers() of kili.client_domain.Kili instead."
    ),
    "remove_reviewers_from_step": (
        "remove_reviewers_from_step is deprecated and will be removed: use"
        " kili.projects.workflow.steps.remove_reviewers() of kili.client_domain.Kili instead."
    ),
    "add_labelers_to_step": (
        "add_labelers_to_step is deprecated and will be removed: use"
        " kili.projects.workflow.steps.add_labelers() of kili.client_domain.Kili instead."
    ),
    "remove_labelers_from_step": (
        "remove_labelers_from_step is deprecated and will be removed: use"
        " kili.projects.workflow.steps.remove_labelers() of kili.client_domain.Kili instead."
    ),
    "copy_workflow_from_project": (
        "copy_workflow_from_project is deprecated and will be removed: use"
        " kili.projects.workflow.copy_from_project() of kili.client_domain.Kili instead."
    ),
    "add_review_step": (
        "add_review_step is deprecated and will be removed: use"
        " kili.projects.workflow.steps.create() of kili.client_domain.Kili instead, which takes the"
        " percentage as sample_percentage and the group as group."
    ),
    "update_labeling_step_properties": (
        "update_labeling_step_properties is deprecated and will be removed: use"
        " kili.projects.workflow.steps.update() of kili.client_domain.Kili instead."
    ),
    "rename_step": (
        "rename_step is deprecated and will be removed: use"
        " kili.projects.workflow.steps.update(name=...) of kili.client_domain.Kili instead."
    ),
    "get_steps": (
        "get_steps is deprecated and will be removed: use kili.projects.workflow.steps.list() of"
        " kili.client_domain.Kili instead, and kili.projects.workflow.get() for a review's"
        " percentage, read on the SAMPLE transition leading to it."
    ),
    "update_review_step_properties": (
        "update_review_step_properties is deprecated and will be removed: use"
        " kili.projects.workflow.steps.update() of kili.client_domain.Kili instead,"
        " steps.add_reviewers() and steps.remove_reviewers() for its assignees, and"
        " kili.projects.workflow.transitions.update() for its percentage, on the SAMPLE"
        " transition leading to it."
    ),
}

DELETE_LAST_STEP_DEPRECATION = (
    "delete_last_step is deprecated and will be removed: use"
    " kili.projects.workflow.steps.delete() of kili.client_domain.Kili instead, which deletes any"
    " step, given by its id or its name."
)


def _required(value: Optional[T], name: str) -> T:
    """The value of an argument that only has a default so that `step_name` can have one."""
    if value is None:
        raise ValueError(f"{name} is required")
    return value


@for_all_methods(log_call, exclude=["__init__"])
class ProjectWorkflowClientMethods(BaseClientMethods):
    """Client presentation methods for project workflow."""

    @deprecated(WORKFLOW_DEPRECATIONS["update_project_workflow"])
    @typechecked
    def update_project_workflow(
        self,
        project_id: str,
        enforce_step_separation: Optional[bool] = None,
        create_steps: Optional[list[WorkflowStepCreate]] = None,
        update_steps: Optional[list[WorkflowStepUpdate]] = None,
        delete_steps: Optional[list[str | WorkflowStepDesignation]] = None,
    ) -> dict[str, Any]:
        """Update properties of a project workflow.

        Deprecated: use `kili.projects.workflow.update()` of `kili.client_domain.Kili`, which takes the
        same changes, with steps and groups given by id or name.

        Args:
            project_id: Id of the project.
            enforce_step_separation: Prevents the same user from being assigned to
                multiple steps in the workflow for a same asset,
                ensuring independent review and labeling processes
            create_steps: List of steps to create in the project workflow. In the multi-group
                workflow, each step gives the `step_group_id` of the group to create it in, and
                consensus can only be set on the labeling step of the first group.
            update_steps: List of steps to update in the project workflow, each given by its `id`,
                or by its `name` with `group_name` when several groups use that name.
                A field set to `None` is left unchanged, and a `consensus_coverage` of 0 keeps
                consensus on: to turn it off, use `disable_consensus` of
                `kili.projects.workflow.steps.update()` in `kili.client_domain.Kili`.
            delete_steps: List of steps to delete from the project workflow, each given by its ID,
                by its name, or as `{"name": ..., "group_name": ...}` when several groups use
                that name.

        Returns:
            A dict with the changed properties which indicates if the mutation was successful,
                else an error message.
        """
        return ProjectWorkflowUseCases(self.kili_api_gateway).update_project_workflow(
            project_id=ProjectId(project_id),
            enforce_step_separation=enforce_step_separation,
            create_steps=create_steps,
            update_steps=update_steps,
            delete_steps=delete_steps,
        )

    @deprecated(WORKFLOW_DEPRECATIONS["get_steps"])
    @typechecked
    def get_steps(
        self,
        project_id: str,
        fields: ListOrTuple[str] = (
            "steps.type",
            "steps.name",
            "steps.id",
            "steps.stepGroupId",
            "steps.assignees.email",
            "steps.assignees.id",
        ),
    ) -> list[dict[str, Any]]:
        """Get steps in a project workflow.

        Deprecated: use `kili.projects.workflow.steps.list()` of `kili.client_domain.Kili`, and
        `kili.projects.workflow.get()` for a review's percentage, read on its `SAMPLE` transition.

        Args:
            project_id: Id of the project.
            fields: All the fields to request among the possible fields for the project.
                See the documentation for all possible fields.

        Returns:
            A dict with the steps of the project workflow.
        """
        return ProjectWorkflowUseCases(self.kili_api_gateway).get_steps(
            project_id=ProjectId(project_id), fields=fields
        )

    @deprecated(WORKFLOW_DEPRECATIONS["add_reviewers_to_step"])
    @typechecked
    def add_reviewers_to_step(
        self,
        project_id: str,
        step_name: Optional[str] = None,
        emails: Optional[list[str]] = None,
        group_name: Optional[str] = None,
        step_id: Optional[str] = None,
    ) -> list[str]:
        """Add reviewers to a specific step.

        Deprecated: use `kili.projects.workflow.steps.add_reviewers()` of `kili.client_domain.Kili`.

        Args:
            project_id: Id of the project.
            step_name: Name of the step. Exclusive with `step_id`.
            emails: List of emails to add.
            group_name: Name of the group containing the step named `step_name`, in the multi-group
                workflow.
                Required when several groups have a step with the same name.
            step_id: Id of the step. Exclusive with `step_name` and `group_name`.

        Returns:
            A list with the added emails.
        """
        return ProjectWorkflowUseCases(self.kili_api_gateway).add_reviewers_to_step(
            project_id=project_id,
            step_name=step_name,
            emails=_required(emails, "emails"),
            group_name=group_name,
            step_id=step_id,
        )

    @deprecated(WORKFLOW_DEPRECATIONS["remove_reviewers_from_step"])
    @typechecked
    def remove_reviewers_from_step(
        self,
        project_id: str,
        step_name: Optional[str] = None,
        emails: Optional[list[str]] = None,
        group_name: Optional[str] = None,
        step_id: Optional[str] = None,
    ) -> list[str]:
        """Remove reviewers from a specific step.

        Deprecated: use `kili.projects.workflow.steps.remove_reviewers()`
        of `kili.client_domain.Kili`.

        Args:
            project_id: Id of the project.
            step_name: Name of the step. Exclusive with `step_id`.
            emails: List of emails to remove.
            group_name: Name of the group containing the step named `step_name`, in the multi-group
                workflow.
                Required when several groups have a step with the same name.
            step_id: Id of the step. Exclusive with `step_name` and `group_name`.

        Returns:
            A list with the removed emails.
        """
        return ProjectWorkflowUseCases(self.kili_api_gateway).remove_reviewers_from_step(
            project_id=project_id,
            step_name=step_name,
            emails=_required(emails, "emails"),
            group_name=group_name,
            step_id=step_id,
        )

    @deprecated(WORKFLOW_DEPRECATIONS["add_labelers_to_step"])
    @typechecked
    def add_labelers_to_step(
        self,
        project_id: str,
        step_name: Optional[str] = None,
        emails: Optional[list[str]] = None,
        group_name: Optional[str] = None,
        step_id: Optional[str] = None,
    ) -> list[str]:
        """Add labelers to a specific labeling step.

        Deprecated: use `kili.projects.workflow.steps.add_labelers()` of `kili.client_domain.Kili`.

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
            A list with the added emails.
        """
        return ProjectWorkflowUseCases(self.kili_api_gateway).add_labelers_to_step(
            project_id=project_id,
            step_name=step_name,
            emails=_required(emails, "emails"),
            group_name=group_name,
            step_id=step_id,
        )

    @deprecated(WORKFLOW_DEPRECATIONS["remove_labelers_from_step"])
    @typechecked
    def remove_labelers_from_step(
        self,
        project_id: str,
        step_name: Optional[str] = None,
        emails: Optional[list[str]] = None,
        group_name: Optional[str] = None,
        step_id: Optional[str] = None,
    ) -> list[str]:
        """Remove labelers from a specific labeling step.

        Deprecated: use `kili.projects.workflow.steps.remove_labelers()` of `kili.client_domain.Kili`.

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
            A list with the removed emails.
        """
        return ProjectWorkflowUseCases(self.kili_api_gateway).remove_labelers_from_step(
            project_id=project_id,
            step_name=step_name,
            emails=_required(emails, "emails"),
            group_name=group_name,
            step_id=step_id,
        )

    @deprecated(WORKFLOW_DEPRECATIONS["copy_workflow_from_project"])
    @typechecked
    def copy_workflow_from_project(
        self,
        destination_project_id: str,
        source_project_id: str,
    ) -> dict[str, Any]:
        """Copy the workflow from a source project to a destination project.

        Deprecated: use `kili.projects.workflow.copy_from_project()` of `kili.client_domain.Kili`.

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
            >>> kili.copy_workflow_from_project(
            ...     destination_project_id="destination_project_id",
            ...     source_project_id="source_project_id",
            ... )
        """
        return ProjectWorkflowUseCases(self.kili_api_gateway).copy_workflow_from_project(
            source_project_id=ProjectId(source_project_id),
            destination_project_id=ProjectId(destination_project_id),
        )

    @deprecated(WORKFLOW_DEPRECATIONS["add_review_step"])
    @typechecked
    def add_review_step(
        self,
        project_id: str,
        step_name: str,
        assignees: list[str],
        step_coverage: int | None = None,
        use_honeypot: bool | None = None,
        send_back_to_step: str | None = None,
        group_name: str | None = None,
    ) -> dict[str, Any]:
        """Add a review step to a project workflow, at the end of its group.

        Deprecated: use `kili.projects.workflow.steps.create()` of `kili.client_domain.Kili`, which takes
        the percentage as `sample_percentage` and the group as `group`.

        Args:
            project_id: Id of the project.
            step_name: Name of the new review step.
            assignees: List of user emails to assign as reviewers.
            step_coverage: Percentage of assets to be reviewed in this step (0-100).
            use_honeypot: Whether to use honeypot on this step.
            send_back_to_step: Name of the step to send assets back to, in the same group.
            group_name: Name of the group to add the step to, in the multi-group workflow.
                Required when the project has several groups.

        Returns:
            A dict with the created step data (id, name).
        """
        return ProjectWorkflowUseCases(self.kili_api_gateway).add_review_step(
            project_id=project_id,
            step_name=step_name,
            assignees=assignees,
            step_coverage=step_coverage,
            use_honeypot=use_honeypot,
            send_back_to_step=send_back_to_step,
            group_name=group_name,
        )

    @deprecated(WORKFLOW_DEPRECATIONS["update_labeling_step_properties"])
    @typechecked
    def update_labeling_step_properties(
        self,
        project_id: str,
        step_name: str | None = None,
        consensus_coverage: int | None = None,
        number_of_expected_labels_for_consensus: int | None = None,
        use_honeypot: bool | None = None,
        group_name: str | None = None,
        step_id: str | None = None,
        disable_consensus: bool | None = None,
    ) -> dict[str, Any]:
        """Update properties of a labeling step.

        Deprecated: use `kili.projects.workflow.steps.update()` of `kili.client_domain.Kili`.

        Args:
            project_id: Id of the project.
            step_name: Name of the labeling step to update. Exclusive with `step_id`.
            consensus_coverage: Percentage of assets to be labeled for consensus (0-100).
                At 0, no asset is picked automatically, but assets can still be added to consensus
                by hand, as long as the step expects at least 2 labels for consensus.
                To turn consensus off, use `disable_consensus`.
                In the multi-group workflow, consensus can only be set on the labeling step of
                the first group.
            number_of_expected_labels_for_consensus: Number of expected labels for consensus.
            use_honeypot: Whether to use honeypot on this step.
            group_name: Name of the group containing the step named `step_name`, in the multi-group
                workflow.
                Required when several groups have a step with the same name.
            step_id: Id of the step to update. Exclusive with `step_name` and `group_name`.
            disable_consensus: Set to `True` to turn consensus off on this step. Exclusive with
                `consensus_coverage` and `number_of_expected_labels_for_consensus`, which are both
                cleared: set both again to turn consensus back on.
                The assets already in consensus stay in it: if needed, remove them first, which is
                only possible before a labeler starts them.

        Returns:
            A dict with the updated step data (id, name).
        """
        return ProjectWorkflowUseCases(self.kili_api_gateway).update_labeling_step_properties(
            project_id=project_id,
            step_name=step_name,
            consensus_coverage=consensus_coverage,
            number_of_expected_labels_for_consensus=number_of_expected_labels_for_consensus,
            use_honeypot=use_honeypot,
            group_name=group_name,
            step_id=step_id,
            disable_consensus=disable_consensus,
        )

    @deprecated(WORKFLOW_DEPRECATIONS["update_review_step_properties"])
    @typechecked
    def update_review_step_properties(
        self,
        project_id: str,
        step_name: str | None = None,
        assignees: list[str] | None = None,
        step_coverage: int | None = None,
        send_back_to_step: str | None = None,
        use_honeypot: bool | None = None,
        group_name: str | None = None,
        step_id: str | None = None,
    ) -> dict[str, Any]:
        """Update properties of a review step.

        Deprecated: use `kili.projects.workflow.steps.update()` of `kili.client_domain.Kili`,
        `steps.add_reviewers()` and `steps.remove_reviewers()` for the assignees, and
        `kili.projects.workflow.transitions.update()` for the percentage, on the `SAMPLE`
        transition leading to the review.

        Args:
            project_id: Id of the project.
            step_name: Name of the review step to update. Exclusive with `step_id`.
            assignees: List of emails to assign to the step.
            step_coverage: Percentage of assets to be reviewed in this step (0-100).
            send_back_to_step: Id of the step to send assets back to when rejected.
            use_honeypot: Whether to use honeypot on this step.
            group_name: Name of the group containing the step named `step_name`, in the multi-group
                workflow.
                Required when several groups have a step with the same name.
            step_id: Id of the step to update. Exclusive with `step_name` and `group_name`.

        Returns:
            A dict with the updated step data (id, name).
        """
        return ProjectWorkflowUseCases(self.kili_api_gateway).update_review_step_properties(
            project_id=project_id,
            step_name=step_name,
            assignees=assignees,
            step_coverage=step_coverage,
            send_back_to_step=send_back_to_step,
            use_honeypot=use_honeypot,
            group_name=group_name,
            step_id=step_id,
        )

    @deprecated(DELETE_LAST_STEP_DEPRECATION)
    @typechecked
    def delete_last_step(
        self,
        project_id: str,
    ) -> dict[str, Any]:
        """Delete the last review step from a project workflow.

        Deprecated: use `kili.projects.workflow.steps.delete()` of `kili.client_domain.Kili`,
        which deletes any step, given by its id or its name.

        Args:
            project_id: Id of the project.

        Returns:
            A dict with the remaining steps.
        """
        return ProjectWorkflowUseCases(self.kili_api_gateway).delete_last_step(
            project_id=project_id,
        )

    @deprecated(WORKFLOW_DEPRECATIONS["rename_step"])
    @typechecked
    def rename_step(
        self,
        project_id: str,
        step_name: str | None = None,
        new_name: str | None = None,
        group_name: str | None = None,
        step_id: str | None = None,
    ) -> dict[str, Any]:
        """Rename a step in a project workflow.

        Deprecated: use `kili.projects.workflow.steps.update(name=...)` of `kili.client_domain.Kili`.

        Args:
            project_id: Id of the project.
            step_name: Name of the step. Exclusive with `step_id`.
            new_name: New name for the step.
            group_name: Name of the group containing the step named `step_name`, in the multi-group
                workflow.
                Required when several groups have a step with the same name.
            step_id: Id of the step. Exclusive with `step_name` and `group_name`.

        Returns:
            A dict with the renamed step data (id, name).
        """
        return ProjectWorkflowUseCases(self.kili_api_gateway).rename_step(
            project_id=project_id,
            step_name=step_name,
            new_name=_required(new_name, "new_name"),
            group_name=group_name,
            step_id=step_id,
        )
