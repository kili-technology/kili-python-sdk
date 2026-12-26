import os
import warnings
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
import pytest_mock
from filelock import FileLock
from graphql import ExecutionResult

from kili.adapters.kili_api_gateway.kili_api_gateway import KiliAPIGateway
from kili.client import Kili
from kili.client_domain import Kili as KiliDomain
from kili.core.graphql.graphql_client import (
    DEFAULT_GRAPHQL_SCHEMA_CACHE_DIR,
    GraphQLClient,
)
from kili.exceptions import AuthenticationFailed
from kili.use_cases.api_key import ApiKeyUseCases


@patch.dict(os.environ, {"KILI_API_KEY": "", "KILI_SDK_SKIP_CHECKS": "True"})
def test_no_api_key(mocker: pytest_mock.MockerFixture):
    """Test fail because no api key is found."""
    mocker.patch("kili.adapters.http_client.requests")
    mocker.patch("kili.core.client_config.getpass.getpass", return_value="")
    with pytest.raises(AuthenticationFailed):
        _ = Kili()


@patch.dict(os.environ, {"KILI_API_KEY": "wrong_api_key"})
def test_wrong_api_key_is_obfuscated(mocker: pytest_mock.MockerFixture):
    mocker.patch("kili.client.is_api_key_valid", return_value=False)
    """Test obfuscation of api key."""
    with pytest.raises(
        AuthenticationFailed,
        match=r"failed with API key: \*{9}_key",  # 9 stars for "wrong_api"
    ):
        _ = Kili()


@patch.dict(os.environ, {"KILI_API_KEY": "no"})
def test_wrong_api_key_no_need_to_obfuscate(mocker: pytest_mock.MockerFixture):
    """Test no need to obfuscate api key."""
    mocker.patch("kili.client.is_api_key_valid", return_value=False)
    with pytest.raises(AuthenticationFailed, match="failed with API key: no"):
        _ = Kili()


@pytest.fixture()
def prepare_cache_dir():
    """Prepare cache dir."""

    def purge_cache_dir():
        with FileLock(DEFAULT_GRAPHQL_SCHEMA_CACHE_DIR / "cache_dir.lock", timeout=15):
            files_in_cache_dir = list(DEFAULT_GRAPHQL_SCHEMA_CACHE_DIR.glob("*"))
            files_to_delete = [f for f in files_in_cache_dir if "cache_dir.lock" not in f.name]

            for f in files_to_delete:
                f.unlink()

    purge_cache_dir()
    yield
    purge_cache_dir()


@patch.dict(os.environ, {"KILI_API_KEY": "fake_key"})
def test_write_to_disk_without_permissions_not_crash(
    prepare_cache_dir, mocker: pytest_mock.MockerFixture
):
    """Test that we can still use kili even if we don't have write permissions."""
    mocker.patch("io.open", side_effect=PermissionError("No write permissions"))
    mocker.patch("os.mkdir", side_effect=PermissionError("No write permissions"))
    mocker.patch.object(Path, "mkdir", side_effect=PermissionError("No write permissions"))
    mocker.patch("kili.client.is_api_key_valid", return_value=True)
    mocker.patch.object(ApiKeyUseCases, "check_expiry_of_key_is_close")

    # caching disabled, should work
    _ = Kili(graphql_client_params={"enable_schema_caching": False})

    # will crash trying to cache the schema
    with pytest.raises(PermissionError):
        _ = Kili()


@patch.dict(os.environ, {"KILI_API_KEY": "", "KILI_SDK_SKIP_CHECKS": "True"})
def test_given_env_without_api_key_when_initializing_kili_client_then_it_asks_for_api_key_getpass(
    mocker: pytest_mock.MockerFixture,
):
    mocker.patch("kili.core.client_config.sys.stdin.isatty", return_value=True)
    mocker_getpass = mocker.patch(
        "kili.core.client_config.getpass.getpass", return_value="fake_key_entered_by_user"
    )

    # When
    _ = Kili()

    # Then
    mocker_getpass.assert_called_once()


@patch.dict(os.environ, {"KILI_API_KEY": "", "KILI_SDK_SKIP_CHECKS": "True"})
def test_given_non_tti_env_without_api_key_when_initializing_kili_client_then_it_crash(
    mocker: pytest_mock.MockerFixture,
):
    mocker.patch("kili.core.client_config.sys.stdin.isatty", return_value=False)
    with pytest.raises(AuthenticationFailed):
        _ = Kili()


@patch.dict(os.environ, {"KILI_API_KEY": "fake_key"})
def test_given_an_api_key_close_to_expiration_when_I_check_expiry_of_key_is_close_then_it_outputs_a_warning(
    mocker: pytest_mock.MockerFixture,
):
    # Given
    mocker.patch("kili.client.is_api_key_valid", return_value=True)
    mocker.patch.object(GraphQLClient, "_initizalize_graphql_client")
    mocker.patch.object(
        KiliAPIGateway, "get_api_key_expiry_date", return_value=datetime.now() + timedelta(days=20)
    )

    # Then
    with pytest.warns(UserWarning, match="Your api key will be deprecated on"):
        # When
        _ = Kili()


@patch.dict(os.environ, {"KILI_API_KEY": "fake_key"})
def test_given_an_api_key_away_to_expiration_when_I_check_expiry_of_key_is_not_close_then_it_does_not_output_anything(
    mocker: pytest_mock.MockerFixture,
):
    # Given
    mocker.patch("kili.client.is_api_key_valid", return_value=True)
    mocker.patch.object(GraphQLClient, "_initizalize_graphql_client")
    mocker.patch.object(
        KiliAPIGateway, "get_api_key_expiry_date", return_value=datetime.now() + timedelta(days=40)
    )

    # Then
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # checks that no warning is raised
        # When
        _ = Kili()


@pytest.mark.parametrize(
    "api_endpoint",
    [
        "https://cloud.kili-technology.com/api/label/v2/graphql",
        "https://cloud.eastus.kili-technology.com/api/label/v2/graphql",
    ],
)
@pytest.mark.parametrize("client", [Kili, KiliDomain], ids=["legacy", "domain"])
@patch.dict(os.environ, {"KILI_API_KEY": "fake_key"})
def test_given_an_outdated_sdk_version_on_saas_when_initializing_kili_client_then_it_outputs_a_warning(
    mocker: pytest_mock.MockerFixture, api_endpoint, client
):
    # Given
    mocker.patch("kili.client.is_api_key_valid", return_value=True)
    mocker.patch("kili.client_domain.is_api_key_valid", return_value=True)
    mocker.patch.object(GraphQLClient, "_initizalize_graphql_client")
    mocker.patch.object(ApiKeyUseCases, "check_expiry_of_key_is_close")
    mocker.patch.object(KiliDomain, "_warn_if_api_key_expires_soon")
    mocker.patch("kili.adapters.pypi.__version__", "1.0.0")
    mocker.patch("kili.adapters.pypi.get_latest_sdk_version_from_pypi", return_value="2.0.0")

    # Then
    with pytest.warns(UserWarning, match="You are using Kili SDK version 1.0.0") as record:
        # When
        _ = client(api_endpoint=api_endpoint)

    upgrade = [w for w in record if "You are using Kili SDK" in str(w.message)]
    assert len(upgrade) == 1
    assert upgrade[0].filename == __file__  # the user's line, not kili's


@patch.dict(os.environ, {"KILI_API_KEY": "fake_key"})
def test_given_an_lts_endpoint_when_initializing_kili_client_then_it_does_not_check_the_sdk_version(
    mocker: pytest_mock.MockerFixture, _no_pypi_call
):
    # Given
    mocker.patch("kili.client.is_api_key_valid", return_value=True)
    mocker.patch.object(GraphQLClient, "_initizalize_graphql_client")
    mocker.patch.object(ApiKeyUseCases, "check_expiry_of_key_is_close")

    # When
    _ = Kili(api_endpoint="https://lts.cloud.kili-technology.com/api/label/v2/graphql")

    # Then
    _no_pypi_call.assert_not_called()


@patch.dict(os.environ, {"KILI_API_KEY": "fake_key", "KILI_SDK_SKIP_CHECKS": "True"})
def test_given_skipped_checks_when_initializing_kili_client_then_it_does_not_check_the_sdk_version(
    mocker: pytest_mock.MockerFixture, _no_pypi_call
):
    # Given
    mocker.patch("kili.client.is_api_key_valid", return_value=True)
    mocker.patch.object(GraphQLClient, "_initizalize_graphql_client")

    # When
    _ = Kili()

    # Then
    _no_pypi_call.assert_not_called()


@patch.dict(os.environ, {"KILI_API_KEY": "fake_key"})
def test_complexity_increases_with_calls(
    mocker: pytest_mock.MockerFixture,
):
    graphql_mock = mocker.MagicMock()
    graphql_mock.execute.return_value = ExecutionResult(
        data={"data": 1},
        extensions=None,
    )
    graphql_mock.transport.response_headers = {"x-complexity": "125"}

    # Given
    mocker.patch("kili.client.is_api_key_valid", return_value=True)
    mocker.patch.object(ApiKeyUseCases, "check_expiry_of_key_is_close")
    mocker.patch(
        "kili.core.graphql.graphql_client.GraphQLClient._initizalize_graphql_client",
        return_value=graphql_mock,
    )
    kili = Kili()

    assert kili.graphql_client.complexity_consumed == 0
    initialized_date = kili.graphql_client.created_at

    kili.count_projects()
    assert kili.graphql_client.complexity_consumed == 125
    assert kili.graphql_client.created_at == initialized_date


@patch.dict(os.environ, {"KILI_API_KEY": "fake_key"})
def test_complexity_compatibility_with_legacy(
    mocker: pytest_mock.MockerFixture,
):
    graphql_mock = mocker.MagicMock()
    graphql_mock.execute.return_value = ExecutionResult(
        data={"data": 1},
        extensions=None,
    )
    graphql_mock.transport.response_headers = {}

    # Given
    mocker.patch("kili.client.is_api_key_valid", return_value=True)
    mocker.patch.object(ApiKeyUseCases, "check_expiry_of_key_is_close")
    mocker.patch(
        "kili.core.graphql.graphql_client.GraphQLClient._initizalize_graphql_client",
        return_value=graphql_mock,
    )
    kili = Kili()

    assert kili.graphql_client.complexity_consumed == 0

    kili.count_projects()
    assert kili.graphql_client.complexity_consumed == 0
