"""The labels of a project a caller asks for: the filter, and what the API takes for it."""

import warnings
from typing import Optional, TypedDict

from kili.core.helpers import validate_category_search_query
from kili.domain_api.common.workflow import get_project_steps, step_ids_of_names
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.enums import (
    LabelType,
    Status,
    StepStatus,
    WorkflowVersion,
)
from kili.domain_api.graphql.generated.input_types import (
    AssetWhere,
    LabelWhere,
    ProjectWhere,
    UserWhere,
)

# more partial external ids in one filter are deprecated by the API
MAX_PARTIAL_EXTERNAL_IDS = 10

_REPLACED_STEP_STATUSES = {
    StepStatus.DOING: StepStatus.IN_PROGRESS,
    StepStatus.REDO: StepStatus.REWORK,
}


class LabelFilter(TypedDict, total=False):
    """The labels to keep.

    Dates are strings of the format `YYYY-MM-DD`. An `_in` filter keeps the labels matching one
    of the items of its list: an empty list keeps none.

    Attributes:
        asset_external_id_in: external ids of the assets of the labels. An asset whose external
            id starts with one of them matches.
        asset_external_id_strictly_in: external ids of the assets of the labels, matched exactly.
        asset_id: id of the asset of the labels.
        asset_status_in: statuses of the assets of the labels. In a project with workflow steps,
            use `asset_step_status_in` and `asset_step_name_in` instead: it is exclusive with
            them and with `asset_step_id_in`.
        asset_step_name_in: names of the steps the assets of the labels are in. A name several
            step groups use matches the step of each of them, unless `asset_group_name_in`
            narrows it down. Exclusive with `asset_step_id_in`.
        asset_step_id_in: ids of the steps the assets of the labels are in.
        asset_step_status_in: statuses, in their step, of the assets of the labels. `DOING` and
            `REDO` are deprecated: use `IN_PROGRESS` and `REWORK`.
        asset_group_name_in: names of the step groups the assets of the labels belong to. For
            the multi-group workflow only.
        asset_group_name_not_in: names of the step groups the assets of the labels do not belong
            to. For the multi-group workflow only.
        author_in: authors of the labels, each given by first name, last name, or first name
            and last name.
        category_search: query on the content of the labels, made of conditions
            `<job>.<category>.count <operator> <number>` joined by `AND` and `OR`, where the
            operator is one of `==`, `>=`, `<=`, `<`, `>`:
            `JOB_0.CAR.count > 0 AND JOB_1.ROAD.count == 1`.
        created_at: date the labels were created on.
        created_at_gte: date the labels were created on, or after.
        created_at_lte: date the labels were created on, or before.
        honeypot_mark_gte: lowest honeypot mark of the labels.
        honeypot_mark_lte: highest honeypot mark of the labels.
        id_in: ids of the labels.
        label_id: id of the label.
        type_in: types of the labels.
        user_id: id of the user who made the labels.
    """

    asset_external_id_in: Optional[list[str]]
    asset_external_id_strictly_in: Optional[list[str]]
    asset_id: Optional[str]
    asset_status_in: Optional[list[Status]]
    asset_step_name_in: Optional[list[str]]
    asset_step_id_in: Optional[list[str]]
    asset_step_status_in: Optional[list[StepStatus]]
    asset_group_name_in: Optional[list[str]]
    asset_group_name_not_in: Optional[list[str]]
    author_in: Optional[list[str]]
    category_search: Optional[str]
    created_at: Optional[str]
    created_at_gte: Optional[str]
    created_at_lte: Optional[str]
    honeypot_mark_gte: Optional[float]
    honeypot_mark_lte: Optional[float]
    id_in: Optional[list[str]]
    label_id: Optional[str]
    type_in: Optional[list[LabelType]]
    user_id: Optional[str]


def _check_workflow_filters(
    options: LabelFilter, workflow_version: Optional[WorkflowVersion]
) -> None:
    """Refuse the filters on the assets' place in the workflow that do not go together."""
    has_group_filter = (
        options.get("asset_group_name_in") is not None
        or options.get("asset_group_name_not_in") is not None
    )
    if has_group_filter and workflow_version != WorkflowVersion.V3:
        raise ValueError(
            "Filters asset_group_name_in and/or asset_group_name_not_in given: they are only"
            " applicable to the multi-group workflow."
        )
    if options.get("asset_status_in") is None or workflow_version == WorkflowVersion.V1:
        return
    if options.get("asset_step_status_in") is not None:
        raise ValueError(
            "Filters asset_step_status_in and asset_status_in both given: only use filter"
            " asset_step_status_in for this project."
        )
    if options.get("asset_step_id_in") is not None:
        raise ValueError(
            "Filters asset_step_id_in and asset_status_in both given: use filter"
            " asset_step_status_in instead of asset_status_in for this project."
        )
    if options.get("asset_step_name_in") is not None:
        raise ValueError(
            "Filters asset_step_name_in and asset_status_in both given: use filter"
            " asset_step_status_in instead of asset_status_in for this project."
        )
    warnings.warn(
        "Filter asset_status_in given: use filters asset_step_status_in and asset_step_name_in"
        " instead for this project.",
        stacklevel=6,
    )


def _asset_where(api: GraphQLApi, project_id: str, options: LabelFilter) -> AssetWhere:
    """The filter on the assets of the labels.

    The project is read when the filter names steps, step groups or statuses: the names of
    `asset_step_name_in` are looked up in it.
    """
    step_status_in = options.get("asset_step_status_in")
    for status in step_status_in or ():
        if status in _REPLACED_STEP_STATUSES:
            warnings.warn(
                f"Step status '{status.value}' is deprecated, use"
                f" '{_REPLACED_STEP_STATUSES[status].value}' instead",
                DeprecationWarning,
                stacklevel=5,
            )
    status_in = options.get("asset_status_in")
    step_id_in, step_name_in = options.get("asset_step_id_in"), options.get("asset_step_name_in")
    if step_id_in is not None and step_name_in is not None:
        raise ValueError(
            "Filters asset_step_id_in and asset_step_name_in both given: use only one of them."
        )
    group_name_in = options.get("asset_group_name_in")
    group_name_not_in = options.get("asset_group_name_not_in")
    workflow_filters = (status_in, step_name_in, step_status_in, group_name_in, group_name_not_in)
    if any(workflow_filter is not None for workflow_filter in workflow_filters):
        steps, workflow_version = get_project_steps(api, project_id)
        _check_workflow_filters(options, workflow_version)
        if step_name_in is not None:
            step_id_in = step_ids_of_names(steps, step_name_in)

    external_id_in = options.get("asset_external_id_in")
    if external_id_in is not None and len(external_id_in) > MAX_PARTIAL_EXTERNAL_IDS:
        warnings.warn(
            f"Requesting more than {MAX_PARTIAL_EXTERNAL_IDS} partial external IDs in a single"
            " query is deprecated. You can use the `asset_external_id_strictly_in` filter to"
            f" filter by more than {MAX_PARTIAL_EXTERNAL_IDS} external IDs. This limit will be"
            " enforced in next versions.",
            stacklevel=5,
        )
    return AssetWhere(
        project=ProjectWhere(id=project_id),
        id=options.get("asset_id") or None,
        external_id_in=external_id_in,
        external_id_strictly_in=options.get("asset_external_id_strictly_in"),
        status_in=None if status_in is None else [status.value for status in status_in],
        step_id_in=step_id_in,
        step_status_in=step_status_in,
        group_name_in=group_name_in,
        group_name_not_in=group_name_not_in,
    )


def label_where(api: GraphQLApi, project_id: str, options: Optional[LabelFilter]) -> LabelWhere:
    """The filter the API takes, for the labels of a project.

    Raises:
        ValueError: `category_search` is not a valid query, two exclusive filters are given, or
            a step name matches no step.
        NotFound: the filter needs the project, which is not found.
    """
    options = options or {}
    category_search = options.get("category_search")
    if category_search:
        validate_category_search_query(category_search)
    type_in = options.get("type_in")
    user_id = options.get("user_id")
    return LabelWhere(
        project=ProjectWhere(id=project_id),
        asset=_asset_where(api, project_id, options),
        author_in=options.get("author_in"),
        created_at=options.get("created_at"),
        created_at_gte=options.get("created_at_gte"),
        created_at_lte=options.get("created_at_lte"),
        honeypot_mark_gte=options.get("honeypot_mark_gte"),
        honeypot_mark_lte=options.get("honeypot_mark_lte"),
        id=options.get("label_id") or None,
        id_in=options.get("id_in"),
        search=category_search,
        type_in=None if type_in is None else [label_type.value for label_type in type_in],
        user=UserWhere(id=user_id) if user_id else None,
    )
