"""What a namespace of the domain API uses to talk to the Kili API."""

from collections.abc import Callable, Iterator
from typing import Any, Optional

from kili.core.constants import QUERY_BATCH_SIZE
from kili.core.graphql.graphql_client import GraphQLClient
from kili.core.utils.batching import query_page_sizer
from kili.domain_api.graphql.executor import sent_variables
from kili.domain_api.graphql.generated.base_operation import GraphQLField
from kili.domain_api.graphql.generated.operations import Operations
from kili.domain_api.graphql.selection import build_query
from kili.utils.tqdm import tqdm


class GraphQLApi:
    """The operations of the catalog, and the queries whose fields the caller selects."""

    def __init__(self, graphql_client: GraphQLClient) -> None:
        self.graphql_client = graphql_client
        self.operations = Operations(graphql_client)

    def select(self, root: GraphQLField, operation_name: str) -> Any:
        """Send the query selecting `root`, and return what the API answers for that field."""
        selection = build_query(root, operation_name)
        data = self.graphql_client.execute(
            selection.document, sent_variables(selection.variables), variables_as_given=True
        )
        return data[selection.result_key]

    # one argument per setting of a paginated read
    # pylint: disable-next=too-many-arguments
    def paginate(
        self,
        root: GraphQLField,
        operation_name: str,
        *,
        first: Optional[int] = None,
        skip: int = 0,
        count: Optional[Callable[[], int]] = None,
        disable_tqdm: Optional[bool] = None,
        description: str = "",
        max_page_size: int = QUERY_BATCH_SIZE,
    ) -> Iterator[dict[str, Any]]:
        """Yield the objects of a list the API pages with `first` and `skip`.

        The size of a page follows what the previous ones of the same query weighed, so that a
        page stays downloadable on a slow connection.

        Args:
            root: the root field with its arguments and its subfields. The values it gives
                `first` and `skip` are replaced.
            operation_name: name of the query.
            first: number of objects to return at most. None returns them all.
            skip: number of objects to skip.
            count: gives the number of objects the root field's filter matches, for the
                progress bar. Without it, no progress bar is shown.
            disable_tqdm: whether to hide the progress bar.
            description: label of the progress bar.
            max_page_size: number of objects to ask for in one page at most.
        """
        selection = build_query(root, operation_name)
        first_variable = selection.argument_variables["first"]
        skip_variable = selection.argument_variables["skip"]
        variables = sent_variables(selection.variables)

        total = None
        if count is not None:
            total = max(count() - skip, 0)
            if first is not None:
                total = min(total, first)
        elif first is not None:
            total = first
        if total == 0:
            return

        returned = 0
        with tqdm(total=total, disable=count is None or disable_tqdm, desc=description) as progress:
            while total is None or returned < total:
                page_size = query_page_sizer.page_size(selection.document, max_page_size)
                if total is not None:
                    page_size = min(page_size, total - returned)
                variables[first_variable] = page_size
                variables[skip_variable] = skip + returned
                data = self.graphql_client.execute(
                    selection.document,
                    dict(variables),
                    page_size=page_size,
                    variables_as_given=True,
                )
                page = data[selection.result_key] or []
                response_bytes = self.graphql_client.last_response_bytes
                if isinstance(response_bytes, int):  # not measured behind a test double
                    query_page_sizer.record_page(selection.document, response_bytes, len(page))
                yield from page
                progress.update(len(page))
                returned += len(page)
                if len(page) < page_size:
                    return
