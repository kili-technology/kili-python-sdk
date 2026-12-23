"""A client of the domain API whose requests a stand-in for the Kili API answers."""

import copy
import re
import warnings
from collections.abc import Callable
from typing import Any, NamedTuple, Union
from unittest.mock import Mock

import pytest
from graphql import FieldNode, OperationDefinitionNode, parse

from kili.client_domain import Kili
from kili.core.graphql.graphql_client import GraphQLClient
from kili.domain_api.graphql.api import GraphQLApi


class Request(NamedTuple):
    """A request the SDK sent: one per root field of its document."""

    root_field: str
    variables: dict[str, Any]
    document: str


class FakeApi:
    """Stands in for the Kili API: answers each root field with what the test said."""

    def __init__(self) -> None:
        self.requests: list[Request] = []
        self._answers: dict[str, Any] = {}
        self.graphql_client = Mock(spec=GraphQLClient)
        self.graphql_client.last_response_bytes = None
        self.graphql_client.execute.side_effect = self._execute

    def answer(self, root_field: str, answer: Union[Any, Callable[[dict[str, Any]], Any]]) -> None:
        """Say what the API answers for a root field: a value, or a function of the variables."""
        self._answers[root_field] = answer

    def answer_pages(self, root_field: str, rows: list[dict[str, Any]]) -> None:
        """Answer a root field paged with `first` and `skip` from the rows.

        Each answer is a copy: the code under test may change the objects it receives.
        """
        self.answer(
            root_field,
            lambda variables: copy.deepcopy(
                rows[variables["skip"] : variables["skip"] + variables["first"]]
            ),
        )

    def raise_on(self, root_field: str, error: BaseException) -> None:
        """Make the requests to a root field fail."""

        def fail(_: dict[str, Any]) -> Any:
            raise error

        self.answer(root_field, fail)

    def variables_of(self, root_field: str) -> list[dict[str, Any]]:
        """The variables of each request sent to a root field, in order."""
        return [request.variables for request in self.requests if request.root_field == root_field]

    def documents_of(self, root_field: str) -> list[str]:
        """The document of each request sent to a root field, in order."""
        return [request.document for request in self.requests if request.root_field == root_field]

    @property
    def root_fields(self) -> list[str]:
        """The root field of each request sent, in order."""
        return [request.root_field for request in self.requests]

    def _execute(self, query: str, variables: Any = None, **_: Any) -> dict[str, Any]:
        operation = next(
            definition
            for definition in parse(query).definitions
            if isinstance(definition, OperationDefinitionNode)
        )
        # the variables of a selection built by the caller are numbered: where_0, first_0
        sent = {re.sub(r"_\d+$", "", name): value for name, value in (variables or {}).items()}
        data = {}
        for selection in operation.selection_set.selections:
            assert isinstance(selection, FieldNode)
            root_field = selection.name.value
            self.requests.append(Request(root_field, copy.deepcopy(sent), query))
            if root_field not in self._answers:
                raise AssertionError(
                    f"The test did not say what the API answers for `{root_field}`."
                )
            answer = self._answers[root_field]
            data[root_field] = answer(sent) if callable(answer) else answer
        return data


@pytest.fixture()
def api() -> FakeApi:
    return FakeApi()


@pytest.fixture()
def kili(api: FakeApi, monkeypatch: pytest.MonkeyPatch) -> Kili:
    """A client that sends its requests to `api`, and shows no progress bar."""
    monkeypatch.setenv("KILI_SDK_SKIP_CHECKS", "true")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        client = Kili(
            api_key="fake-key",
            api_endpoint="http://kili.test/api/label/v2/graphql",
            disable_tqdm=True,
        )
    client.graphql_client = api.graphql_client
    client.graphql = GraphQLApi(api.graphql_client)
    return client
