"""The members of a project: what `projects.users` and `projects.workflow` share."""

from collections.abc import Callable, Iterator, Sequence
from itertools import islice
from typing import Any, Optional, TypedDict, TypeVar

from kili.domain_api.common.listing import resolve_selection
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.custom_fields import (
    ProjectUserFields,
    ProjectUserSelector,
    UserFields,
)
from kili.domain_api.graphql.generated.custom_queries import Query
from kili.domain_api.graphql.generated.enums import ProjectUserStatus
from kili.domain_api.graphql.generated.fragments import ProjectUser
from kili.domain_api.graphql.generated.input_types import (
    OrganizationWhere,
    ProjectUserWhere,
    ProjectWhere,
    UserWhere,
)
from kili.domain_api.graphql.generated.views import ProjectUserView
from kili.domain_api.graphql.selection import response_key
from kili.utils.tqdm import tqdm

ProjectUserViewT = TypeVar("ProjectUserViewT", bound=ProjectUserView)

DEFAULT_PROJECT_USER_FIELDS: tuple[ProjectUserSelector, ...] = (
    ProjectUserFields.role,
    ProjectUserFields.status,
    ProjectUserFields.activated,
    ProjectUserFields.starred,
    ProjectUserFields.user().fields(UserFields.id, UserFields.email),
)

DEFAULT_STATUSES = (ProjectUserStatus.ACTIVATED, ProjectUserStatus.ORG_ADMIN)


class ProjectUserFilter(TypedDict, total=False):
    """The members of a project to keep.

    Attributes:
        email: email of the user.
        id: id of the membership, the `id` of a project user. It is not the id of the user.
        organization_id: id of the organization the users belong to.
        status_in: the statuses to keep. Left out, the members whose access is active are kept:
            `ACTIVATED` and `ORG_ADMIN`. `None` keeps the members of every status.
    """

    email: Optional[str]
    id: Optional[str]
    organization_id: Optional[str]
    status_in: Optional[Sequence[ProjectUserStatus]]


def _kept_statuses(options: Optional[ProjectUserFilter]) -> Optional[list[ProjectUserStatus]]:
    """The statuses a filter keeps, each once.

    None when it keeps them all.
    """
    if options is None or "status_in" not in options:
        return list(DEFAULT_STATUSES)
    status_in = options["status_in"]
    return None if status_in is None else list(dict.fromkeys(status_in))


def _project_user_where(
    project_id: str,
    options: Optional[ProjectUserFilter],
    status: Optional[ProjectUserStatus] = None,
) -> ProjectUserWhere:
    """The filter the API takes: the members of a project a filter keeps, of one status or all."""
    options = options or {}
    email, organization_id = options.get("email"), options.get("organization_id")
    user = None
    if email is not None or organization_id is not None:
        user = UserWhere(
            email=email,
            organization=None if organization_id is None else OrganizationWhere(id=organization_id),
        )
    return ProjectUserWhere(
        id=options.get("id"),
        project=ProjectWhere(id=project_id),
        user=user,
        status=status,
        deleted=False,
    )


def count_project_users(
    api: GraphQLApi, project_id: str, options: Optional[ProjectUserFilter]
) -> int:
    """The number of members of a project a filter keeps.

    The API counts the members of one status: the statuses kept are counted one after the other.
    """
    statuses = _kept_statuses(options)
    if statuses is None:
        where = _project_user_where(project_id, options)
        return api.operations.count_project_users(where).count_project_users
    return sum(
        api.operations.count_project_users(
            _project_user_where(project_id, options, status)
        ).count_project_users
        for status in statuses
    )


# one argument per option of the methods that list the members of a project
# pylint: disable-next=too-many-arguments
def fetch_project_users(
    api: GraphQLApi,
    project_id: str,
    options: Optional[ProjectUserFilter],
    *,
    fields: Optional[Sequence[ProjectUserSelector]],
    view: Optional[type[ProjectUserView]],
    first: Optional[int],
    skip: int,
    with_progress: bool,
    disable_tqdm: Optional[bool],
) -> Iterator[dict[str, Any]]:
    """Fetch the members of a project a filter keeps, page after page, as they are iterated over.

    They are given as the API returns them: `ProjectUser`, or the view, reads them. `first` and
    `skip` count the members kept.
    """
    selection = resolve_selection(fields, view, DEFAULT_PROJECT_USER_FIELDS)
    statuses = _kept_statuses(options)
    if statuses is not None and not statuses:
        return iter(())
    if statuses is None or len(statuses) == 1:
        where = _project_user_where(project_id, options, statuses[0] if statuses else None)
        return api.paginate(
            Query.project_users(where=where, first=0, skip=0).fields(*selection),
            "projectUsers",
            first=first,
            skip=skip,
            count=(lambda: api.operations.count_project_users(where).count_project_users)
            if with_progress
            else None,
            disable_tqdm=disable_tqdm,
            description="Retrieving project users",
        )
    # The API filters on one status, and only its recent versions on several: the members are
    # read whatever their status, and the ones of another status are left out here.
    status_selected = any(response_key(field) == "status" for field in selection)
    if not status_selected:
        selection = (*selection, ProjectUserFields.status)
    where = _project_user_where(project_id, options)
    return _keep_statuses(
        api.paginate(
            Query.project_users(where=where, first=0, skip=0).fields(*selection), "projectUsers"
        ),
        {status.value for status in statuses},
        first=first,
        skip=skip,
        count=(lambda: count_project_users(api, project_id, options))
        if with_progress and not disable_tqdm
        else None,
        drop_status=not status_selected,
    )


def _keep_statuses(
    rows: Iterator[dict[str, Any]],
    statuses: set[str],
    *,
    first: Optional[int],
    skip: int,
    count: Optional[Callable[[], int]],
    drop_status: bool,
) -> Iterator[dict[str, Any]]:
    """Yield the members of the given statuses, `skip` of them left out and `first` at most.

    `count` gives the number of members of those statuses: with it, a progress bar is shown.
    `drop_status` takes the status out of the members: it was fetched to filter them, not asked
    for.
    """
    total = None
    if count is not None:
        total = max(count() - skip, 0)
        if first is not None:
            total = min(total, first)
    kept = (row for row in rows if row["status"] in statuses)
    with tqdm(total=total, disable=count is None, desc="Retrieving project users") as progress:
        for row in islice(kept, skip, None if first is None else skip + first):
            if drop_status:
                yield {key: value for key, value in row.items() if key != "status"}
            else:
                yield row
            progress.update(1)


def activated_project_users(api: GraphQLApi, project_id: str) -> list[ProjectUser]:
    """The members of a project whose status is `ACTIVATED`, with their role and their user."""
    where = ProjectUserWhere(
        project=ProjectWhere(id=project_id), status=ProjectUserStatus.ACTIVATED, deleted=False
    )
    root = Query.project_users(where=where, first=0, skip=0).fields(
        ProjectUserFields.role, ProjectUserFields.user().fields(UserFields.id, UserFields.email)
    )
    return [ProjectUser.model_validate(row) for row in api.paginate(root, "projectUsers")]


def count_activated_project_users(api: GraphQLApi, project_id: str) -> int:
    """The number of members of a project whose status is `ACTIVATED`."""
    where = ProjectUserWhere(
        project=ProjectWhere(id=project_id), status=ProjectUserStatus.ACTIVATED, deleted=False
    )
    return api.operations.count_project_users(where).count_project_users
