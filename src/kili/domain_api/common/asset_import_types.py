"""What the import of assets is given, and the errors it raises."""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Optional, TypedDict
from uuid import uuid4

from kili.domain_api.common.asset_mutations import (
    PROCESSING_PARAMETERS,
    AssetProcessingParameters,
    processing_parameters_metadata,
)
from kili.utils.bucket import generate_unique_id


class ImportValidationError(Exception):
    """The assets cannot be imported as they are given."""


class MimeTypeError(Exception):
    """The type of a local file is not known, or is not one the project takes."""


class UploadFromLocalDataForbiddenError(Exception):
    """The license of the organization does not let its users upload the data of their machine."""


class BatchImportError(Exception):
    """Kili could not create assets it was handed to process."""


class _LayerFile(TypedDict):
    path: str


class ImageLayerParam(_LayerFile, total=False):
    """A layer of an image.

    Attributes:
        path: path of the local file of the layer.
        name: name of the layer.
    """

    name: Optional[str]


class GeospatialLayerParam(ImageLayerParam, total=False):
    """A layer of a geospatial asset: a local file, or the URL of a tile server.

    Attributes:
        path: path of the local file of the layer, or URL of its tiles.
        name: name of the layer.
        bounds: for a layer given by its URL, its extent: `[[min_x, min_y], [max_x, max_y]]`.
        epsg: for a layer given by its URL, its projection. `EPSG3857` by default.
    """

    bounds: Optional[list[list[float]]]
    epsg: Optional[Literal["EPSG3857", "EPSG4326"]]


def _per_asset(
    name: str, values: Optional[Sequence[Any]], items_name: str, count: int
) -> Sequence[Any]:
    if values is None:
        return [None] * count
    if len(values) != count:
        raise ValueError(
            f"`{name}` has {len(values)} item(s) and `{items_name}` {count}: give one per asset,"
            " in the same order."
        )
    return values


def _video_metadata(
    json_metadata: Optional[Mapping[str, Any]],
    parameters: Optional[AssetProcessingParameters],
    from_files: bool,
) -> dict[str, Any]:
    metadata = dict(json_metadata or {})
    if parameters is None:
        metadata[PROCESSING_PARAMETERS] = dict(metadata.get(PROCESSING_PARAMETERS) or {})
        return metadata
    if not from_files and parameters.get("should_use_native_video"):
        raise ValueError(
            "A video given by its frames is played frame by frame: `should_use_native_video`"
            " cannot be true."
        )
    named: dict[str, Any] = processing_parameters_metadata(parameters)[PROCESSING_PARAMETERS]
    if named.setdefault("shouldUseNativeVideo", from_files):
        # Kili refuses to process a video played as a video at another frame rate than its own
        if not named.get("shouldKeepNativeFrameRate", "framesPlayedPerSecond" not in named):
            raise ValueError(
                "A video played as a video keeps its own frame rate: `frames_played_per_second`"
                " needs `should_use_native_video=False`, which has Kili cut the video into"
                " frames, and `should_keep_native_frame_rate` cannot be false."
            )
    elif "framesPlayedPerSecond" in named:
        named.setdefault("shouldKeepNativeFrameRate", False)
    metadata[PROCESSING_PARAMETERS] = named
    return metadata


def videos_metadata(
    items_name: str,
    count: int,
    metadata: Optional[Sequence[Mapping[str, Any]]],
    parameters: Optional[Sequence[AssetProcessingParameters]],
    *,
    from_files: bool,
) -> list[dict[str, Any]]:
    """The metadata of videos, holding their processing parameters as the API names them.

    The parameters given for a video replace the ones its metadata holds. Unless they say
    otherwise, a video file is played as a video, at its own frame rate, and a video played
    frame by frame, at the frame rate given, if any. The metadata given are left as they are.

    Args:
        items_name: name of the argument that gives the videos, for messages.
        count: number of videos.
        metadata: the metadata of each video.
        parameters: the processing parameters of each video.
        from_files: whether the videos are given as video files, rather than by their frames.

    Raises:
        ValueError: an array does not have one item per video, a video given by its frames is
            asked to be played as a video, or a video played as a video is given a frame rate.
    """
    return [
        _video_metadata(json_metadata, video_parameters, from_files)
        for json_metadata, video_parameters in zip(
            _per_asset("json_metadata_array", metadata, items_name, count),
            _per_asset("processing_parameters_array", parameters, items_name, count),
            strict=False,
        )
    ]


@dataclass(frozen=True)
class LocalLayer:
    """A file of this machine, used as a layer of an image."""

    path: str
    name: Optional[str] = None


@dataclass(frozen=True)
class AssetToImport:
    """An asset to create, as a `create_*` method is given it.

    Attributes:
        position: its position among the assets of the call.
        external_id: its external id: the one given, else a generated one.
        has_given_external_id: whether the caller chose the external id.
        json_metadata: its metadata.
        is_honeypot: whether it is a honeypot.
        content: a URL, the path of a local file or a text, depending on what is created.
        layers: the local files of its layers.
        frames: the URLs, or the local files, of the frames of a video.
        json_content: its rich text, or its layers served by tile servers.
        id: the id it is created with.
    """

    position: int
    external_id: str
    has_given_external_id: bool
    json_metadata: Mapping[str, Any]
    is_honeypot: bool = False
    content: str = ""
    layers: Sequence[LocalLayer] = ()
    frames: Sequence[str] = ()
    json_content: Any = None
    id: str = field(default_factory=generate_unique_id)

    @property
    def shown_external_id(self) -> str:
        """The external id to name the asset by in a message."""
        return self.external_id if self.has_given_external_id else "unknown"

    def metadata_string(self) -> str:
        """The metadata as it is sent.

        Raises:
            ValueError: the metadata holds what JSON cannot.
        """
        try:
            return json.dumps(self.json_metadata, allow_nan=False)
        except (ValueError, TypeError) as error:
            raise ValueError(
                f"Invalid json_metadata: cannot be serialized to valid JSON ({error})"
            ) from error


# one argument per array of the methods that create assets
# pylint: disable-next=too-many-arguments
def assets_to_import(
    items_name: str,
    count: int,
    *,
    external_ids: Optional[Sequence[str]],
    metadata: Optional[Sequence[Mapping[str, Any]]],
    honeypots: Optional[Sequence[bool]] = None,
    contents: Optional[Sequence[str]] = None,
    layers: Optional[Sequence[Sequence[LocalLayer]]] = None,
    frames: Optional[Sequence[Sequence[str]]] = None,
    json_contents: Optional[Sequence[Any]] = None,
) -> list[AssetToImport]:
    """The assets a `create_*` method is asked to create, from its arrays.

    Args:
        items_name: name of the argument that gives the assets, for messages.
        count: number of assets.
        external_ids: the external id of each asset. Without one, an asset gets a random one.
        metadata: the metadata of each asset.
        honeypots: whether each asset is a honeypot.
        contents: the URL, the local file or the text of each asset.
        layers: the local files of the layers of each asset.
        frames: the frames of each asset.
        json_contents: the rich text, or the layers served by tile servers, of each asset.

    Raises:
        ValueError: an array does not have one item per asset, or a metadata is not valid JSON.
    """
    per_asset = zip(
        _per_asset("external_id_array", external_ids, items_name, count),
        _per_asset("json_metadata_array", metadata, items_name, count),
        _per_asset("is_honeypot_array", honeypots, items_name, count),
        _per_asset(items_name, contents, items_name, count),
        _per_asset(items_name, layers, items_name, count),
        _per_asset(items_name, frames, items_name, count),
        _per_asset(items_name, json_contents, items_name, count),
        strict=False,
    )
    assets = [
        AssetToImport(
            position=position,
            external_id=external_id or uuid4().hex,
            has_given_external_id=bool(external_id),
            json_metadata=json_metadata or {},
            is_honeypot=bool(is_honeypot),
            content=content or "",
            layers=asset_layers or (),
            frames=asset_frames or (),
            json_content=json_content,
        )
        for position, (
            external_id,
            json_metadata,
            is_honeypot,
            content,
            asset_layers,
            asset_frames,
            json_content,
        ) in enumerate(per_asset)
    ]
    for asset in assets:
        asset.metadata_string()
    return assets
