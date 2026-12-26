"""The `projects.users` namespace of the Kili Python SDK."""

from collections.abc import Iterator, Sequence
from typing import List, Optional, Union, overload

from typeguard import typechecked

from kili.domain_api.base import DomainNamespace
from kili.domain_api.common.listing import list_objects, read_objects
from kili.domain_api.common.project_users import (
    DEFAULT_PROJECT_USER_FIELDS,
    ProjectUserFilter,
    ProjectUserViewT,
    count_project_users,
    fetch_project_users,
)
from kili.domain_api.graphql.generated.custom_fields import ProjectUserSelector
from kili.domain_api.graphql.generated.enums import ProjectRole
from kili.domain_api.graphql.generated.fragments import ProjectUser
from kili.domain_api.graphql.generated.input_types import (
    AppendToRolesData,
    ProjectUserWhere,
    ProjectWhere,
    RoleData,
    UserWhere,
)
from kili.exceptions import NotFound

__all__ = ["DEFAULT_PROJECT_USER_FIELDS", "ProjectUserFilter", "ProjectUsersNamespace"]


def _member_where(project_id: str, email: str) -> ProjectUserWhere:
    return ProjectUserWhere(project=ProjectWhere(id=project_id), user=UserWhere(email=email))


class ProjectUsersNamespace(DomainNamespace):
    """The members of a project: the users who have a role in it.

    A member is designated by the email of the user.

    Examples:
        >>> kili = Kili()
        >>> members = kili.projects.users.list(project_id="my_project")
        >>> kili.projects.users.create(project_id="my_project", email="john@doe.com")
        >>> kili.projects.users.update(
        ...     project_id="my_project", email="john@doe.com", role=ProjectRole.REVIEWER
        ... )
        >>> kili.projects.users.remove(project_id="my_project", email="john@doe.com")
    """

    def __init__(self, client) -> None:
        """Initialize the namespace of the members of a project.

        Args:
            client: The Kili client instance
        """
        super().__init__(client, "projects.users")

    @overload
    def list(
        self,
        project_id: str,
        *,
        fields: Optional[Sequence[ProjectUserSelector]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[ProjectUserFilter] = None,
    ) -> list[ProjectUser]:
        ...

    @overload
    def list(
        self,
        project_id: str,
        *,
        view: type[ProjectUserViewT],
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[ProjectUserFilter] = None,
    ) -> List[ProjectUserViewT]:
        ...

    @typechecked
    def list(
        self,
        project_id: str,
        *,
        fields: Optional[Sequence[ProjectUserSelector]] = None,
        view: Optional[type[ProjectUserViewT]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[ProjectUserFilter] = None,
    ) -> Union[List[ProjectUser], List[ProjectUserViewT]]:
        """Get the members of a project that match a set of criteria.

        Args:
            project_id: Id of the project.
            fields: The fields to fetch, among `ProjectUserFields`. By default: the role, the
                status, whether the member is activated, whether they starred the project, and
                the id and the email of the user.
            view: A view of the members, which lists the fields to fetch: the members are
                returned as instances of it. Exclusive with `fields`.
            first: Maximum number of members to return.
            skip: Number of members to skip.
            disable_tqdm: If `True`, the progress bar will be disabled.
            filter: The members to keep. See `ProjectUserFilter`. By default, the members
                whose access is active.

        Returns:
            The members, with the fields asked for. Reading another field raises
            `FieldNotSelectedError`.

        Examples:
            >>> members = kili.projects.users.list(project_id="my_project")
            >>> [(member.user.email, member.role) for member in members]

            >>> # The member of a given email, with the names of the user
            >>> members = kili.projects.users.list(
            ...     project_id="my_project",
            ...     filter={"email": "john@doe.com"},
            ...     fields=[
            ...         ProjectUserFields.id,
            ...         ProjectUserFields.role,
            ...         ProjectUserFields.user().fields(UserFields.firstname, UserFields.lastname),
            ...     ],
            ... )

            >>> # The members of every status
            >>> members = kili.projects.users.list(
            ...     project_id="my_project", filter={"status_in": None}
            ... )
        """
        rows = fetch_project_users(
            self._api,
            project_id,
            filter,
            fields=fields,
            view=view,
            first=first,
            skip=skip,
            with_progress=True,
            disable_tqdm=self._disable_tqdm(disable_tqdm),
        )
        return list_objects(rows, ProjectUser, view)

    @overload
    def list_as_generator(
        self,
        project_id: str,
        *,
        fields: Optional[Sequence[ProjectUserSelector]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[ProjectUserFilter] = None,
    ) -> Iterator[ProjectUser]:
        ...

    @overload
    def list_as_generator(
        self,
        project_id: str,
        *,
        view: type[ProjectUserViewT],
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[ProjectUserFilter] = None,
    ) -> Iterator[ProjectUserViewT]:
        ...

    @typechecked
    def list_as_generator(
        self,
        project_id: str,
        *,
        fields: Optional[Sequence[ProjectUserSelector]] = None,
        view: Optional[type[ProjectUserViewT]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[ProjectUserFilter] = None,
    ) -> Union[Iterator[ProjectUser], Iterator[ProjectUserViewT]]:
        """Iterate over the members of a project that match a set of criteria.

        The members are fetched page after page, as the iteration goes: nothing is requested
        before the first one is read.

        Args:
            project_id: Id of the project.
            fields: The fields to fetch, among `ProjectUserFields`. By default: the role, the
                status, whether the member is activated, whether they starred the project, and
                the id and the email of the user.
            view: A view of the members, which lists the fields to fetch: the members are
                returned as instances of it. Exclusive with `fields`.
            first: Maximum number of members to return.
            skip: Number of members to skip.
            filter: The members to keep. See `ProjectUserFilter`. By default, the members
                whose access is active.

        Returns:
            An iterator over the members, with the fields asked for.

        Examples:
            >>> for member in kili.projects.users.list_as_generator(project_id="my_project"):
            ...     print(member.user.email, member.role)
        """
        rows = fetch_project_users(
            self._api,
            project_id,
            filter,
            fields=fields,
            view=view,
            first=first,
            skip=skip,
            with_progress=False,
            disable_tqdm=True,
        )
        return read_objects(rows, ProjectUser, view)

    @typechecked
    def count(self, project_id: str, filter: Optional[ProjectUserFilter] = None) -> int:
        """Count the members of a project that match a set of criteria.

        Args:
            project_id: Id of the project.
            filter: The members to count. See `ProjectUserFilter`. By default, the members
                whose access is active.

        Returns:
            The number of members that match.

        Examples:
            >>> kili.projects.users.count(project_id="my_project")
            >>> kili.projects.users.count(
            ...     project_id="my_project",
            ...     filter={"status_in": [ProjectUserStatus.ORG_ADMIN]},
            ... )
        """
        return count_project_users(self._api, project_id, filter)

    @typechecked
    def create(
        self, project_id: str, email: str, role: ProjectRole = ProjectRole.LABELER
    ) -> ProjectUser:
        """Add a user to a project.

        A user who does not belong to your organization yet is invited to it, and added to the
        project. A user who is already a member of the project is given the role.

        Args:
            project_id: Id of the project.
            email: Email of the user, which identifies them.
            role: Role of the user in the project.

        Returns:
            The member, with its `id`, its `role`, and the `id` and the `email` of its user.

        Raises:
            NotFound: the API did not return the user with that role among the members of the
                project.

        Examples:
            >>> member = kili.projects.users.create(project_id="my_project", email="john@doe.com")
            >>> member.user.id
            >>> kili.projects.users.create(
            ...     project_id="my_project", email="jane@doe.com", role=ProjectRole.REVIEWER
            ... )
        """
        result = self._api.operations.add_project_user(
            AppendToRolesData(user_email=email, role=role), ProjectWhere(id=project_id)
        ).append_to_roles
        members = (result.roles if result is not None else None) or []
        member = next(
            (
                member
                for member in members
                if member.user.email == email.lower() and member.role == role
            ),
            None,
        )
        if member is None:
            raise NotFound(
                f"user {email} with the role {role.value} in the project {project_id}: the API"
                " did not return it among the members of the project."
            )
        return ProjectUser.model_validate(member, from_attributes=True)

    @typechecked
    def update(self, project_id: str, email: str, role: ProjectRole) -> ProjectUser:
        """Change the role of a member of a project.

        It takes an admin or a team manager of the project, or an admin of the organization.

        Args:
            project_id: Id of the project.
            email: Email of the user.
            role: The new role of the user in the project.

        Returns:
            The member, with its `id`, its `role`, and the `id` and the `email` of its user.

        Raises:
            NotFound: the API returned no member for that user.

        Examples:
            >>> kili.projects.users.update(
            ...     project_id="my_project", email="john@doe.com", role=ProjectRole.TEAM_MANAGER
            ... )
        """
        member = self._api.operations.update_project_user(
            RoleData(role=role), _member_where(project_id, email)
        ).update_properties_in_role
        if member is None:
            raise NotFound(f"user {email} among the members of the project {project_id}")
        return ProjectUser.model_validate(member, from_attributes=True)

    @typechecked
    def remove(self, project_id: str, email: str) -> None:
        """Remove a user from a project: they no longer have access to it.

        Args:
            project_id: Id of the project.
            email: Email of the user.

        Examples:
            >>> kili.projects.users.remove(project_id="my_project", email="john@doe.com")
        """
        self._api.operations.remove_project_user(_member_where(project_id, email))
