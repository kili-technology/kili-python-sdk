"""GraphQL Client."""

import logging
import os
import threading
import time
import warnings
from pathlib import Path
from typing import Any, Optional, Union
from urllib.parse import urlparse

import graphql
from filelock import FileLock
from gql import Client, GraphQLRequest
from gql.transport import exceptions
from gql.transport.requests import log as gql_requests_logger
from graphql import DocumentNode, print_schema
from pyrate_limiter import Duration, Rate
from pyrate_limiter.limiter import Limiter
from tenacity import RetryCallState, Retrying, retry_if_exception, wait_random_exponential

import kili.exceptions
from kili import __version__
from kili.adapters.http_client import HttpClient
from kili.core.constants import MAX_CALLS_PER_MINUTE
from kili.core.graphql.clientnames import GraphQLClientName
from kili.core.graphql.exceptions import extract_error_context
from kili.core.graphql.retry import (
    MAX_BACKOFF_SECONDS,
    RETRY_DEADLINE_SECONDS,
    Outcome,
    attempts_allowed,
    classify,
    describe,
    is_mutation,
    is_overload,
    operation_name,
    retry_after_seconds,
    should_retry,
)
from kili.core.graphql.transport import Exchange, KiliRequestsHTTPTransport
from kili.core.utils.batching import mutation_batch_sizer, query_page_sizer
from kili.log.logging import logger
from kili.utils.logcontext import LogContext

gql_requests_logger.setLevel(logging.WARNING)

# _limiter and _execute_lock must be kept at module-level
# they need to be shared between all instances of Kili client within the same process

# rate limiter to avoid sending too many queries to the backend
_limiter = Limiter(Rate(MAX_CALLS_PER_MINUTE, Duration.MINUTE), max_delay=120 * 1000)

# mutex to avoid multiple threads sending queries to the backend at the same time
_execute_lock = threading.Lock()

DEFAULT_GRAPHQL_SCHEMA_CACHE_DIR = Path.home() / ".cache" / "kili" / "graphql"

# full jitter: clients failing together do not retry together
_backoff = wait_random_exponential(multiplier=1, max=MAX_BACKOFF_SECONDS)

# Retries shorter than this stay silent: the user only hears about the ones that delay them.
WARN_AFTER_RETRYING_SECONDS = 5


class _RetryPolicy:
    """Decides, for one operation, whether and when a failed attempt is sent again.

    It warns once when retrying starts to delay the user, and tells when that ended well.
    """

    def __init__(self, operation: str, mutation: bool, with_retries: bool) -> None:
        self.operation = operation
        self.mutation = mutation
        self.with_retries = with_retries
        self.start = time.monotonic()
        self.warned = False

    def retrying(self) -> Retrying:
        """The tenacity loop applying this policy."""
        return Retrying(
            reraise=True,
            retry=retry_if_exception(lambda error: should_retry(error, self.mutation)),
            stop=self.stop,
            wait=self.wait,
            before_sleep=self.before_sleep,
        )

    def stop(self, retry_state: RetryCallState) -> bool:
        """Stop at the deadline, or once the error has had the attempts it allows.

        The deadline is checked between attempts: one that starts just before it can end up to
        a timeout later.
        """
        elapsed = retry_state.seconds_since_start or 0
        if not self.with_retries or elapsed >= RETRY_DEADLINE_SECONDS:
            return True
        error = retry_state.outcome.exception() if retry_state.outcome else None
        limit = attempts_allowed(error, self.mutation) if error is not None else 1
        return limit is not None and retry_state.attempt_number >= limit

    def wait(self, retry_state: RetryCallState) -> float:
        """Honour Retry-After, otherwise back off with full jitter, never past the deadline."""
        error = retry_state.outcome.exception() if retry_state.outcome else None
        retry_after = retry_after_seconds(error) if error is not None else None
        delay = retry_after if retry_after is not None else _backoff(retry_state)
        remaining = RETRY_DEADLINE_SECONDS - (retry_state.seconds_since_start or 0)
        return max(0.0, min(delay, remaining))

    def before_sleep(self, retry_state: RetryCallState) -> None:
        """Warn once, when the retries start to cost the user noticeable time."""
        if self.warned:
            return
        sleep = retry_state.next_action.sleep if retry_state.next_action else 0
        if time.monotonic() - self.start + sleep < WARN_AFTER_RETRYING_SECONDS:
            return
        error = retry_state.outcome.exception() if retry_state.outcome else None
        limit = attempts_allowed(error, self.mutation) if error is not None else None
        logger.warning(
            "The Kili API could not process %s (%s). %s...",
            self.operation,
            describe(error) if error is not None else "unknown error",
            f"Retrying for up to {RETRY_DEADLINE_SECONDS} s"
            if limit is None
            else f"Retrying, {limit - retry_state.attempt_number} attempt(s) left",
        )
        self.warned = True

    def succeeded(self) -> None:
        """Tell the user who was warned that the operation went through."""
        if self.warned:
            logger.warning(
                "%s succeeded after %.0f s of retries.",
                self.operation,
                time.monotonic() - self.start,
            )


# pylint: disable=too-many-instance-attributes
class GraphQLClient:
    """GraphQL client."""

    # pylint: disable=too-many-arguments
    def __init__(
        self,
        endpoint: str,
        api_key: str,
        client_name: GraphQLClientName,
        http_client: HttpClient,
        verify: Union[bool, str] = True,
        enable_schema_caching: bool = True,
        graphql_schema_cache_dir: Optional[Union[str, Path]] = DEFAULT_GRAPHQL_SCHEMA_CACHE_DIR,
        disable_request_compression: bool = False,
        fetch_schema: bool = True,
    ) -> None:
        """Initialize the GraphQL client.

        Args:
            endpoint: Kili API endpoint.
            api_key: Kili API key.
            client_name: Name of the client.
            http_client: HTTP client.
            verify: Whether to verify the SSL certificate.
            enable_schema_caching: Whether to cache the GraphQL schema on disk.
            graphql_schema_cache_dir: Directory where to cache the GraphQL schema.
            disable_request_compression: Whether to send large request bodies uncompressed.
            fetch_schema: Whether to read the GraphQL schema from the API, to validate a query
                before sending it. Without it, nothing is asked to the API but the queries
                themselves, and the schema is neither cached nor needed.
        """
        self.endpoint = endpoint
        self.api_key = api_key
        self.client_name = client_name
        self.http_client = http_client
        self.verify = verify
        self.fetch_schema = fetch_schema
        self.enable_schema_caching = enable_schema_caching and fetch_schema
        self.created_at = time.time()
        self._local = threading.local()
        self.complexity_consumed: float = 0
        self.graphql_schema_cache_dir = (
            Path(graphql_schema_cache_dir) if graphql_schema_cache_dir and fetch_schema else None
        )

        self.ws_endpoint = self.endpoint.replace("http", "ws")

        # no transport-level retry: _execute_with_retries decides, knowing query from mutation
        self._gql_transport = KiliRequestsHTTPTransport(
            url=endpoint,
            headers=self._get_headers(),
            timeout=60,
            verify=verify,
            compress_requests=not disable_request_compression,
        )

        if self.enable_schema_caching is True:
            if self.graphql_schema_cache_dir is None:
                raise ValueError(
                    "You must specify a cache directory if you want to enable schema caching."
                )

            self.graphql_schema_cache_dir.mkdir(parents=True, exist_ok=True)

            # mutex to avoid multiple processes operating in cache directory at the same time
            self._cache_dir_lock = FileLock(
                self.graphql_schema_cache_dir / "cache_dir.lock", timeout=15
            )

        self._gql_client = self._initizalize_graphql_client()

    def _get_headers(self) -> dict[str, str]:
        """Get the headers."""
        return {
            "Authorization": f"X-API-Key: {self.api_key}",
            "Accept": "application/json",
            "Content-Type": "application/json",
            "apollographql-client-name": self.client_name.value,
            "apollographql-client-version": __version__,
        }

    @staticmethod
    def _get_introspection_args() -> dict[str, bool]:
        """Get the introspection arguments."""
        return {
            "descriptions": True,  # descriptions for the schema, types, fields, and arguments
            "specified_by_url": False,  # https://spec.graphql.org/draft/#sec--specifiedBy
            "directive_is_repeatable": True,  # include repeatability of directives
            "schema_description": True,  # include schema description
            "input_value_deprecation": True,  # request deprecated input fields
        }

    def _initizalize_graphql_client(self) -> Client:
        """Initialize the GraphQL client."""
        if not self.fetch_schema or os.environ.get("KILI_SDK_SKIP_CHECKS", None) is not None:
            return Client(
                transport=self._gql_transport,
                fetch_schema_from_transport=False,
                introspection_args=self._get_introspection_args(),
            )

        if self.enable_schema_caching is False:
            return Client(
                transport=self._gql_transport,
                fetch_schema_from_transport=True,
                introspection_args=self._get_introspection_args(),
            )

        # In some cases (local development), we cannot get the kili version from the backend
        # and therefore we cannot determine the schema version, so we don't cache the schema
        graphql_schema_path = self._get_graphql_schema_path()
        if graphql_schema_path is None:
            return Client(
                transport=self._gql_transport,
                fetch_schema_from_transport=True,
                introspection_args=self._get_introspection_args(),
            )

        with self._cache_dir_lock:
            if not (graphql_schema_path.is_file() and graphql_schema_path.stat().st_size > 0):
                self._purge_graphql_schema_cache_dir()  # delete old schema files
                schema_str = self._get_graphql_schema_from_endpoint()
                self._cache_graphql_schema(graphql_schema_path, schema_str)

            else:
                schema_str = graphql_schema_path.read_text(encoding="utf-8")

        return Client(
            transport=self._gql_transport,
            schema=schema_str,
            introspection_args=self._get_introspection_args(),
        )

    def _get_graphql_schema_from_endpoint(self) -> str:
        """Get the GraphQL schema from the endpoint, retried like any query."""
        return self._run(
            "the schema introspection", False, True, self._fetch_graphql_schema_from_endpoint
        )

    def _fetch_graphql_schema_from_endpoint(self) -> str:
        with Client(
            transport=self._gql_transport,
            fetch_schema_from_transport=True,
            introspection_args=self._get_introspection_args(),
        ) as session:
            schema = session.client.schema
            if schema is None:
                raise ValueError("Failed to fetch GraphQL schema from endpoint")
            return print_schema(schema)

    def _cache_graphql_schema(self, graphql_schema_path: Path, schema_str: str) -> None:
        """Cache the graphql schema on disk."""
        with self._cache_dir_lock, graphql_schema_path.open("w", encoding="utf-8") as file:
            file.write(schema_str)
            file.flush()

    def _purge_graphql_schema_cache_dir(self) -> None:
        """Purge the schema cache directory."""
        if self.graphql_schema_cache_dir is None:
            return

        with self._cache_dir_lock:
            for file in self.graphql_schema_cache_dir.glob("*.graphql"):
                file.unlink()

    def _get_graphql_schema_path(self) -> Optional[Path]:
        """Get the path of the GraphQL schema.

        Will return None if we cannot get the schema version.
        """
        if self.graphql_schema_cache_dir is None:
            return None

        endpoint_netloc = urlparse(self.endpoint).netloc
        version = self._get_kili_app_version()
        if version is None:
            return None
        filename = f"{endpoint_netloc}_{version}.graphql"
        return self.graphql_schema_cache_dir / filename

    def _get_kili_app_version(self) -> Optional[str]:
        """Get the version of the Kili app server.

        Returns None if the version cannot be retrieved.
        """
        url = self.endpoint.replace("/graphql", "/version")
        response = self.http_client.get(url, timeout=30)
        if response.status_code == 200 and '"version":' in response.text:
            response_json = response.json()
            return response_json["version"]
        return None

    @classmethod
    def _remove_nullable_inputs(cls, variables: dict) -> dict:
        """Remove nullable inputs from the variables."""
        for key in ("data", "where", "project", "asset", "label", "issue"):
            if key in variables and isinstance(variables[key], dict):
                variables[key] = cls._remove_nullable_inputs(variables[key])

        return {k: v for k, v in variables.items() if v is not None}

    def execute(
        self, query: Union[str, DocumentNode], variables: Optional[dict] = None, **kwargs
    ) -> dict[str, Any]:
        """Execute a query.

        Args:
            query: the GraphQL query
            variables: the payload of the query
            kwargs: additional arguments to pass to the GraphQL client. `page_size` is kept
                apart: the number of items the query asks for, when it is a page and does not
                name it in a `first` variable. So is `page_key`, the name a caller measures the
                pages of the query under when it is not the query itself. So is
                `variables_as_given`: the variables are sent as they are, nulls included, for
                a caller that has left out what is not set.
        """
        variables_as_given = kwargs.pop("variables_as_given", False)
        if variables and not variables_as_given:
            variables = self._remove_nullable_inputs(variables)
        request = GraphQLRequest(query, variable_values=variables or None)

        with_retries = kwargs.pop("retry", True)
        page_size = kwargs.pop("page_size", None)
        # a page: other queries say nothing of page sizes
        self._local.page_size = (
            page_size if page_size is not None else (request.variable_values or {}).get("first")
        )
        self._local.page_key = kwargs.pop("page_key", None)

        try:
            return self._execute_with_retries(request, with_retries, **kwargs)

        except graphql.GraphQLError:  # local validation error
            # the local schema might be outdated
            # we refresh the schema and retry once
            self._purge_graphql_schema_cache_dir()
            self._gql_client = self._initizalize_graphql_client()
            try:
                return self._execute_with_retries(request, with_retries, **kwargs)

            except graphql.GraphQLError as err:
                # even after updating the schema, the query is invalid , we crash
                raise kili.exceptions.GraphQLError(error=err.message) from err

            # the query is valid but the server refused it, we crash
            except exceptions.TransportQueryError as err:
                raise kili.exceptions.GraphQLError(error=err.errors) from err

        except exceptions.TransportQueryError as err:  # remove validation error
            context = extract_error_context(str(err.errors))
            raise kili.exceptions.GraphQLError(error=err.errors, context=context) from err

    def _execute_with_retries(
        self, request: GraphQLRequest, with_retries: bool, **kwargs
    ) -> dict[str, Any]:
        mutation = is_mutation(request.document)
        name = operation_name(request.document)
        self._local.page_overload_recorded = False  # the page budget shrinks once per operation
        try:
            return self._run(name, mutation, with_retries, self._raw_execute, request, **kwargs)
        except Exception as err:
            if mutation and classify(err) is Outcome.UNKNOWN:
                raise kili.exceptions.MutationOutcomeUnknownError(name, err) from err
            raise

    @staticmethod
    def _run(operation: str, mutation: bool, with_retries: bool, function, *args, **kwargs):
        policy = _RetryPolicy(operation, mutation, with_retries)
        result = policy.retrying()(function, *args, **kwargs)
        policy.succeeded()
        return result

    @property
    def last_response_bytes(self) -> Optional[int]:
        """Size of the response to the last request this thread sent, once decompressed."""
        return getattr(self._local, "last_response_bytes", None)

    def _account(
        self,
        request: GraphQLRequest,
        exchange: Optional[Exchange],
        error: Optional[BaseException],
    ) -> None:
        """Feed what the request cost to the budgets of mutation batches and query pages.

        A request that may have been too heavy shrinks a budget once per operation: a mutation
        is not retried then, and a query records only its first such failure.
        """
        self._local.last_response_bytes = exchange.response_bytes if exchange else None
        if exchange is None:
            return
        document = request.document
        if is_mutation(document):
            if error is None:
                if exchange.succeeded:
                    mutation_batch_sizer.record_success(exchange.payload_bytes, exchange.seconds)
            elif is_overload(error):
                mutation_batch_sizer.record_failure(exchange.payload_bytes)
        elif error is None:
            if exchange.succeeded:
                # the download alone: the time the server takes to build a page is not a matter
                # of its size, and would shrink pages on a fast link too
                query_page_sizer.sizer.record_success(
                    exchange.response_bytes, exchange.download_seconds
                )
        elif (
            is_overload(error)
            and getattr(self._local, "page_size", None) is not None
            and not getattr(self._local, "page_overload_recorded", False)
        ):
            # the key the page's items were measured under: its query string, unless the
            # caller named another
            query = getattr(self._local, "page_key", None) or (
                document.loc.source.body if document.loc else ""
            )
            query_page_sizer.record_failure(query, self._local.page_size)
            self._local.page_overload_recorded = True

    def _raw_execute(self, request: GraphQLRequest, **kwargs) -> dict[str, Any]:
        _limiter.try_acquire("GraphQLClient.execute")
        log_context = LogContext()
        log_context.set_client_name(self.client_name)
        with _execute_lock:
            self._gql_transport.adapter.last_exchange = None
            error: Optional[BaseException] = None
            try:
                res = self._gql_client.execute(
                    request,
                    get_execution_result=True,
                    extra_args={
                        "headers": {
                            **(self._gql_transport.headers or {}),
                            **log_context,
                        }
                    },
                    **kwargs,
                )
            except Exception as err:
                error = err
                raise
            finally:
                self._account(request, self._gql_transport.adapter.last_exchange, error)

            extensions = getattr(res, "extensions", None)
            if isinstance(extensions, dict):
                for item in extensions.get("deprecations") or []:
                    warnings.warn(
                        f"[Kili SDK] Deprecated GraphQL field used: "
                        f"{item.get('path')} – {item.get('reason')}"
                    )
                for message in extensions.get("warnings") or []:
                    warnings.warn(f"[Kili SDK] {message}")

            transport = self._gql_client.transport
            if transport:
                headers = transport.response_headers  # pyright: ignore[reportAttributeAccessIssue]
                # a fraction for some queries: "2.75"
                self.complexity_consumed += float(headers.get("x-complexity", 0)) if headers else 0

            if res.data is None:
                raise kili.exceptions.GraphQLError(
                    error="GraphQL response contains no data",
                )

            return res.data
