"""Use case of kili.projects.workflow.update, which takes what the step and group methods take."""

import warnings
from collections.abc import Iterable, Mapping
from contextlib import AbstractContextManager, nullcontext
from functools import cached_property
from typing import Any, Optional, Union, cast

from cuid import cuid

from kili.adapters.kili_api_gateway.project_workflow.common import (
    find_step,
    find_step_by_name,
    find_step_group,
    get_assignees_to_add_ids,
)
from kili.adapters.kili_api_gateway.project_workflow.types import (
    ProjectWorkflowDataKiliAPIGatewayInput,
    StepGroupToCreate,
    StepGroupToUpdate,
    StepToCreate,
    StepToUpdate,
)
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
from kili.use_cases.base import BaseUseCases
from kili.use_cases.project_workflow.helpers import (
    check_consensus_change,
    check_percentage,
    conditional_routing_required,
)
from kili.use_cases.project_workflow.transitions import (
    TRANSITION_FIELDS,
    NewWorkflowParts,
    WorkflowTransitionUseCases,
)

_CREATE_STEP_KEYS = (
    "name",
    "type",
    "assignees",
    "group",
    "sample_percentage",
    "send_back_to_step",
    "send_back_to_previous_step",
    "consensus_coverage",
    "number_of_expected_labels_for_consensus",
    "id",
)
_UPDATE_STEP_KEYS = (
    "step",
    "name",
    "assignees",
    "consensus_coverage",
    "number_of_expected_labels_for_consensus",
    "disable_consensus",
    "use_honeypot",
    "send_back_to_step",
    "send_back_to_previous_step",
    "type",
)
_CREATE_GROUP_KEYS = ("name", "steps", "allowed_job_names", "id")
_UPDATE_GROUP_KEYS = ("group", "name", "allowed_job_names")
# The keys a change cannot go without.
_REQUIRED_CREATE_STEP_KEYS = ("name", "type", "assignees")
_REQUIRED_CREATE_GROUP_KEYS = ("name", "steps")
_REQUIRED_UPDATE_GROUP_KEYS = ("group",)

# Each deprecated key, with the key that replaces it.
_DEPRECATED_CREATE_STEP_KEYS = {
    "step_coverage": "sample_percentage",
    "send_back_step_id": "send_back_to_step",
    "step_group_id": "group",
}
_DEPRECATED_UPDATE_STEP_KEYS = {
    "id": "step",
    "group_name": "step",
    "send_back_step_id": "send_back_to_step",
}

STEP_COVERAGE_DEPRECATION = (
    "In kili.projects.workflow.update(), giving step_coverage in a step of update_steps is"
    " deprecated and will be removed: change the percentage of the SAMPLE transition leading to"
    " the review instead, with update_transitions or kili.projects.workflow.transitions.update()."
)

# The prefix of the id a group or a step the call creates has until another change names it.
_UNNAMED = "\x00new-"


class WorkflowUpdateUseCases(BaseUseCases):
    """Use case of `kili.projects.workflow.update()`, in the domain client."""

    def update_workflow(
        self,
        project_id: ProjectId,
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
    ) -> dict[str, object]:
        """Send the changes of one call in one editProjectWorkflowSettings, given by ids.

        With any transition list, even empty, the call sends every transition of the workflow:
        the stored ones, less those deleted or leaving or entering a step or group deleted, with
        their updates, and the created ones. A multi-group workflow project then wires nothing
        itself; a multi-step one wires its steps and takes only a `SAMPLE` percentage changed.
        """
        call = _WorkflowCall(self._kili_api_gateway, project_id)
        explicit = any(
            transitions is not None
            for transitions in (create_transitions, update_transitions, delete_transitions)
        )
        if explicit:
            _refuse_percentages_beside_transitions(
                create_steps or [], update_steps or [], create_step_groups or []
            )
        groups_to_create = call.groups_to_create(create_step_groups or [], explicit)
        steps_to_create = call.steps_to_create(create_steps or [])
        steps_to_update = [call.step_to_update(update) for update in update_steps or []]
        # A step or a group given twice, by id and by name, is deleted once.
        deleted_step_ids = _once(call.existing_step_id(step) for step in delete_steps or [])
        deleted_group_ids = _once(
            call.existing_group_id(group) for group in delete_step_groups or []
        )
        with _conditional_routing_if_needed(
            explicit, [*steps_to_create, *steps_to_update, *call.steps_of(groups_to_create)]
        ):
            transitions = (
                WorkflowTransitionUseCases(self._kili_api_gateway).transitions_to_save(
                    project_id,
                    call.new_parts(deleted_step_ids or [], deleted_group_ids or []),
                    create_transitions or [],
                    update_transitions or [],
                    delete_transitions or [],
                )
                if explicit
                else None
            )
            call.give_ids(groups_to_create, steps_to_create)

            has_group_change = bool(create_step_groups or update_step_groups or delete_step_groups)
            return self._kili_api_gateway.update_project_workflow(
                project_id,
                ProjectWorkflowDataKiliAPIGatewayInput(
                    enforce_step_separation=enforce_step_separation,
                    create_steps=steps_to_create or None,
                    update_steps=steps_to_update or None,
                    delete_steps=deleted_step_ids,
                    create_step_groups=groups_to_create or None,
                    update_step_groups=[
                        call.group_to_update(update) for update in update_step_groups or []
                    ]
                    or None,
                    delete_step_groups=deleted_group_ids,
                    transitions=transitions,
                    keep_path_after_send_back=keep_path_after_send_back,
                ),
                fields=[
                    "enforceStepSeparation",
                    "steps{id}",
                    *(["stepGroups{id}"] if has_group_change else []),
                    *(
                        [*(f"transitions.{field}" for field in TRANSITION_FIELDS), "warnings"]
                        if explicit
                        else []
                    ),
                ],
            )


class _WorkflowCall:
    """The changes of one `update()` call, turned into ids.

    A group or a step the call creates can be named by the call's other changes: it is found as if
    it already existed, and given an id when it is named. A change to an existing step or group
    can only name what exists, since the server applies updates and deletions before creations.
    """

    def __init__(self, gateway, project_id: ProjectId) -> None:
        self._gateway = gateway
        self._project_id = project_id
        self._new_groups: list[dict] = []
        self._new_steps: list[dict] = []
        # The id of each group or step created without one: chosen once another change names it.
        self._chosen_ids: dict[str, Optional[str]] = {}

    @cached_property
    def _context(self) -> dict:
        return self._gateway.get_project_workflow_context(self._project_id)

    @cached_property
    def _members(self) -> list[dict]:
        return self._gateway.list_activated_project_users(self._project_id)

    def _with_new(self, given: Union[str, Mapping]) -> dict:
        """The project's workflow plus the groups and steps the call creates, to find `given` in.

        An id finds either. A name finds a new group or step before an existing one: names are
        unique once saved, so an existing one named as a new one is renamed or deleted by the call,
        which the server does before the creations.
        """
        groups = [*(self._context.get("stepGroups") or []), *self._new_groups]
        steps = [*(self._context.get("steps") or []), *self._new_steps]
        if isinstance(given, str) and any(entity.get("id") == given for entity in groups + steps):
            return {**self._context, "steps": steps, "stepGroups": groups}
        new_group_names = {group["name"] for group in self._new_groups}
        new_step_names = {(step["stepGroupId"], step["name"]) for step in self._new_steps}
        multi_group = self._context.get("workflowVersion") == "V3"
        return {
            **self._context,
            "steps": [
                *(
                    step
                    for step in self._context.get("steps") or []
                    if (step.get("stepGroupId") if multi_group else None, step["name"])
                    not in new_step_names
                ),
                *self._new_steps,
            ],
            "stepGroups": [
                *(
                    group
                    for group in self._context.get("stepGroups") or []
                    if group["name"] not in new_group_names
                ),
                *self._new_groups,
            ],
        }

    def _add_new(self, entities: list[dict], given_id: Optional[str], **fields) -> str:
        entity_id = given_id
        if entity_id is None:
            entity_id = f"{_UNNAMED}{len(self._chosen_ids)}"
            self._chosen_ids[entity_id] = None
        entities.append({"id": entity_id, **fields})
        return entity_id

    def _named(self, entity_id: str) -> str:
        """The id of a group or step another change names, chosen if the call creates it."""
        if entity_id not in self._chosen_ids:
            return entity_id
        chosen = self._chosen_ids[entity_id]
        if chosen is None:
            chosen = self._chosen_ids[entity_id] = cuid()
        return chosen

    def _own_id(self, entity_id: Optional[str]) -> Optional[str]:
        """The id sent for a group or step the call creates: none if it was never named."""
        if entity_id is None or entity_id not in self._chosen_ids:
            return entity_id
        return self._chosen_ids[entity_id]

    def groups_to_create(
        self, groups: list[WorkflowStepGroupToCreate], explicit: bool
    ) -> list[StepGroupToCreate]:
        """Record each new group and its steps, before their steps' references are resolved.

        Without transitions in the call, a new review needs its percentage, or no asset goes to
        it; with them, the `SAMPLE` transition the call leads into it gives that percentage.
        """
        recorded: list[tuple[WorkflowStepGroupToCreate, str, list[str]]] = []
        for group in groups:
            _check_keys(
                group,
                _CREATE_GROUP_KEYS,
                (),
                "a group of create_step_groups",
                _REQUIRED_CREATE_GROUP_KEYS,
            )
            group_id = self._add_new(self._new_groups, group.get("id"), name=group["name"])
            step_ids = []
            for step in group["steps"]:
                _check_keys(
                    step,
                    _CREATE_STEP_KEYS,
                    _DEPRECATED_CREATE_STEP_KEYS,
                    "a step of create_step_groups",
                    _REQUIRED_CREATE_STEP_KEYS,
                )
                if step.get("group") is not None or step.get("step_group_id") is not None:
                    raise ValueError(
                        f"The steps of the new group '{group['name']}' are created in it: they"
                        " take no group"
                    )
                if (
                    not explicit
                    and step.get("type") == "REVIEW"
                    and step.get("sample_percentage") is None
                    and step.get("step_coverage") is None
                ):
                    raise ValueError(
                        f"The review '{step['name']}' of the new group '{group['name']}' needs its"
                        " sample_percentage: without one, no asset goes to it"
                    )
                step_ids.append(self._add_new_step(step, group_id))
            recorded.append((group, group_id, step_ids))
        return [
            {
                "id": group_id,
                "name": group["name"],
                "allowed_job_names": group.get("allowed_job_names"),
                "steps": [
                    self._step_to_create(step, step_id, None, "a step of create_step_groups")
                    for step, step_id in zip(group["steps"], step_ids, strict=True)
                ],
            }
            for group, group_id, step_ids in recorded
        ]

    def steps_to_create(self, steps: list[WorkflowStepToCreate]) -> list[StepToCreate]:
        """The steps to create outside a new group, each in the group it names."""
        where = "a step of create_steps"
        recorded = []
        for step in steps:
            _check_keys(
                step,
                _CREATE_STEP_KEYS,
                _DEPRECATED_CREATE_STEP_KEYS,
                where,
                _REQUIRED_CREATE_STEP_KEYS,
            )
            group = step.get("group")
            if group is not None:
                _refuse_both(step, "group", "step_group_id", where)
                group_id: Optional[str] = find_step_group(self._with_new(group), group)["id"]
            else:
                group_id = _deprecated(step, "step_group_id", "group", where)
            # The step is recorded in its group as the call knows it, so that a later change finds
            # it there; a group the call creates gets its id once the step is sent.
            recorded.append((step, self._add_new_step(step, group_id), group_id))
        return [
            self._step_to_create(step, step_id, group_id and self._named(group_id), where)
            for step, step_id, group_id in recorded
        ]

    def _add_new_step(self, step: Mapping, group_id: Optional[str]) -> str:
        if step.get("type") is None:
            raise ValueError(f"The new step '{step['name']}' needs its type, DEFAULT or REVIEW")
        return self._add_new(
            self._new_steps,
            step.get("id"),
            name=step["name"],
            type=step["type"],
            stepGroupId=group_id,
        )

    def _step_to_create(
        self, step: Mapping, step_id: str, group_id: Optional[str], where: str
    ) -> StepToCreate:
        _check_keys(step, _CREATE_STEP_KEYS, _DEPRECATED_CREATE_STEP_KEYS, where)
        sample_percentage = step.get("sample_percentage")
        if sample_percentage is not None:
            _refuse_both(step, "sample_percentage", "step_coverage", where)
            check_percentage("sample_percentage", sample_percentage)
        else:
            sample_percentage = _deprecated(step, "step_coverage", "sample_percentage", where)
        send_back_to_step = step.get("send_back_to_step")
        if send_back_to_step is not None:
            _refuse_both(step, "send_back_to_step", "send_back_step_id", where)
            send_back_step_id = self._named(
                find_step(self._with_new(send_back_to_step), send_back_to_step)["id"]
            )
        else:
            send_back_step_id = _deprecated(step, "send_back_step_id", "send_back_to_step", where)
        _check_send_back(step, send_back_step_id, where)
        return {
            "id": step_id,
            "type": step["type"],
            "name": step["name"],
            "assignees": self._assignee_ids(step["assignees"], step["type"], step["name"]),
            "step_group_id": group_id,
            "step_coverage": sample_percentage,
            "send_back_step_id": send_back_step_id,
            "send_back_to_previous_step": step.get("send_back_to_previous_step"),
            "consensus_coverage": step.get("consensus_coverage"),
            "number_of_expected_labels_for_consensus": step.get(
                "number_of_expected_labels_for_consensus"
            ),
        }

    def step_to_update(self, update: WorkflowStepToUpdate) -> StepToUpdate:
        """The update, its step and its send back target given by id."""
        where = "a step of update_steps"
        _check_keys(
            update, _UPDATE_STEP_KEYS, (*_DEPRECATED_UPDATE_STEP_KEYS, "step_coverage"), where
        )
        if update.get("step_coverage") is not None:
            warnings.warn(STEP_COVERAGE_DEPRECATION, DeprecationWarning, stacklevel=2)
        step = update.get("step")
        if step is not None:
            _refuse_both(update, "step", "id", where)
            _refuse_both(update, "step", "group_name", where)
            target: Optional[dict] = find_step(self._context, step)
            step_id = cast(dict, target)["id"]
            new_name = update.get("name")
        else:
            target, step_id, new_name = self._step_given_the_deprecated_way(update, where)

        send_back_to_step = update.get("send_back_to_step")
        if send_back_to_step is not None:
            _refuse_both(update, "send_back_to_step", "send_back_step_id", where)
            send_back_step_id = find_step(self._context, send_back_to_step)["id"]
        else:
            send_back_step_id = _deprecated(update, "send_back_step_id", "send_back_to_step", where)
        _check_send_back(update, send_back_step_id, where)

        check_consensus_change(
            update.get("disable_consensus"),
            update.get("consensus_coverage"),
            update.get("number_of_expected_labels_for_consensus"),
        )
        assignees = update.get("assignees")
        if assignees is not None:
            if update.get("type") is None and target is None:
                target = find_step(self._context, step_id)
            step_type = update.get("type") or cast(dict, target).get("type")
            assignees = self._assignee_ids(assignees, step_type, new_name or step_id)
        return {
            "id": step_id,
            "name": new_name,
            "assignees": assignees,
            "step_coverage": update.get("step_coverage"),
            "consensus_coverage": update.get("consensus_coverage"),
            "number_of_expected_labels_for_consensus": update.get(
                "number_of_expected_labels_for_consensus"
            ),
            "use_honeypot": update.get("use_honeypot"),
            "disable_consensus": update.get("disable_consensus"),
            "send_back_step_id": send_back_step_id,
            "send_back_to_previous_step": update.get("send_back_to_previous_step"),
            "type": update.get("type"),
        }

    def _step_given_the_deprecated_way(
        self, update: Mapping, where: str
    ) -> tuple[Optional[dict], str, Optional[str]]:
        """The step, its id and its new name, of an update giving it by `id` or by `name`."""
        step_id = update.get("id")
        if step_id is not None:
            _warn_deprecated("id", "step", where)
            if update.get("group_name") is not None:
                raise ValueError(
                    "group_name goes with a step given by its name, not with one given by its id"
                )
            return None, step_id, update.get("name")
        if update.get("name") is None:
            raise ValueError(f"Give the step of {where}, by id, by name, or by name and group")
        _warn_deprecated("name", "step", where)
        target = find_step_by_name(self._context, update["name"], update.get("group_name"))
        return target, target["id"], None

    def group_to_update(self, update: WorkflowStepGroupToUpdate) -> StepGroupToUpdate:
        """The update, its group given by id."""
        _check_keys(
            update,
            _UPDATE_GROUP_KEYS,
            (),
            "a group of update_step_groups",
            _REQUIRED_UPDATE_GROUP_KEYS,
        )
        return {
            "id": self.existing_group_id(update["group"]),
            "name": update.get("name"),
            "allowed_job_names": update.get("allowed_job_names"),
        }

    def existing_step_id(self, step: Union[str, WorkflowStepDesignation]) -> str:
        """The id of an existing step, given by id, by name, or by name and group."""
        return find_step(self._context, step)["id"]

    def existing_group_id(self, group: str) -> str:
        """The id of an existing group, given by id or by name."""
        return find_step_group(self._context, group)["id"]

    def _assignee_ids(
        self, assignees: list[str], step_type: Optional[str], step_name: str
    ) -> list[str]:
        """The user ids to assign: an email is a project member's, anything else a user id."""
        emails = [assignee for assignee in assignees if "@" in assignee]
        if not emails:
            return list(dict.fromkeys(assignees))
        user_ids = [
            *get_assignees_to_add_ids(
                self._members, emails, exclude_labelers=step_type == "REVIEW"
            ),
            *(assignee for assignee in assignees if "@" not in assignee),
        ]
        if not user_ids:
            raise ValueError(
                f"None of the assignees given can be assigned to step '{step_name}': a step needs"
                " at least one activated member of the project"
                + (", who is not a labeler" if step_type == "REVIEW" else "")
            )
        return list(dict.fromkeys(user_ids))

    @staticmethod
    def steps_of(groups: list[StepGroupToCreate]) -> list[StepToCreate]:
        """The steps of the groups the call creates."""
        return [step for group in groups for step in group["steps"]]

    def new_parts(
        self, deleted_step_ids: list[str], deleted_group_ids: list[str]
    ) -> NewWorkflowParts:
        """What the call creates and deletes, for its transitions: each new one gets its id."""
        return NewWorkflowParts(
            steps=[
                {
                    **step,
                    "id": self._named(step["id"]),
                    "stepGroupId": step["stepGroupId"] and self._named(step["stepGroupId"]),
                }
                for step in self._new_steps
            ],
            step_groups=[{**group, "id": self._named(group["id"])} for group in self._new_groups],
            deleted_step_ids=deleted_step_ids,
            deleted_group_ids=deleted_group_ids,
        )

    def give_ids(self, groups: list[StepGroupToCreate], steps: list[StepToCreate]) -> None:
        """Set the id of each group and step created: the one chosen, or none if never named."""
        for created in [*groups, *steps, *(step for group in groups for step in group["steps"])]:
            created_id = self._own_id(created.get("id"))
            if created_id is None:
                created.pop("id", None)
            else:
                created["id"] = created_id


def _refuse_percentages_beside_transitions(
    create_steps: Iterable[Mapping],
    update_steps: Iterable[Mapping],
    create_step_groups: Iterable[Mapping],
) -> None:
    """Refuse a step's percentage in a call with transitions, before any request.

    A review's percentage is then the `SAMPLE` transition into it, and the server refuses one
    given beside the transitions, in words naming its own field.
    """
    new_steps = [
        *create_steps,
        *(step for group in create_step_groups for step in group.get("steps") or []),
    ]
    named_steps = [
        *((step, step.get("name")) for step in new_steps),
        # An update names its step by `step`, or the deprecated way, by `id` or by `name`.
        *(
            (update, update.get("step") or update.get("id") or update.get("name"))
            for update in update_steps
        ),
    ]
    for step, designation in named_steps:
        for key in ("sample_percentage", "step_coverage"):
            if step.get(key) is None:
                continue
            name = designation["name"] if isinstance(designation, Mapping) else designation
            noun = "review" if step.get("type") == "REVIEW" else "step"
            raise ValueError(
                f"The {noun} '{name}' takes its percentage from the SAMPLE transition into it in a"
                f" call with transitions: give it there, not as {key}"
            )


def _check_keys(
    change: Mapping,
    keys: Iterable[str],
    deprecated_keys: Iterable[str],
    where: str,
    required: Iterable[str] = (),
) -> None:
    """Refuse a key the change does not take, rather than leave it out of the request.

    A list is type-checked on its first item only: a key missing from another is refused here.
    """
    keys = tuple(keys)
    unknown = sorted(set(change) - set(keys) - set(deprecated_keys))
    if unknown:
        raise ValueError(
            f"Unknown key {', '.join(repr(key) for key in unknown)} in {where}, which takes "
            + ", ".join(repr(key) for key in keys)
        )
    missing = [key for key in required if key not in change]
    if missing:
        raise ValueError(f"{where} {dict(change)} needs {', '.join(map(repr, missing))}")


def _check_send_back(change: Mapping, send_back_step_id: Optional[str], where: str) -> None:
    if change.get("send_back_to_previous_step") and send_back_step_id is not None:
        raise ValueError(
            f"{where} sends back to the step given in send_back_to_step, or to the step the asset"
            " came from with send_back_to_previous_step: not both"
        )


def _refuse_both(change: Mapping, key: str, deprecated_key: str, where: str) -> None:
    if change.get(deprecated_key) is not None:
        raise ValueError(f"{where} gives both {key} and {deprecated_key}: give {key} only")


def _deprecated(change: Mapping, deprecated_key: str, key: str, where: str) -> Any:
    """The value of a deprecated key, with a warning when it is given."""
    value = change.get(deprecated_key)
    if value is not None:
        _warn_deprecated(deprecated_key, key, where)
    return value


def _warn_deprecated(deprecated_key: str, key: str, where: str) -> None:
    warnings.warn(
        f"In kili.projects.workflow.update(), giving {deprecated_key} in {where} is deprecated and"
        f" will be removed: give {key} instead, as kili.projects.workflow.steps takes it.",
        DeprecationWarning,
        stacklevel=2,
    )


def _conditional_routing_if_needed(explicit: bool, steps: list) -> AbstractContextManager[None]:
    """Explain an older server's refusal of transitions, or of send_back_to_previous_step."""
    if explicit:
        return conditional_routing_required("Saving the transitions")
    if any(step.get("send_back_to_previous_step") is not None for step in steps):
        return conditional_routing_required("send_back_to_previous_step")
    return nullcontext()


def _once(ids: Iterable[str]) -> Optional[list[str]]:
    return list(dict.fromkeys(ids)) or None
