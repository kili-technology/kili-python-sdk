"""The client of the domain API, from its creation to its first request."""

import gzip
import http.server
import json
import threading
import warnings
from datetime import datetime, timedelta, timezone

import pytest

from kili.client_domain import Kili
from kili.core.graphql.clientnames import GraphQLClientName
from kili.domain_api import (
    AssetsNamespace,
    ExportNamespace,
    IssuesNamespace,
    LabelsNamespace,
    OrganizationsNamespace,
    PluginsNamespace,
    ProjectsNamespace,
    QuestionsNamespace,
    StoragesNamespace,
    TagsNamespace,
    UsersNamespace,
)
from kili.exceptions import AuthenticationFailed


class KiliApi:
    """A local server standing in for the Kili API: records what it is asked."""

    def __init__(self) -> None:
        self.queries: list[str] = []
        self.headers: list[dict[str, str]] = []
        self.key_is_valid = True
        self.key_expires_in = timedelta(days=365)

    def answer(self, query: str) -> dict:
        if "viewer" in query:
            if not self.key_is_valid:
                return {"errors": [{"message": "Invalid API key"}]}
            return {"data": {"viewer": {"id": "user-1", "email": "user@kili.test"}}}
        if "apiKeys" in query:
            expiry = datetime.now(timezone.utc) + self.key_expires_in
            return {"data": {"apiKeys": [{"expiryDate": expiry.isoformat()}]}}
        if "countIssues" in query:
            return {"data": {"countIssues": 3}}
        return {"errors": [{"message": f"unexpected query: {query}"}]}


@pytest.fixture()
def kili_api(monkeypatch):
    api = KiliApi()

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # pylint: disable=invalid-name
            body = self.rfile.read(int(self.headers["Content-Length"]))
            if self.headers.get("Content-Encoding") == "gzip":
                body = gzip.decompress(body)
            query = json.loads(body)["query"]
            api.queries.append(query)
            api.headers.append(dict(self.headers))
            answer = json.dumps(api.answer(query)).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(answer)))
            self.end_headers()
            self.wfile.write(answer)

        def log_message(self, *_):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    api.endpoint = f"http://127.0.0.1:{server.server_address[1]}/api/label/v2/graphql"
    for variable in ("KILI_API_KEY", "KILI_API_ENDPOINT", "KILI_SDK_SKIP_CHECKS"):
        monkeypatch.delenv(variable, raising=False)
    yield api
    server.shutdown()
    server.server_close()


def create(api: KiliApi, **arguments) -> Kili:
    return Kili(api_key="the-key", api_endpoint=api.endpoint, **arguments)


def test_the_client_never_reads_the_schema_of_the_api(kili_api):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        kili = create(kili_api)

        assert kili.issues.count("project-1") == 3

    assert len(kili_api.queries) == 3  # the key, its expiry, the count
    assert not any("__schema" in query or "__type" in query for query in kili_api.queries)
    assert kili.graphql_client.fetch_schema is False


def test_the_requests_say_they_come_from_the_domain_api(kili_api):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        kili = create(kili_api)
        kili.issues.count("project-1")

    assert kili.client_name is GraphQLClientName.SDK_DOMAIN
    assert {headers["apollographql-client-name"] for headers in kili_api.headers} == {
        GraphQLClientName.SDK_DOMAIN.value
    }
    assert kili_api.headers[-1]["kili-client-method-name"] == "issues.count"
    assert kili_api.headers[-1]["Authorization"] == "X-API-Key: the-key"


def test_a_key_the_api_refuses_fails_the_creation(kili_api):
    kili_api.key_is_valid = False

    with pytest.warns(UserWarning), pytest.raises(AuthenticationFailed):
        create(kili_api)


def test_a_key_about_to_expire_is_said(kili_api):
    kili_api.key_expires_in = timedelta(days=10)

    with pytest.warns(UserWarning) as warned:
        create(kili_api)

    expiry = datetime.now(timezone.utc) + timedelta(days=10)
    assert any(
        f"Your api key will be deprecated on {expiry:%Y-%m-%d}" in str(warning.message)
        for warning in warned
    )


def test_a_key_far_from_its_expiry_is_not_mentioned(kili_api):
    with pytest.warns(UserWarning) as warned:
        create(kili_api)

    assert not any("api key will be deprecated" in str(warning.message) for warning in warned)


def test_the_checks_can_be_skipped(kili_api, monkeypatch):
    monkeypatch.setenv("KILI_SDK_SKIP_CHECKS", "true")
    kili_api.key_is_valid = False

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        create(kili_api)

    assert kili_api.queries == []


def test_the_settings_come_from_the_arguments_then_the_environment(kili_api, monkeypatch):
    monkeypatch.setenv("KILI_SDK_SKIP_CHECKS", "true")
    monkeypatch.setenv("KILI_API_KEY", "key-of-the-environment")
    monkeypatch.setenv("KILI_API_ENDPOINT", kili_api.endpoint)
    monkeypatch.setenv("KILI_DISABLE_TQDM", "true")

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        from_environment = Kili()
        from_arguments = Kili(api_key="the-key", disable_tqdm=False, verify=False)

    assert from_environment.api_key == "key-of-the-environment"
    assert from_environment.api_endpoint == kili_api.endpoint
    assert from_environment.disable_tqdm is True
    assert from_environment.verify is True
    assert from_arguments.api_key == "the-key"
    assert from_arguments.disable_tqdm is False
    assert from_arguments.verify is False


def test_the_creation_reminds_that_the_api_may_still_change(kili_api, monkeypatch):
    monkeypatch.setenv("KILI_SDK_SKIP_CHECKS", "true")

    with pytest.warns(UserWarning, match="still a work in progress"):
        create(kili_api)


@pytest.mark.parametrize(
    ("name", "namespace"),
    [
        ("assets", AssetsNamespace),
        ("labels", LabelsNamespace),
        ("projects", ProjectsNamespace),
        ("users", UsersNamespace),
        ("organizations", OrganizationsNamespace),
        ("issues", IssuesNamespace),
        ("questions", QuestionsNamespace),
        ("tags", TagsNamespace),
        ("storages", StoragesNamespace),
        ("exports", ExportNamespace),
        ("plugins", PluginsNamespace),
    ],
)
def test_each_namespace_is_built_once_on_the_typed_api(kili, name, namespace):
    built = getattr(kili, name)

    assert isinstance(built, namespace)
    assert getattr(kili, name) is built
    assert built._api is kili.graphql  # pylint: disable=protected-access
