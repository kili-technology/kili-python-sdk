"""Sends the generated operations through the SDK's GraphQL client."""

from typing import Any, Optional

from pydantic import BaseModel
from pydantic_core import to_jsonable_python

from kili.core.graphql.graphql_client import GraphQLClient
from kili.domain_api.graphql.partial import InputModel, graphql_name


def to_variable(value: Any) -> Any:
    """Turn an operation's argument into what is sent.

    An input model gives the fields that were set to a value: one left out, or None, is not
    sent, so that a backend that does not know it yet does not refuse the request. The fields
    the input names as nulls are sent as null.
    """
    if isinstance(value, BaseModel):
        sent = {
            graphql_name(type(value), name): to_variable(getattr(value, name))
            for name in sorted(value.model_fields_set)
            if getattr(value, name) is not None
        }
        if isinstance(value, InputModel):
            sent.update({graphql_name(type(value), name): None for name in sorted(value.nulls)})
        return sent
    if isinstance(value, (list, tuple)):
        return [to_variable(item) for item in value]
    if isinstance(value, dict):
        # a JSON value, or the variables of an operation: sent whole, None included
        return {key: to_variable(item) for key, item in value.items()}
    return to_jsonable_python(value)


def sent_variables(variables: dict[str, Any]) -> dict[str, Any]:
    """The variables of an operation as they are sent.

    A variable that is None is left out: the API reads the default of its argument. What an
    input sends is `to_variable`'s to say, nulls included: the GraphQL client is asked to send
    the variables as given.
    """
    return {name: value for name, value in to_variable(variables).items() if value is not None}


class OperationExecutor:
    """Base of the generated client: one request per operation, on the SDK's GraphQL client.

    The retries, the rate limit, the compression and the adaptive sizes of batches and pages
    are the GraphQL client's.
    """

    def __init__(self, graphql_client: GraphQLClient) -> None:
        self.graphql_client = graphql_client

    def execute(
        self,
        query: str,
        operation_name: Optional[str] = None,  # pylint: disable=unused-argument
        variables: Optional[dict[str, Any]] = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Send an operation and return its data.

        The operation's name is not sent apart: the document holds one operation.
        """
        return self.graphql_client.execute(
            query, sent_variables(variables or {}), variables_as_given=True, **kwargs
        )

    def get_data(self, response: dict[str, Any]) -> dict[str, Any]:
        """The GraphQL client already returns the data of the response."""
        return response
