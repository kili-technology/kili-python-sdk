"""The files of the assets: their OCR, which a query gives the URL of, and their media."""

import json
import re
import threading
import uuid
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, TypeVar, Union

import requests
from kili_formats.layout import frame_name, image_filename

from kili.adapters.http_client import HttpClient
from kili.core.constants import QUERY_BATCH_SIZE
from kili.core.helpers import is_url
from kili.core.utils.pagination import batcher
from kili.domain_api.common.downloads import download_attempts
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.base_operation import GraphQLField
from kili.domain_api.graphql.generated.custom_fields import AssetFields
from kili.domain_api.graphql.generated.custom_queries import Query
from kili.domain_api.graphql.generated.enums import InputType
from kili.domain_api.graphql.generated.input_types import AssetWhere, ProjectWhere
from kili.domain_api.graphql.selection import find_subfield, response_key, subfields
from kili.exceptions import NotFound

OCR_METADATA = "ocrMetadata"

DOWNLOADS_AT_ONCE = 10
DOWNLOAD_TIMEOUT_SECONDS = 30
DOWNLOAD_CHUNK_BYTES = 1024 * 1024
# the assets whose OCR is downloaded together
ASSETS_PER_DOWNLOAD_ROUND = 50


T = TypeVar("T")


class DownloadNotAllowedError(Exception):
    """Raised when asked to download the assets of a project connected to a cloud storage."""


class AssetFileDownloadError(requests.RequestException):
    """Raised when a file of an asset could not be downloaded from its storage.

    The download is tried again when the error may not last (a timeout, a dropped connection, a
    429 or a 5xx). Nothing is changed in Kili: running the call again downloads the file with a
    new link.

    It is a requests RequestException. Its message never holds the query of the download link,
    which signs it.

    Attributes:
        asset_id: the id of the asset.
        file: what the file is: `"OCR metadata"`, `"content"`, `"JSON content"`, `"frame"` or
            `"annotation file"`.
        cause: the error the last attempt failed with, as requests raised it: its message may
            hold the signed link.
        attempts: how many times the download was tried.
    """

    def __init__(self, asset_id: str, file: str, cause: BaseException, attempts: int) -> None:
        """Build the error of a file that could not be downloaded."""
        self.asset_id = asset_id
        self.file = file
        self.cause = cause
        self.attempts = attempts
        tries = "once" if attempts == 1 else f"{attempts} times"
        # requests names the URL it failed on, query included: the signature of the link
        reason = re.sub(r"\?[^\s'\")]*", "", str(cause))
        super().__init__(
            f"Could not download the {file} of asset {asset_id} (tried {tries}, last error"
            f" {type(cause).__name__}: {reason}). Run the call again: it downloads the file with"
            " a new link. If it keeps failing, check that this machine can reach your Kili"
            " storage, or contact Kili support."
        )

    def __reduce__(self) -> tuple[Any, ...]:
        """Rebuild from the attributes: args holds only the message, which __init__ cannot take."""
        return (
            type(self),
            (self.asset_id, self.file, self.cause, self.attempts),
            {"args": self.args},
        )


def _download(asset_id: str, file: str, fetch: Callable[[], T]) -> T:
    """Run a download, trying again on an error that may not last.

    Raises:
        AssetFileDownloadError: the download failed on an error that lasts, or too many times.
    """
    retrying = download_attempts()
    try:
        return retrying(fetch)
    except (requests.RequestException, json.JSONDecodeError) as error:
        attempts = retrying.statistics.get("attempt_number", 1)
        # not chained: the message of requests holds the signed URL, query included
        raise AssetFileDownloadError(asset_id, file, error, attempts) from None


def _get_json(url: str, http_client: HttpClient) -> Any:
    response = http_client.get(url, timeout=DOWNLOAD_TIMEOUT_SECONDS)
    response.raise_for_status()
    return response.json()


def _ocr_paths(field: GraphQLField, path: tuple[str, ...] = ()) -> list[tuple[str, ...]]:
    """The paths, from an object of the response, of the assets whose OCR is selected."""
    paths = []
    if isinstance(field, AssetFields) and find_subfield(field, OCR_METADATA) is not None:
        paths.append(path)
    for subfield in subfields(field):
        if subfields(subfield):
            paths.extend(_ocr_paths(subfield, (*path, response_key(subfield))))
    return paths


def _objects_at(value: Any, path: tuple[str, ...]) -> Iterator[dict[str, Any]]:
    """The objects an object of the response holds at a path, through the lists on the way."""
    if value is None:
        return
    if isinstance(value, list):
        for item in value:
            yield from _objects_at(item, path)
    elif not path:
        yield value
    else:
        yield from _objects_at(value.get(path[0]), path[1:])


class AssetOcrReader:
    """Gives the assets of a query the OCR metadata its caller selected.

    The API gives the OCR of an asset as the URL of the file that holds it, which is downloaded.

        reader = AssetOcrReader(http_client, root)
        for row in reader.read(api.paginate(root, ...)): ...

    The rows are returned as they are when the query selects the OCR of no asset.
    """

    def __init__(self, http_client: HttpClient, root: GraphQLField) -> None:
        """Prepare the reading of the answers of a query.

        Args:
            http_client: downloads the files.
            root: the root field of the query, with the caller's selection. The assets may be
                the objects of the query, or objects they hold.
        """
        self._http_client = http_client
        self._paths = _ocr_paths(root)

    @property
    def active(self) -> bool:
        """Whether the query selects the OCR of assets."""
        return bool(self._paths)

    def read(self, rows: Iterable[dict[str, Any]]) -> Iterator[dict[str, Any]]:
        """Give the objects of the response, their assets holding their OCR.

        Raises:
            AssetFileDownloadError: the OCR of an asset could not be downloaded.
        """
        if not self.active:
            yield from rows
            return
        for batch in batcher(rows, ASSETS_PER_DOWNLOAD_ROUND):
            assets = [
                asset for row in batch for path in self._paths for asset in _objects_at(row, path)
            ]
            stored = [asset for asset in assets if is_url(asset.get(OCR_METADATA))]
            for asset in assets:
                ocr = asset.get(OCR_METADATA)
                if isinstance(ocr, str) and not is_url(ocr):
                    # an OCR that is not stored apart: the API gives it
                    try:
                        asset[OCR_METADATA] = json.loads(ocr or "{}")
                    except json.JSONDecodeError:
                        asset[OCR_METADATA] = {}
            with ThreadPoolExecutor(max_workers=DOWNLOADS_AT_ONCE) as pool:
                downloads = pool.map(self._download, stored)
                for asset, ocr in zip(stored, downloads, strict=False):
                    asset[OCR_METADATA] = ocr
            yield from batch

    def _download(self, asset: dict[str, Any]) -> Any:
        url = asset[OCR_METADATA]
        return _download(
            asset.get("id") or "<id not selected>",
            "OCR metadata",
            lambda: _get_json(url, self._http_client),
        )


@dataclass(frozen=True)
class AssetMedia:
    """The files of an asset, downloaded.

    Attributes:
        asset_id: the id of the asset.
        external_id: the external id of the asset.
        content_path: the file of the asset: its image, its video, its document, its text...
            `None` when the asset has no such file: a rich text, a video imported as frames.
        json_content_path: the file of the rich text of an asset of a `TEXT` project. `None`
            for any other asset.
        frame_paths: the images of a video imported as frames, in the order of the frames.
            Empty for any other asset.
    """

    asset_id: str
    external_id: Optional[str]
    content_path: Optional[Path]
    json_content_path: Optional[Path]
    frame_paths: tuple[Path, ...]


class _MediaDownloader:
    """Downloads the files of the assets of a project into a folder."""

    def __init__(self, http_client: HttpClient, folder: Path, input_type: InputType) -> None:
        self._http_client = http_client
        self._folder = folder
        self._input_type = input_type
        self._placing = threading.Lock()

    def download(self, asset: dict[str, Any]) -> AssetMedia:
        """Download the files of an asset, as the API returned it."""
        asset_id: str = asset["id"]
        external_id: Optional[str] = asset.get("externalId")
        name = external_id or asset_id
        content, json_content = asset.get("content"), asset.get("jsonContent")
        json_content_path = None
        if isinstance(json_content, str) and is_url(json_content):
            if self._input_type == InputType.VIDEO:
                # the frames are the asset: its video, if it has one, is not downloaded
                frames = self._frames(asset_id, name, json_content)
                return AssetMedia(asset_id, external_id, None, None, frames)
            json_content_path = self._file(asset_id, "JSON content", json_content, name)
        content_path = None
        if isinstance(content, str) and is_url(content):
            content_path = self._file(asset_id, "content", content, name)
        return AssetMedia(asset_id, external_id, content_path, json_content_path, ())

    def _frames(self, asset_id: str, name: str, json_content_url: str) -> tuple[Path, ...]:
        """Download the frames of a video, which its JSON content gives the URLs of."""
        frame_urls: dict[str, str] = _download(
            asset_id, "JSON content", lambda: _get_json(json_content_url, self._http_client)
        )
        urls = list(frame_urls.values())
        names = [f"{frame_name(name, index, len(urls))}.jpg" for index in range(len(urls))]
        with ThreadPoolExecutor(max_workers=DOWNLOADS_AT_ONCE) as pool:
            return tuple(
                pool.map(lambda url, frame: self._frame(asset_id, url, frame), urls, names)
            )

    def _frame(self, asset_id: str, url: str, file_name: str) -> Path:
        """Download a frame, whose name already ends with the extension of an image."""
        return _download(asset_id, "frame", lambda: self._fetch(url, image_filename(file_name)))

    def _file(self, asset_id: str, file: str, url: str, name: str) -> Path:
        """Download a file, unless the folder already holds it, and give its path.

        The file is named after `name`, with the extension of its type.
        """
        return _download(
            asset_id,
            file,
            lambda: self._fetch(url, image_filename(name, self._content_type(url))),
        )

    def _fetch(self, url: str, file_name: str) -> Path:
        path = (self._folder / file_name).resolve()
        if path.is_file():
            return path
        path.parent.mkdir(parents=True, exist_ok=True)
        # written under a name of its own first: a download cut short leaves no file that looks
        # whole, and two assets whose files get one name do not write in each other's
        partial = path.with_name(f"{path.name}.{uuid.uuid4().hex}.part")
        try:
            with self._http_client.get(
                url, stream=True, timeout=DOWNLOAD_TIMEOUT_SECONDS
            ) as response:
                response.raise_for_status()
                with partial.open("wb") as file:
                    for chunk in response.iter_content(chunk_size=DOWNLOAD_CHUNK_BYTES):
                        file.write(chunk)
        except BaseException:
            partial.unlink(missing_ok=True)
            raise
        # one download at a time puts its file in place: Windows refuses two that replace one file
        with self._placing:
            if path.is_file():
                # another asset whose file gets this name was first: its file is the one kept
                partial.unlink()
            else:
                partial.replace(path)
        return path

    def _content_type(self, url: str) -> Optional[str]:
        """The content type of a file, which gives its extension."""
        with self._http_client.head(url, timeout=DOWNLOAD_TIMEOUT_SECONDS) as head:
            if head.status_code == 200:
                return head.headers.get("content-type")
        # a storage that refuses HEAD on a link signed for GET
        with self._http_client.get(url, stream=True, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response:
            response.raise_for_status()
            return response.headers.get("content-type")


def download_assets_media(
    api: GraphQLApi,
    http_client: HttpClient,
    project_id: str,
    where: AssetWhere,
    *,
    local_media_dir: Optional[Union[str, Path]],
    first: Optional[int],
    skip: int,
    disable_tqdm: Optional[bool],
) -> list[AssetMedia]:
    """Download the files of the assets of a project matching a filter, and say where each is.

    A file the folder already holds is not downloaded again. The folder is `local_media_dir`,
    or `~/.cache/kili/projects/<project id>/assets`.

    Raises:
        NotFound: the project does not exist, or the user cannot see it.
        DownloadNotAllowedError: the project is connected to a cloud storage.
        AssetFileDownloadError: a file could not be downloaded.
    """
    projects = api.operations.project_media_source(ProjectWhere(id=project_id)).projects
    if not projects:
        raise NotFound(
            f"project ID: {project_id}. The project does not exist or you do not have access to it."
        )
    project = projects[0]
    if project.data_connections:
        raise DownloadNotAllowedError(
            "The download of assets from a project connected to a cloud storage is not allowed."
            " Asset download is disabled."
        )
    folder = (
        Path(local_media_dir)
        if local_media_dir is not None
        else Path.home() / ".cache" / "kili" / "projects" / project_id / "assets"
    )
    selection = [AssetFields.id, AssetFields.external_id, AssetFields.content]
    if project.input_type in (InputType.TEXT, InputType.VIDEO):
        # where the rich text of a text, and the frames of a video, are
        selection.append(AssetFields.json_content)
    rows = api.paginate(
        Query.assets(where=where, first=0, skip=0).fields(*selection),
        "assets",
        first=first,
        skip=skip,
        count=lambda: api.operations.count_assets(where).count_assets,
        disable_tqdm=disable_tqdm,
        description="Downloading assets",
    )
    downloader = _MediaDownloader(http_client, folder, project.input_type)
    media: list[AssetMedia] = []
    with ThreadPoolExecutor(max_workers=DOWNLOADS_AT_ONCE) as pool:
        # page after page: the links of a page are used before they expire
        for batch in batcher(rows, QUERY_BATCH_SIZE):
            folder.mkdir(parents=True, exist_ok=True)
            media.extend(pool.map(downloader.download, batch))
    return media
