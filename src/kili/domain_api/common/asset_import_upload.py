"""How the content of the assets to import reaches Kili: its uploads, and what a mutation carries."""

import json
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Union

from tenacity import Retrying
from tenacity.retry import retry_if_exception
from tenacity.stop import stop_after_attempt
from tenacity.wait import wait_random

from kili.adapters.http_client import HttpClient
from kili.core.helpers import get_mime_type
from kili.core.utils.pagination import batcher
from kili.domain_api.common.asset_import_types import AssetToImport
from kili.domain_api.common.downloads import is_transient
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.input_types import MultiLayerContent
from kili.exceptions import GraphQLError
from kili.utils.bucket import clean_signed_url

# more paths in one request are refused
SIGNED_URLS_PER_QUERY = 30
UPLOAD_ATTEMPTS = 3


@dataclass(frozen=True)
class BucketFile:
    """A file to upload to the bucket of a project.

    Attributes:
        path: where it goes, under the folder of the assets of the project.
        source: the path of a local file, read when it is uploaded, or the data itself.
        content_type: its mime type, when it is known.
    """

    path: str
    source: Union[str, bytes]
    content_type: Optional[str]


class BucketUploader:
    """Uploads the files of the assets of a project to its bucket."""

    def __init__(self, api: GraphQLApi, http_client: HttpClient, project_id: str) -> None:
        self._api = api
        self._http_client = http_client
        self._folder = f"projects/{project_id}/assets"

    def upload(self, files: Sequence[BucketFile]) -> list[str]:
        """Upload files, several at a time, and give the signed URL of each, in the same order.

        An upload that fails in a way that may not last is tried again, twice at most.

        Raises:
            GraphQLError: the API did not give one upload URL per file.
            requests.HTTPError: the storage refused a file.
        """
        urls: list[str] = []
        paths_in_bucket = [f"{self._folder}/{file.path}" for file in files]
        for paths in batcher(paths_in_bucket, SIGNED_URLS_PER_QUERY):
            answer = self._api.operations.asset_upload_urls(paths)
            signed = answer.create_upload_bucket_signed_urls
            if len(signed) != len(paths):
                raise GraphQLError(
                    f"The API gave {len(signed)} upload URL(s) for {len(paths)} file(s)."
                )
            urls.extend(signed)
        with ThreadPoolExecutor() as pool:
            return list(pool.map(self._put, urls, files))

    def _put(self, signed_url: str, file: BucketFile) -> str:
        """Upload one file, and give its signed URL: the name Kili knows the file by."""
        content_type = file.content_type
        if content_type == "text/plain":
            content_type = "text/plain; charset=utf-8"
        headers = {} if content_type is None else {"Content-type": content_type}
        upload_url = signed_url.split("&id=")[0]
        if "blob.core.windows.net" in upload_url:
            headers["x-ms-blob-type"] = "BlockBlob"
        data = file.source if isinstance(file.source, bytes) else Path(file.source).read_bytes()
        attempts = Retrying(
            retry=retry_if_exception(is_transient),
            stop=stop_after_attempt(UPLOAD_ATTEMPTS),
            wait=wait_random(min=1, max=2),
            reraise=True,
        )
        for attempt in attempts:
            with attempt:
                # no timeout: an upload lasts as long as its file is large
                response = self._http_client.put(upload_url, data=data, headers=dict(headers))
                response.raise_for_status()
        return signed_url


@dataclass(frozen=True)
class ImportRow:
    """What a mutation carries to create one asset.

    Attributes:
        position: position of the asset among the assets of the call.
        id: id of the asset.
        external_id: its external id.
        json_metadata: its metadata, as a JSON string.
        is_honeypot: whether it is a honeypot.
        content: the URL of its file, hosted or uploaded.
        json_content: its JSON content, or the URL it was uploaded to.
        layers: its uploaded layers, when it is made of layers.
    """

    position: int
    id: str
    external_id: str
    json_metadata: str
    is_honeypot: bool
    content: str = ""
    json_content: str = ""
    layers: Optional[Sequence[MultiLayerContent]] = None


def _row(
    asset: AssetToImport,
    *,
    content: str = "",
    json_content: str = "",
    layers: Optional[Sequence[MultiLayerContent]] = None,
) -> ImportRow:
    return ImportRow(
        position=asset.position,
        id=asset.id,
        external_id=asset.external_id,
        json_metadata=asset.metadata_string(),
        is_honeypot=asset.is_honeypot,
        content=content,
        json_content=json_content,
        layers=layers,
    )


def _json_string(value: Any) -> str:
    return "" if value is None else json.dumps(value)


class Transfer:
    """How the content of assets reaches Kili: what is uploaded, and what the mutation carries."""

    def draft(self, asset: AssetToImport) -> ImportRow:
        """What the mutation carries for an asset, as far as it is known before the uploads.

        The size of a batch is measured on it: what is uploaded does not weigh on the mutation.
        """
        return _row(asset)

    def rows(self, assets: Sequence[AssetToImport]) -> list[ImportRow]:
        """Upload what must be, and give what the mutation carries for each asset."""
        return [self.draft(asset) for asset in assets]


class HostedContent(Transfer):
    """Nothing is uploaded: the content is a URL Kili reads, the JSON content is sent as it is."""

    def draft(self, asset: AssetToImport) -> ImportRow:
        """What the mutation carries: the URL and the JSON content."""
        return _row(asset, content=asset.content, json_content=_json_string(asset.json_content))


class UploadedFiles(Transfer):
    """The content is a local file, uploaded."""

    def __init__(self, uploader: BucketUploader, file_name: str = "content") -> None:
        self._uploader = uploader
        self._file_name = file_name

    def rows(self, assets: Sequence[AssetToImport]) -> list[ImportRow]:
        """Upload the file of each asset."""
        urls = self._uploader.upload(
            [
                BucketFile(
                    f"{asset.id}/{self._file_name}", asset.content, get_mime_type(asset.content)
                )
                for asset in assets
            ]
        )
        return [_row(asset, content=url) for asset, url in zip(assets, urls, strict=False)]


class UploadedTexts(Transfer):
    """The content is a text, uploaded as a file."""

    def __init__(self, uploader: BucketUploader) -> None:
        self._uploader = uploader

    def rows(self, assets: Sequence[AssetToImport]) -> list[ImportRow]:
        """Upload the text of each asset."""
        urls = self._uploader.upload(
            [
                BucketFile(f"{asset.id}/content", asset.content.encode("utf-8"), "text/plain")
                for asset in assets
            ]
        )
        return [_row(asset, content=url) for asset, url in zip(assets, urls, strict=False)]


class UploadedLayers(Transfer):
    """The asset is made of local files, its layers, uploaded.

    Its JSON content is sent as it is.
    """

    def __init__(self, uploader: BucketUploader, extension: str = "") -> None:
        self._uploader = uploader
        self._extension = extension

    def draft(self, asset: AssetToImport) -> ImportRow:
        """What the mutation carries, but the layers: the JSON content."""
        return _row(asset, json_content=_json_string(asset.json_content))

    def rows(self, assets: Sequence[AssetToImport]) -> list[ImportRow]:
        """Upload the layers of each asset."""
        urls = iter(
            self._uploader.upload(
                [
                    BucketFile(
                        f"{asset.id}/content/{index}{self._extension}",
                        layer.path,
                        get_mime_type(layer.path),
                    )
                    for asset in assets
                    for index, layer in enumerate(asset.layers)
                ]
            )
        )
        return [
            _row(
                asset,
                json_content=_json_string(asset.json_content),
                layers=[
                    MultiLayerContent(url=next(urls), name=layer.name) for layer in asset.layers
                ],
            )
            for asset in assets
        ]


class UploadedJson(Transfer):
    """The asset is made of a JSON content, uploaded as a file."""

    def __init__(self, uploader: BucketUploader) -> None:
        self._uploader = uploader

    def documents(self, assets: Sequence[AssetToImport]) -> list[Any]:
        """The JSON content to upload for each asset."""
        return [asset.json_content for asset in assets]

    def rows(self, assets: Sequence[AssetToImport]) -> list[ImportRow]:
        """Upload the JSON content of each asset."""
        urls = self._uploader.upload(
            [
                BucketFile(f"{asset.id}/jsonContent", json.dumps(document).encode(), "text/plain")
                for asset, document in zip(assets, self.documents(assets), strict=False)
            ]
        )
        return [_row(asset, json_content=url) for asset, url in zip(assets, urls, strict=False)]


class HostedFrames(UploadedJson):
    """A video given by the URLs of its frames: the list of the frames is uploaded."""

    def frame_urls(self, asset: AssetToImport) -> Sequence[str]:
        """The URL of each frame of a video."""
        return asset.frames

    def documents(self, assets: Sequence[AssetToImport]) -> list[Any]:
        """The frames of each video, by their index."""
        return [dict(enumerate(self.frame_urls(asset))) for asset in assets]


class UploadedFrames(HostedFrames):
    """A video given by the local files of its frames: the frames are uploaded, then their list."""

    def __init__(self, uploader: BucketUploader, api_endpoint: str) -> None:
        super().__init__(uploader)
        self._api_endpoint = api_endpoint

    def frame_urls(self, asset: AssetToImport) -> Sequence[str]:
        """Upload the frames of a video, and give the URL Kili serves each at."""
        urls = self._uploader.upload(
            [
                BucketFile(f"{asset.id}/frame/{index}", frame, get_mime_type(frame))
                for index, frame in enumerate(asset.frames)
            ]
        )
        return [clean_signed_url(url, self._api_endpoint) for url in urls]
