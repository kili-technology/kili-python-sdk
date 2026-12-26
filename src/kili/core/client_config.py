"""What a Kili client is built with: the arguments, else the environment, else the config file."""

import getpass
import os
import sys
from dataclasses import dataclass
from typing import Optional, Union

from kili.core.config_loader import load_config_from_file
from kili.exceptions import AuthenticationFailed

DEFAULT_API_ENDPOINT = "https://cloud.kili-technology.com/api/label/v2/graphql"


@dataclass(frozen=True)
class ClientConfig:
    """The settings of a Kili client, resolved."""

    api_key: str
    api_endpoint: str
    verify: Union[bool, str]
    # None lets each method use its own default
    disable_tqdm: Optional[bool]
    disable_request_compression: bool


def _resolve_flag(
    value: Optional[bool],
    env_var: str,
    config_file: dict,
    config_key: str,
    default: Optional[bool] = None,
) -> Optional[bool]:
    """A boolean option: the argument, else the environment variable, else the config file."""
    if value is not None:
        return value
    env_value = os.getenv(env_var)
    if env_value is not None:
        return env_value.lower() in ("true", "1", "yes")
    return config_file.get(config_key, default)


def resolve_client_config(
    api_key: Optional[str] = None,
    api_endpoint: Optional[str] = None,
    verify: Optional[Union[bool, str]] = None,
    disable_tqdm: Optional[bool] = None,
    disable_request_compression: Optional[bool] = None,
) -> ClientConfig:
    """Resolve the settings of a client.

    Each one is the argument, else its `KILI_*` environment variable, else its entry in the
    `kili-sdk-config.json` file, else its default. Without an API key, it is asked for in a
    terminal.

    Raises:
        AuthenticationFailed: no API key was given or found.
    """
    config_file = load_config_from_file()

    api_key = api_key or os.getenv("KILI_API_KEY") or config_file.get("api_key")
    if not api_key and sys.stdin.isatty():
        api_key = getpass.getpass(
            "No `KILI_API_KEY` environment variable found.\nPlease enter your API key: "
        )

    if api_endpoint is None:
        api_endpoint = (
            os.getenv("KILI_API_ENDPOINT")
            or config_file.get("api_endpoint")
            or DEFAULT_API_ENDPOINT
        )

    if verify is None:
        verify_env = os.getenv("KILI_VERIFY")
        if verify_env is not None:
            verify = verify_env.lower() in ("true", "1", "yes")
        elif "verify_ssl" in config_file:
            verify = config_file["verify_ssl"]
        else:
            verify = True

    assert api_endpoint is not None
    assert verify is not None

    if not api_key:
        raise AuthenticationFailed(api_key, api_endpoint)

    return ClientConfig(
        api_key=api_key,
        api_endpoint=api_endpoint,
        verify=verify,
        disable_tqdm=_resolve_flag(disable_tqdm, "KILI_DISABLE_TQDM", config_file, "disable_tqdm"),
        disable_request_compression=bool(
            _resolve_flag(
                disable_request_compression,
                "KILI_DISABLE_REQUEST_COMPRESSION",
                config_file,
                "disable_request_compression",
                default=False,
            )
        ),
    )
