"""The `projects.workflow` namespace of the Kili Python SDK."""

from collections.abc import Sequence
from typing import List, Optional, Union, overload

from typeguard import typechecked

from kili.domain_api.base import DomainNamespace
from kili.domain_api.common.listing import list_objects, resolve_selection
from kili.domain_api.common.project_workflow import (
    DEFAULT_WORKFLOW_STEP_FIELDS,
    ProjectWorkflowStepViewT,
    WorkflowStepCreate,
    WorkflowStepDesignation,
    WorkflowStepUpdate,
    add_step_assignees,
    copy_workflow,
    remove_step_assignees,
    update_workflow,
)
from kili.domain_api.graphql.generated.custom_fields import (
    ProjectFields,
    ProjectWorkflowStepSelector,
)
from kili.domain_api.graphql.generated.custom_queries import Query
from kili.domain_api.graphql.generated.fragments import (
    ProjectWorkflowSettings,
    ProjectWorkflowStep,
)
from kili.domain_api.graphql.generated.input_types import ProjectWhere
from kili.exceptions import NotFound

__all__ = [
    "DEFAULT_WORKFLOW_STEP_FIELDS",
    "ProjectWorkflowNamespace",
    "WorkflowStepCreate",
    "WorkflowStepDesignation",
    "WorkflowStepUpdate",
]


class ProjectWorkflowNamespace(DomainNamespace):
    """The workflow of a project: its steps, and the users assigned to them.

    A step is designated by its id, or by its name, with the name of its group when several
    groups of a multi-group workflow have a step of that name.

    Examples:
        >>> kili = Kili()
        >>> steps = kili.projects.workflow.list(project_id="my_project")
        >>> kili.projects.workflow.add_reviewers(
        ...     project_id="my_project", emails=["jane@doe.com"], step_name="Review"
        ... )
        >>> kili.projects.workflow.update(project_id="my_project", enforce_step_separation=True)
    """

    def __init__(self, client) -> None:
        """Initialize the namespace of the workflow of a project.

        Args:
            client: The Kili client instance
        """
        super().__init__(client, "projects.workflow")

    @overload
    def list(
        self,
        project_id: str,
        *,
        fields: Optional[Sequence[ProjectWorkflowStepSelector]] = None,
    ) -> list[ProjectWorkflowStep]:
        ...

    @overload
    def list(
        self,
        project_id: str,
        *,
        view: type[ProjectWorkflowStepViewT],
    ) -> List[ProjectWorkflowStepViewT]:
        ...

    @typechecked
    def list(
        self,
        project_id: str,
        *,
        fields: Optional[Sequence[ProjectWorkflowStepSelector]] = None,
        view: Optional[type[ProjectWorkflowStepViewT]] = None,
    ) -> Union[List[ProjectWorkflowStep], List[ProjectWorkflowStepViewT]]:
        """Get the steps of the workflow of a project.

        Args:
            project_id: Id of the project.
            fields: The fields to fetch, among `ProjectWorkflowStepFields`. By default: the id,
                the name and the type of the step, the id of its group, and the id and the
                email of its assignees.
            view: A view of the steps, which lists the fields to fetch: the steps are returned
                as instances of it. Exclusive with `fields`.

        Returns:
            The steps, with the fields asked for. Reading another field raises
            `FieldNotSelectedError`.

        Raises:
            NotFound: the project does not exist, or you do not have access to it.

        Examples:
            >>> steps = kili.projects.workflow.list(project_id="my_project")
            >>> [(step.name, step.type_, [user.email for user in step.assignees]) for step in steps]

            >>> # The consensus settings of the steps
            >>> steps = kili.projects.workflow.list(
            ...     project_id="my_project",
            ...     fields=[
            ...         ProjectWorkflowStepFields.name,
            ...         ProjectWorkflowStepFields.consensus_coverage,
            ...         ProjectWorkflowStepFields.number_of_expected_labels_for_consensus,
            ...     ],
            ... )
        """
        selection = resolve_selection(fields, view, DEFAULT_WORKFLOW_STEP_FIELDS)
        root = Query.projects(where=ProjectWhere(id=project_id), first=1, skip=0).fields(
            ProjectFields.steps().fields(*selection)
        )
        projects = self._api.select(root, "projectWorkflowSteps")
        if not projects:
            raise NotFound(
                f"project ID: {project_id}. The project does not exist or you do not have access"
                " to it."
            )
        return list_objects(projects[0]["steps"], ProjectWorkflowStep, view)

    @typechecked
    def update(
        self,
        project_id: str,
        enforce_step_separation: Optional[bool] = None,
        create_steps: Optional[Sequence[WorkflowStepCreate]] = None,
        update_steps: Optional[Sequence[WorkflowStepUpdate]] = None,
        delete_steps: Optional[Sequence[Union[str, WorkflowStepDesignation]]] = None,
    ) -> ProjectWorkflowSettings:
        """Change the workflow of a project: its step separation, and its steps.

        Args:
            project_id: Id of the project.
            enforce_step_separation: Whether a user may work on one step only of an asset,
                which keeps the labeling and the reviews of an asset independent.
            create_steps: The steps to create. See `WorkflowStepCreate`. In the multi-group
                workflow, each step gives the `step_group_id` of the group to create it in,
                and consensus can only be set on the labeling step of the first group.
            update_steps: The changes to make to steps, each given by its `id`, or by its
                `name` with `group_name` when several groups have a step of that name. See
                `WorkflowStepUpdate`.
            delete_steps: The steps to delete, each given by its id, by its name, or as
                `{"name": ..., "group_name": ...}` when several groups have a step of that
                name.

        Returns:
            The workflow once changed: `enforce_step_separation`, and the `steps` of the
            project with their `id`, `name` and `type_`.

        Raises:
            ValueError: a step to update or to delete is not found, or its designation matches
                several steps.
            NotFound: a step is given by its name, and the project does not exist or you do
                not have access to it.

        Examples:
            >>> kili.projects.workflow.update(project_id="my_project", enforce_step_separation=True)

            >>> # Add a review step, and rename the labeling step
            >>> workflow = kili.projects.workflow.update(
            ...     project_id="my_project",
            ...     create_steps=[
            ...         {"name": "Second review", "type": StepType.REVIEW, "assignees": ["user_id"]}
            ...     ],
            ...     update_steps=[{"id": "labeling_step_id", "name": "Annotation"}],
            ... )
            >>> [step.id for step in workflow.steps]

            >>> kili.projects.workflow.update(
            ...     project_id="my_project", delete_steps=["Second review"]
            ... )
        """
        return update_workflow(
            self._api,
            project_id,
            enforce_step_separation=enforce_step_separation,
            create_steps=create_steps,
            update_steps=update_steps,
            delete_steps=delete_steps,
        )

    @typechecked
    def add_reviewers(
        self,
        project_id: str,
        emails: List[str],
        *,
        step_name: Optional[str] = None,
        group_name: Optional[str] = None,
        step_id: Optional[str] = None,
    ) -> List[str]:
        """Assign members of a project to one of its review steps.

        Only a member whose access is activated and whose role is not labeler is assigned: a
        warning names the other emails.

        Args:
            project_id: Id of the project.
            emails: Emails of the users to assign.
            step_name: Name of the step. Exclusive with `step_id`.
            group_name: Name of the group of the step named `step_name`, in the multi-group
                workflow. Required when several groups have a step of that name.
            step_id: Id of the step. Exclusive with `step_name` and `group_name`.

        Returns:
            The emails assigned to the step.

        Raises:
            ValueError: the step is not found, or it is a labeling step.
            NotFound: the project does not exist, or you do not have access to it.

        Examples:
            >>> kili.projects.workflow.add_reviewers(
            ...     project_id="my_project", emails=["jane@doe.com"], step_name="Review"
            ... )
        """
        return add_step_assignees(
            self._api,
            project_id,
            emails,
            step_id=step_id,
            step_name=step_name,
            group_name=group_name,
            labelers=False,
        )

    @typechecked
    def remove_reviewers(
        self,
        project_id: str,
        emails: List[str],
        *,
        step_name: Optional[str] = None,
        group_name: Optional[str] = None,
        step_id: Optional[str] = None,
    ) -> List[str]:
        """Take users off the reviewers of a review step of a project.

        A warning names the emails that are not assigned to the step.

        Args:
            project_id: Id of the project.
            emails: Emails of the users to take off.
            step_name: Name of the step. Exclusive with `step_id`.
            group_name: Name of the group of the step named `step_name`, in the multi-group
                workflow. Required when several groups have a step of that name.
            step_id: Id of the step. Exclusive with `step_name` and `group_name`.

        Returns:
            The emails taken off the step.

        Raises:
            ValueError: the step is not found, it is a labeling step, or it would keep no
                assignee.
            NotFound: the project does not exist, or you do not have access to it.

        Examples:
            >>> kili.projects.workflow.remove_reviewers(
            ...     project_id="my_project", emails=["jane@doe.com"], step_name="Review"
            ... )
        """
        return remove_step_assignees(
            self._api,
            project_id,
            emails,
            step_id=step_id,
            step_name=step_name,
            group_name=group_name,
            labelers=False,
        )

    @typechecked
    def add_labelers(
        self,
        project_id: str,
        emails: List[str],
        *,
        step_name: Optional[str] = None,
        group_name: Optional[str] = None,
        step_id: Optional[str] = None,
    ) -> List[str]:
        """Assign members of a project to one of its labeling steps.

        Only the multi-group workflow assigns labelers to a step. Only a member whose access
        is activated is assigned: a warning names the other emails.

        Args:
            project_id: Id of the project.
            emails: Emails of the users to assign.
            step_name: Name of the labeling step. Exclusive with `step_id`.
            group_name: Name of the group of the step named `step_name`. Required when several
                groups have a step of that name.
            step_id: Id of the step. Exclusive with `step_name` and `group_name`.

        Returns:
            The emails assigned to the step.

        Raises:
            ValueError: the project does not use the multi-group workflow, the step is not
                found, or it is a review step.
            NotFound: the project does not exist, or you do not have access to it.

        Examples:
            >>> kili.projects.workflow.add_labelers(
            ...     project_id="my_project",
            ...     emails=["john@doe.com"],
            ...     step_name="Label",
            ...     group_name="Team 1",
            ... )
        """
        return add_step_assignees(
            self._api,
            project_id,
            emails,
            step_id=step_id,
            step_name=step_name,
            group_name=group_name,
            labelers=True,
        )

    @typechecked
    def remove_labelers(
        self,
        project_id: str,
        emails: List[str],
        *,
        step_name: Optional[str] = None,
        group_name: Optional[str] = None,
        step_id: Optional[str] = None,
    ) -> List[str]:
        """Take users off the labelers of a labeling step of a project.

        Only the multi-group workflow assigns labelers to a step. A labeler taken off a step
        also loses the assets assigned to them in that step. A warning names the emails that
        are not assigned to the step.

        Args:
            project_id: Id of the project.
            emails: Emails of the users to take off.
            step_name: Name of the labeling step. Exclusive with `step_id`.
            group_name: Name of the group of the step named `step_name`. Required when several
                groups have a step of that name.
            step_id: Id of the step. Exclusive with `step_name` and `group_name`.

        Returns:
            The emails taken off the step.

        Raises:
            ValueError: the project does not use the multi-group workflow, the step is not
                found, it is a review step, or it would keep no assignee.
            NotFound: the project does not exist, or you do not have access to it.

        Examples:
            >>> kili.projects.workflow.remove_labelers(
            ...     project_id="my_project", emails=["john@doe.com"], step_id="step_id"
            ... )
        """
        return remove_step_assignees(
            self._api,
            project_id,
            emails,
            step_id=step_id,
            step_name=step_name,
            group_name=group_name,
            labelers=True,
        )

    @typechecked
    def copy_from_project(
        self, destination_project_id: str, source_project_id: str
    ) -> ProjectWorkflowSettings:
        """Give a project the workflow of another project.

        The steps of the source are copied with their name, their type, their consensus
        settings, their coverage and the step they send assets back to, and so is its step
        separation. The steps of the destination are replaced. The assignees are not copied:
        a labeling step is assigned to every activated member of the destination, a review
        step to the ones whose role is not labeler.

        The source must have a single group of steps, and the destination must use the
        multi-step workflow and have no label.

        Args:
            destination_project_id: Id of the project to copy the workflow to.
            source_project_id: Id of the project to copy the workflow from.

        Returns:
            The workflow of the destination: `enforce_step_separation`, and its `steps` with
            their `id`, `name` and `type_`.

        Raises:
            ValueError: the two projects are the same, the source has no step, several groups
                or steps of the same name, or the destination does not use the multi-step
                workflow, already has labels, or has fewer activated members than the
                consensus of the source needs.
            NotFound: one of the projects does not exist, or you do not have access to it.

        Examples:
            >>> kili.projects.workflow.copy_from_project(
            ...     destination_project_id="destination_project_id",
            ...     source_project_id="source_project_id",
            ... )
        """
        return copy_workflow(self._api, destination_project_id, source_project_id)
