"""The GraphQL client against a local HTTP server, through the real transport, requests and urllib3."""

import base64
import gzip
import http.server
import json
import os
import socketserver
import threading
import time
from collections.abc import Callable, Iterator
from typing import Optional

import pytest
import pytest_mock

from kili.adapters.http_client import HttpClient
from kili.core.graphql.graphql_client import GraphQLClient, GraphQLClientName
from kili.core.utils.batching import (
    MAX_PAGE_BYTES,
    MIN_PAGE_SAMPLE_BYTES,
    AdaptiveBatchSizer,
    PageSizer,
)
from kili.exceptions import MutationOutcomeUnknownError

MUTATION = "mutation { appendManyAssets(data: {}) { id } }"
ENVOY_REFUSED = (
    b"upstream connect error or disconnect/reset before headers. reset reason: remote connection"
    b" failure, transport failure reason: delayed connect error: Connection refused"
)
ENVOY_RESET_AFTER_FORWARD = (
    b"upstream connect error or disconnect/reset before headers. reset reason: connection"
    b" termination"
)


class Backend:
    """Records the requests it receives; answers each with the next scripted reply."""

    def __init__(self) -> None:
        self.bodies: list[bytes] = []
        self.encodings: list[Optional[str]] = []
        self.replies: list[Callable[[http.server.BaseHTTPRequestHandler], None]] = []
        self.read_bytes_per_second: Optional[int] = None  # None: read the body at once

    def handle(self, handler: http.server.BaseHTTPRequestHandler) -> None:
        length = int(handler.headers["Content-Length"])
        self.bodies.append(self._read(handler, length))
        self.encodings.append(handler.headers.get("Content-Encoding"))
        reply = self.replies.pop(0) if self.replies else ok
        reply(handler)

    def _read(self, handler: http.server.BaseHTTPRequestHandler, length: int) -> bytes:
        if self.read_bytes_per_second is None:
            return handler.rfile.read(length)
        body = b""
        while len(body) < length:
            body += handler.rfile.read(min(65536, length - len(body)))
            time.sleep(65536 / self.read_bytes_per_second)
        return body


def ok(handler: http.server.BaseHTTPRequestHandler) -> None:
    body = json.dumps({"data": {"appendManyAssets": [{"id": "asset"}]}}).encode()
    handler.send_response(200)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def with_warning(handler: http.server.BaseHTTPRequestHandler) -> None:
    body = json.dumps(
        {
            "data": {"appendManyAssets": [{"id": "asset"}]},
            "extensions": {"warnings": ["Use your personal account."]},
        }
    ).encode()
    handler.send_response(200)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def with_complexity(value: str) -> Callable[[http.server.BaseHTTPRequestHandler], None]:
    def reply(handler: http.server.BaseHTTPRequestHandler) -> None:
        body = json.dumps({"data": {"appendManyAssets": [{"id": "asset"}]}}).encode()
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(body)))
        handler.send_header("x-complexity", value)
        handler.end_headers()
        handler.wfile.write(body)

    return reply


def slow(handler: http.server.BaseHTTPRequestHandler) -> None:
    time.sleep(1.5)  # longer than the client's read timeout: the mutation outcome is unknown
    ok(handler)


def envoy_503(body: bytes) -> Callable[[http.server.BaseHTTPRequestHandler], None]:
    def reply(handler: http.server.BaseHTTPRequestHandler) -> None:
        handler.send_response(503)
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        handler.wfile.write(body)

    return reply


@pytest.fixture()
def backend() -> Iterator[tuple[Backend, str]]:
    state = Backend()

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            state.handle(self)

        def log_message(self, format, *args):  # pylint: disable=redefined-builtin
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield state, f"http://127.0.0.1:{server.server_address[1]}/graphql"
    server.shutdown()


@pytest.fixture()
def client_for(mocker: pytest_mock.MockerFixture) -> Callable[..., GraphQLClient]:
    mocker.patch.dict("os.environ", {"KILI_SDK_SKIP_CHECKS": "true"})  # no schema introspection
    mocker.patch("kili.core.graphql.graphql_client._backoff", return_value=0)

    def build(endpoint: str, disable_request_compression: bool = False) -> GraphQLClient:
        return GraphQLClient(
            endpoint=endpoint,
            api_key="key",
            client_name=GraphQLClientName.SDK,
            http_client=HttpClient(kili_endpoint=endpoint, api_key="key", verify=True),
            enable_schema_caching=False,
            disable_request_compression=disable_request_compression,
        )

    return build


def test_the_warnings_of_a_response_are_shown(backend, client_for):
    state, endpoint = backend
    state.replies = [with_warning]

    with pytest.warns(UserWarning, match=r"^\[Kili SDK\] Use your personal account\.$"):
        client_for(endpoint).execute(MUTATION)


def test_the_complexity_of_the_responses_is_summed_fractions_included(backend, client_for):
    state, endpoint = backend
    state.replies = [with_complexity("125"), with_complexity("2.75")]
    client = client_for(endpoint)

    client.execute(MUTATION)
    client.execute(MUTATION)

    assert client.complexity_consumed == 127.75


def test_a_mutation_that_times_out_reaches_the_server_once(backend, client_for):
    state, endpoint = backend
    state.replies = [slow]

    with pytest.raises(MutationOutcomeUnknownError):
        client_for(endpoint).execute(MUTATION, timeout=0.5)

    time.sleep(1)  # time for a resent copy to arrive, if one had been sent
    assert len(state.bodies) == 1


def test_a_mutation_envoy_could_not_forward_is_resent(backend, client_for):
    state, endpoint = backend
    state.replies = [envoy_503(ENVOY_REFUSED)]

    result = client_for(endpoint).execute(MUTATION)

    assert result == {"appendManyAssets": [{"id": "asset"}]}
    assert len(state.bodies) == 2


def test_a_mutation_reset_after_envoy_forwarded_it_is_not_resent(backend, client_for):
    state, endpoint = backend
    state.replies = [envoy_503(ENVOY_RESET_AFTER_FORWARD)]

    with pytest.raises(MutationOutcomeUnknownError):
        client_for(endpoint).execute(MUTATION)

    assert len(state.bodies) == 1


def test_a_mutation_that_drops_after_going_through_a_proxy_is_not_resent(client_for, mocker):
    received = []

    class Proxy(socketserver.BaseRequestHandler):
        """Reads the whole request, then closes the connection without answering."""

        def handle(self):
            data = b""
            while b"\r\n\r\n" not in data:
                data += self.request.recv(65536)
            head, _, body = data.partition(b"\r\n\r\n")
            length = next(
                int(line.split(b":")[1])
                for line in head.split(b"\r\n")
                if line.lower().startswith(b"content-length")
            )
            while len(body) < length:
                body += self.request.recv(65536)
            received.append(body)
            self.request.close()

    proxy = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Proxy)
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    address = f"http://127.0.0.1:{proxy.server_address[1]}"
    # requests reads both cases, the lowercase first: neither may bypass the proxy
    mocker.patch.dict("os.environ", {"HTTP_PROXY": address, "http_proxy": address})
    for bypass in ("NO_PROXY", "no_proxy"):
        mocker.patch.dict("os.environ", {bypass: ""})
    try:
        with pytest.raises(MutationOutcomeUnknownError):
            client_for("http://kili.invalid/graphql").execute(MUTATION)
        time.sleep(1)  # time for a resent copy to arrive, if one had been sent
    finally:
        proxy.shutdown()

    assert len(received) == 1


def test_a_large_request_is_gzipped(backend, client_for):
    state, endpoint = backend
    metadata = "x" * 2_000_000

    client_for(endpoint).execute(
        "mutation($m: String) { appendManyAssets(data: {m: $m}) { id } }", {"m": metadata}
    )

    assert state.encodings == ["gzip"]
    assert json.loads(gzip.decompress(state.bodies[0]))["variables"] == {"m": metadata}


def test_a_slow_upload_is_given_the_time_to_arrive(backend, client_for):
    state, endpoint = backend
    state.read_bytes_per_second = 2_000_000  # 4 MB: about 2 s, well over the 0.5 s timeout
    metadata = base64.b64encode(os.urandom(3_000_000)).decode()  # does not compress

    client_for(endpoint, disable_request_compression=True).execute(
        "mutation($m: String) { appendManyAssets(data: {m: $m}) { id } }",
        {"m": metadata},
        timeout=0.5,
    )

    assert len(state.bodies) == 1
    assert json.loads(state.bodies[0])["variables"] == {"m": metadata}


def test_a_client_without_compression_sends_large_requests_as_is(backend, client_for):
    state, endpoint = backend
    metadata = "x" * 2_000_000

    client_for(endpoint, disable_request_compression=True).execute(
        "mutation($m: String) { appendManyAssets(data: {m: $m}) { id } }", {"m": metadata}
    )

    assert state.encodings == [None]
    assert json.loads(state.bodies[0])["variables"] == {"m": metadata}


LARGE = "x" * 200_000  # above the size at which a request tells something about throughput


def test_a_large_mutation_feeds_the_batch_budget(backend, client_for, mocker):
    _, endpoint = backend
    sizer = mocker.patch("kili.core.graphql.graphql_client.mutation_batch_sizer")

    client_for(endpoint).execute(
        "mutation($m: String) { appendManyAssets(data: {m: $m}) { id } }", {"m": LARGE}
    )

    sizer.record_success.assert_called_once()
    payload_bytes, seconds = sizer.record_success.call_args.args
    assert payload_bytes > len(LARGE)
    assert seconds > 0


def test_a_query_feeds_the_page_budget_not_the_batch_budget(backend, client_for, mocker):
    _, endpoint = backend
    batches = mocker.patch("kili.core.graphql.graphql_client.mutation_batch_sizer")
    pages = mocker.patch("kili.core.graphql.graphql_client.query_page_sizer")
    client = client_for(endpoint)

    client.execute("query($m: String) { assets(where: {m: $m}) { id } }", {"m": LARGE})

    batches.record_success.assert_not_called()
    batches.record_failure.assert_not_called()
    pages.sizer.record_success.assert_called_once()
    response_bytes, _ = pages.sizer.record_success.call_args.args
    assert response_bytes == client.last_response_bytes > 0


def test_a_large_mutation_that_times_out_shrinks_the_batch_budget(backend, client_for, mocker):
    state, endpoint = backend
    state.replies = [slow]
    sizer = mocker.patch("kili.core.graphql.graphql_client.mutation_batch_sizer")
    # keep the read timeout at 0.5 s: by default a 200 kB body is given 2 s to arrive
    mocker.patch("kili.core.graphql.transport.MIN_UPLOAD_BYTES_PER_SECOND", 10**9)

    with pytest.raises(MutationOutcomeUnknownError):
        client_for(endpoint).execute(
            "mutation($m: String) { appendManyAssets(data: {m: $m}) { id } }",
            {"m": LARGE},
            timeout=0.5,
        )

    sizer.record_failure.assert_called_once()
    assert sizer.record_failure.call_args.args[0] > len(LARGE)


def test_a_large_mutation_the_server_did_not_process_leaves_the_batch_budget(
    backend, client_for, mocker
):
    state, endpoint = backend
    state.replies = [envoy_503(ENVOY_REFUSED)]
    sizer = mocker.patch("kili.core.graphql.graphql_client.mutation_batch_sizer")

    client_for(endpoint).execute(
        "mutation($m: String) { appendManyAssets(data: {m: $m}) { id } }", {"m": LARGE}
    )

    assert len(state.bodies) == 2  # resent, since Envoy never forwarded it
    sizer.record_failure.assert_not_called()


def test_a_mutation_too_large_for_the_server_shrinks_the_batch_budget(backend, client_for, mocker):
    state, endpoint = backend
    state.replies = [envoy_503(b"")]  # reset after forwarding: may have been too heavy
    sizer = mocker.patch("kili.core.graphql.graphql_client.mutation_batch_sizer")

    with pytest.raises(MutationOutcomeUnknownError):
        client_for(endpoint).execute(
            "mutation($m: String) { appendManyAssets(data: {m: $m}) { id } }", {"m": LARGE}
        )

    sizer.record_failure.assert_called_once()


PAGE_QUERY = "query($first: Int, $skip: Int) { assets(first: $first, skip: $skip) { id } }"


def slow_to_start(handler: http.server.BaseHTTPRequestHandler) -> None:
    time.sleep(1)  # the server builds the page before the first byte
    body = json.dumps({"data": {"assets": [{"id": "x" * 200_000}]}}).encode()
    handler.send_response(200)
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def test_a_page_is_timed_on_its_download_not_on_the_server_work(backend, client_for, mocker):
    state, endpoint = backend
    state.replies = [slow_to_start]
    pages = mocker.patch("kili.core.graphql.graphql_client.query_page_sizer")

    client_for(endpoint).execute(PAGE_QUERY, {"first": 100, "skip": 0})

    response_bytes, seconds = pages.sizer.record_success.call_args.args
    assert response_bytes > 200_000
    assert seconds < 0.5  # the second the server took before answering is left out


def test_a_page_that_keeps_failing_shrinks_the_page_budget_once(backend, client_for, mocker):
    state, endpoint = backend
    state.replies = [envoy_503(b"")] * 3  # reset after forwarding: may have been too heavy
    pages = mocker.patch("kili.core.graphql.graphql_client.query_page_sizer")

    client_for(endpoint).execute(PAGE_QUERY, {"first": 100, "skip": 0})

    assert len(state.bodies) == 4  # retried, since it is a query
    pages.record_failure.assert_called_once_with(PAGE_QUERY, 100)


def test_a_query_that_is_not_a_page_leaves_the_page_budget(backend, client_for, mocker):
    state, endpoint = backend
    state.replies = [envoy_503(b"")]
    pages = mocker.patch("kili.core.graphql.graphql_client.query_page_sizer")

    client_for(endpoint).execute("query { countAssets }")

    pages.record_failure.assert_not_called()


def test_a_failed_page_shrinks_the_pages_of_its_query_as_the_paginator_measured_them(
    backend, client_for, mocker
):
    # the client and PaginatedGraphQLQuery must agree on the key of the query
    state, endpoint = backend
    state.replies = [envoy_503(b""), ok]
    pages = PageSizer(
        AdaptiveBatchSizer(
            MAX_PAGE_BYTES,
            MAX_PAGE_BYTES,
            min_sample_bytes=MIN_PAGE_SAMPLE_BYTES,
            max_shrink_factor=0,
        )
    )
    mocker.patch("kili.core.graphql.graphql_client.query_page_sizer", pages)
    pages.record_page(PAGE_QUERY, 20_000_000, 100)  # an earlier page: items of 200 kB

    client_for(endpoint).execute(PAGE_QUERY, {"first": 100, "skip": 100})

    assert pages.page_size(PAGE_QUERY, 100) == 50


def test_a_page_that_names_its_size_apart_shrinks_the_page_budget(backend, client_for, mocker):
    """A query built from selectors does not call its variable `first`."""
    state, endpoint = backend
    state.replies = [envoy_503(b"")]
    pages = mocker.patch("kili.core.graphql.graphql_client.query_page_sizer")
    query = "query assets($first_0: Int) { assets(first: $first_0) { id } }"

    client_for(endpoint).execute(query, {"first_0": 100}, page_size=100)

    pages.record_failure.assert_called_once_with(query, 100)


def test_a_page_measured_under_a_name_shrinks_the_page_budget_under_it(backend, client_for, mocker):
    state, endpoint = backend
    state.replies = [envoy_503(b""), ok, envoy_503(b"")]
    pages = mocker.patch("kili.core.graphql.graphql_client.query_page_sizer")
    client = client_for(endpoint)

    client.execute(PAGE_QUERY, {"first": 100, "skip": 0}, page_key="export_assets")
    # the name is the one of its request only
    client.execute(PAGE_QUERY, {"first": 50, "skip": 0})

    assert pages.record_failure.call_args_list == [
        mocker.call("export_assets", 100),
        mocker.call(PAGE_QUERY, 50),
    ]


def test_a_query_sent_after_a_page_is_not_taken_for_a_page(backend, client_for, mocker):
    state, endpoint = backend
    state.replies = [ok, envoy_503(b"")]
    pages = mocker.patch("kili.core.graphql.graphql_client.query_page_sizer")
    client = client_for(endpoint)

    client.execute(PAGE_QUERY, {"first": 100, "skip": 0})
    client.execute("query { countAssets }")

    pages.record_failure.assert_not_called()


def test_a_client_that_does_not_fetch_the_schema_sends_only_its_queries(backend, tmp_path):
    state, endpoint = backend
    cache_dir = tmp_path / "schema-cache"

    client = GraphQLClient(
        endpoint=endpoint,
        api_key="key",
        client_name=GraphQLClientName.SDK_DOMAIN,
        http_client=HttpClient(kili_endpoint=endpoint, api_key="key", verify=True),
        graphql_schema_cache_dir=cache_dir,
        fetch_schema=False,
    )

    assert state.bodies == []
    assert not cache_dir.exists()

    client.execute("query { countAssets }")

    (body,) = state.bodies
    assert "countAssets" in json.loads(body)["query"]


def test_the_nulls_of_the_variables_are_sent_only_when_they_are_sent_as_given(backend, client_for):
    state, endpoint = backend
    client = client_for(endpoint)

    def variables():
        return {"where": {"id": "a"}, "data": {"priority": 3, "externalId": None}, "first": None}

    client.execute("mutation { updateAsset }", variables())
    client.execute("mutation { updateAsset }", variables(), variables_as_given=True)

    cleaned, as_given = (json.loads(body)["variables"] for body in state.bodies)
    assert cleaned == {"where": {"id": "a"}, "data": {"priority": 3}}
    assert as_given == variables()
