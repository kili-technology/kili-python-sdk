"""The assets of a project a caller asks for: the filter, and what the API takes for it."""

import warnings
from collections.abc import Sequence
from typing import Any, Optional, TypedDict

from kili.core.helpers import validate_category_search_query
from kili.domain_api.common.workflow import get_project_steps, step_ids_of_names
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.executor import to_variable
from kili.domain_api.graphql.generated.enums import (
    IssueStatus,
    IssueType,
    LabelType,
    Status,
    StepStatus,
    WorkflowVersion,
)
from kili.domain_api.graphql.generated.input_types import (
    AssetWhere,
    IssueWhere,
    LabelWhere,
    ProjectWhere,
    StepIdAndStatusInput,
)
from kili.domain_api.graphql.generated.project_steps import ProjectStepsProjectsSteps

# more partial external ids in one filter are deprecated by the API
MAX_PARTIAL_EXTERNAL_IDS = 10

_REPLACED_STEP_STATUSES = {
    StepStatus.DOING: StepStatus.IN_PROGRESS,
    StepStatus.REDO: StepStatus.REWORK,
}

# the filters given by step id, each with the one that gives the same steps by their name
_STEP_FILTERS_BY_ID_AND_NAME = (
    ("step_id_in", "step_name_in"),
    ("step_id_not_in", "step_name_not_in"),
    ("step_id_and_status_in", "step_name_and_status_in"),
    ("step_id_and_status_not_in", "step_name_and_status_not_in"),
)

# from a function `asset_where` calls, the line that called the method of the namespace
_CALLER_STACK_LEVEL = 5


class AssetFilter(TypedDict, total=False):
    """The assets to keep.

    Dates are strings of the format `YYYY-MM-DD`. An `_in` filter keeps the assets matching one
    of the items of its list: an empty list keeps none.

    When the assets are filtered by their labels, with the `label_*` filters, an asset is kept
    as soon as one of its labels matches all of them. The labels fetched with the asset are
    then all its labels, not only the ones that match.

    Attributes:
        asset_id_in: ids of the assets.
        asset_id_not_in: ids of the assets to leave out.
        assignee_in: ids of users: the assets assigned to one of them.
        assignee_not_in: ids of users: the assets assigned to none of them.
        consensus_mark_gte: lowest consensus mark of the assets.
        consensus_mark_lte: highest consensus mark of the assets.
        created_at_gte: date the assets were imported on, or after.
        created_at_lte: date the assets were imported on, or before.
        external_id_in: external ids of the assets. An asset whose external id holds one of
            them matches: `["abc"]` keeps `abc`, `abcd` and `1abc`.
        external_id_strictly_in: external ids of the assets, matched exactly.
        honeypot_mark_gte: lowest honeypot mark of the assets.
        honeypot_mark_lte: highest honeypot mark of the assets.
        inference_mark_gte: lowest agreement between the labels of the assets and the
            predictions of a model.
        inference_mark_lte: highest agreement between the labels of the assets and the
            predictions of a model.
        issue_status: status of an issue or a question of the assets.
        issue_type: `IssueType.ISSUE` for the assets with an issue, `IssueType.QUESTION` for the
            ones with a question.
        label_author_in: authors of a label of the assets, each given by first name, last name,
            or first name and last name.
        label_category_search: query on the content of a label of the assets, made of
            conditions `<job>.<category>.count <operator> <number>` joined by `AND` and `OR`,
            where the operator is one of `==`, `>=`, `<=`, `<`, `>`:
            `JOB_0.CAR.count > 0 AND JOB_1.ROAD.count == 1`.
        label_consensus_mark_gte: lowest consensus mark of a label of the assets.
        label_consensus_mark_lte: highest consensus mark of a label of the assets.
        label_created_at: date a label of the assets was created on.
        label_created_at_gte: date a label of the assets was created on, or after.
        label_created_at_lte: date a label of the assets was created on, or before.
        label_honeypot_mark_gte: lowest honeypot mark of a label of the assets.
        label_honeypot_mark_lte: highest honeypot mark of a label of the assets.
        label_labeler_in: ids of users: the assets one of them labeled.
        label_labeler_not_in: ids of users: the assets none of them labeled.
        label_reviewer_in: ids of users: the assets one of them reviewed.
        label_reviewer_not_in: ids of users: the assets none of them reviewed.
        label_type_in: types of a label of the assets.
        metadata_where: values of the metadata of the assets, by key. `{"key": "value"}` keeps
            the assets whose metadata `key` is `value`, `{"key": ["a", "b"]}` the ones whose
            `key` is `a` or `b`, and `{"key": [2, 10]}` the ones whose `key` is between 2 and 10.
        skipped: whether the assets are skipped. Rather filter on the `SKIPPED` status with
            `step_status_in`.
        status_in: statuses of the assets. Rather use `step_status_in` and `step_name_in`: it
            is exclusive with them and with the filters by step id.
        step_name_in: names of the steps the assets are in. A name several step groups use
            matches the step of each of them, unless `group_name_in` narrows it down.
        step_name_not_in: names of the steps the assets are not in.
        step_name_and_status_in: pairs of the name of a step and a status: the assets that are
            in one of these steps with that status.
        step_name_and_status_not_in: pairs of the name of a step and a status: the assets that
            match none of them.
        step_id_in: ids of the steps the assets are in. Exclusive with `step_name_in`.
        step_id_not_in: ids of the steps the assets are not in. Exclusive with
            `step_name_not_in`.
        step_id_and_status_in: pairs of the id of a step and a status: the assets that are in
            one of these steps with that status. Exclusive with `step_name_and_status_in`.
        step_id_and_status_not_in: pairs of the id of a step and a status: the assets that
            match none of them. Exclusive with `step_name_and_status_not_in`.
        step_status_in: statuses of the assets in their step. `DOING` and `REDO` are deprecated:
            use `IN_PROGRESS` and `REWORK`.
        step_status_not_in: statuses the assets do not have in their step.
        updated_at_gte: date the assets were last changed on, or after.
        updated_at_lte: date the assets were last changed on, or before.
        group_name_in: names of the step groups the assets belong to. For the multi-group
            workflow only.
        group_name_not_in: names of the step groups the assets do not belong to. For the
            multi-group workflow only.
    """

    asset_id_in: Optional[list[str]]
    asset_id_not_in: Optional[list[str]]
    assignee_in: Optional[list[str]]
    assignee_not_in: Optional[list[str]]
    consensus_mark_gte: Optional[float]
    consensus_mark_lte: Optional[float]
    created_at_gte: Optional[str]
    created_at_lte: Optional[str]
    external_id_in: Optional[list[str]]
    external_id_strictly_in: Optional[list[str]]
    honeypot_mark_gte: Optional[float]
    honeypot_mark_lte: Optional[float]
    inference_mark_gte: Optional[float]
    inference_mark_lte: Optional[float]
    issue_status: Optional[IssueStatus]
    issue_type: Optional[IssueType]
    label_author_in: Optional[list[str]]
    label_category_search: Optional[str]
    label_consensus_mark_gte: Optional[float]
    label_consensus_mark_lte: Optional[float]
    label_created_at: Optional[str]
    label_created_at_gte: Optional[str]
    label_created_at_lte: Optional[str]
    label_honeypot_mark_gte: Optional[float]
    label_honeypot_mark_lte: Optional[float]
    label_labeler_in: Optional[list[str]]
    label_labeler_not_in: Optional[list[str]]
    label_reviewer_in: Optional[list[str]]
    label_reviewer_not_in: Optional[list[str]]
    label_type_in: Optional[list[LabelType]]
    metadata_where: Optional[dict[str, Any]]
    skipped: Optional[bool]
    status_in: Optional[list[Status]]
    step_name_in: Optional[list[str]]
    step_name_not_in: Optional[list[str]]
    step_name_and_status_in: Optional[list[tuple[str, StepStatus]]]
    step_name_and_status_not_in: Optional[list[tuple[str, StepStatus]]]
    step_id_in: Optional[list[str]]
    step_id_not_in: Optional[list[str]]
    step_id_and_status_in: Optional[list[tuple[str, StepStatus]]]
    step_id_and_status_not_in: Optional[list[tuple[str, StepStatus]]]
    step_status_in: Optional[list[StepStatus]]
    step_status_not_in: Optional[list[StepStatus]]
    updated_at_gte: Optional[str]
    updated_at_lte: Optional[str]
    group_name_in: Optional[list[str]]
    group_name_not_in: Optional[list[str]]


def _warn_of_replaced_step_statuses(options: AssetFilter) -> None:
    statuses = [
        *(options.get("step_status_in") or ()),
        *(options.get("step_status_not_in") or ()),
        *(status for _, status in options.get("step_id_and_status_in") or ()),
        *(status for _, status in options.get("step_id_and_status_not_in") or ()),
        *(status for _, status in options.get("step_name_and_status_in") or ()),
        *(status for _, status in options.get("step_name_and_status_not_in") or ()),
    ]
    for replaced, replacement in _REPLACED_STEP_STATUSES.items():
        if replaced in statuses:
            warnings.warn(
                f"Step status '{replaced.value}' is deprecated, use '{replacement.value}' instead",
                DeprecationWarning,
                stacklevel=_CALLER_STACK_LEVEL,
            )


def _check_status_filters(options: AssetFilter) -> None:
    """Refuse the filter on the status of the assets with the ones on their place in a step."""
    if options.get("status_in") is not None:
        if options.get("step_status_in") is not None:
            raise ValueError(
                "Filters step_status_in and status_in both given : only use filter step_status_in"
                " for this project."
            )
        if any(options.get(by_id) is not None for by_id, _ in _STEP_FILTERS_BY_ID_AND_NAME):
            raise ValueError(
                "Filters by step id and status_in both given : use filter step_status_in instead"
                " of status_in for this project."
            )
        if options.get("step_name_in") is not None:
            raise ValueError(
                "Filters step_name_in and status_in both given : use filter step_status_in"
                " instead of status_in for this project."
            )
        warnings.warn(
            "Filter status_in given : use filters step_status_in and step_name_in instead for"
            " this project.",
            stacklevel=_CALLER_STACK_LEVEL,
        )
    if options.get("skipped") is not None:
        warnings.warn(
            "Filter skipped given : only use filter step_status_in with the SKIPPED step status"
            " instead for this project",
            stacklevel=_CALLER_STACK_LEVEL,
        )


def _step_and_status_inputs(
    pairs: Optional[Sequence[tuple[str, StepStatus]]],
) -> Optional[list[StepIdAndStatusInput]]:
    if pairs is None:
        return None
    return [StepIdAndStatusInput(step_id=step_id, status=status) for step_id, status in pairs]


def _pairs_by_step_id(
    steps: Sequence[ProjectStepsProjectsSteps], pairs: Sequence[tuple[str, StepStatus]]
) -> list[tuple[str, StepStatus]]:
    """The pairs of a step name and a status, for each step bearing that name."""
    step_ids_of_names(steps, [name for name, _ in pairs])
    return [(step.id, status) for name, status in pairs for step in steps if step.name == name]


class _StepFilters(TypedDict):
    step_id_in: Optional[list[str]]
    step_id_not_in: Optional[list[str]]
    step_id_and_status_in: Optional[list[tuple[str, StepStatus]]]
    step_id_and_status_not_in: Optional[list[tuple[str, StepStatus]]]


def _step_filters_by_id(api: GraphQLApi, project_id: str, options: AssetFilter) -> _StepFilters:
    """The filters on the steps of the assets, the ones given by step name turned into ids.

    The project is read when a filter names steps or step groups.
    """
    for by_id, by_name in _STEP_FILTERS_BY_ID_AND_NAME:
        if options.get(by_id) is not None and options.get(by_name) is not None:
            raise ValueError(f"Filters {by_id} and {by_name} both given: use only one of them.")
    filters = _StepFilters(
        step_id_in=options.get("step_id_in"),
        step_id_not_in=options.get("step_id_not_in"),
        step_id_and_status_in=options.get("step_id_and_status_in"),
        step_id_and_status_not_in=options.get("step_id_and_status_not_in"),
    )
    step_name_in, step_name_not_in = options.get("step_name_in"), options.get("step_name_not_in")
    name_and_status_in = options.get("step_name_and_status_in")
    name_and_status_not_in = options.get("step_name_and_status_not_in")
    has_group_filter = (
        options.get("group_name_in") is not None or options.get("group_name_not_in") is not None
    )
    names = (step_name_in, step_name_not_in, name_and_status_in, name_and_status_not_in)
    if not has_group_filter and all(by_name is None for by_name in names):
        return filters

    steps, workflow_version = get_project_steps(api, project_id)
    if has_group_filter and workflow_version != WorkflowVersion.V3:
        raise ValueError(
            "Filters group_name_in and/or group_name_not_in given : they are only applicable to"
            " the multi-group workflow."
        )
    if step_name_in is not None:
        filters["step_id_in"] = step_ids_of_names(steps, step_name_in)
    if step_name_not_in is not None:
        filters["step_id_not_in"] = step_ids_of_names(steps, step_name_not_in)
    if name_and_status_in is not None:
        filters["step_id_and_status_in"] = _pairs_by_step_id(steps, name_and_status_in)
    if name_and_status_not_in is not None:
        filters["step_id_and_status_not_in"] = _pairs_by_step_id(steps, name_and_status_not_in)
    return filters


def _label_where(options: AssetFilter) -> Optional[LabelWhere]:
    category_search = options.get("label_category_search")
    if category_search:
        validate_category_search_query(category_search)
    type_in = options.get("label_type_in")
    where = LabelWhere(
        author_in=options.get("label_author_in"),
        consensus_mark_gte=options.get("label_consensus_mark_gte"),
        consensus_mark_lte=options.get("label_consensus_mark_lte"),
        created_at=options.get("label_created_at"),
        created_at_gte=options.get("label_created_at_gte"),
        created_at_lte=options.get("label_created_at_lte"),
        honeypot_mark_gte=options.get("label_honeypot_mark_gte"),
        honeypot_mark_lte=options.get("label_honeypot_mark_lte"),
        labeler_in=options.get("label_labeler_in"),
        labeler_not_in=options.get("label_labeler_not_in"),
        reviewer_in=options.get("label_reviewer_in"),
        reviewer_not_in=options.get("label_reviewer_not_in"),
        search=category_search,
        type_in=None if type_in is None else [label_type.value for label_type in type_in],
    )
    return where if to_variable(where) else None


def _issue_where(options: AssetFilter) -> Optional[IssueWhere]:
    where = IssueWhere(type_=options.get("issue_type"), status=options.get("issue_status"))
    return where if to_variable(where) else None


def asset_where(api: GraphQLApi, project_id: str, options: Optional[AssetFilter]) -> AssetWhere:
    """The filter the API takes, for the assets of a project.

    The project is read when the filter names steps or step groups: the step names are looked
    up in it.

    Raises:
        ValueError: `label_category_search` is not a valid query, two exclusive filters are
            given, a step name matches no step, or step groups are named for a project whose
            workflow has none.
        NotFound: the filter needs the project, which is not found.
    """
    options = options or {}
    _warn_of_replaced_step_statuses(options)
    _check_status_filters(options)
    step_filters = _step_filters_by_id(api, project_id, options)

    external_id_in = options.get("external_id_in")
    if external_id_in is not None and len(external_id_in) > MAX_PARTIAL_EXTERNAL_IDS:
        warnings.warn(
            f"Requesting more than {MAX_PARTIAL_EXTERNAL_IDS} partial external IDs in a single"
            " query is deprecated. You can use the `external_id_strictly_in` filter to filter by"
            f" more than {MAX_PARTIAL_EXTERNAL_IDS} external IDs. This limit will be enforced in"
            " next versions.",
            stacklevel=_CALLER_STACK_LEVEL - 1,
        )
    status_in = options.get("status_in")
    return AssetWhere(
        project=ProjectWhere(id=project_id),
        id_in=options.get("asset_id_in"),
        id_not_in=options.get("asset_id_not_in"),
        assignee_in=options.get("assignee_in"),
        assignee_not_in=options.get("assignee_not_in"),
        consensus_mark_gte=options.get("consensus_mark_gte"),
        consensus_mark_lte=options.get("consensus_mark_lte"),
        created_at_gte=options.get("created_at_gte"),
        created_at_lte=options.get("created_at_lte"),
        external_id_in=external_id_in,
        external_id_strictly_in=options.get("external_id_strictly_in"),
        honeypot_mark_gte=options.get("honeypot_mark_gte"),
        honeypot_mark_lte=options.get("honeypot_mark_lte"),
        inference_mark_gte=options.get("inference_mark_gte"),
        inference_mark_lte=options.get("inference_mark_lte"),
        issue=_issue_where(options),
        label=_label_where(options),
        metadata=options.get("metadata_where"),
        skipped=options.get("skipped"),
        status_in=None if status_in is None else [status.value for status in status_in],
        step_id_in=step_filters["step_id_in"],
        step_id_not_in=step_filters["step_id_not_in"],
        step_id_and_status_in=_step_and_status_inputs(step_filters["step_id_and_status_in"]),
        step_id_and_status_not_in=_step_and_status_inputs(
            step_filters["step_id_and_status_not_in"]
        ),
        step_status_in=options.get("step_status_in"),
        step_status_not_in=options.get("step_status_not_in"),
        updated_at_gte=options.get("updated_at_gte"),
        updated_at_lte=options.get("updated_at_lte"),
        group_name_in=options.get("group_name_in"),
        group_name_not_in=options.get("group_name_not_in"),
    )
