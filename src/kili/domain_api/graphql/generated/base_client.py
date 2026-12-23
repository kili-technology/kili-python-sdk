"""Base class of the generated client, copied into the generated package."""

from typing import Any, Optional

from kili.domain_api.graphql.executor import OperationExecutor

# resolved in the generated package, where this file is copied
from .base_model import UNSET  # pylint: disable=import-error  # pyright: ignore


class BaseClient(OperationExecutor):
    """Sends the generated operations through the SDK's own GraphQL client."""

    def execute(
        self,
        query: str,
        operation_name: Optional[str] = None,
        variables: Optional[dict[str, Any]] = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Send an operation without the arguments its caller left out."""
        given = {name: value for name, value in (variables or {}).items() if value is not UNSET}
        return super().execute(query, operation_name, given, **kwargs)
