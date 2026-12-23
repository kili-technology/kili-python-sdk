"""Users domain namespace for the Kili Python SDK."""

from collections.abc import Iterator, Sequence
from typing import List, Optional, TypedDict, TypeVar, Union, overload

from typeguard import typechecked

from kili.domain_api.base import DomainNamespace
from kili.domain_api.common.listing import list_objects, read_objects, resolve_selection
from kili.domain_api.common.user_validation import (
    check_email,
    check_new_user_password,
    check_password_change,
    normalized_email,
)
from kili.domain_api.graphql.generated.custom_fields import UserFields, UserSelector
from kili.domain_api.graphql.generated.custom_queries import Query
from kili.domain_api.graphql.generated.enums import OrganizationRole
from kili.domain_api.graphql.generated.fragments import User
from kili.domain_api.graphql.generated.input_types import (
    CreateUserData,
    OrganizationWhere,
    UpdatePasswordData,
    UserData,
    UserWhere,
)
from kili.domain_api.graphql.generated.views import UserView
from kili.exceptions import GraphQLError, NotFound

__all__ = ["DEFAULT_USER_FIELDS", "UserFilter", "UsersNamespace"]

UserViewT = TypeVar("UserViewT", bound=UserView)

DEFAULT_USER_FIELDS: tuple[UserSelector, ...] = (
    UserFields.email,
    UserFields.id,
    UserFields.firstname,
    UserFields.lastname,
)


class UserFilter(TypedDict, total=False):
    """The users to keep.

    Attributes:
        email: their email. Kili stores emails in lower case: the one given is lowercased.
        organization_id: id of their organization.
    """

    email: Optional[str]
    organization_id: Optional[str]


def _user_where(options: Optional[UserFilter]) -> UserWhere:
    """The filter the API takes."""
    options = options or {}
    email, organization_id = options.get("email"), options.get("organization_id")
    return UserWhere(
        email=normalized_email(email) if email else None,
        organization=OrganizationWhere(id=organization_id) if organization_id else None,
    )


def _changed_user(answer: Optional[object], email: str) -> User:
    """The user a mutation answered with, holding the fields the mutation selects.

    Raises:
        NotFound: the API answered with no user.
    """
    if answer is None:
        raise NotFound(f"user of email {email}")
    return User.model_validate(answer, from_attributes=True)


class UsersNamespace(DomainNamespace):
    """The users of your organization.

    The members of a project, with their role in it, are in `kili.projects.users`.

    Examples:
        >>> kili = Kili()
        >>> me = kili.users.me(fields=[UserFields.id, UserFields.organization_id])
        >>> users = kili.users.list(filter={"organization_id": me.organization_id})
        >>> kili.users.count()
        >>> user = kili.users.create(
        ...     email="jane@example.com",
        ...     password="a-first-Passw0rd",
        ...     organization_role=OrganizationRole.USER,
        ... )
        >>> kili.users.update(email="jane@example.com", firstname="Jane")
    """

    def __init__(self, client) -> None:
        """Initialize the users namespace.

        Args:
            client: The Kili client instance
        """
        super().__init__(client, "users")

    @overload
    def list(
        self,
        *,
        fields: Optional[Sequence[UserSelector]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[UserFilter] = None,
    ) -> list[User]:
        ...

    @overload
    def list(
        self,
        *,
        view: type[UserViewT],
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[UserFilter] = None,
    ) -> List[UserViewT]:
        ...

    @typechecked
    def list(
        self,
        *,
        fields: Optional[Sequence[UserSelector]] = None,
        view: Optional[type[UserViewT]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[UserFilter] = None,
    ) -> Union[List[User], List[UserViewT]]:
        """Get the users that match a set of criteria.

        Args:
            fields: The fields to fetch, among `UserFields`. By default: the email, the id, the
                first name and the last name.
            view: A view of the users, which lists the fields to fetch: the users are returned
                as instances of it. Exclusive with `fields`.
            first: Maximum number of users to return.
            skip: Number of users to skip (they are ordered by their date of creation).
            disable_tqdm: If `True`, the progress bar will be disabled.
            filter: The users to keep. See `UserFilter`.

        Returns:
            The users, with the fields asked for. Reading another field raises
            `FieldNotSelectedError`.

        Examples:
            >>> users = kili.users.list()
            >>> users[0].email

            >>> # One user, by their email
            >>> users = kili.users.list(filter={"email": "jane@example.com"})

            >>> # The role and the last sign-in of the users of an organization
            >>> users = kili.users.list(
            ...     filter={"organization_id": "my_organization"},
            ...     fields=[
            ...         UserFields.email,
            ...         UserFields.organization_role,
            ...         UserFields.last_sign_in,
            ...     ],
            ... )

            >>> class Member(UserView):
            ...     email: str
            ...     activated: bool
            >>> members = kili.users.list(view=Member)
        """
        where = _user_where(filter)
        selection = resolve_selection(fields, view, DEFAULT_USER_FIELDS)
        rows = self._api.paginate(
            Query.users(where=where, first=0, skip=0).fields(*selection),
            "users",
            first=first,
            skip=skip,
            count=lambda: self._api.operations.count_users(where).count_users,
            disable_tqdm=self._disable_tqdm(disable_tqdm),
            description="Retrieving users",
        )
        return list_objects(rows, User, view)

    @overload
    def list_as_generator(
        self,
        *,
        fields: Optional[Sequence[UserSelector]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[UserFilter] = None,
    ) -> Iterator[User]:
        ...

    @overload
    def list_as_generator(
        self,
        *,
        view: type[UserViewT],
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[UserFilter] = None,
    ) -> Iterator[UserViewT]:
        ...

    @typechecked
    def list_as_generator(
        self,
        *,
        fields: Optional[Sequence[UserSelector]] = None,
        view: Optional[type[UserViewT]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[UserFilter] = None,
    ) -> Union[Iterator[User], Iterator[UserViewT]]:
        """Iterate over the users that match a set of criteria.

        The users are fetched page after page, as the iteration goes: nothing is requested
        before the first one is read.

        Args:
            fields: The fields to fetch, among `UserFields`. By default: the email, the id, the
                first name and the last name.
            view: A view of the users, which lists the fields to fetch: the users are returned
                as instances of it. Exclusive with `fields`.
            first: Maximum number of users to return.
            skip: Number of users to skip (they are ordered by their date of creation).
            filter: The users to keep. See `UserFilter`.

        Returns:
            An iterator over the users, with the fields asked for.

        Examples:
            >>> for user in kili.users.list_as_generator(
            ...     filter={"organization_id": "my_organization"}
            ... ):
            ...     print(user.email)
        """
        selection = resolve_selection(fields, view, DEFAULT_USER_FIELDS)
        rows = self._api.paginate(
            Query.users(where=_user_where(filter), first=0, skip=0).fields(*selection),
            "users",
            first=first,
            skip=skip,
            disable_tqdm=True,
            description="Retrieving users",
        )
        return read_objects(rows, User, view)

    @typechecked
    def count(self, filter: Optional[UserFilter] = None) -> int:
        """Count the users that match a set of criteria.

        Args:
            filter: The users to count. See `UserFilter`.

        Returns:
            The number of users that match.

        Examples:
            >>> kili.users.count()
            >>> kili.users.count(filter={"organization_id": "my_organization"})
        """
        return self._api.operations.count_users(_user_where(filter)).count_users

    @overload
    def me(self, *, fields: Optional[Sequence[UserSelector]] = None) -> User:
        ...

    @overload
    def me(self, *, view: type[UserViewT]) -> UserViewT:
        ...

    @typechecked
    def me(
        self,
        *,
        fields: Optional[Sequence[UserSelector]] = None,
        view: Optional[type[UserViewT]] = None,
    ) -> Union[User, UserViewT]:
        """Get the user the client is connected as: the one its API key belongs to.

        Args:
            fields: The fields to fetch, among `UserFields`. By default: the email, the id, the
                first name and the last name.
            view: A view of the user, which lists the fields to fetch: the user is returned as
                an instance of it. Exclusive with `fields`.

        Returns:
            The user, with the fields asked for. Reading another field raises
            `FieldNotSelectedError`.

        Raises:
            NotFound: the API knows no user for the API key.

        Examples:
            >>> kili.users.me().email
            >>> me = kili.users.me(fields=[UserFields.id, UserFields.organization_id])
            >>> me.organization_id
        """
        selection = resolve_selection(fields, view, DEFAULT_USER_FIELDS)
        row = self._api.select(Query.viewer().fields(*selection), "me")
        if row is None:
            raise NotFound("user of the API key")
        return list_objects([row], User, view)[0]

    @typechecked
    def create(
        self,
        email: str,
        password: str,
        organization_role: OrganizationRole,
        firstname: Optional[str] = None,
        lastname: Optional[str] = None,
    ) -> User:
        """Add a user to your organization.

        When a user of this email already exists, in your organization or in none, no user is
        created: that one is activated in your organization with the role given, and keeps
        their password and their name.

        Args:
            email: Email of the new user, their unique identifier. It is stored in lower case.
            password: The password of their first sign in, which they can change afterwards.
            organization_role: Their role in the organization.
            firstname: First name of the new user.
            lastname: Last name of the new user.

        Returns:
            The user, with their `id` and `email`.

        Raises:
            ValueError: the email is not written as an email, or the password is shorter than 8
                characters or lacks a letter or a digit.

        Examples:
            >>> user = kili.users.create(
            ...     email="jane@example.com",
            ...     password="a-first-Passw0rd",
            ...     organization_role=OrganizationRole.USER,
            ...     firstname="Jane",
            ...     lastname="Doe",
            ... )
            >>> user.id
        """
        check_email(email)
        check_new_user_password(password)
        data = CreateUserData(
            email=normalized_email(email),
            password=password,
            organization_role=organization_role,
            firstname=firstname,
            lastname=lastname,
        )
        return _changed_user(self._api.operations.create_user(data).create_user, email)

    @typechecked
    def update(
        self,
        email: str,
        firstname: Optional[str] = None,
        lastname: Optional[str] = None,
        organization_id: Optional[str] = None,
        organization_role: Optional[OrganizationRole] = None,
        activated: Optional[bool] = None,
    ) -> User:
        """Update the properties of a user.

        Args:
            email: Email of the user to update.
            firstname: Their new first name.
            lastname: Their new last name.
            organization_id: Id of the organization to move them to.
            organization_role: Their new role in the organization.
            activated: `False` deactivates the user and keeps their account; `True` activates
                them again.

        Returns:
            The user, with their `id` and `email`.

        Raises:
            ValueError: the email is not written as an email, or there is nothing to update.
            GraphQLError: no user you can update has this email.

        Examples:
            >>> kili.users.update(email="jane@example.com", firstname="Jane", lastname="Doe")
            >>> kili.users.update(
            ...     email="jane@example.com", organization_role=OrganizationRole.ADMIN
            ... )
            >>> kili.users.update(email="jane@example.com", activated=False)
        """
        check_email(email)
        data = UserData(
            firstname=firstname,
            lastname=lastname,
            organization_id=organization_id or None,
            organization_role=organization_role,
            activated=activated,
        )
        if not data.model_dump(exclude_none=True):
            raise ValueError(
                "Nothing to update: give at least one of `firstname`, `lastname`,"
                " `organization_id`, `organization_role` and `activated`."
            )
        where = UserWhere(email=normalized_email(email))
        user = self._api.operations.update_user(data, where).update_properties_in_user
        return _changed_user(user, email)

    @typechecked
    def update_password(
        self, email: str, old_password: str, new_password_1: str, new_password_2: str
    ) -> User:
        """Change the password a user signs in to Kili with.

        It only works on an on-premise Kili whose users sign in with a password. You can change
        your own password and, as an admin, the one of a user of your organization.

        Args:
            email: Email of the user whose password changes.
            old_password: Your own current password: the one of the user the client is
                connected as.
            new_password_1: The new password: 8 to 128 characters, with a letter and a digit,
                without one or two characters repeated all along nor a sequence such as `1234`.
            new_password_2: The new password again.

        Returns:
            The user, with their `id` and `email`.

        Raises:
            ValueError: the email is not written as an email, a password is empty, the two new
                passwords differ, or the new password is too weak, too long, or the current one.
            RuntimeError: the API refused the passwords: `old_password` is not yours.
            GraphQLError: no user whose password you can change has this email.

        Examples:
            >>> kili.users.update_password(
            ...     email="jane@example.com",
            ...     old_password="my-current-Passw0rd",
            ...     new_password_1="a-brand-new-Passw0rd",
            ...     new_password_2="a-brand-new-Passw0rd",
            ... )
        """
        check_email(email)
        check_password_change(old_password, new_password_1, new_password_2)
        data = UpdatePasswordData(
            old_password=old_password,
            new_password_1=new_password_1,
            new_password_2=new_password_2,
        )
        where = UserWhere(email=normalized_email(email))
        try:
            user = self._api.operations.update_password(data, where).update_password
        except GraphQLError as err:
            refusal = str(err).lower()
            if "authentication" in refusal or "password" in refusal:
                raise RuntimeError(
                    "Password update failed: Authentication error. Please verify your current"
                    f" password is correct. Details: {err!s}"
                ) from err
            raise
        return _changed_user(user, email)
