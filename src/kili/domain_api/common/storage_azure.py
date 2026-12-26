"""The files of an Azure container, listed from here when Kili cannot list them itself."""

import re
from collections.abc import Sequence
from typing import TYPE_CHECKING, NamedTuple, Optional
from urllib.parse import urlparse

from kili.domain_api.graphql.generated.enums import InputType

if TYPE_CHECKING:
    from azure.storage.blob import ContainerClient

AZURE_BLOB_HOST = ".blob.core.windows.net"

MISSING_CONTENT_TYPE = "Objects with missing content-type were ignored"
UNSUPPORTED_CONTENT_TYPE = (
    "Objects with unsupported content-type for this type of project were ignored"
)


class AzureBlobs(NamedTuple):
    """The files of a container that a connection keeps."""

    paths: list[str]
    # the content type of each path
    content_types: list[str]
    # why some files of the container were left aside
    warnings: list[str]


def accepted_content_types(input_type: InputType) -> tuple[str, ...]:
    """What the content type of a file starts with, for a project of that input type to take it.

    Raises:
        ValueError: no file of a storage makes an asset of a project of that input type.
    """
    if input_type == InputType.IMAGE:
        return ("image",)
    if input_type == InputType.VIDEO:
        return ("video",)
    if input_type == InputType.PDF:
        return ("application/pdf",)
    if input_type == InputType.TEXT:
        return ("application/json", "text/plain", "text/html", "text/csv", "text/xml")
    raise ValueError(f"Unknown project input type: {input_type.value}")


def pattern_regex(pattern: str) -> str:
    """The regular expression of an `include` or `exclude` pattern of a connection.

    A pattern holding `*` describes the whole path, each `*` standing for one character or
    more; any other pattern is the start of the path.
    """
    escaped = re.escape(pattern)
    if "*" in pattern:
        return "^" + escaped.replace(r"\*", ".+") + "$"
    return "^" + escaped


def split_connection_url(connection_url: str) -> tuple[str, str]:
    """The storage account and the container that the URL of an Azure container names.

    Raises:
        ValueError: the URL is not the one of an Azure container.
    """
    url = urlparse(connection_url)
    host = url.hostname or ""
    container_name = url.path.lstrip("/")
    if AZURE_BLOB_HOST not in host or not container_name:
        raise ValueError(
            f"{connection_url!r} is not the URL of an Azure container:"
            f" https://<storage account>{AZURE_BLOB_HOST}/<container> is expected."
        )
    return host.split(AZURE_BLOB_HOST)[0], container_name


def _container_client(connection_url: str, sas_token: str) -> "ContainerClient":
    try:
        # pylint: disable-next=import-outside-toplevel
        from azure.storage.blob import BlobServiceClient
    except ImportError as err:
        raise ImportError(
            "The azure-storage-blob package is required to use Azure buckets. "
            " Run `pip install kili[azure]` to install it."
        ) from err
    storage_account, container_name = split_connection_url(connection_url)
    account_url = f"https://{storage_account}{AZURE_BLOB_HOST}?{sas_token}"
    service = BlobServiceClient(account_url=account_url)
    return service.get_container_client(container_name)


# the connection, then one argument per rule that selects the blobs
# pylint: disable-next=too-many-arguments
def list_azure_blobs(
    connection_url: str,
    sas_token: str,
    input_type: InputType,
    *,
    selected_folders: Optional[Sequence[str]] = None,
    prefix: Optional[str] = None,
    include: Optional[Sequence[str]] = None,
    exclude: Optional[Sequence[str]] = None,
) -> AzureBlobs:
    """List the files of an Azure container that a connection keeps for its project.

    Args:
        connection_url: URL of the container.
        sas_token: SAS token that gives access to the container.
        input_type: input type of the project, which says the content types it takes.
        selected_folders: the folders of the connection. Not looked at when `prefix` is given.
        prefix: what the path of a file starts with.
        include: patterns of the paths to keep. See `pattern_regex`.
        exclude: patterns of the paths to leave aside.

    Raises:
        ImportError: the `azure-storage-blob` package is not installed.
        ValueError: the URL is not the one of an Azure container, or the project's input type
            takes no file of a storage.
    """
    accepted = accepted_content_types(input_type)
    included = [pattern_regex(pattern) for pattern in include or ()]
    excluded = [pattern_regex(pattern) for pattern in exclude or ()]
    blobs = AzureBlobs(paths=[], content_types=[], warnings=[])
    container = _container_client(connection_url, sas_token)
    for blob in container.list_blobs(name_starts_with=prefix):
        name = blob.name
        if not isinstance(name, str):
            continue
        if (
            prefix is None
            and selected_folders is not None
            and not any(name.startswith(folder) for folder in selected_folders)
        ):
            continue
        if included and not any(re.match(pattern, name) for pattern in included):
            continue
        if any(re.match(pattern, name) for pattern in excluded):
            continue
        content_type = blob.content_settings.content_type if blob.content_settings else None
        if isinstance(content_type, str) and content_type.startswith(accepted):
            blobs.paths.append(name)
            blobs.content_types.append(content_type)
            continue
        warning = (
            UNSUPPORTED_CONTENT_TYPE if isinstance(content_type, str) else MISSING_CONTENT_TYPE
        )
        if warning not in blobs.warnings:
            blobs.warnings.append(warning)
    return blobs
