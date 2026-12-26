"""What every namespace of the domain API has."""

import gc
import warnings

import pytest

from kili.client_domain import Kili
from kili.domain_api.base import DomainNamespace
from kili.domain_api.common.arguments import one_or_several
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.namespace_utils import get_available_methods
from kili.utils.logcontext import LogContext


class _Things(DomainNamespace):
    def list(self):
        return "things"

    def _helper(self):
        return "private"


class _MoreThings(_Things):
    def count(self):
        return 2


def test_a_namespace_reaches_the_api_of_its_client(kili):
    namespace = _Things(kili, "things")

    assert namespace._client is kili  # pylint: disable=protected-access
    assert isinstance(namespace._api, GraphQLApi)  # pylint: disable=protected-access
    assert repr(namespace) == "_Things(client=Kili, domain='things')"


def test_a_namespace_keeps_its_client(monkeypatch):
    """`Kili(...).assets.count(...)`: the client is held by its namespace alone."""
    monkeypatch.setenv("KILI_SDK_SKIP_CHECKS", "true")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        namespace = Kili(
            api_key="fake-key", api_endpoint="http://kili.test/api/label/v2/graphql"
        ).assets

    gc.collect()

    assert isinstance(namespace._api, GraphQLApi)  # pylint: disable=protected-access
    assert repr(namespace) == "AssetsNamespace(client=Kili, domain='assets')"


def test_the_progress_bar_setting_of_a_call_wins_over_the_client_s(kili):
    namespace = _Things(kili, "things")  # the fixture's client hides the bars

    # pylint: disable=protected-access
    assert namespace._disable_tqdm(None) is True
    assert namespace._disable_tqdm(False) is False


def test_a_public_method_names_its_call_in_the_request_headers(kili):
    namespace = _MoreThings(kili, "things")

    assert namespace.count() == 2
    context = LogContext()
    assert context["kili-client-method-name"] == "things.count"
    first_call = context["kili-client-call-uuid"]

    assert namespace.list() == "things"
    assert context["kili-client-method-name"] == "things.list"
    assert context["kili-client-call-uuid"] != first_call
    assert context["kili-client-call-time"].endswith("Z")


def test_a_private_method_leaves_the_headers_alone(kili):
    namespace = _Things(kili, "things")
    namespace.list()

    namespace._helper()  # pylint: disable=protected-access

    assert LogContext()["kili-client-method-name"] == "things.list"


def test_the_methods_of_a_namespace_include_those_of_the_classes_it_is_made_of(kili):
    assert get_available_methods(_MoreThings(kili, "things")) == ["count", "list"]


def test_calling_a_namespace_says_which_methods_it_has(kili):
    with pytest.warns(DeprecationWarning), pytest.raises(TypeError) as raised:
        _MoreThings(kili, "things")()

    assert "'things' is a namespace, not a callable method" in str(raised.value)
    assert "kili.things.count(), kili.things.list()" in str(raised.value)


def test_one_or_several_gives_the_items_of_the_argument_given():
    assert one_or_several("a", None, "id", "ids") == ["a"]
    assert one_or_several(None, ["a", "b"], "id", "ids") == ["a", "b"]
    assert one_or_several(None, None, "id", "ids") is None
    # an empty value is a value: only None says "not given"
    assert one_or_several(0, None, "priority", "priorities") == [0]


def test_one_or_several_refuses_both_arguments():
    with pytest.raises(ValueError, match="Give `id` or `ids`: not both."):
        one_or_several("a", ["b"], "id", "ids")
