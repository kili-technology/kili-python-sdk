"""Issues and questions are the same object of the API: what their two namespaces share."""

from collections.abc import Iterator, Sequence
from typing import Any, Optional, TypedDict, TypeVar

from kili.adapters.http_client import HttpClient
from kili.domain_api.common.asset_files import AssetOcrReader
from kili.domain_api.common.batching import mutation_batches
from kili.domain_api.common.listing import resolve_selection
from kili.domain_api.common.workflow import get_project_steps, step_ids_of_names
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.custom_fields import (
    CommentFields,
    IssueFields,
    IssueSelector,
)
from kili.domain_api.graphql.generated.custom_queries import Query
from kili.domain_api.graphql.generated.enums import IssueStatus, IssueType
from kili.domain_api.graphql.generated.fragments import Issue
from kili.domain_api.graphql.generated.input_types import (
    AssetWhere,
    IssueData,
    IssueToCreate,
    IssueWhere,
    ProjectWhere,
)
from kili.domain_api.graphql.generated.views import IssueView
from kili.exceptions import MutationOutcomeUnknownError
from kili.utils.tqdm import tqdm

IssueViewT = TypeVar("IssueViewT", bound=IssueView)

DEFAULT_ISSUE_FIELDS: tuple[IssueSelector, ...] = (
    IssueFields.id,
    IssueFields.created_at,
    IssueFields.status,
    IssueFields.type_,
    IssueFields.asset_id,
    IssueFields.comments().fields(
        CommentFields.id,
        CommentFields.text,
        CommentFields.author_id_user,
        CommentFields.created_at,
    ),
)


class IssueFilter(TypedDict, total=False):
    """The issues, or the questions, to keep.

    Attributes:
        asset_id: id of the asset they are on. Exclusive with `asset_id_in`.
        asset_id_in: ids of the assets they are on.
        status: their status.
        step_id_in: ids of the steps they were raised in.
        step_name_in: names of the project's current steps they were raised in. A step removed
            from the workflow is filtered by its id, with `step_id_in`. Exclusive with
            `step_id_in`.
    """

    asset_id: Optional[str]
    asset_id_in: Optional[list[str]]
    status: Optional[IssueStatus]
    step_id_in: Optional[list[str]]
    step_name_in: Optional[list[str]]


def issue_where(
    api: GraphQLApi, project_id: str, options: Optional[IssueFilter], issue_type: IssueType
) -> IssueWhere:
    """The filter the API takes, for the issues of one type of a project.

    The names of `step_name_in` are looked up in the project.

    Raises:
        ValueError: two exclusive filters are given, or a step name matches no step.
        NotFound: `step_name_in` is given and the project is not found.
    """
    options = options or {}
    asset_id, asset_id_in = options.get("asset_id"), options.get("asset_id_in")
    if asset_id and asset_id_in:
        raise ValueError("You cannot provide both `asset_id` and `asset_id_in` at the same time.")
    step_id_in, step_name_in = options.get("step_id_in"), options.get("step_name_in")
    if step_id_in is not None and step_name_in is not None:
        raise ValueError("Filters step_id_in and step_name_in both given: use only one of them.")
    if step_name_in is not None:
        steps, _ = get_project_steps(api, project_id)
        step_id_in = step_ids_of_names(
            steps,
            step_name_in,
            " Issues raised in a step since removed from the workflow are filtered by its id:"
            " use step_id_in with the issues' step_id.",
        )
    return IssueWhere(
        project=ProjectWhere(id=project_id),
        asset=AssetWhere(id=asset_id) if asset_id else None,
        asset_in=asset_id_in,
        status=options.get("status"),
        step_id_in=step_id_in,
        type_=issue_type,
    )


# one argument per option of the methods that list issues and questions
# pylint: disable-next=too-many-arguments
def fetch_issues(
    api: GraphQLApi,
    http_client: HttpClient,
    where: IssueWhere,
    *,
    fields: Optional[Sequence[IssueSelector]],
    view: Optional[type[IssueView]],
    first: Optional[int],
    skip: int,
    with_progress: bool,
    disable_tqdm: Optional[bool],
    description: str,
) -> Iterator[dict[str, Any]]:
    """Fetch the issues matching a filter, page after page, as they are iterated over.

    They are given as the API returns them, their asset holding the OCR metadata the caller
    selected: `Issue`, or the view, reads them.
    """
    selection = resolve_selection(fields, view, DEFAULT_ISSUE_FIELDS)
    root = Query.issues(where=where, first=0, skip=0).fields(*selection)
    rows = api.paginate(
        root,
        "issues",
        first=first,
        skip=skip,
        count=(lambda: api.operations.count_issues(where).count_issues) if with_progress else None,
        disable_tqdm=disable_tqdm,
        description=description,
    )
    return AssetOcrReader(http_client, root).read(rows)


def create_issues(
    api: GraphQLApi,
    project_id: str,
    issues: Sequence[IssueToCreate],
    *,
    disable_tqdm: Optional[bool],
    description: str,
) -> list[Issue]:
    """Create issues in a project, in batches, and return them with their id, in the same order.

    Raises:
        MutationOutcomeUnknownError: a batch failed without telling whether it was applied.
            Its `index` is the position of the first item of that batch: the ones before it
            were created.
    """
    where = AssetWhere(project=ProjectWhere(id=project_id))
    created: list[Issue] = []
    sent = 0
    with tqdm(total=len(issues), desc=description, disable=disable_tqdm) as progress:
        for batch in mutation_batches(issues):
            try:
                result = api.operations.create_issues(batch, where)
            except MutationOutcomeUnknownError as err:
                raise err.at_index(sent) from err.cause
            created.extend(
                Issue.model_validate(issue, from_attributes=True) for issue in result.create_issues
            )
            sent += len(batch)
            progress.update(len(batch))
    return created


def set_issues_status(
    api: GraphQLApi,
    issue_ids: Sequence[str],
    status: IssueStatus,
    *,
    disable_tqdm: Optional[bool],
    description: str,
) -> list[Issue]:
    """Give issues a status, one request each, and return them with their id and status.

    An error stops at the issue it happened on: the ones before it have their new status.
    """
    updated: list[Issue] = []
    for issue_id in tqdm(issue_ids, desc=description, disable=disable_tqdm):
        result = api.operations.update_issue(IssueData(status=status), IssueWhere(id=issue_id))
        issue: Any = result.update_properties_in_issue
        updated.append(
            Issue(id=issue_id, status=status)
            if issue is None
            else Issue.model_validate(issue, from_attributes=True)
        )
    return updated
