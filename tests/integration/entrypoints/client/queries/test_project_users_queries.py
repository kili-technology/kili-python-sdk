import pytest_mock

from kili.adapters.http_client import HttpClient
from kili.core.graphql.graphql_client import GraphQLClient
from kili.entrypoints.queries.project_user import QueriesProjectUser


def test_project_users_query(mocker: pytest_mock.MockFixture):
    kili = QueriesProjectUser()
    kili.graphql_client = mocked_graphql = mocker.MagicMock()
    kili.http_client = mocker.MagicMock()

    kili.project_users(project_id="fake_project_id", status_in=("ACTIVATED",))

    query, variables = mocked_graphql.execute.call_args[0]

    assert "query projectUsers" in query
    assert variables == {
        "where": {
            "deleted": False,
            "id": None,
            "status": None,
            "activeInProject": None,
            "project": {"id": "fake_project_id"},
            "user": {"email": None, "organization": {"id": None}},
        },
        "skip": 0,
        "first": 1,
    }


def test_count_project_users_sends_org_suspended_only_when_asked(mocker: pytest_mock.MockFixture):
    kili = QueriesProjectUser()
    kili.graphql_client = mocked_graphql = mocker.MagicMock(spec=GraphQLClient)
    kili.http_client = mocker.MagicMock(spec=HttpClient)
    mocked_graphql.execute.return_value = {"data": 2}

    def sent_statuses() -> set:
        statuses = {
            call.args[1]["where"]["status"] for call in mocked_graphql.execute.call_args_list
        }
        mocked_graphql.execute.reset_mock()
        return statuses

    assert kili.count_project_users(project_id="fake_project_id") == 4
    assert sent_statuses() == {"ACTIVATED", "ORG_ADMIN"}
    kili.count_project_users(project_id="fake_project_id", status_in=["ORG_SUSPENDED"])
    assert sent_statuses() == {"ORG_SUSPENDED"}
