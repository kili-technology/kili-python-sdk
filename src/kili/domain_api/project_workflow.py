"""Workflow namespaces of the projects domain, for the Kili Python SDK."""

from typing import TYPE_CHECKING, Any, List, Optional

from typeguard import typechecked

from kili.domain.project import (
    ProjectId,
    WorkflowStepCreate,
    WorkflowStepDesignation,
    WorkflowStepUpdate,
)
from kili.use_cases.project_workflow import ProjectWorkflowUseCases
from kili.use_cases.project_workflow.helpers import required
from kili.utils.logcontext import for_all_methods, log_call_in_namespace

if TYPE_CHECKING:
    from kili.adapters.kili_api_gateway.kili_api_gateway import KiliAPIGateway
    from kili.client import Kili as KiliLegacy

# What workflow.list answers, as the method client's get_steps does by default.
STEP_FIELDS = (
    "steps.type",
    "steps.name",
    "steps.id",
    "steps.stepGroupId",
    "steps.assignees.email",
    "steps.assignees.id",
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

    @typechecked
    def update(
        self,
        project_id: str,
        enforce_step_separation: Optional[bool] = None,
        create_steps: Optional[list[WorkflowStepCreate]] = None,
        update_steps: Optional[list[WorkflowStepUpdate]] = None,
        delete_steps: Optional[list[str | WorkflowStepDesignation]] = None,
    ) -> dict[str, Any]:
        """Update properties of a project workflow.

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
            delete_steps: List of steps to delete from the project workflow, each given by its ID,
                by its name, or as `{"name": ..., "group_name": ...}` when several groups use
                that name.

        Returns:
            A dict with the changed properties which indicates if the mutation was successful,
                else an error message.
        """
        return ProjectWorkflowUseCases(self._gateway).update_project_workflow(
            project_id=ProjectId(project_id),
            enforce_step_separation=enforce_step_separation,
            create_steps=create_steps,
            update_steps=update_steps,
            delete_steps=delete_steps,
        )

    @typechecked
    def list(self, project_id: str) -> list[dict[str, Any]]:
        """Get steps in a project workflow.

        Args:
            project_id: Id of the project.

        Returns:
            A list with the steps of the project workflow.
        """
        return ProjectWorkflowUseCases(self._gateway).get_steps(ProjectId(project_id), STEP_FIELDS)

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
            ValueError: If the source project has no workflow steps, or if the
                destination project already has labels.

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
