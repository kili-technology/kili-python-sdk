"""The users namespace."""

from typing import Optional

import pytest
import requests
from typeguard import TypeCheckError

from kili.domain_api.enums import OrganizationRole, UserStatus
from kili.domain_api.fields import IssueFields, UserFields
from kili.domain_api.graphql.partial import FieldNotSelectedError
from kili.domain_api.models import User
from kili.domain_api.views import UserView
from kili.exceptions import GraphQLError, MutationOutcomeUnknownError, NotFound
from kili.utils.logcontext import LogContext

PASSWORD = "a-first-Passw0rd"
NEW_PASSWORD = "a-brand-new-Passw0rd"


def user_rows(count):
    return [{"id": f"user-{index}"} for index in range(count)]


def test_list_returns_the_users_with_the_default_fields(kili, api):
    api.answer("countUsers", 1)
    api.answer_pages(
        "users",
        [{"email": "jane@kili.test", "id": "user-1", "firstname": "Jane", "lastname": None}],
    )

    users = kili.users.list()

    assert len(users) == 1
    user = users[0]
    assert isinstance(user, User)
    assert (user.email, user.id, user.firstname, user.lastname) == (
        "jane@kili.test",
        "user-1",
        "Jane",
        None,
    )
    with pytest.raises(FieldNotSelectedError, match="UserFields.activated"):
        _ = user.activated
    assert api.documents_of("users") == [
        "query users($where_0: UserWhere!, $first_0: PageSize!, $skip_0: Int!) {\n"
        "  users(where: $where_0, first: $first_0, skip: $skip_0) {\n"
        "    email\n"
        "    id\n"
        "    firstname\n"
        "    lastname\n"
        "  }\n"
        "}"
    ]
    assert api.variables_of("users") == [{"where": {}, "first": 1, "skip": 0}]
    assert api.variables_of("countUsers") == [{"where": {}}]


def test_list_fetches_the_fields_asked_for(kili, api):
    api.answer("countUsers", 1)
    api.answer_pages(
        "users",
        [
            {
                "organizationRole": "ADMIN",
                "status": "CREATED",
                "isServiceAccount": False,
                "lastSignIn": "2026-12-01T10:00:00.000Z",
            }
        ],
    )

    users = kili.users.list(
        fields=[
            UserFields.organization_role,
            UserFields.status,
            UserFields.is_service_account,
            UserFields.last_sign_in,
        ]
    )

    assert users[0].organization_role == OrganizationRole.ADMIN
    assert users[0].status == UserStatus.CREATED
    assert users[0].is_service_account is False
    assert users[0].last_sign_in.year == 2026
    assert (
        "    organizationRole\n    status\n    isServiceAccount\n    lastSignIn\n"
        in api.documents_of("users")[0]
    )


def test_list_with_a_view_fetches_its_fields_and_returns_it(kili, api):
    class Member(UserView):
        email: str
        activated: bool
        firstname: Optional[str]

    api.answer("countUsers", 1)
    api.answer_pages("users", [{"email": "jane@kili.test", "activated": True, "firstname": None}])

    users = kili.users.list(view=Member)

    assert users == [Member(email="jane@kili.test", activated=True, firstname=None)]
    assert "    email\n    activated\n    firstname\n" in api.documents_of("users")[0]


def test_list_refuses_fields_with_a_view(kili):
    class OnlyId(UserView):
        id: str

    with pytest.raises(ValueError, match="`fields` and `view` both given"):
        kili.users.list(fields=[UserFields.id], view=OnlyId)


def test_list_refuses_the_fields_of_another_object(kili):
    with pytest.raises(TypeCheckError):
        kili.users.list(fields=[IssueFields.status])


def test_list_refuses_a_field_given_by_its_name(kili):
    with pytest.raises(TypeCheckError):
        kili.users.list(fields=["email"])


def test_list_pages_through_the_users(kili, api):
    api.answer("countUsers", 250)
    api.answer_pages("users", user_rows(250))

    users = kili.users.list(fields=[UserFields.id], skip=20, first=180)

    assert [user.id for user in users] == [f"user-{index}" for index in range(20, 200)]
    assert [(v["skip"], v["first"]) for v in api.variables_of("users")] == [(20, 100), (120, 80)]


def test_the_filter_becomes_the_where_of_the_request(kili, api):
    api.answer("countUsers", 0)

    users = kili.users.list(filter={"email": "Jane@Kili.Test", "organization_id": "organization-1"})

    assert users == []
    assert api.variables_of("countUsers") == [
        {"where": {"email": "jane@kili.test", "organization": {"id": "organization-1"}}}
    ]
    assert "users" not in api.root_fields  # nothing to fetch


def test_a_filter_left_to_none_is_not_sent(kili, api):
    api.answer("countUsers", 3)

    assert kili.users.count(filter={"email": None, "organization_id": None}) == 3
    assert api.variables_of("countUsers") == [{"where": {}}]


def test_an_unknown_filter_is_refused(kili):
    with pytest.raises(TypeCheckError):
        kili.users.count(filter={"organisation_id": "organization-1"})


def test_the_generator_requests_nothing_before_it_is_read_and_does_not_count(kili, api):
    api.answer_pages("users", user_rows(150))

    users = kili.users.list_as_generator(
        fields=[UserFields.id], filter={"organization_id": "organization-1"}
    )

    assert api.requests == []
    assert next(users).id == "user-0"
    assert api.root_fields == ["users"]
    assert len(list(users)) == 149
    assert api.root_fields == ["users", "users"]
    assert api.variables_of("users")[0]["where"] == {"organization": {"id": "organization-1"}}


def test_the_generator_returns_the_view(kili, api):
    class OnlyId(UserView):
        id: str

    api.answer_pages("users", user_rows(2))

    assert list(kili.users.list_as_generator(view=OnlyId, first=1)) == [OnlyId(id="user-0")]


def test_count_counts_the_users_of_the_filter(kili, api):
    api.answer("countUsers", 42)

    assert kili.users.count(filter={"organization_id": "organization-1"}) == 42
    assert api.variables_of("countUsers") == [{"where": {"organization": {"id": "organization-1"}}}]


def test_me_returns_the_user_of_the_api_key(kili, api):
    api.answer(
        "viewer", {"email": "me@kili.test", "id": "user-1", "firstname": "Me", "lastname": "Too"}
    )

    me = kili.users.me()

    assert isinstance(me, User)
    assert (me.email, me.id, me.firstname, me.lastname) == ("me@kili.test", "user-1", "Me", "Too")
    assert api.documents_of("viewer") == [
        "query me {\n  viewer {\n    email\n    id\n    firstname\n    lastname\n  }\n}"
    ]
    assert api.variables_of("viewer") == [{}]


def test_me_fetches_the_fields_asked_for(kili, api):
    api.answer("viewer", {"organizationId": "organization-1"})

    me = kili.users.me(fields=[UserFields.organization_id])

    assert me.organization_id == "organization-1"
    with pytest.raises(FieldNotSelectedError, match="UserFields.email"):
        _ = me.email
    assert api.documents_of("viewer") == ["query me {\n  viewer {\n    organizationId\n  }\n}"]


def test_me_with_a_view_returns_it(kili, api):
    class Me(UserView):
        id: str
        organization_role: Optional[OrganizationRole]

    api.answer("viewer", {"id": "user-1", "organizationRole": "USER"})

    assert kili.users.me(view=Me) == Me(id="user-1", organization_role=OrganizationRole.USER)


def test_me_refuses_fields_with_a_view(kili):
    class OnlyId(UserView):
        id: str

    with pytest.raises(ValueError, match="`fields` and `view` both given"):
        kili.users.me(fields=[UserFields.id], view=OnlyId)


def test_me_of_a_key_without_user_is_not_found(kili, api):
    api.answer("viewer", None)

    with pytest.raises(NotFound, match="user of the API key"):
        kili.users.me()


def test_create_sends_the_user_and_returns_it(kili, api):
    api.answer("createUser", {"id": "user-9", "email": "jane@kili.test"})

    user = kili.users.create(
        email="Jane@Kili.Test",
        password=PASSWORD,
        organization_role=OrganizationRole.PROJECT_CREATOR,
        firstname="Jane",
    )

    assert isinstance(user, User)
    assert (user.id, user.email) == ("user-9", "jane@kili.test")
    with pytest.raises(FieldNotSelectedError, match="UserFields.firstname"):
        _ = user.firstname
    assert api.variables_of("createUser") == [
        {
            "data": {
                "email": "jane@kili.test",
                "firstname": "Jane",
                "organizationRole": "PROJECT_CREATOR",
                "password": PASSWORD,
            }
        }
    ]


@pytest.mark.parametrize("email", ["jane", "jane@kili", "@kili.test", "jane doe@kili.test"])
def test_create_refuses_what_is_not_an_email(kili, api, email):
    with pytest.raises(ValueError, match="Invalid email format: " + email):
        kili.users.create(email=email, password=PASSWORD, organization_role=OrganizationRole.USER)

    assert api.requests == []


@pytest.mark.parametrize("password", ["Sh0rt", "without-a-digit", "1234567890"])
def test_create_refuses_a_password_too_simple(kili, api, password):
    with pytest.raises(ValueError, match="Password must be at least 8 characters long"):
        kili.users.create(
            email="jane@kili.test", password=password, organization_role=OrganizationRole.USER
        )

    assert api.requests == []


def test_create_refuses_a_role_given_by_its_name(kili):
    with pytest.raises(TypeCheckError):
        kili.users.create(email="jane@kili.test", password=PASSWORD, organization_role="USER")


def test_create_answered_with_no_user_is_not_found(kili, api):
    api.answer("createUser", None)

    with pytest.raises(NotFound, match="jane@kili.test"):
        kili.users.create(
            email="jane@kili.test", password=PASSWORD, organization_role=OrganizationRole.USER
        )


def test_update_sends_what_is_given_only(kili, api):
    api.answer("updatePropertiesInUser", {"id": "user-9", "email": "jane@kili.test"})

    user = kili.users.update(email="Jane@Kili.Test", lastname="Doe", activated=False)

    assert (user.id, user.email) == ("user-9", "jane@kili.test")
    assert api.variables_of("updatePropertiesInUser") == [
        {"data": {"activated": False, "lastname": "Doe"}, "where": {"email": "jane@kili.test"}}
    ]


def test_update_can_change_the_organization_and_the_role(kili, api):
    api.answer("updatePropertiesInUser", {"id": "user-9", "email": "jane@kili.test"})

    kili.users.update(
        email="jane@kili.test",
        firstname="Jane",
        organization_id="organization-2",
        organization_role=OrganizationRole.ADMIN,
    )

    assert api.variables_of("updatePropertiesInUser")[0]["data"] == {
        "firstname": "Jane",
        "organizationId": "organization-2",
        "organizationRole": "ADMIN",
    }


@pytest.mark.parametrize("changes", [{}, {"organization_id": ""}, {"firstname": None}])
def test_update_refuses_to_update_nothing(kili, api, changes):
    with pytest.raises(ValueError, match="Nothing to update"):
        kili.users.update(email="jane@kili.test", **changes)

    assert api.requests == []


def test_update_refuses_what_is_not_an_email(kili, api):
    with pytest.raises(ValueError, match="Invalid email format: jane"):
        kili.users.update(email="jane", firstname="Jane")

    assert api.requests == []


def test_update_answered_with_no_user_is_not_found(kili, api):
    api.answer("updatePropertiesInUser", None)

    with pytest.raises(NotFound, match="jane@kili.test"):
        kili.users.update(email="jane@kili.test", firstname="Jane")


def test_update_password_sends_the_passwords_and_returns_the_user(kili, api):
    api.answer("updatePassword", {"id": "user-9", "email": "jane@kili.test"})

    user = kili.users.update_password(
        email="Jane@Kili.Test",
        old_password=PASSWORD,
        new_password_1=NEW_PASSWORD,
        new_password_2=NEW_PASSWORD,
    )

    assert (user.id, user.email) == ("user-9", "jane@kili.test")
    assert api.variables_of("updatePassword") == [
        {
            "data": {
                "newPassword1": NEW_PASSWORD,
                "newPassword2": NEW_PASSWORD,
                "oldPassword": PASSWORD,
            },
            "where": {"email": "jane@kili.test"},
        }
    ]


@pytest.mark.parametrize(
    ("email", "old", "new", "confirmation", "message"),
    [
        ("jane", PASSWORD, NEW_PASSWORD, NEW_PASSWORD, "Invalid email format: jane"),
        ("j@k.io", "", NEW_PASSWORD, NEW_PASSWORD, "Current password cannot be empty"),
        ("j@k.io", PASSWORD, "", NEW_PASSWORD, "New password cannot be empty"),
        ("j@k.io", PASSWORD, NEW_PASSWORD, "", "Password confirmation cannot be empty"),
        ("j@k.io", PASSWORD, NEW_PASSWORD, "another-Passw0rd", "confirmation does not match"),
        ("j@k.io", PASSWORD, "Sh0rt", "Sh0rt", "New password must be at least 8 characters"),
        ("j@k.io", PASSWORD, "no-digit-here", "no-digit-here", "New password must be at least"),
        ("j@k.io", PASSWORD, PASSWORD, PASSWORD, "must be different from the current password"),
        ("j@k.io", PASSWORD, "aB3" * 43, "aB3" * 43, "cannot be longer than 128 characters"),
        ("j@k.io", PASSWORD, "aaaaaaa1", "aaaaaaa1", "Password is too weak"),
        ("j@k.io", PASSWORD, "my-1234-pass", "my-1234-pass", "Password is too weak"),
        ("j@k.io", PASSWORD, "my-9-wxyz-pass", "my-9-wxyz-pass", "Password is too weak"),
    ],
)
def test_update_password_refuses_before_any_request(
    kili, api, email, old, new, confirmation, message
):
    with pytest.raises(ValueError, match=message):
        kili.users.update_password(
            email=email, old_password=old, new_password_1=new, new_password_2=confirmation
        )

    assert api.requests == []


@pytest.mark.parametrize(
    "new_password", ["my-123-abc-pass9", "password-0f-mine", "a1-" * 42 + "zz"]
)
def test_update_password_accepts_a_password_without_weak_pattern(kili, api, new_password):
    api.answer("updatePassword", {"id": "user-9", "email": "jane@kili.test"})

    user = kili.users.update_password(
        email="jane@kili.test",
        old_password=PASSWORD,
        new_password_1=new_password,
        new_password_2=new_password,
    )

    assert user.id == "user-9"


def test_update_password_says_when_the_api_refuses_the_current_password(kili, api):
    api.raise_on("updatePassword", GraphQLError([{"message": "[unexpected] Wrong password"}]))

    with pytest.raises(RuntimeError, match="verify your current password is correct") as raised:
        kili.users.update_password(
            email="jane@kili.test",
            old_password=PASSWORD,
            new_password_1=NEW_PASSWORD,
            new_password_2=NEW_PASSWORD,
        )

    assert "Wrong password" in str(raised.value)
    assert isinstance(raised.value.__cause__, GraphQLError)
    assert PASSWORD not in str(raised.value)
    assert NEW_PASSWORD not in str(raised.value)


def test_update_password_lets_the_other_refusals_of_the_api_through(kili, api):
    api.raise_on("updatePassword", GraphQLError([{"message": "[accessDenied] Access denied."}]))

    with pytest.raises(GraphQLError, match="Access denied"):
        kili.users.update_password(
            email="jane@kili.test",
            old_password=PASSWORD,
            new_password_1=NEW_PASSWORD,
            new_password_2=NEW_PASSWORD,
        )


def test_update_password_does_not_take_a_lost_request_for_a_wrong_password(kili, api):
    api.raise_on(
        "updatePassword",
        MutationOutcomeUnknownError("updatePassword", requests.ConnectionError("reset")),
    )

    with pytest.raises(MutationOutcomeUnknownError, match="updatePassword"):
        kili.users.update_password(
            email="jane@kili.test",
            old_password=PASSWORD,
            new_password_1=NEW_PASSWORD,
            new_password_2=NEW_PASSWORD,
        )


def test_update_password_answered_with_no_user_is_not_found(kili, api):
    api.answer("updatePassword", None)

    with pytest.raises(NotFound, match="jane@kili.test"):
        kili.users.update_password(
            email="jane@kili.test",
            old_password=PASSWORD,
            new_password_1=NEW_PASSWORD,
            new_password_2=NEW_PASSWORD,
        )


def test_a_call_is_named_in_the_headers_of_its_requests(kili, api):
    api.answer("countUsers", 0)

    kili.users.count()

    assert LogContext()["kili-client-method-name"] == "users.count"


def test_calling_the_namespace_lists_its_methods(kili):
    with pytest.raises(TypeError, match=r"kili\.users\.update_password\(\)"):
        kili.users(email="jane@kili.test")
