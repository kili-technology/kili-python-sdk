"""The workflow of a project: its steps, who is assigned to them, and how it is edited."""

import logging
import warnings
from collections.abc import Collection, Sequence
from typing import Optional, TypedDict, TypeVar, Union

from typing_extensions import Required

from kili.domain_api.common.project_users import (
    activated_project_users,
    count_activated_project_users,
)
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.custom_fields import (
    ProjectWorkflowStepFields,
    ProjectWorkflowStepSelector,
    UserFields,
)
from kili.domain_api.graphql.generated.enums import ProjectRole, StepType, WorkflowVersion
from kili.domain_api.graphql.generated.fragments import ProjectWorkflowSettings
from kili.domain_api.graphql.generated.input_types import (
    CreateProjectWorkflowStepInput,
    EditProjectWorkflowSettingsInput,
    EditProjectWorkflowSteps,
    LabelWhere,
    ProjectWhere,
    UpdateProjectWorkflowStepInput,
)
from kili.domain_api.graphql.generated.project_workflow import (
    ProjectWorkflowProjects,
    ProjectWorkflowProjectsSteps,
)
from kili.domain_api.graphql.generated.views import ProjectWorkflowStepView
from kili.exceptions import NotFound

logger = logging.getLogger(__name__)

ProjectWorkflowStepViewT = TypeVar("ProjectWorkflowStepViewT", bound=ProjectWorkflowStepView)

DEFAULT_WORKFLOW_STEP_FIELDS: tuple[ProjectWorkflowStepSelector, ...] = (
    ProjectWorkflowStepFields.id,
    ProjectWorkflowStepFields.name,
    ProjectWorkflowStepFields.type_,
    ProjectWorkflowStepFields.step_group_id,
    ProjectWorkflowStepFields.assignees().fields(UserFields.id, UserFields.email),
)

# the GraphQL names of the fields of a step that say how much of it goes through consensus
CONSENSUS_FIELDS = ("consensus_coverage", "number_of_expected_labels_for_consensus")

# the frames from a warning about the assignees of a step up to the caller of the namespace
CALLER_OF_THE_NAMESPACE = 4


class WorkflowStepCreate(TypedDict, total=False):
    """A step to create in the workflow of a project.

    Attributes:
        name: name of the step.
        type: `StepType.DEFAULT` for a labeling step, `StepType.REVIEW` for a review step.
        assignees: ids of the users assigned to the step.
        consensus_coverage: percentage of the assets labeled by several users.
        number_of_expected_labels_for_consensus: number of users who label such an asset.
        step_coverage: percentage of the assets that go through the step.
        send_back_step_id: id of the step an asset sent back from this one returns to.
        step_group_id: id of the group to create the step in. Required in the multi-group
            workflow, where consensus can only be set on the labeling step of the first group.
    """

    name: Required[str]
    type: Required[StepType]
    assignees: Required[list[str]]
    consensus_coverage: Optional[int]
    number_of_expected_labels_for_consensus: Optional[int]
    step_coverage: Optional[int]
    send_back_step_id: Optional[str]
    step_group_id: Optional[str]


class WorkflowStepUpdate(TypedDict, total=False):
    """The changes to make to a step of the workflow of a project.

    The step is given by its `id`, or by its `name`, with `group_name` when several groups have
    a step of that name. A value left out, or `None`, is not changed.

    Attributes:
        id: id of the step.
        name: with an `id`, the new name of the step; without one, the name of the step to
            change.
        group_name: name of the group of the step given by its name. Not with an `id`.
        type: `StepType.DEFAULT` for a labeling step, `StepType.REVIEW` for a review step.
        assignees: ids of the users assigned to the step: they replace the current ones.
        consensus_coverage: percentage of the assets labeled by several users.
        number_of_expected_labels_for_consensus: number of users who label such an asset.
        step_coverage: percentage of the assets that go through the step.
        send_back_step_id: id of the step an asset sent back from this one returns to.
    """

    id: Optional[str]
    name: Optional[str]
    group_name: Optional[str]
    type: Optional[StepType]
    assignees: Optional[list[str]]
    consensus_coverage: Optional[int]
    number_of_expected_labels_for_consensus: Optional[int]
    step_coverage: Optional[int]
    send_back_step_id: Optional[str]


class WorkflowStepDesignation(TypedDict, total=False):
    """A step given by its name.

    Attributes:
        name: name of the step.
        group_name: name of its group, when several groups have a step of that name.
    """

    name: Required[str]
    group_name: Optional[str]


def get_workflow(api: GraphQLApi, project_id: str) -> ProjectWorkflowProjects:
    """The steps of a project with their assignees, its groups and its workflow settings.

    Raises:
        NotFound: the project does not exist, or the user cannot see it.
    """
    projects = api.operations.project_workflow(ProjectWhere(id=project_id)).projects
    if not projects:
        raise NotFound(
            f"project ID: {project_id}. The project does not exist or you do not have access to it."
        )
    return projects[0]


def _step_of_group(
    workflow: ProjectWorkflowProjects,
    named: Sequence[ProjectWorkflowProjectsSteps],
    step_name: Optional[str],
    group_name: str,
) -> ProjectWorkflowProjectsSteps:
    """The step of that group among the steps of one name.

    Raises ValueError without one.
    """
    if workflow.workflow_version != WorkflowVersion.V3:
        raise ValueError("group_name is only supported in the multi-group workflow")
    group = next((group for group in workflow.step_groups if group.name == group_name), None)
    if group is None:
        raise ValueError(f"Group '{group_name}' not found in project workflow")
    step = next((step for step in named if step.step_group_id == group.id), None)
    if step is None:
        raise ValueError(f"Step '{step_name}' not found in group '{group_name}'")
    return step


def find_step(
    workflow: ProjectWorkflowProjects,
    step_id: Optional[str],
    step_name: Optional[str],
    group_name: Optional[str],
) -> ProjectWorkflowProjectsSteps:
    """The step given by its id, or by its name and the name of its group.

    The name of a step is unique in its group only: a name several groups use needs the group.

    Raises:
        ValueError: the step is given both ways or neither, a group is given with an id, or
            no step, or several, match.
    """
    if (step_id is None) == (step_name is None):
        raise ValueError(
            "Provide either step_id, or step_name (with group_name when several groups use it),"
            " but not both"
        )
    if step_id is not None:
        if group_name is not None:
            raise ValueError("group_name goes with step_name only, not with step_id")
        step = next((step for step in workflow.steps if step.id == step_id), None)
        if step is None:
            raise ValueError(f"Step '{step_id}' not found in project workflow")
        return step

    named = [step for step in workflow.steps if step.name == step_name]
    if group_name is not None:
        return _step_of_group(workflow, named, step_name, group_name)
    if not named:
        raise ValueError(f"Step '{step_name}' not found in project workflow")
    if len(named) > 1:
        raise ValueError(
            f"Multiple steps named '{step_name}' exist across groups; please provide group_name,"
            " or the step_id"
        )
    return named[0]


# one argument per option of `projects.update_workflow_settings`
# pylint: disable-next=too-many-arguments
def edit_workflow(
    api: GraphQLApi,
    project_id: str,
    *,
    enforce_step_separation: Optional[bool] = None,
    creates: Sequence[CreateProjectWorkflowStepInput] = (),
    updates: Sequence[UpdateProjectWorkflowStepInput] = (),
    deletes: Sequence[str] = (),
    steps_without_consensus: Collection[str] = (),
) -> ProjectWorkflowSettings:
    """Send an edition of the workflow of a project, and return the workflow it gives.

    Args:
        api: the access to the Kili API.
        project_id: the project.
        enforce_step_separation: whether a user may work on one step only of an asset. None
            leaves the setting as it is.
        creates: the steps to create.
        updates: the changes to make to steps.
        deletes: ids of the steps to delete.
        steps_without_consensus: ids of updated steps whose consensus settings are removed when
            their update does not set them.

    Returns:
        The step separation, and the steps of the project with their `id`, `name` and `type_`.
    """
    data = EditProjectWorkflowSettingsInput(
        project_id=project_id,
        enforce_step_separation=enforce_step_separation,
        # the three lists are always sent, empty when nothing is asked
        steps=EditProjectWorkflowSteps(
            creates=list(creates),
            # removing a setting takes a null
            updates=[
                update.with_nulls(
                    *(field for field in CONSENSUS_FIELDS if getattr(update, field) is None)
                )
                if update.id in steps_without_consensus
                else update
                for update in updates
            ],
            deletes=list(deletes),
        ),
    )
    result = api.operations.edit_project_workflow(data).edit_project_workflow_settings
    return ProjectWorkflowSettings.model_validate(result, from_attributes=True)


def _step_creation(step: WorkflowStepCreate) -> CreateProjectWorkflowStepInput:
    return CreateProjectWorkflowStepInput(
        name=step["name"],
        type_=step["type"],
        assignees=step["assignees"],
        consensus_coverage=step.get("consensus_coverage"),
        number_of_expected_labels_for_consensus=step.get("number_of_expected_labels_for_consensus"),
        step_coverage=step.get("step_coverage"),
        send_back_step_id=step.get("send_back_step_id"),
        step_group_id=step.get("step_group_id"),
    )


def _step_update(
    update: WorkflowStepUpdate, step_id: str, name: Optional[str]
) -> UpdateProjectWorkflowStepInput:
    return UpdateProjectWorkflowStepInput(
        id=step_id,
        name=name,
        type_=update.get("type"),
        assignees=update.get("assignees"),
        consensus_coverage=update.get("consensus_coverage"),
        number_of_expected_labels_for_consensus=update.get(
            "number_of_expected_labels_for_consensus"
        ),
        step_coverage=update.get("step_coverage"),
        send_back_step_id=update.get("send_back_step_id"),
    )


def _step_ids_to_delete(
    steps: Sequence[Union[str, WorkflowStepDesignation]], workflow: ProjectWorkflowProjects
) -> list[str]:
    """The ids of the steps given by id, by name, or by name and group, each once."""
    known_ids = {step.id for step in workflow.steps}
    step_ids: list[str] = []
    for step in steps:
        if isinstance(step, str):
            step_ids.append(step if step in known_ids else find_step(workflow, None, step, None).id)
        else:
            step_ids.append(find_step(workflow, None, step["name"], step.get("group_name")).id)
    return list(dict.fromkeys(step_ids))


def update_workflow(
    api: GraphQLApi,
    project_id: str,
    *,
    enforce_step_separation: Optional[bool],
    create_steps: Optional[Sequence[WorkflowStepCreate]],
    update_steps: Optional[Sequence[WorkflowStepUpdate]],
    delete_steps: Optional[Sequence[Union[str, WorkflowStepDesignation]]],
) -> ProjectWorkflowSettings:
    """Change the settings and the steps of the workflow of a project.

    The steps given by name are looked up in the workflow, which is read once, and only then.

    Raises:
        ValueError: a step to update or delete is not designated properly, or is not found.
        NotFound: a step is given by name and the project is not found.
    """
    for update in update_steps or []:
        if update.get("id") is None and update.get("name") is None:
            raise ValueError("A step to update is given by its id, or by its name")
        if update.get("id") is not None and update.get("group_name") is not None:
            raise ValueError(
                "group_name goes with a step given by its name, not with one given by its id"
            )
    by_name = any(update.get("id") is None for update in update_steps or [])
    workflow = get_workflow(api, project_id) if by_name or delete_steps else None

    updates: list[UpdateProjectWorkflowStepInput] = []
    for update in update_steps or []:
        step_id, name = update.get("id"), update.get("name")
        if step_id is None and workflow is not None:
            step_id = find_step(workflow, None, name, update.get("group_name")).id
            # the name said which step it is: it is not a new name
            name = None
        if step_id is not None:
            updates.append(_step_update(update, step_id, name))
    deletes = _step_ids_to_delete(delete_steps, workflow) if delete_steps and workflow else []

    return edit_workflow(
        api,
        project_id,
        enforce_step_separation=enforce_step_separation,
        creates=[_step_creation(step) for step in create_steps or []],
        updates=updates,
        deletes=deletes,
    )


def _step_to_assign(
    workflow: ProjectWorkflowProjects,
    step_id: Optional[str],
    step_name: Optional[str],
    group_name: Optional[str],
    *,
    labelers: bool,
    verb: str,
) -> ProjectWorkflowProjectsSteps:
    """The step whose labelers, or reviewers, are changed, once checked that it takes them."""
    if labelers and workflow.workflow_version != WorkflowVersion.V3:
        raise ValueError("Assigning labelers to a step requires the multi-group workflow")
    step = find_step(workflow, step_id, step_name, group_name)
    preposition = "to" if verb == "add" else "from"
    if labelers and step.type_ != StepType.DEFAULT:
        raise ValueError(
            f"The step must be a labeling step, can't {verb} labelers {preposition} a review step"
        )
    if not labelers and step.type_ == StepType.DEFAULT:
        raise ValueError(
            f"The step must be a review step, can't {verb} reviewers {preposition} a label step"
        )
    return step


def _set_assignees(api: GraphQLApi, project_id: str, step_id: str, user_ids: list[str]) -> None:
    edit_workflow(
        api,
        project_id,
        updates=[UpdateProjectWorkflowStepInput(id=step_id, assignees=user_ids)],
    )


# one argument per option of the methods that assign a step
# pylint: disable-next=too-many-arguments
def add_step_assignees(
    api: GraphQLApi,
    project_id: str,
    emails: Sequence[str],
    *,
    step_id: Optional[str],
    step_name: Optional[str],
    group_name: Optional[str],
    labelers: bool,
) -> list[str]:
    """Assign members of a project to one of its steps, and return the emails that were.

    Only an activated member of the project is assigned, and to a review step only one whose
    role is not labeler: a warning names the other emails.

    Args:
        api: the access to the Kili API.
        project_id: the project.
        emails: emails of the users to assign.
        step_id: id of the step. Exclusive with `step_name`.
        step_name: name of the step.
        group_name: name of the group of the step given by its name.
        labelers: whether the step is a labeling step, of the multi-group workflow, else a
            review step.

    Raises:
        ValueError: the step is not found, or is not of the type expected.
        NotFound: the project is not found.
    """
    workflow = get_workflow(api, project_id)
    step = _step_to_assign(workflow, step_id, step_name, group_name, labelers=labelers, verb="add")
    members = {member.user.email: member for member in activated_project_users(api, project_id)}
    user_ids: list[str] = []
    added: list[str] = []
    not_added: list[str] = []
    for email in emails:
        member = members.get(email)
        if member is not None and (labelers or member.role != ProjectRole.LABELER):
            user_ids.append(member.user.id)
            added.append(email)
        else:
            not_added.append(email)
    if not_added:
        reason = "not project members" if labelers else "not found or can not review"
        warnings.warn(
            f"These emails were not added ({reason}): " + ", ".join(not_added),
            stacklevel=CALLER_OF_THE_NAMESPACE,
        )
    current = [assignee.id for assignee in step.assignees]
    assigned = list(dict.fromkeys(current + user_ids))
    if assigned != current:
        _set_assignees(api, project_id, step.id, assigned)
    return added


def remove_step_assignees(
    api: GraphQLApi,
    project_id: str,
    emails: Sequence[str],
    *,
    step_id: Optional[str],
    step_name: Optional[str],
    group_name: Optional[str],
    labelers: bool,
) -> list[str]:
    """Take users off the assignees of a step of a project, and return the emails that were.

    A warning names the emails that are not assigned to the step.

    Args:
        api: the access to the Kili API.
        project_id: the project.
        emails: emails of the users to take off.
        step_id: id of the step. Exclusive with `step_name`.
        step_name: name of the step.
        group_name: name of the group of the step given by its name.
        labelers: whether the step is a labeling step, of the multi-group workflow, else a
            review step.

    Raises:
        ValueError: the step is not found, is not of the type expected, or would keep no
            assignee.
        NotFound: the project is not found.
    """
    workflow = get_workflow(api, project_id)
    step = _step_to_assign(
        workflow, step_id, step_name, group_name, labelers=labelers, verb="remove"
    )
    assigned = {assignee.email: assignee.id for assignee in step.assignees}
    removed = [email for email in emails if email in assigned]
    not_removed = [email for email in emails if email not in assigned]
    if removed:
        removed_ids = {assigned[email] for email in removed}
        remaining = [assignee.id for assignee in step.assignees if assignee.id not in removed_ids]
        if not remaining:
            raise ValueError(
                "Cannot remove all assignees from a step; a step must keep at least one assignee"
            )
        _set_assignees(api, project_id, step.id, remaining)
    if not_removed:
        warnings.warn(
            "These emails were not removed because they are not assigned to this step: "
            + ", ".join(not_removed),
            stacklevel=CALLER_OF_THE_NAMESPACE,
        )
    return removed


def _check_source(source_id: str, source: ProjectWorkflowProjects) -> None:
    """Raise unless the workflow can be copied: it has steps, one group, and distinct names."""
    if not source.steps:
        raise ValueError(f"Source project {source_id} has no workflow steps to copy.")
    group_ids = {step.step_group_id for step in source.steps}
    if len(group_ids) > 1:
        raise ValueError(
            f"Source project {source_id} has {len(group_ids)} step groups: only a workflow with"
            " a single group can be copied."
        )
    names = [step.name for step in source.steps]
    if len(names) != len(set(names)):
        raise ValueError(
            f"Source project {source_id} has duplicate step names. Cannot reliably copy workflow"
            " with duplicate step names."
        )


def _check_destination(
    api: GraphQLApi,
    destination_id: str,
    destination: ProjectWorkflowProjects,
    source: ProjectWorkflowProjects,
) -> None:
    """Raise unless the project can take the workflow: no label yet, enough labelers."""
    if destination.workflow_version != WorkflowVersion.V2:
        raise ValueError(
            f"Destination project {destination_id} does not use the multi-step workflow, the"
            " only one a workflow can be copied to."
        )
    label_count = api.operations.count_labels(
        LabelWhere(project=ProjectWhere(id=destination_id))
    ).count_labels
    if label_count > 0:
        raise ValueError(
            f"Destination project {destination_id} already has {label_count} label(s). Cannot"
            " copy workflow to a project that has already been labeled."
        )
    required = max(
        (step.number_of_expected_labels_for_consensus or 0 for step in source.steps), default=0
    )
    if required:
        activated_count = count_activated_project_users(api, destination_id)
        if activated_count < required:
            raise ValueError(
                f"Destination project {destination_id} has {activated_count} activated"
                f" labeler(s), but the source workflow requires {required} for consensus. Add"
                " more labelers before copying the workflow."
            )


def copy_workflow(
    api: GraphQLApi, destination_project_id: str, source_project_id: str
) -> ProjectWorkflowSettings:
    """Give a project the steps and the step separation of the workflow of another one.

    The first step of the destination cannot be deleted: it takes the name and the consensus
    settings of the first step of the source. Its other steps are deleted, and the other steps
    of the source created, assigned to the activated members of the destination: all of them
    for a labeling step, the ones whose role is not labeler for a review step.

    Raises:
        ValueError: the source cannot be copied, or the destination cannot take the workflow.
        NotFound: one of the two projects is not found.
    """
    if source_project_id == destination_project_id:
        raise ValueError(
            "Source and destination project IDs must be different."
            f" Got the same ID: {source_project_id}"
        )
    source = get_workflow(api, source_project_id)
    _check_source(source_project_id, source)
    destination = get_workflow(api, destination_project_id)
    _check_destination(api, destination_project_id, destination, source)

    members = activated_project_users(api, destination_project_id)
    labeler_ids = [member.user.id for member in members]
    reviewer_ids = [member.user.id for member in members if member.role != ProjectRole.LABELER]

    kept_step = destination.steps[0] if destination.steps else None
    updates: list[UpdateProjectWorkflowStepInput] = []
    if kept_step is not None:
        first = source.steps[0]
        updates.append(
            UpdateProjectWorkflowStepInput(
                id=kept_step.id,
                name=first.name,
                consensus_coverage=first.consensus_coverage,
                number_of_expected_labels_for_consensus=(
                    first.number_of_expected_labels_for_consensus
                ),
            )
        )
    creates = [
        CreateProjectWorkflowStepInput(
            name=step.name,
            type_=step.type_,
            assignees=labeler_ids if step.type_ == StepType.DEFAULT else reviewer_ids,
            consensus_coverage=step.consensus_coverage,
            number_of_expected_labels_for_consensus=step.number_of_expected_labels_for_consensus,
            step_coverage=step.step_coverage,
        )
        for step in (source.steps if kept_step is None else source.steps[1:])
    ]
    result = edit_workflow(
        api,
        destination_project_id,
        enforce_step_separation=source.enforce_step_separation,
        creates=creates,
        updates=updates,
        deletes=[step.id for step in destination.steps[1:]],
        steps_without_consensus=() if kept_step is None else (kept_step.id,),
    )

    send_back_updates = _send_back_updates(source, result)
    if send_back_updates:
        result = edit_workflow(api, destination_project_id, updates=send_back_updates)
    return result


def _send_back_updates(
    source: ProjectWorkflowProjects, copied: ProjectWorkflowSettings
) -> list[UpdateProjectWorkflowStepInput]:
    """The updates that give the copied steps the step they send back to, found by its name."""
    source_names = {step.id: step.name for step in source.steps}
    copied_ids = {step.name: step.id for step in copied.steps or []}
    updates: list[UpdateProjectWorkflowStepInput] = []
    for step in source.steps:
        if not step.send_back_step_id:
            continue
        target_name = source_names.get(step.send_back_step_id)
        if target_name is None:
            logger.warning(
                "Could not find source step for sendBackStepId %s, skipping",
                step.send_back_step_id,
            )
            continue
        step_id, target_id = copied_ids.get(step.name), copied_ids.get(target_name)
        if step_id and target_id:
            updates.append(UpdateProjectWorkflowStepInput(id=step_id, send_back_step_id=target_id))
    return updates
