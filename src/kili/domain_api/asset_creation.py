"""The methods of the assets namespace that add assets to a project."""
# pylint: disable=too-many-lines

from collections.abc import Sequence
from typing import Any, Optional, TypeVar, overload

from typeguard import typechecked

from kili.core.helpers import is_empty_list_with_warning
from kili.domain_api.base import DomainNamespace
from kili.domain_api.common.asset_import import (
    AUDIOS,
    GEOSPATIAL_IMAGES,
    IMAGES,
    LAYERED_IMAGES,
    PDFS,
    RICH_TEXTS,
    TEXTS,
    VIDEO_FRAMES,
    VIDEOS,
    AssetKind,
    create_assets,
    split_geospatial_layers,
)
from kili.domain_api.common.asset_import_types import (
    AssetToImport,
    BatchImportError,
    GeospatialLayerParam,
    ImageLayerParam,
    ImportValidationError,
    LocalLayer,
    MimeTypeError,
    UploadFromLocalDataForbiddenError,
    assets_to_import,
    videos_metadata,
)
from kili.domain_api.common.asset_mutations import AssetProcessingParameters
from kili.domain_api.graphql.generated.fragments import Asset

__all__ = [
    "AssetCreationMethods",
    "BatchImportError",
    "GeospatialLayerParam",
    "ImageLayerParam",
    "ImportValidationError",
    "MimeTypeError",
    "UploadFromLocalDataForbiddenError",
]

T = TypeVar("T")


def _alone(value: Optional[T]) -> Optional[list[T]]:
    return None if value is None else [value]


def _gives_one_asset(of_one_asset: Sequence[object], per_asset: Sequence[object]) -> bool:
    """Whether a call gives one asset, rather than one item per asset in arrays.

    Raises:
        ValueError: it gives both.
    """
    if all(value is None for value in of_one_asset):
        return False
    if any(value is not None for value in per_asset):
        raise ValueError(
            "Give one asset, or several with the arguments that take one item per asset: not"
            " both."
        )
    return True


class AssetCreationMethods(DomainNamespace):
    """The `create_*` methods of `kili.assets`, one per type of asset."""

    def _create(
        self,
        kind: AssetKind,
        project_id: str,
        assets: Sequence[AssetToImport],
        disable_tqdm: Optional[bool],
        wait: bool = True,
    ) -> list[Asset]:
        return create_assets(
            self._api,
            self._client.http_client,
            self._client.api_endpoint,
            project_id,
            kind,
            assets,
            wait=wait,
            disable_tqdm=self._disable_tqdm(disable_tqdm),
        )

    # one argument per option of the methods that create assets
    # pylint: disable-next=too-many-arguments
    def _create_from_contents(
        self,
        kind: AssetKind,
        project_id: str,
        *,
        content: Optional[str],
        content_array: Optional[list[str]],
        external_id: Optional[str],
        external_id_array: Optional[list[str]],
        json_metadata: Optional[dict[str, Any]],
        json_metadata_array: Optional[list[dict[str, Any]]],
        is_honeypot: Optional[bool],
        is_honeypot_array: Optional[list[bool]],
        disable_tqdm: Optional[bool],
        wait: bool = True,
    ) -> list[Asset]:
        """Create assets made of one file each, a URL or a local path, or of a text."""
        if _gives_one_asset(
            (content, external_id, json_metadata, is_honeypot),
            (content_array, external_id_array, json_metadata_array, is_honeypot_array),
        ):
            content_array = _alone(content)
            external_id_array = _alone(external_id)
            json_metadata_array = _alone(json_metadata)
            is_honeypot_array = _alone(is_honeypot)
        if content_array is None:
            raise ValueError("Give what the assets are made of: `content` or `content_array`.")
        if is_empty_list_with_warning(kind.method, "content_array", content_array):
            return []
        assets = assets_to_import(
            "content_array",
            len(content_array),
            external_ids=external_id_array,
            metadata=json_metadata_array,
            honeypots=is_honeypot_array,
            contents=content_array,
        )
        return self._create(kind, project_id, assets, disable_tqdm, wait)

    @overload
    def create_image(
        self,
        *,
        project_id: str,
        content: str,
        external_id: Optional[str] = None,
        json_metadata: Optional[dict[str, Any]] = None,
        is_honeypot: Optional[bool] = None,
        disable_tqdm: Optional[bool] = None,
        wait_until_availability: bool = True,
    ) -> list[Asset]:
        ...

    @overload
    def create_image(
        self,
        *,
        project_id: str,
        content_array: list[str],
        external_id_array: Optional[list[str]] = None,
        json_metadata_array: Optional[list[dict[str, Any]]] = None,
        is_honeypot_array: Optional[list[bool]] = None,
        disable_tqdm: Optional[bool] = None,
        wait_until_availability: bool = True,
    ) -> list[Asset]:
        ...

    @typechecked
    def create_image(
        self,
        *,
        project_id: str,
        content: Optional[str] = None,
        content_array: Optional[list[str]] = None,
        external_id: Optional[str] = None,
        external_id_array: Optional[list[str]] = None,
        json_metadata: Optional[dict[str, Any]] = None,
        json_metadata_array: Optional[list[dict[str, Any]]] = None,
        is_honeypot: Optional[bool] = None,
        is_honeypot_array: Optional[list[bool]] = None,
        disable_tqdm: Optional[bool] = None,
        wait_until_availability: bool = True,
    ) -> list[Asset]:
        """Create image assets in a project.

        An image is given by its URL, or by the path of a local file, which is uploaded. Kili
        processes a local image before it creates its asset when browsers do not show its
        format (TIFF, JPEG 2000, NITF), or when it is large (30 MB, or 10,000 pixels wide or
        high): the asset exists once the processing ends.

        Give one image with `content`, `external_id`, `json_metadata` and `is_honeypot`, or
        several with the `_array` arguments, which then have one item per image.

        Args:
            project_id: Id of the project, an image or a geospatial one.
            content: URL, or local path, of the image.
            content_array: URLs, or local paths, of the images: not both in one call.
            external_id: External id of the asset. A random one by default.
            external_id_array: External id of each asset.
            json_metadata: Metadata of the asset.
            json_metadata_array: Metadata of each asset.
            is_honeypot: Whether the asset is a honeypot.
            is_honeypot_array: Whether each asset is a honeypot.
            disable_tqdm: Whether to hide the progress bar. The client's setting by default.
            wait_until_availability: Whether to wait for the end of the processing of the
                images Kili processes.

        Returns:
            The assets created, with their `id` and `external_id`, in the order given. An image
            whose external id is given twice in the call, or is the one of an asset of the
            project, is not created, and a warning names it. An asset whose image Kili
            processes is returned with the id it is created with: without
            `wait_until_availability`, it may not exist yet.

        Raises:
            ValueError: no image is given, one image is given with `_array` arguments, an array
                does not have one item per image, or a metadata is not valid JSON.
            NotFound: the project does not exist, or you cannot see it.
            ImportValidationError: the project is not an image or geospatial one, a content is
                empty, URLs and local paths are mixed, the extension of a file is not one the
                project takes, an image Kili processes is a honeypot, or every external id is
                already in the project.
            FileNotFoundError: a local file does not exist.
            MimeTypeError: the type of a local file is not one the project takes.
            UploadFromLocalDataForbiddenError: the license of your organization does not allow
                uploading local data.
            BatchImportError: Kili could not process some images.
            MutationOutcomeUnknownError: a batch of assets failed without telling whether it
                was applied. Its `external_ids` are the ones of the assets of that batch.

        Examples:
            >>> asset = kili.assets.create_image(
            ...     project_id="my_project",
            ...     content="https://example.com/image.png",
            ...     external_id="image-1",
            ...     json_metadata={"camera": "front"},
            ... )[0]
            >>> assets = kili.assets.create_image(
            ...     project_id="my_project",
            ...     content_array=["./images/1.jpg", "./images/2.jpg"],
            ...     external_id_array=["image-1", "image-2"],
            ... )
            >>> [asset.id for asset in assets]
        """
        return self._create_from_contents(
            IMAGES,
            project_id,
            content=content,
            content_array=content_array,
            external_id=external_id,
            external_id_array=external_id_array,
            json_metadata=json_metadata,
            json_metadata_array=json_metadata_array,
            is_honeypot=is_honeypot,
            is_honeypot_array=is_honeypot_array,
            disable_tqdm=disable_tqdm,
            wait=wait_until_availability,
        )

    @overload
    def create_layered_image(
        self,
        *,
        project_id: str,
        layers: list[ImageLayerParam],
        external_id: Optional[str] = None,
        json_metadata: Optional[dict[str, Any]] = None,
        disable_tqdm: Optional[bool] = None,
        wait_until_availability: bool = True,
    ) -> list[Asset]:
        ...

    @overload
    def create_layered_image(
        self,
        *,
        project_id: str,
        layers_array: list[list[ImageLayerParam]],
        external_id_array: Optional[list[str]] = None,
        json_metadata_array: Optional[list[dict[str, Any]]] = None,
        disable_tqdm: Optional[bool] = None,
        wait_until_availability: bool = True,
    ) -> list[Asset]:
        ...

    @typechecked
    def create_layered_image(
        self,
        *,
        project_id: str,
        layers: Optional[list[ImageLayerParam]] = None,
        layers_array: Optional[list[list[ImageLayerParam]]] = None,
        external_id: Optional[str] = None,
        external_id_array: Optional[list[str]] = None,
        json_metadata: Optional[dict[str, Any]] = None,
        json_metadata_array: Optional[list[dict[str, Any]]] = None,
        disable_tqdm: Optional[bool] = None,
        wait_until_availability: bool = True,
    ) -> list[Asset]:
        """Create image assets made of several layers in a project.

        A layer is a local file, which is uploaded. Kili processes the layers before it creates
        their asset: the asset exists once the processing ends.

        Give one image with `layers`, `external_id` and `json_metadata`, or several with the
        `_array` arguments, which then have one item per image.

        Args:
            project_id: Id of the project, an image or a geospatial one.
            layers: Layers of the image. See `ImageLayerParam`.
            layers_array: Layers of each image.
            external_id: External id of the asset. A random one by default.
            external_id_array: External id of each asset.
            json_metadata: Metadata of the asset.
            json_metadata_array: Metadata of each asset.
            disable_tqdm: Whether to hide the progress bar. The client's setting by default.
            wait_until_availability: Whether to wait for the end of the processing of the
                images.

        Returns:
            The assets, with the `id` they are created with and their `external_id`, in the
            order given: without `wait_until_availability`, they may not exist yet. An image
            whose external id is given twice in the call, or is the one of an asset of the
            project, is not created, and a warning names it.

        Raises:
            ValueError: no image is given, one image is given with `_array` arguments, an array
                does not have one item per image, or a metadata is not valid JSON.
            NotFound: the project does not exist, or you cannot see it.
            ImportValidationError: the project is not an image or geospatial one, an image has
                no layer, a layer is a URL, the extension of a file is not one the project
                takes, or every external id is already in the project.
            FileNotFoundError: a local file does not exist.
            UploadFromLocalDataForbiddenError: the license of your organization does not allow
                uploading local data.
            BatchImportError: Kili could not process some images.
            MutationOutcomeUnknownError: a batch of assets failed without telling whether it
                was applied. Its `external_ids` are the ones of the assets of that batch.

        Examples:
            >>> asset = kili.assets.create_layered_image(
            ...     project_id="my_project",
            ...     layers=[
            ...         {"path": "./scan/visible.tif", "name": "Visible"},
            ...         {"path": "./scan/infrared.tif", "name": "Infrared"},
            ...     ],
            ...     external_id="scan-1",
            ... )[0]
            >>> assets = kili.assets.create_layered_image(
            ...     project_id="my_project",
            ...     layers_array=[
            ...         [{"path": "./scan-1/visible.tif"}, {"path": "./scan-1/infrared.tif"}],
            ...         [{"path": "./scan-2/visible.tif"}],
            ...     ],
            ...     wait_until_availability=False,
            ... )
        """
        if _gives_one_asset(
            (layers, external_id, json_metadata),
            (layers_array, external_id_array, json_metadata_array),
        ):
            layers_array = _alone(layers)
            external_id_array = _alone(external_id)
            json_metadata_array = _alone(json_metadata)
        if layers_array is None:
            raise ValueError("Give the layers of the images: `layers` or `layers_array`.")
        if is_empty_list_with_warning("create_layered_image", "layers_array", layers_array):
            return []
        assets = assets_to_import(
            "layers_array",
            len(layers_array),
            external_ids=external_id_array,
            metadata=json_metadata_array,
            layers=[
                [LocalLayer(path=layer["path"], name=layer.get("name")) for layer in image_layers]
                for image_layers in layers_array
            ],
        )
        return self._create(
            LAYERED_IMAGES, project_id, assets, disable_tqdm, wait_until_availability
        )

    @overload
    def create_video_native(
        self,
        *,
        project_id: str,
        content: str,
        processing_parameters: Optional[AssetProcessingParameters] = None,
        external_id: Optional[str] = None,
        json_metadata: Optional[dict[str, Any]] = None,
        disable_tqdm: Optional[bool] = None,
        wait_until_availability: bool = True,
    ) -> list[Asset]:
        ...

    @overload
    def create_video_native(
        self,
        *,
        project_id: str,
        content_array: list[str],
        processing_parameters_array: Optional[list[AssetProcessingParameters]] = None,
        external_id_array: Optional[list[str]] = None,
        json_metadata_array: Optional[list[dict[str, Any]]] = None,
        disable_tqdm: Optional[bool] = None,
        wait_until_availability: bool = True,
    ) -> list[Asset]:
        ...

    @typechecked
    def create_video_native(
        self,
        *,
        project_id: str,
        content: Optional[str] = None,
        content_array: Optional[list[str]] = None,
        processing_parameters: Optional[AssetProcessingParameters] = None,
        processing_parameters_array: Optional[list[AssetProcessingParameters]] = None,
        external_id: Optional[str] = None,
        external_id_array: Optional[list[str]] = None,
        json_metadata: Optional[dict[str, Any]] = None,
        json_metadata_array: Optional[list[dict[str, Any]]] = None,
        disable_tqdm: Optional[bool] = None,
        wait_until_availability: bool = True,
    ) -> list[Asset]:
        """Create video assets from video files in a project.

        A video is given by its URL, or by the path of a local file, which is uploaded. Kili
        processes a video before it creates its asset, a transport stream (`.ts`) apart: the
        asset exists once the processing ends.

        The videos are played as videos, at their own frame rate, unless their processing
        parameters hold `should_use_native_video=False`: Kili then cuts them into frames,
        played at `frames_played_per_second` when it is given. What the processing parameters
        leave out is read from the video.

        Give one video with `content`, `processing_parameters`, `external_id` and
        `json_metadata`, or several with the `_array` arguments, which then have one item per
        video.

        Args:
            project_id: Id of the project, a video one.
            content: URL, or local path, of the video.
            content_array: URLs, or local paths, of the videos: not both in one call.
            processing_parameters: How Kili processes and plays the video. See
                `AssetProcessingParameters`. They replace the `processingParameters` of the
                metadata.
            processing_parameters_array: Processing parameters of each video.
            external_id: External id of the asset. A random one by default.
            external_id_array: External id of each asset.
            json_metadata: Metadata of the asset.
            json_metadata_array: Metadata of each asset.
            disable_tqdm: Whether to hide the progress bar. The client's setting by default.
            wait_until_availability: Whether to wait for the end of the processing of the
                videos.

        Returns:
            The assets, with the `id` they are created with and their `external_id`, in the
            order given: without `wait_until_availability`, they may not exist yet. A video
            whose external id is given twice in the call, or is the one of an asset of the
            project, is not created, and a warning names it.

        Raises:
            ValueError: no video is given, one video is given with `_array` arguments, an array
                does not have one item per video, a video played as a video is given a frame
                rate, or a metadata is not valid JSON.
            NotFound: the project does not exist, or you cannot see it.
            ImportValidationError: the project is not a video one, a content is empty, URLs and
                local paths are mixed, the extension of a file is not one the project takes,
                a transport stream is to be cut into frames, or every external id is already in
                the project.
            FileNotFoundError: a local file does not exist.
            MimeTypeError: the type of a local file is not one the project takes.
            UploadFromLocalDataForbiddenError: the license of your organization does not allow
                uploading local data.
            BatchImportError: Kili could not process some videos.
            MutationOutcomeUnknownError: a batch of assets failed without telling whether it
                was applied. Its `external_ids` are the ones of the assets of that batch.

        Examples:
            >>> asset = kili.assets.create_video_native(
            ...     project_id="my_project",
            ...     content="https://example.com/video.mp4",
            ... )[0]
            >>> cut_into_frames = kili.assets.create_video_native(
            ...     project_id="my_project",
            ...     content="https://example.com/video.mp4",
            ...     processing_parameters={
            ...         "should_use_native_video": False,
            ...         "frames_played_per_second": 25,
            ...     },
            ... )[0]
            >>> assets = kili.assets.create_video_native(
            ...     project_id="my_project",
            ...     content_array=["./videos/1.mp4", "./videos/2.mp4"],
            ...     external_id_array=["video-1", "video-2"],
            ... )
        """
        if _gives_one_asset(
            (content, processing_parameters, external_id, json_metadata),
            (content_array, processing_parameters_array, external_id_array, json_metadata_array),
        ):
            content_array = _alone(content)
            processing_parameters_array = _alone(processing_parameters)
            external_id_array = _alone(external_id)
            json_metadata_array = _alone(json_metadata)
        if content_array is None:
            raise ValueError("Give the videos: `content` or `content_array`.")
        if is_empty_list_with_warning("create_video_native", "content_array", content_array):
            return []
        assets = assets_to_import(
            "content_array",
            len(content_array),
            external_ids=external_id_array,
            metadata=videos_metadata(
                "content_array",
                len(content_array),
                json_metadata_array,
                processing_parameters_array,
                from_files=True,
            ),
            contents=content_array,
        )
        return self._create(VIDEOS, project_id, assets, disable_tqdm, wait_until_availability)

    @overload
    def create_video_frame(
        self,
        *,
        project_id: str,
        json_content: list[str],
        processing_parameters: Optional[AssetProcessingParameters] = None,
        external_id: Optional[str] = None,
        json_metadata: Optional[dict[str, Any]] = None,
        is_honeypot: Optional[bool] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> list[Asset]:
        ...

    @overload
    def create_video_frame(
        self,
        *,
        project_id: str,
        json_content_array: list[list[str]],
        processing_parameters_array: Optional[list[AssetProcessingParameters]] = None,
        external_id_array: Optional[list[str]] = None,
        json_metadata_array: Optional[list[dict[str, Any]]] = None,
        is_honeypot_array: Optional[list[bool]] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> list[Asset]:
        ...

    @typechecked
    def create_video_frame(
        self,
        *,
        project_id: str,
        json_content: Optional[list[str]] = None,
        json_content_array: Optional[list[list[str]]] = None,
        processing_parameters: Optional[AssetProcessingParameters] = None,
        processing_parameters_array: Optional[list[AssetProcessingParameters]] = None,
        external_id: Optional[str] = None,
        external_id_array: Optional[list[str]] = None,
        json_metadata: Optional[dict[str, Any]] = None,
        json_metadata_array: Optional[list[dict[str, Any]]] = None,
        is_honeypot: Optional[bool] = None,
        is_honeypot_array: Optional[list[bool]] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> list[Asset]:
        """Create video assets from their frames in a project.

        A video is given by the images of its frames, in the order they are played: their URLs,
        or the paths of local files, which are uploaded.

        Give one video with `json_content`, `processing_parameters`, `external_id`,
        `json_metadata` and `is_honeypot`, or several with the `_array` arguments, which then
        have one item per video.

        Args:
            project_id: Id of the project, a video one.
            json_content: URLs, or local paths, of the frames of the video: not both for one
                video.
            json_content_array: Frames of each video.
            processing_parameters: How Kili plays the video. See `AssetProcessingParameters`.
                They replace the `processingParameters` of the metadata.
            processing_parameters_array: Processing parameters of each video.
            external_id: External id of the asset. A random one by default.
            external_id_array: External id of each asset.
            json_metadata: Metadata of the asset.
            json_metadata_array: Metadata of each asset.
            is_honeypot: Whether the asset is a honeypot.
            is_honeypot_array: Whether each asset is a honeypot.
            disable_tqdm: Whether to hide the progress bar. The client's setting by default.

        Returns:
            The assets created, with their `id` and `external_id`, in the order given. A video
            whose external id is given twice in the call, or is the one of an asset of the
            project, is not created, and a warning names it.

        Raises:
            ValueError: no video is given, one video is given with `_array` arguments, an array
                does not have one item per video, a metadata is not valid JSON, or processing
                parameters hold `should_use_native_video=True`.
            NotFound: the project does not exist, or you cannot see it.
            ImportValidationError: the project is not a video one, a video has no frame or has
                both URLs and local paths, or every external id is already in the project.
            FileNotFoundError: a local file does not exist.
            MutationOutcomeUnknownError: a batch of assets failed without telling whether it
                was applied. Its `external_ids` are the ones of the assets of that batch.

        Examples:
            >>> asset = kili.assets.create_video_frame(
            ...     project_id="my_project",
            ...     json_content=[
            ...         "https://example.com/frame-1.png",
            ...         "https://example.com/frame-2.png",
            ...     ],
            ...     processing_parameters={"frames_played_per_second": 25},
            ... )[0]
            >>> assets = kili.assets.create_video_frame(
            ...     project_id="my_project",
            ...     json_content_array=[
            ...         ["./video-1/frame-1.png", "./video-1/frame-2.png"],
            ...         ["./video-2/frame-1.png", "./video-2/frame-2.png"],
            ...     ],
            ...     external_id_array=["video-1", "video-2"],
            ... )
        """
        if _gives_one_asset(
            (json_content, processing_parameters, external_id, json_metadata, is_honeypot),
            (
                json_content_array,
                processing_parameters_array,
                external_id_array,
                json_metadata_array,
                is_honeypot_array,
            ),
        ):
            json_content_array = _alone(json_content)
            processing_parameters_array = _alone(processing_parameters)
            external_id_array = _alone(external_id)
            json_metadata_array = _alone(json_metadata)
            is_honeypot_array = _alone(is_honeypot)
        if json_content_array is None:
            raise ValueError(
                "Give the frames of the videos: `json_content` or `json_content_array`."
            )
        if is_empty_list_with_warning(
            "create_video_frame", "json_content_array", json_content_array
        ):
            return []
        assets = assets_to_import(
            "json_content_array",
            len(json_content_array),
            external_ids=external_id_array,
            metadata=videos_metadata(
                "json_content_array",
                len(json_content_array),
                json_metadata_array,
                processing_parameters_array,
                from_files=False,
            ),
            honeypots=is_honeypot_array,
            frames=json_content_array,
        )
        return self._create(VIDEO_FRAMES, project_id, assets, disable_tqdm)

    @overload
    def create_geospatial(
        self,
        *,
        project_id: str,
        layer_array: list[GeospatialLayerParam],
        external_id: Optional[str] = None,
        json_metadata: Optional[dict[str, Any]] = None,
        disable_tqdm: Optional[bool] = None,
        wait_until_availability: bool = True,
    ) -> list[Asset]:
        ...

    @overload
    def create_geospatial(
        self,
        *,
        project_id: str,
        layer_arrays: list[list[GeospatialLayerParam]],
        external_id_array: Optional[list[str]] = None,
        json_metadata_array: Optional[list[dict[str, Any]]] = None,
        disable_tqdm: Optional[bool] = None,
        wait_until_availability: bool = True,
    ) -> list[Asset]:
        ...

    @typechecked
    def create_geospatial(
        self,
        *,
        project_id: str,
        layer_array: Optional[list[GeospatialLayerParam]] = None,
        layer_arrays: Optional[list[list[GeospatialLayerParam]]] = None,
        external_id: Optional[str] = None,
        external_id_array: Optional[list[str]] = None,
        json_metadata: Optional[dict[str, Any]] = None,
        json_metadata_array: Optional[list[dict[str, Any]]] = None,
        disable_tqdm: Optional[bool] = None,
        wait_until_availability: bool = True,
    ) -> list[Asset]:
        """Create geospatial assets, made of one or several layers, in a project.

        A layer is a local file, which is uploaded, or the URL of a tile server. Kili processes
        the local layers of an asset before it creates the asset, which exists once the
        processing ends. An asset made of tile servers only is created at once.

        Give one asset with `layer_array`, `external_id` and `json_metadata`, or several with
        `layer_arrays` and the `_array` arguments, which then have one item per asset.

        Args:
            project_id: Id of the project, a geospatial or an image one.
            layer_array: Layers of the asset. See `GeospatialLayerParam`.
            layer_arrays: Layers of each asset.
            external_id: External id of the asset. A random one by default.
            external_id_array: External id of each asset.
            json_metadata: Metadata of the asset.
            json_metadata_array: Metadata of each asset.
            disable_tqdm: Whether to hide the progress bar. The client's setting by default.
            wait_until_availability: Whether to wait for the end of the processing of the
                assets that have local layers.

        Returns:
            The assets, with the `id` they are created with and their `external_id`, in the
            order given: without `wait_until_availability`, the ones that have local layers
            may not exist yet. An asset whose external id is given twice in the call, or is
            the one of an asset of the project, is not created, and a warning names it.

        Raises:
            ValueError: no asset is given, one asset is given with arguments that take one
                item per asset, an array does not have one item per asset, or a metadata is
                not valid JSON.
            NotFound: the project does not exist, or you cannot see it.
            ImportValidationError: the project is not a geospatial or image one, an asset has
                no layer, the extension of a file is not one the project takes, or every
                external id is already in the project.
            FileNotFoundError: a local file does not exist.
            UploadFromLocalDataForbiddenError: the license of your organization does not allow
                uploading local data.
            BatchImportError: Kili could not process some assets.
            MutationOutcomeUnknownError: a batch of assets failed without telling whether it
                was applied. Its `external_ids` are the ones of the assets of that batch.

        Examples:
            >>> asset = kili.assets.create_geospatial(
            ...     project_id="my_project",
            ...     layer_array=[
            ...         {"path": "./area/visible.tif", "name": "Visible"},
            ...         {
            ...             "path": "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
            ...             "name": "OpenStreetMap",
            ...             "epsg": "EPSG3857",
            ...         },
            ...     ],
            ...     external_id="area-1",
            ... )[0]
            >>> assets = kili.assets.create_geospatial(
            ...     project_id="my_project",
            ...     layer_arrays=[[{"path": "./area-1.tif"}], [{"path": "./area-2.tif"}]],
            ...     wait_until_availability=False,
            ... )
        """
        if _gives_one_asset(
            (layer_array, external_id, json_metadata),
            (layer_arrays, external_id_array, json_metadata_array),
        ):
            layer_arrays = _alone(layer_array)
            external_id_array = _alone(external_id)
            json_metadata_array = _alone(json_metadata)
        if layer_arrays is None:
            raise ValueError(
                "One of layer_array or layer_arrays parameter need to be filled to create a"
                " geospatial asset"
            )
        if is_empty_list_with_warning("create_geospatial", "layer_arrays", layer_arrays):
            return []
        split = [split_geospatial_layers(asset_layers) for asset_layers in layer_arrays]
        assets = assets_to_import(
            "layer_arrays",
            len(layer_arrays),
            external_ids=external_id_array,
            metadata=json_metadata_array,
            layers=[local for local, _ in split],
            json_contents=[served for _, served in split],
        )
        return self._create(
            GEOSPATIAL_IMAGES, project_id, assets, disable_tqdm, wait_until_availability
        )

    @overload
    def create_pdf(
        self,
        *,
        project_id: str,
        content: str,
        external_id: Optional[str] = None,
        json_metadata: Optional[dict[str, Any]] = None,
        is_honeypot: Optional[bool] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> list[Asset]:
        ...

    @overload
    def create_pdf(
        self,
        *,
        project_id: str,
        content_array: list[str],
        external_id_array: Optional[list[str]] = None,
        json_metadata_array: Optional[list[dict[str, Any]]] = None,
        is_honeypot_array: Optional[list[bool]] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> list[Asset]:
        ...

    @typechecked
    def create_pdf(
        self,
        *,
        project_id: str,
        content: Optional[str] = None,
        content_array: Optional[list[str]] = None,
        external_id: Optional[str] = None,
        external_id_array: Optional[list[str]] = None,
        json_metadata: Optional[dict[str, Any]] = None,
        json_metadata_array: Optional[list[dict[str, Any]]] = None,
        is_honeypot: Optional[bool] = None,
        is_honeypot_array: Optional[list[bool]] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> list[Asset]:
        """Create PDF assets in a project.

        A PDF is given by its URL, or by the path of a local file, which is uploaded.

        Give one PDF with `content`, `external_id`, `json_metadata` and `is_honeypot`, or
        several with the `_array` arguments, which then have one item per PDF.

        Args:
            project_id: Id of the project, a PDF one.
            content: URL, or local path, of the PDF.
            content_array: URLs, or local paths, of the PDFs: not both in one call.
            external_id: External id of the asset. A random one by default.
            external_id_array: External id of each asset.
            json_metadata: Metadata of the asset.
            json_metadata_array: Metadata of each asset.
            is_honeypot: Whether the asset is a honeypot.
            is_honeypot_array: Whether each asset is a honeypot.
            disable_tqdm: Whether to hide the progress bar. The client's setting by default.

        Returns:
            The assets created, with their `id` and `external_id`, in the order given. A PDF
            whose external id is given twice in the call, or is the one of an asset of the
            project, is not created, and a warning names it.

        Raises:
            ValueError: no PDF is given, one PDF is given with `_array` arguments, an array
                does not have one item per PDF, or a metadata is not valid JSON.
            NotFound: the project does not exist, or you cannot see it.
            ImportValidationError: the project is not a PDF one, a content is empty, URLs and
                local paths are mixed, the extension of a file is not `.pdf`, or every
                external id is already in the project.
            FileNotFoundError: a local file does not exist.
            MimeTypeError: a local file is not a PDF.
            UploadFromLocalDataForbiddenError: the license of your organization does not allow
                uploading local data.
            MutationOutcomeUnknownError: a batch of assets failed without telling whether it
                was applied. Its `external_ids` are the ones of the assets of that batch.

        Examples:
            >>> asset = kili.assets.create_pdf(
            ...     project_id="my_project", content="https://example.com/document.pdf"
            ... )[0]
            >>> assets = kili.assets.create_pdf(
            ...     project_id="my_project",
            ...     content_array=["./documents/1.pdf", "./documents/2.pdf"],
            ...     json_metadata_array=[{"source": "scan"}, {"source": "export"}],
            ... )
        """
        return self._create_from_contents(
            PDFS,
            project_id,
            content=content,
            content_array=content_array,
            external_id=external_id,
            external_id_array=external_id_array,
            json_metadata=json_metadata,
            json_metadata_array=json_metadata_array,
            is_honeypot=is_honeypot,
            is_honeypot_array=is_honeypot_array,
            disable_tqdm=disable_tqdm,
        )

    @overload
    def create_text(
        self,
        *,
        project_id: str,
        content: str,
        external_id: Optional[str] = None,
        json_metadata: Optional[dict[str, Any]] = None,
        is_honeypot: Optional[bool] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> list[Asset]:
        ...

    @overload
    def create_text(
        self,
        *,
        project_id: str,
        content_array: list[str],
        external_id_array: Optional[list[str]] = None,
        json_metadata_array: Optional[list[dict[str, Any]]] = None,
        is_honeypot_array: Optional[list[bool]] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> list[Asset]:
        ...

    @typechecked
    def create_text(
        self,
        *,
        project_id: str,
        content: Optional[str] = None,
        content_array: Optional[list[str]] = None,
        external_id: Optional[str] = None,
        external_id_array: Optional[list[str]] = None,
        json_metadata: Optional[dict[str, Any]] = None,
        json_metadata_array: Optional[list[dict[str, Any]]] = None,
        is_honeypot: Optional[bool] = None,
        is_honeypot_array: Optional[list[bool]] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> list[Asset]:
        """Create plain text assets in a project.

        A text is given as it is, by the URL of a text file, or by the path of a local text
        file. The texts and the local files are uploaded. When a content of the call is the
        path of a file that exists, all of them are read as paths. Rich texts are created with
        `create_rich_text`.

        Give one text with `content`, `external_id`, `json_metadata` and `is_honeypot`, or
        several with the `_array` arguments, which then have one item per text.

        Args:
            project_id: Id of the project, a text one.
            content: The text, or the URL or the local path of a text file.
            content_array: The texts, or the URLs or the local paths of text files: one of the
                three in one call.
            external_id: External id of the asset. A random one by default.
            external_id_array: External id of each asset.
            json_metadata: Metadata of the asset.
            json_metadata_array: Metadata of each asset.
            is_honeypot: Whether the asset is a honeypot.
            is_honeypot_array: Whether each asset is a honeypot.
            disable_tqdm: Whether to hide the progress bar. The client's setting by default.

        Returns:
            The assets created, with their `id` and `external_id`, in the order given. A text
            whose external id is given twice in the call, or is the one of an asset of the
            project, is not created, and a warning names it.

        Raises:
            ValueError: no text is given, one text is given with `_array` arguments, an array
                does not have one item per text, or a metadata is not valid JSON.
            NotFound: the project does not exist, or you cannot see it.
            ImportValidationError: the project is not a text one, a content is empty, URLs are
                mixed with texts or local paths, the extension of a file is not one the
                project takes, or every external id is already in the project.
            FileNotFoundError: local files are given, and one of them does not exist.
            MimeTypeError: a local file is not a text file.
            UploadFromLocalDataForbiddenError: the license of your organization does not allow
                uploading local data.
            MutationOutcomeUnknownError: a batch of assets failed without telling whether it
                was applied. Its `external_ids` are the ones of the assets of that batch.

        Examples:
            >>> asset = kili.assets.create_text(
            ...     project_id="my_project", content="The quick brown fox", external_id="fox"
            ... )[0]
            >>> assets = kili.assets.create_text(
            ...     project_id="my_project",
            ...     content_array=["./texts/1.txt", "./texts/2.txt"],
            ...     external_id_array=["text-1", "text-2"],
            ... )
        """
        return self._create_from_contents(
            TEXTS,
            project_id,
            content=content,
            content_array=content_array,
            external_id=external_id,
            external_id_array=external_id_array,
            json_metadata=json_metadata,
            json_metadata_array=json_metadata_array,
            is_honeypot=is_honeypot,
            is_honeypot_array=is_honeypot_array,
            disable_tqdm=disable_tqdm,
        )

    @overload
    def create_rich_text(
        self,
        *,
        project_id: str,
        json_content: list[dict[str, Any]],
        external_id: Optional[str] = None,
        json_metadata: Optional[dict[str, Any]] = None,
        is_honeypot: Optional[bool] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> list[Asset]:
        ...

    @overload
    def create_rich_text(
        self,
        *,
        project_id: str,
        json_content_array: list[list[dict[str, Any]]],
        external_id_array: Optional[list[str]] = None,
        json_metadata_array: Optional[list[dict[str, Any]]] = None,
        is_honeypot_array: Optional[list[bool]] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> list[Asset]:
        ...

    @typechecked
    def create_rich_text(
        self,
        *,
        project_id: str,
        json_content: Optional[list[dict[str, Any]]] = None,
        json_content_array: Optional[list[list[dict[str, Any]]]] = None,
        external_id: Optional[str] = None,
        external_id_array: Optional[list[str]] = None,
        json_metadata: Optional[dict[str, Any]] = None,
        json_metadata_array: Optional[list[dict[str, Any]]] = None,
        is_honeypot: Optional[bool] = None,
        is_honeypot_array: Optional[list[bool]] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> list[Asset]:
        """Create rich text assets in a project.

        A rich text is a list of nodes: an element node holds `children`, other nodes, and a
        text node holds a `text` and an `id` that no other node of the text has. Nodes take
        style properties, such as `bold`. The rich text is uploaded.

        Give one text with `json_content`, `external_id`, `json_metadata` and `is_honeypot`, or
        several with the `_array` arguments, which then have one item per text.

        Args:
            project_id: Id of the project, a text one.
            json_content: Nodes of the rich text.
            json_content_array: Nodes of each rich text.
            external_id: External id of the asset. A random one by default.
            external_id_array: External id of each asset.
            json_metadata: Metadata of the asset.
            json_metadata_array: Metadata of each asset.
            is_honeypot: Whether the asset is a honeypot.
            is_honeypot_array: Whether each asset is a honeypot.
            disable_tqdm: Whether to hide the progress bar. The client's setting by default.

        Returns:
            The assets created, with their `id` and `external_id`, in the order given. A text
            whose external id is given twice in the call, or is the one of an asset of the
            project, is not created, and a warning names it.

        Raises:
            ValueError: no text is given, one text is given with `_array` arguments, an array
                does not have one item per text, or a metadata is not valid JSON.
            NotFound: the project does not exist, or you cannot see it.
            ImportValidationError: the project is not a text one, a rich text has no node, or
                every external id is already in the project.
            MutationOutcomeUnknownError: a batch of assets failed without telling whether it
                was applied. Its `external_ids` are the ones of the assets of that batch.

        Examples:
            >>> asset = kili.assets.create_rich_text(
            ...     project_id="my_project",
            ...     json_content=[
            ...         {
            ...             "children": [
            ...                 {"id": "1", "text": "Hello ", "bold": True},
            ...                 {"id": "2", "text": "world"},
            ...             ]
            ...         }
            ...     ],
            ...     external_id="greeting",
            ... )[0]
            >>> texts = [[{"children": [{"id": "1", "text": text}]}] for text in ("A", "B")]
            >>> assets = kili.assets.create_rich_text(
            ...     project_id="my_project", json_content_array=texts
            ... )
        """
        if _gives_one_asset(
            (json_content, external_id, json_metadata, is_honeypot),
            (json_content_array, external_id_array, json_metadata_array, is_honeypot_array),
        ):
            json_content_array = _alone(json_content)
            external_id_array = _alone(external_id)
            json_metadata_array = _alone(json_metadata)
            is_honeypot_array = _alone(is_honeypot)
        if json_content_array is None:
            raise ValueError("Give the rich texts: `json_content` or `json_content_array`.")
        if is_empty_list_with_warning("create_rich_text", "json_content_array", json_content_array):
            return []
        assets = assets_to_import(
            "json_content_array",
            len(json_content_array),
            external_ids=external_id_array,
            metadata=json_metadata_array,
            honeypots=is_honeypot_array,
            json_contents=json_content_array,
        )
        return self._create(RICH_TEXTS, project_id, assets, disable_tqdm)

    @overload
    def create_audio(
        self,
        *,
        project_id: str,
        content: str,
        external_id: Optional[str] = None,
        json_metadata: Optional[dict[str, Any]] = None,
        is_honeypot: Optional[bool] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> list[Asset]:
        ...

    @overload
    def create_audio(
        self,
        *,
        project_id: str,
        content_array: list[str],
        external_id_array: Optional[list[str]] = None,
        json_metadata_array: Optional[list[dict[str, Any]]] = None,
        is_honeypot_array: Optional[list[bool]] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> list[Asset]:
        ...

    @typechecked
    def create_audio(
        self,
        *,
        project_id: str,
        content: Optional[str] = None,
        content_array: Optional[list[str]] = None,
        external_id: Optional[str] = None,
        external_id_array: Optional[list[str]] = None,
        json_metadata: Optional[dict[str, Any]] = None,
        json_metadata_array: Optional[list[dict[str, Any]]] = None,
        is_honeypot: Optional[bool] = None,
        is_honeypot_array: Optional[list[bool]] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> list[Asset]:
        """Create audio assets in a project.

        An audio is given by its URL, or by the path of a local file, which is uploaded.

        Give one audio with `content`, `external_id`, `json_metadata` and `is_honeypot`, or
        several with the `_array` arguments, which then have one item per audio.

        Args:
            project_id: Id of the project, an audio one.
            content: URL, or local path, of the audio.
            content_array: URLs, or local paths, of the audios: not both in one call.
            external_id: External id of the asset. A random one by default.
            external_id_array: External id of each asset.
            json_metadata: Metadata of the asset.
            json_metadata_array: Metadata of each asset.
            is_honeypot: Whether the asset is a honeypot.
            is_honeypot_array: Whether each asset is a honeypot.
            disable_tqdm: Whether to hide the progress bar. The client's setting by default.

        Returns:
            The assets created, with their `id` and `external_id`, in the order given. An audio
            whose external id is given twice in the call, or is the one of an asset of the
            project, is not created, and a warning names it.

        Raises:
            ValueError: no audio is given, one audio is given with `_array` arguments, an array
                does not have one item per audio, or a metadata is not valid JSON.
            NotFound: the project does not exist, or you cannot see it.
            ImportValidationError: the project is not an audio one, a content is empty, URLs
                and local paths are mixed, the extension of a file is not one the project
                takes, or every external id is already in the project.
            FileNotFoundError: a local file does not exist.
            MimeTypeError: the type of a local file is not one the project takes.
            UploadFromLocalDataForbiddenError: the license of your organization does not allow
                uploading local data.
            MutationOutcomeUnknownError: a batch of assets failed without telling whether it
                was applied. Its `external_ids` are the ones of the assets of that batch.

        Examples:
            >>> asset = kili.assets.create_audio(
            ...     project_id="my_project", content="https://example.com/audio.mp3"
            ... )[0]
            >>> assets = kili.assets.create_audio(
            ...     project_id="my_project",
            ...     content_array=["./audios/1.wav", "./audios/2.wav"],
            ...     external_id_array=["audio-1", "audio-2"],
            ... )
        """
        return self._create_from_contents(
            AUDIOS,
            project_id,
            content=content,
            content_array=content_array,
            external_id=external_id,
            external_id_array=external_id_array,
            json_metadata=json_metadata,
            json_metadata_array=json_metadata_array,
            is_honeypot=is_honeypot,
            is_honeypot_array=is_honeypot_array,
            disable_tqdm=disable_tqdm,
        )
