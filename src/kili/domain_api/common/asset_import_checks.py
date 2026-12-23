"""What is checked on the assets to import before anything is sent: no request is made here."""

import os
from collections.abc import Callable, Iterable, Sequence
from pathlib import PurePosixPath
from typing import Literal
from urllib.parse import urlparse

from kili_formats.exceptions import UnidentifiedImageError
from kili_formats.media.image import get_image_dimensions_from_file

from kili.core import helpers
from kili.core.constants import MIME_EXTENSIONS_FOR_IV2, mime_extensions_that_need_post_processing
from kili.domain_api.common.asset_import_types import (
    AssetToImport,
    ImportValidationError,
    MimeTypeError,
)
from kili.domain_api.common.asset_mutations import PROCESSING_PARAMETERS
from kili.domain_api.graphql.generated.enums import InputType

ALLOWED_EXTENSIONS: dict[InputType, frozenset[str]] = {
    InputType.AUDIO: frozenset({".flac", ".mp3", ".mp4", ".wav"}),
    InputType.GEOSPATIAL: frozenset({".tif", ".tiff", ".jp2", ".ntf", ".nitf", ".r0"}),
    InputType.IMAGE: frozenset(
        {
            ".jpeg",
            ".jpg",
            ".png",
            ".bmp",
            ".gif",
            ".webp",
            ".ico",
            ".tif",
            ".tiff",
            ".jp2",
            ".ntf",
            ".nitf",
        }
    ),
    InputType.PDF: frozenset({".pdf"}),
    InputType.TEXT: frozenset({".txt", ".csv"}),
    InputType.VIDEO: frozenset({".mp4", ".mkv", ".3gp", ".avi", ".m4v", ".mov", ".webm", ".ts"}),
}

# a local image this heavy, or this wide or high, is cut in tiles by Kili
LARGE_IMAGE_BYTES = 30 * 1024**2
LARGE_IMAGE_SIDE = 10_000

TextSource = Literal["hosted", "files", "raw"]


def is_url(value: str) -> bool:
    """Whether a content is the URL of a hosted file, and not a local path or a text."""
    return bool(helpers.is_url(value))


def require(
    assets: Iterable[AssetToImport], given: Callable[[AssetToImport], object], what: str
) -> None:
    """Check that each asset has what it is made of.

    Raises:
        ImportValidationError: an asset has none.
    """
    for asset in assets:
        if not given(asset):
            raise ImportValidationError(
                f"Cannot import an asset with an empty {what} (asset number {asset.position},"
                f" external_id='{asset.shown_external_id}')"
            )


def are_hosted(contents: Sequence[str]) -> bool:
    """Whether the contents are URLs of hosted files, rather than local data.

    Raises:
        ImportValidationError: some are URLs, and some are not.
    """
    hosted = [is_url(content) for content in contents]
    if all(hosted):
        return True
    if any(hosted):
        raise ImportValidationError(
            "Cannot upload hosted data and local files at the same time. Please separate the"
            " assets into 2 calls."
        )
    return False


def text_source(contents: Sequence[str]) -> TextSource:
    """What the contents of text assets are: URLs, local files, or the texts themselves.

    Raises:
        ImportValidationError: some are URLs, and some are not.
    """
    if are_hosted(contents):
        return "hosted"
    if any(os.path.isfile(content) for content in contents):
        return "files"
    return "raw"


def _extension(path_or_url: str) -> str:
    path = urlparse(path_or_url).path if is_url(path_or_url) else path_or_url
    return PurePosixPath(path).suffix.lower()


def check_extensions(assets: Iterable[AssetToImport], input_type: InputType) -> None:
    """Check the extension of the files of the assets, URLs or local paths, when they have one.

    Raises:
        ImportValidationError: an extension is not one the type of project takes.
    """
    allowed = ALLOWED_EXTENSIONS.get(input_type)
    if allowed is None:
        return
    for asset in assets:
        for path in (asset.content, *(layer.path for layer in asset.layers)):
            extension = _extension(path)
            if extension and extension not in allowed:
                raise ImportValidationError(
                    f"File extension '{extension}' is not allowed for {input_type.value} projects"
                    f" (asset external_id='{asset.shown_external_id}')."
                    f" Allowed extensions: {', '.join(sorted(allowed))}"
                )


def check_file_exists(path: str) -> None:
    """Check that a local file exists.

    Raises:
        FileNotFoundError: it does not.
    """
    if not os.path.isfile(path):
        raise FileNotFoundError(f"file {path} does not exist")


def check_local_file(path: str, input_type: InputType) -> None:
    """Check that a local file exists, and that its type is one the type of project takes.

    Raises:
        FileNotFoundError: the file does not exist.
        MimeTypeError: its type is not known, or not one the type of project takes.
    """
    check_file_exists(path)
    mime_type = helpers.get_mime_type(path)
    if mime_type is None:
        raise MimeTypeError(f"The mime type of the asset {path} has not been found")
    accepted = MIME_EXTENSIONS_FOR_IV2.get(input_type.value, "")
    if mime_type not in [accepted_type.strip() for accepted_type in accepted.split(",")]:
        raise MimeTypeError(
            f"File mime type for {path} is {mime_type} and does not correspond to the type of"
            f" the project. File mime type should be one of {accepted}"
        )


def needs_processing(image_path: str) -> bool:
    """Whether Kili processes a local image before it creates its asset.

    It does for the formats browsers do not show (TIFF, JPEG 2000, NITF), and for the large
    images, which it cuts in tiles.

    Raises:
        ImportError: the package that reads the size of images is not installed.
    """
    if helpers.get_mime_type(image_path) in mime_extensions_that_need_post_processing:
        return True
    if os.path.getsize(image_path) >= LARGE_IMAGE_BYTES:
        return True
    try:
        width, height = get_image_dimensions_from_file(image_path)
    except ImportError as error:
        raise ImportError("Install with `pip install kili[image]` to use this feature.") from error
    except UnidentifiedImageError:
        return True
    return width >= LARGE_IMAGE_SIDE or height >= LARGE_IMAGE_SIDE


def is_transport_stream(content: str) -> bool:
    """Whether a video, a URL or a local path, is a transport stream (.ts)."""
    path = urlparse(content).path if is_url(content) else content
    return path.lower().endswith(".ts")


def plays_natively(asset: AssetToImport) -> bool:
    """Whether the video of an asset is played as a video, rather than cut into frames."""
    parameters = asset.json_metadata.get(PROCESSING_PARAMETERS) or {}
    return bool(parameters.get("shouldUseNativeVideo", True))


def check_transport_streams(assets: Iterable[AssetToImport]) -> None:
    """Check that no transport stream is asked to be cut into frames, or played at another rate.

    Raises:
        ImportValidationError: one is.
    """
    for asset in assets:
        parameters = asset.json_metadata.get(PROCESSING_PARAMETERS) or {}
        if (
            parameters.get("shouldUseNativeVideo") is False
            or parameters.get("shouldKeepNativeFrameRate") is False
        ):
            raise ImportValidationError(
                f"Asset '{asset.shown_external_id}' is a transport stream (.ts), which Kili plays"
                " as a native video at its native frame rate: remove `frames_played_per_second`,"
                " `should_use_native_video=False` and `should_keep_native_frame_rate=False` from"
                " its processing parameters, or convert it to MP4 to split it into frames."
            )


def refuse_honeypots(assets: Iterable[AssetToImport], reason: str) -> None:
    """Refuse the honeypots among assets whose import cannot create one.

    Raises:
        ImportValidationError: an asset is a honeypot.
    """
    for asset in assets:
        if asset.is_honeypot:
            raise ImportValidationError(
                f"Asset '{asset.shown_external_id}' cannot be created as a honeypot: {reason}"
            )
