"""The import of assets: how each kind of asset the `create_*` methods take is created."""

import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Optional

from kili.adapters.http_client import HttpClient
from kili.domain_api.common.asset_import_checks import (
    are_hosted,
    check_extensions,
    check_file_exists,
    check_local_file,
    check_transport_streams,
    is_transport_stream,
    is_url,
    needs_processing,
    plays_natively,
    refuse_honeypots,
    require,
    text_source,
)
from kili.domain_api.common.asset_import_session import ImportSession
from kili.domain_api.common.asset_import_types import (
    AssetToImport,
    GeospatialLayerParam,
    ImportValidationError,
    LocalLayer,
)
from kili.domain_api.common.asset_import_upload import (
    BucketUploader,
    HostedContent,
    HostedFrames,
    Transfer,
    UploadedFiles,
    UploadedFrames,
    UploadedJson,
    UploadedLayers,
    UploadedTexts,
)
from kili.domain_api.common.caller_warning import warn_caller
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.enums import InputType, UploadType
from kili.domain_api.graphql.generated.fragments import Asset
from kili.domain_api.graphql.generated.input_types import ProjectWhere
from kili.exceptions import NotFound
from kili.utils.tqdm import tqdm

# A video given by local frames uploads each of them before its mutation: one video a batch
# keeps what a failed batch has to send again, and what is held in memory, to one video.
LOCAL_FRAMES_BATCH_SIZE = 1


def _processed_as(input_type: InputType) -> UploadType:
    """What an image Kili processes before it creates its asset is, in a type of project."""
    if input_type == InputType.GEOSPATIAL:
        return UploadType.GEO_SATELLITE
    return UploadType.TILED_IMAGE


def _check_layer_files(assets: Sequence[AssetToImport]) -> None:
    for asset in assets:
        for layer in asset.layers:
            check_file_exists(layer.path)


def _import_files(session: ImportSession, assets: Sequence[AssetToImport]) -> None:
    """Assets made of one file, a URL or a local path, created as soon as they are sent."""
    require(assets, lambda asset: asset.content, "content")
    check_extensions(assets, session.input_type)
    hosted = are_hosted([asset.content for asset in assets])
    if not hosted:
        for asset in assets:
            check_local_file(asset.content, session.input_type)
        session.check_local_upload_allowed()
    assets = session.without_known_external_ids(assets)
    session.send(assets, HostedContent() if hosted else UploadedFiles(session.uploader))


def _import_images(session: ImportSession, assets: Sequence[AssetToImport]) -> None:
    require(assets, lambda asset: asset.content, "content")
    check_extensions(assets, session.input_type)
    hosted = are_hosted([asset.content for asset in assets])
    if hosted:
        session.send(session.without_known_external_ids(assets), HostedContent())
        return
    for asset in assets:
        check_local_file(asset.content, session.input_type)
    session.check_local_upload_allowed()
    assets = session.without_known_external_ids(assets)
    processed = {asset.position for asset in assets if needs_processing(asset.content)}
    refuse_honeypots(
        (asset for asset in assets if asset.position in processed),
        "Kili processes its image before it creates the asset (a large image, or a TIFF, JPEG"
        " 2000 or NITF one), and that import takes no honeypot.",
    )
    geospatial = session.input_type == InputType.GEOSPATIAL
    files = UploadedFiles(session.uploader, "content.tif" if geospatial else "content")
    session.send([asset for asset in assets if asset.position not in processed], files)
    session.send(
        [asset for asset in assets if asset.position in processed],
        files,
        upload_type=_processed_as(session.input_type),
    )


def _layers_extension(input_type: InputType) -> str:
    return ".tif" if input_type == InputType.GEOSPATIAL else ""


def _import_layered_images(session: ImportSession, assets: Sequence[AssetToImport]) -> None:
    require(assets, lambda asset: asset.layers, "list of layers")
    for asset in assets:
        for layer in asset.layers:
            if is_url(layer.path):
                raise ImportValidationError(
                    f"Layer {layer.path} of asset '{asset.shown_external_id}' is a URL: the"
                    " layers of an image are local files."
                )
    check_extensions(assets, session.input_type)
    _check_layer_files(assets)
    session.check_local_upload_allowed()
    session.send(
        session.without_known_external_ids(assets),
        UploadedLayers(session.uploader, _layers_extension(session.input_type)),
        upload_type=_processed_as(session.input_type),
    )


def _import_geospatial(session: ImportSession, assets: Sequence[AssetToImport]) -> None:
    require(assets, lambda asset: asset.layers or asset.json_content, "list of layers")
    check_extensions(assets, session.input_type)
    _check_layer_files(assets)
    if any(asset.layers for asset in assets):
        session.check_local_upload_allowed()
    assets = session.without_known_external_ids(assets)
    # an asset made of layers served by tile servers needs no processing
    session.send([asset for asset in assets if not asset.layers], HostedContent())
    session.send(
        [asset for asset in assets if asset.layers],
        UploadedLayers(session.uploader, _layers_extension(session.input_type)),
        upload_type=_processed_as(session.input_type),
    )


def _import_videos(session: ImportSession, assets: Sequence[AssetToImport]) -> None:
    require(assets, lambda asset: asset.content, "content")
    check_extensions(assets, session.input_type)
    check_transport_streams(asset for asset in assets if is_transport_stream(asset.content))
    hosted = are_hosted([asset.content for asset in assets])
    if not hosted:
        for asset in assets:
            check_local_file(asset.content, session.input_type)
        session.check_local_upload_allowed()
    assets = session.without_known_external_ids(assets)
    transfer: Transfer = HostedContent() if hosted else UploadedFiles(session.uploader)
    # the browser converts a transport stream when it plays it: Kili has nothing to process
    session.send([asset for asset in assets if is_transport_stream(asset.content)], transfer)
    others = [asset for asset in assets if not is_transport_stream(asset.content)]
    session.send(
        [asset for asset in others if plays_natively(asset)],
        transfer,
        upload_type=UploadType.NATIVE_VIDEO,
    )
    session.send(
        [asset for asset in others if not plays_natively(asset)],
        transfer,
        upload_type=UploadType.FRAME_VIDEO,
    )


def _has_hosted_frames(asset: AssetToImport) -> bool:
    return is_url(asset.frames[0])


def _import_video_frames(session: ImportSession, assets: Sequence[AssetToImport]) -> None:
    require(assets, lambda asset: asset.frames, "list of frames")
    for asset in assets:
        hosted = [is_url(frame) for frame in asset.frames]
        if any(hosted) and not all(hosted):
            raise ImportValidationError(
                f"Asset '{asset.shown_external_id}' has frames that are URLs and frames that are"
                " local files: give the frames of a video one way or the other."
            )
        if not any(hosted):
            for frame in asset.frames:
                check_file_exists(frame)
    assets = session.without_known_external_ids(assets)
    session.send(
        [asset for asset in assets if _has_hosted_frames(asset)], HostedFrames(session.uploader)
    )
    session.send(
        [asset for asset in assets if not _has_hosted_frames(asset)],
        UploadedFrames(session.uploader, session.api_endpoint),
        max_items=LOCAL_FRAMES_BATCH_SIZE,
    )


def _import_texts(session: ImportSession, assets: Sequence[AssetToImport]) -> None:
    require(assets, lambda asset: asset.content, "content")
    source = text_source([asset.content for asset in assets])
    # a text is not read as a file: a dot in it starts no extension
    check_extensions(
        (asset for asset in assets if is_url(asset.content) or os.path.isfile(asset.content)),
        session.input_type,
    )
    if source == "files":
        for asset in assets:
            check_local_file(asset.content, session.input_type)
    if source != "hosted":
        session.check_local_upload_allowed()
    transfers: dict[str, Transfer] = {
        "hosted": HostedContent(),
        "files": UploadedFiles(session.uploader),
        "raw": UploadedTexts(session.uploader),
    }
    session.send(session.without_known_external_ids(assets), transfers[source])


def _import_rich_texts(session: ImportSession, assets: Sequence[AssetToImport]) -> None:
    require(assets, lambda asset: asset.json_content, "json_content")
    session.send(session.without_known_external_ids(assets), UploadedJson(session.uploader))


@dataclass(frozen=True)
class AssetKind:
    """A kind of asset a `create_*` method creates.

    Attributes:
        method: the method of `kili.assets` that creates it.
        input_types: the types of project that take it.
        create: creates assets of the kind, through an import.
    """

    method: str
    input_types: tuple[InputType, ...]
    create: Callable[[ImportSession, Sequence[AssetToImport]], None]


IMAGES = AssetKind("create_image", (InputType.IMAGE, InputType.GEOSPATIAL), _import_images)
LAYERED_IMAGES = AssetKind(
    "create_layered_image", (InputType.IMAGE, InputType.GEOSPATIAL), _import_layered_images
)
GEOSPATIAL_IMAGES = AssetKind(
    "create_geospatial", (InputType.GEOSPATIAL, InputType.IMAGE), _import_geospatial
)
VIDEOS = AssetKind("create_video_native", (InputType.VIDEO,), _import_videos)
VIDEO_FRAMES = AssetKind("create_video_frame", (InputType.VIDEO,), _import_video_frames)
PDFS = AssetKind("create_pdf", (InputType.PDF,), _import_files)
TEXTS = AssetKind("create_text", (InputType.TEXT,), _import_texts)
RICH_TEXTS = AssetKind("create_rich_text", (InputType.TEXT,), _import_rich_texts)
AUDIOS = AssetKind("create_audio", (InputType.AUDIO,), _import_files)

_KINDS = (
    IMAGES,
    LAYERED_IMAGES,
    GEOSPATIAL_IMAGES,
    VIDEOS,
    VIDEO_FRAMES,
    PDFS,
    TEXTS,
    RICH_TEXTS,
    AUDIOS,
)


def _project_input_type(api: GraphQLApi, project_id: str) -> InputType:
    projects = api.operations.asset_import_project(ProjectWhere(id=project_id)).projects
    if not projects:
        raise NotFound(
            f"project ID: {project_id}. The project does not exist or you do not have access to it."
        )
    return projects[0].input_type


def _check_project_takes(kind: AssetKind, project_id: str, input_type: InputType) -> None:
    if input_type in kind.input_types:
        return
    methods = [other.method for other in _KINDS if input_type in other.input_types]
    advice = (
        f" Use {' or '.join(f'`kili.assets.{method}`' for method in methods)}."
        if methods
        else " No `create_*` method of `kili.assets` creates assets in such a project."
    )
    raise ImportValidationError(
        f"`kili.assets.{kind.method}` creates assets in"
        f" {' and '.join(accepted.value for accepted in kind.input_types)} projects, and the type"
        f" of project {project_id} is {input_type.value}.{advice}"
    )


# one argument per option of the methods that create assets
# pylint: disable-next=too-many-arguments
def create_assets(
    api: GraphQLApi,
    http_client: HttpClient,
    api_endpoint: str,
    project_id: str,
    kind: AssetKind,
    assets: Sequence[AssetToImport],
    *,
    wait: bool = True,
    disable_tqdm: Optional[bool],
) -> list[Asset]:
    """Create assets of one kind in a project.

    Args:
        api: the access to the Kili API.
        http_client: uploads the local files, texts and JSON contents of the assets.
        api_endpoint: the endpoint of the Kili API.
        project_id: the project the assets are created in.
        kind: what the assets are.
        assets: the assets to create.
        wait: whether to wait for the assets Kili processes before it creates them.
        disable_tqdm: whether to hide the progress bar.

    Returns:
        The assets created, with their `id` and `external_id`, in the order given. An asset
        whose external id is given twice, or is already the one of an asset of the project, is
        not created.

    Raises:
        NotFound: the project does not exist, or the user cannot see it.
        ImportValidationError: the project does not take this kind of asset, or the assets
            cannot be imported as they are given.
        FileNotFoundError: a local file does not exist.
        MimeTypeError: the type of a local file is not one the project takes.
        UploadFromLocalDataForbiddenError: the license of the organization does not allow
            uploading local data.
        BatchImportError: Kili could not process some assets.
        MutationOutcomeUnknownError: a batch failed without telling whether it was applied.
    """
    input_type = _project_input_type(api, project_id)
    _check_project_takes(kind, project_id, input_type)
    with tqdm(total=len(assets), desc="Creating assets", disable=disable_tqdm) as progress:
        session = ImportSession(
            api,
            BucketUploader(api, http_client, project_id),
            project_id,
            input_type,
            api_endpoint=api_endpoint,
            wait=wait,
            progress=progress,
        )
        kind.create(session, assets)
        return session.finish()


def split_geospatial_layers(
    layers: Sequence[GeospatialLayerParam],
) -> tuple[list[LocalLayer], list[dict[str, Any]]]:
    """The layers of a geospatial asset: its local files, and its layers served by tile servers.

    The latter are given as Kili reads them in the JSON content of an asset.
    """
    local: list[LocalLayer] = []
    served: list[dict[str, Any]] = []
    for layer in layers:
        if is_url(layer["path"]):
            served.append(
                {
                    "bounds": layer.get("bounds"),
                    "epsg": layer.get("epsg") or "EPSG3857",
                    "name": layer.get("name"),
                    "tileLayerUrl": layer["path"],
                    "useClassicCoordinates": False,
                    "isBaseLayer": False,
                }
            )
            continue
        if layer.get("bounds"):
            warn_caller("Custom bounds are not yet supported for local layers.")
        if layer.get("epsg"):
            warn_caller("Forced epsg are not yet supported for local layers.")
        local.append(LocalLayer(path=layer["path"], name=layer.get("name")))
    return local, served
