"""The files an export downloads: the media of its assets, and the files its labels point to."""

import json
import uuid
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Optional, TypeVar

import requests
from kili_formats.layout import frame_name, image_filename

from kili.adapters.http_client import HttpClient
from kili.core.constants import QUERY_BATCH_SIZE
from kili.core.helpers import is_url
from kili.core.utils.pagination import batcher
from kili.domain_api.common.asset_files import (
    DOWNLOAD_CHUNK_BYTES,
    DOWNLOAD_TIMEOUT_SECONDS,
    DOWNLOADS_AT_ONCE,
    AssetFileDownloadError,
)
from kili.domain_api.common.downloads import download_attempts
from kili.exceptions import NotFound

T = TypeVar("T")


def _attempt(asset_id: str, file: str, fetch: Callable[[], T]) -> T:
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


def _get_json(http_client: HttpClient, url: str) -> Any:
    response = http_client.get(url, timeout=DOWNLOAD_TIMEOUT_SECONDS)
    response.raise_for_status()
    return response.json()


def _write(response: requests.Response, path: Path) -> None:
    """Write a streamed response to a file, which exists only once whole."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # a name of its own: two assets whose files are named alike may be downloaded at once
    partial = path.with_name(f"{path.name}.{uuid.uuid4().hex}.part")
    try:
        with partial.open("wb") as file:
            for chunk in response.iter_content(chunk_size=DOWNLOAD_CHUNK_BYTES):
                file.write(chunk)
    except BaseException:
        partial.unlink(missing_ok=True)
        raise
    partial.replace(path)


def read_json_content(http_client: HttpClient, asset: dict[str, Any]) -> Any:
    """The JSON content of an asset, downloaded when the asset holds its URL.

    Raises:
        AssetFileDownloadError: it could not be downloaded.
    """
    json_content = asset.get("jsonContent")
    if isinstance(json_content, str) and is_url(json_content):
        return _attempt(asset["id"], "JSON content", lambda: _get_json(http_client, json_content))
    return json_content


def video_frame_urls(http_client: HttpClient, asset: dict[str, Any]) -> list[str]:
    """The URLs of the frames of a video imported as frames, in their order."""
    frames = read_json_content(http_client, asset)
    return list(frames.values()) if isinstance(frames, dict) else []


def is_geotiff_with_geographic_coordinates(asset: dict[str, Any], http_client: HttpClient) -> bool:
    """Whether the asset is a GeoTIFF whose labels are in latitudes and longitudes."""
    if "jsonContent" not in asset:
        return False
    json_content = read_json_content(http_client, asset)
    return (
        isinstance(json_content, list)
        and len(json_content) > 0
        and isinstance(json_content[0], dict)
        and json_content[0].get("useClassicCoordinates") is False
        and "epsg" in json_content[0]
        and json_content[0]["epsg"] != "TiledImage"
    )


class ExportMediaDownloader:
    """Downloads the media of the assets of an export, and makes each asset point to its files.

    A downloaded `content` becomes the path of its file. The `jsonContent` of a video imported
    as frames becomes the paths of its frames, and its video is not downloaded; the one of a
    rich text becomes the path of its file; the one of an image becomes what it holds, its
    layers. The asset of a geospatial project made of layers is left as it is.
    """

    def __init__(
        self,
        http_client: HttpClient,
        input_type: str,
        folder: Path,
        images_by_asset_folder: Optional[Path] = None,
    ) -> None:
        """Prepare the downloads.

        Args:
            http_client: downloads the files.
            input_type: the type of the assets of the project.
            folder: where the files are written.
            images_by_asset_folder: when given, the image of an asset is written there, in a
                folder named after the id of the asset: two assets named alike never share a
                file.
        """
        self._http_client = http_client
        self._input_type = input_type
        self._folder = folder
        self._images_by_asset_folder = images_by_asset_folder

    def download(self, assets: Iterable[dict[str, Any]]) -> Iterator[dict[str, Any]]:
        """Download the media of the assets, a page at a time: links are used before they expire.

        Raises:
            AssetFileDownloadError: a file could not be downloaded.
        """
        with ThreadPoolExecutor(max_workers=DOWNLOADS_AT_ONCE) as pool:
            for batch in batcher(assets, QUERY_BATCH_SIZE):
                self._folder.mkdir(parents=True, exist_ok=True)
                yield from pool.map(self._download_asset, batch)

    def _download_asset(self, asset: dict[str, Any]) -> dict[str, Any]:
        asset_id: str = asset["id"]
        name = asset.get("externalId") or asset_id
        json_content = asset.get("jsonContent")
        if isinstance(json_content, str) and is_url(json_content):
            if self._input_type == "TEXT":
                asset["jsonContent"] = self._file(
                    asset_id, "JSON content", json_content, name, self._folder
                )
            elif self._input_type == "VIDEO":
                # the frames are the asset: its video, if it has one, is not downloaded
                asset["jsonContent"] = self._frames(asset, name)
                return asset
            elif self._input_type == "IMAGE":
                asset["jsonContent"] = read_json_content(self._http_client, asset)
            elif self._input_type == "GEOSPATIAL":
                return asset
        content = asset.get("content")
        if isinstance(content, str) and is_url(content):
            folder = self._folder
            if self._images_by_asset_folder is not None and self._input_type == "IMAGE":
                folder = self._images_by_asset_folder / asset_id
            asset["content"] = self._file(asset_id, "content", content, name, folder)
        return asset

    def _frames(self, asset: dict[str, Any], name: str) -> list[str]:
        urls = video_frame_urls(self._http_client, asset)
        names = [f"{frame_name(name, index, len(urls))}.jpg" for index in range(len(urls))]
        with ThreadPoolExecutor(max_workers=DOWNLOADS_AT_ONCE) as pool:
            return list(
                pool.map(
                    lambda url, frame: str(
                        _attempt(
                            asset["id"],
                            "frame",
                            # the name of a frame already ends with the extension of an image
                            lambda: self._fetch(url, image_filename(frame), self._folder),
                        )
                    ),
                    urls,
                    names,
                )
            )

    def _file(self, asset_id: str, file: str, url: str, name: str, folder: Path) -> str:
        """Download a file, unless the folder already holds it, and give its path.

        The file is named after `name`, with the extension of its type.
        """
        return str(
            _attempt(
                asset_id,
                file,
                lambda: self._fetch(url, image_filename(name, self._content_type(url)), folder),
            )
        )

    def _fetch(self, url: str, file_name: str, folder: Path) -> Path:
        path = (folder / file_name).resolve()
        if path.is_file():
            return path
        with self._http_client.get(url, stream=True, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response:
            response.raise_for_status()
            _write(response, path)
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


def download_annotation_file(
    http_client: HttpClient, url: str, asset_id: str, file_id: str, output_path: Path
) -> None:
    """Download the file a label answers a file job with, from its signed link.

    Raises:
        NotFound: the storage holds no such file for this asset.
        AssetFileDownloadError: the file could not be downloaded.
    """

    def fetch() -> None:
        with http_client.get(url, stream=True, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response:
            # a file is stored under its asset: the id of a file of another asset is a 404 too
            if response.status_code == requests.codes.not_found:
                raise NotFound(
                    f"file {file_id} on asset {asset_id}: use the fileId read from this asset's"
                    " label"
                )
            response.raise_for_status()
            _write(response, output_path)

    _attempt(asset_id, "annotation file", fetch)
