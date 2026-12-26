"""The batches a mutation on many items is sent in."""

from collections.abc import Iterable, Iterator
from typing import TypeVar

from kili.core.constants import MUTATION_BATCH_SIZE
from kili.core.utils.batching import json_size, size_aware_batcher
from kili.domain_api.graphql.executor import to_variable
from kili.exceptions import GraphQLError

T = TypeVar("T")


def mutation_batches(items: Iterable[T], max_items: int = MUTATION_BATCH_SIZE) -> Iterator[list[T]]:
    """Cut the items of a mutation in batches a request can carry.

    A batch holds `max_items` items at most, and fewer when they are heavy: its size in bytes
    follows what the previous requests of the process showed the connection can upload.
    """
    return size_aware_batcher(items, max_items, item_size=lambda item: json_size(to_variable(item)))


def refused_at(error: GraphQLError, index: int) -> GraphQLError:
    """The refusal of a batch, its message giving the position of the first item of that batch.

    The items before that position were sent in batches the API accepted.
    """
    return GraphQLError(error=error.error, context=error.context, index=index)
