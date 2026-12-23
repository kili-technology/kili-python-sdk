"""Assets domain namespace for the Kili Python SDK."""
# pylint: disable=too-many-lines

import warnings
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any, List, Optional, Union, overload

from typeguard import typechecked

from kili.core.helpers import is_empty_list_with_warning
from kili.domain_api.asset_creation import (
    AssetCreationMethods,
    BatchImportError,
    GeospatialLayerParam,
    ImageLayerParam,
    ImportValidationError,
    MimeTypeError,
    UploadFromLocalDataForbiddenError,
)
from kili.domain_api.common.arguments import one_or_several
from kili.domain_api.common.asset_files import (
    AssetFileDownloadError,
    AssetMedia,
    DownloadNotAllowedError,
    download_assets_media,
)
from kili.domain_api.common.asset_filters import AssetFilter, asset_where
from kili.domain_api.common.asset_listing import DEFAULT_ASSET_FIELDS, AssetViewT, fetch_assets
from kili.domain_api.common.asset_mutations import (
    PROCESSING_PARAMETERS,
    AssetAction,
    AssetProcessingParameters,
    action_target_ids,
    added_metadata,
    assign_assets,
    empty_action_outcome,
    metadata_targets,
    processing_parameters_metadata,
    pruned_metadata,
    replaced_metadata,
    run_asset_action,
    update_assets,
    write_metadata,
)
from kili.domain_api.common.assets import resolve_asset_ids
from kili.domain_api.common.label_json import JsonResponseDownloadError
from kili.domain_api.common.listing import list_objects, read_objects
from kili.domain_api.graphql.generated.custom_fields import AssetSelector
from kili.domain_api.graphql.generated.fragments import Asset, AssetActionOutput
from kili.domain_api.graphql.generated.input_types import AssetData, AssetWhere, ProjectWhere

__all__ = [
    "AssetFileDownloadError",
    "AssetFilter",
    "AssetMedia",
    "AssetProcessingParameters",
    "AssetsNamespace",
    "BatchImportError",
    "DEFAULT_ASSET_FIELDS",
    "DownloadNotAllowedError",
    "GeospatialLayerParam",
    "ImageLayerParam",
    "ImportValidationError",
    "JsonResponseDownloadError",
    "MimeTypeError",
    "UploadFromLocalDataForbiddenError",
]


class AssetsNamespace(AssetCreationMethods):
    """The assets of a project: what is labeled.

    Examples:
        >>> kili = Kili()
        >>> assets = kili.assets.list(project_id="my_project")
        >>> kili.assets.count(project_id="my_project")
        >>> kili.assets.add_metadata(
        ...     project_id="my_project", asset_id=assets[0].id, json_metadata={"batch": 3}
        ... )
        >>> outcome = kili.assets.set_priority(asset_ids=[asset.id for asset in assets], priority=2)
        >>> [ref.asset_id for ref in outcome.declined]
    """

    def __init__(self, client) -> None:
        """Initialize the assets namespace.

        Args:
            client: The Kili client instance
        """
        super().__init__(client, "assets")

    @overload
    def list(
        self,
        project_id: str,
        *,
        fields: Optional[Sequence[AssetSelector]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[AssetFilter] = None,
    ) -> list[Asset]:
        ...

    @overload
    def list(
        self,
        project_id: str,
        *,
        view: type[AssetViewT],
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[AssetFilter] = None,
    ) -> List[AssetViewT]:
        ...

    @typechecked
    def list(
        self,
        project_id: str,
        *,
        fields: Optional[Sequence[AssetSelector]] = None,
        view: Optional[type[AssetViewT]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[AssetFilter] = None,
    ) -> Union[List[Asset], List[AssetViewT]]:
        """Get the assets of a project that match a set of criteria.

        The `json_response` of the labels and the `ocr_metadata` of the assets are stored apart
        from the rest: when they are selected, they are downloaded, and given parsed.

        Args:
            project_id: Id of the project.
            fields: The fields to fetch, among `AssetFields`. By default: the id, the external
                id, the content, the date of creation, the metadata, whether the asset is a
                honeypot and whether it is skipped, the name, the status and the group of its
                current step, and its labels with their id, date of creation, author and
                `json_response`.
            view: A view of the assets, which lists the fields to fetch: the assets are
                returned as instances of it. Exclusive with `fields`.
            first: Maximum number of assets to return.
            skip: Number of assets to skip (they are ordered by their date of creation, first
                to last).
            disable_tqdm: If `True`, the progress bar will be disabled.
            filter: The assets to keep. See `AssetFilter`.

        Returns:
            The assets, with the fields asked for. Reading another field raises
            `FieldNotSelectedError`.

        Raises:
            ValueError: `fields` and `view` are both given, or the filter is not valid.
            JsonResponseDownloadError: the `json_response` of a label could not be downloaded.
            AssetFileDownloadError: the `ocr_metadata` of an asset could not be downloaded.

        Examples:
            >>> assets = kili.assets.list(project_id="my_project")
            >>> assets[0].labels[0].json_response

            >>> # The assets waiting for a review, with their external id only
            >>> assets = kili.assets.list(
            ...     project_id="my_project",
            ...     filter={
            ...         "step_name_in": ["Review"],
            ...         "step_status_in": [StepStatus.TO_DO],
            ...     },
            ...     fields=[AssetFields.id, AssetFields.external_id],
            ... )

            >>> # The latest label of each asset, as a view
            >>> class LatestLabel(LabelView):
            ...     id: str
            ...     json_response: dict
            >>> class LabeledAsset(AssetView):
            ...     external_id: Optional[str]
            ...     latest_label: Optional[LatestLabel]
            >>> assets = kili.assets.list(
            ...     project_id="my_project",
            ...     filter={"label_type_in": [LabelType.DEFAULT, LabelType.REVIEW]},
            ...     view=LabeledAsset,
            ... )

            >>> # As a pandas DataFrame
            >>> dataframe = pandas.DataFrame(asset.model_dump() for asset in assets)
        """
        rows = fetch_assets(
            self._api,
            self._client.http_client,
            project_id,
            asset_where(self._api, project_id, filter),
            fields=fields,
            view=view,
            first=first,
            skip=skip,
            with_progress=True,
            disable_tqdm=self._disable_tqdm(disable_tqdm),
        )
        return list_objects(rows, Asset, view)

    @overload
    def list_as_generator(
        self,
        project_id: str,
        *,
        fields: Optional[Sequence[AssetSelector]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[AssetFilter] = None,
    ) -> Iterator[Asset]:
        ...

    @overload
    def list_as_generator(
        self,
        project_id: str,
        *,
        view: type[AssetViewT],
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[AssetFilter] = None,
    ) -> Iterator[AssetViewT]:
        ...

    @typechecked
    def list_as_generator(
        self,
        project_id: str,
        *,
        fields: Optional[Sequence[AssetSelector]] = None,
        view: Optional[type[AssetViewT]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[AssetFilter] = None,
    ) -> Union[Iterator[Asset], Iterator[AssetViewT]]:
        """Iterate over the assets of a project that match a set of criteria.

        The assets are fetched page after page, as the iteration goes: nothing is requested
        before the first one is read, apart from the steps and the step groups the filter names.

        Args:
            project_id: Id of the project.
            fields: The fields to fetch, among `AssetFields`. By default: the id, the external
                id, the content, the date of creation, the metadata, whether the asset is a
                honeypot and whether it is skipped, the name, the status and the group of its
                current step, and its labels with their id, date of creation, author and
                `json_response`.
            view: A view of the assets, which lists the fields to fetch: the assets are
                returned as instances of it. Exclusive with `fields`.
            first: Maximum number of assets to return.
            skip: Number of assets to skip (they are ordered by their date of creation, first
                to last).
            filter: The assets to keep. See `AssetFilter`.

        Returns:
            An iterator over the assets, with the fields asked for.

        Raises:
            ValueError: `fields` and `view` are both given, or the filter is not valid.
            JsonResponseDownloadError: while iterating, the `json_response` of a label could
                not be downloaded.
            AssetFileDownloadError: while iterating, the `ocr_metadata` of an asset could not be
                downloaded.

        Examples:
            >>> for asset in kili.assets.list_as_generator(
            ...     project_id="my_project", fields=[AssetFields.id, AssetFields.external_id]
            ... ):
            ...     print(asset.external_id)
        """
        rows = fetch_assets(
            self._api,
            self._client.http_client,
            project_id,
            asset_where(self._api, project_id, filter),
            fields=fields,
            view=view,
            first=first,
            skip=skip,
            with_progress=False,
            disable_tqdm=True,
        )
        return read_objects(rows, Asset, view)

    @typechecked
    def count(self, project_id: str, filter: Optional[AssetFilter] = None) -> int:
        """Count the assets of a project that match a set of criteria.

        Args:
            project_id: Id of the project.
            filter: The assets to count. See `AssetFilter`.

        Returns:
            The number of assets that match.

        Examples:
            >>> kili.assets.count(project_id="my_project")
            >>> kili.assets.count(
            ...     project_id="my_project", filter={"step_status_in": [StepStatus.DONE]}
            ... )
        """
        where = asset_where(self._api, project_id, filter)
        return self._api.operations.count_assets(where).count_assets

    @typechecked
    def download_media(
        self,
        project_id: str,
        *,
        local_media_dir: Optional[Union[str, Path]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[AssetFilter] = None,
    ) -> List[AssetMedia]:
        """Download the files of the assets of a project that match a set of criteria.

        A file is named after the external id of its asset, with the extension of its type,
        and a frame of a video after the external id and its number. A file the folder already
        holds is not downloaded again.

        Args:
            project_id: Id of the project.
            local_media_dir: Folder the files are written to. By default
                `~/.cache/kili/projects/<project_id>/assets`.
            first: Maximum number of assets to download.
            skip: Number of assets to skip (they are ordered by their date of creation, first
                to last).
            disable_tqdm: If `True`, the progress bar will be disabled.
            filter: The assets to download. See `AssetFilter`.

        Returns:
            For each asset, in the order of `list`, the paths of its files: `content_path`,
            `json_content_path` for the rich text of a text asset, and `frame_paths` for a video
            imported as frames, whose video is then not downloaded.

        Raises:
            NotFound: the project does not exist, or you do not have access to it.
            DownloadNotAllowedError: the project is connected to a cloud storage.
            AssetFileDownloadError: a file could not be downloaded.

        Examples:
            >>> media = kili.assets.download_media(project_id="my_project")
            >>> media[0].content_path

            >>> # The frames of two videos, in a folder of your own
            >>> media = kili.assets.download_media(
            ...     project_id="my_video_project",
            ...     local_media_dir="./frames",
            ...     filter={"external_id_strictly_in": ["video_1", "video_2"]},
            ... )
            >>> media[0].frame_paths
        """
        return download_assets_media(
            self._api,
            self._client.http_client,
            project_id,
            asset_where(self._api, project_id, filter),
            local_media_dir=local_media_dir,
            first=first,
            skip=skip,
            disable_tqdm=self._disable_tqdm(disable_tqdm),
        )

    @overload
    def delete(self, *, asset_id: str, project_id: str = "") -> AssetActionOutput:
        ...

    @overload
    def delete(self, *, asset_ids: List[str], project_id: str = "") -> AssetActionOutput:
        ...

    @overload
    def delete(self, *, external_id: str, project_id: str) -> AssetActionOutput:
        ...

    @overload
    def delete(self, *, external_ids: List[str], project_id: str) -> AssetActionOutput:
        ...

    @typechecked
    def delete(
        self,
        *,
        asset_id: Optional[str] = None,
        asset_ids: Optional[List[str]] = None,
        external_id: Optional[str] = None,
        external_ids: Optional[List[str]] = None,
        project_id: str = "",
    ) -> AssetActionOutput:
        """Delete assets from a project.

        An asset already deleted, given by its id, is reported under `succeeded`: it is in the
        state that was asked for.

        Args:
            asset_id: Id of the asset to delete.
            asset_ids: Ids of the assets to delete.
            external_id: External id of the asset to delete.
            external_ids: External ids of the assets to delete.
            project_id: Id of the project. Only required with `external_id` or `external_ids`.

        Returns:
            What became of every asset given, in three lists:

            - `succeeded`: the assets that ended up in the state that was asked for.
            - `declined`: the assets the request could not be applied to.
            - `failed`: the assets whose write failed, with the `details` of the failure.
              Unlike a declined asset, these are worth retrying as is.

        Raises:
            IncompatibleArgumentsError: ids and external ids are both given.
            MissingArgumentError: neither ids, nor external ids with a project, are given.
            NotFound: an external id is the one of no asset of the project.
            MutationOutcomeUnknownError: a batch of assets failed without telling whether it
                was applied. Its `index` is the position of the first asset of that batch.

        Examples:
            >>> outcome = kili.assets.delete(asset_id="ckg22d81r0jrg0885unmuswj8")
            >>> outcome = kili.assets.delete(
            ...     external_ids=["asset1", "asset2"], project_id="my_project"
            ... )
            >>> [ref.external_id for ref in outcome.succeeded]
        """
        return self._act(
            "delete",
            lambda where: self._api.operations.delete_assets(where).delete_assets,
            "Deleting assets",
            asset_id,
            asset_ids,
            external_id,
            external_ids,
            project_id,
        )

    @overload
    def update_processing_parameter(
        self,
        *,
        asset_id: str,
        processing_parameter: AssetProcessingParameters,
        project_id: str = "",
    ) -> List[Asset]:
        ...

    @overload
    def update_processing_parameter(
        self,
        *,
        asset_ids: List[str],
        processing_parameters: List[AssetProcessingParameters],
        project_id: str = "",
    ) -> List[Asset]:
        ...

    @overload
    def update_processing_parameter(
        self,
        *,
        external_id: str,
        processing_parameter: AssetProcessingParameters,
        project_id: str,
    ) -> List[Asset]:
        ...

    @overload
    def update_processing_parameter(
        self,
        *,
        external_ids: List[str],
        processing_parameters: List[AssetProcessingParameters],
        project_id: str,
    ) -> List[Asset]:
        ...

    @typechecked
    def update_processing_parameter(
        self,
        *,
        asset_id: Optional[str] = None,
        asset_ids: Optional[List[str]] = None,
        processing_parameter: Optional[AssetProcessingParameters] = None,
        processing_parameters: Optional[List[AssetProcessingParameters]] = None,
        external_id: Optional[str] = None,
        external_ids: Optional[List[str]] = None,
        project_id: str = "",
    ) -> List[Asset]:
        """Change the processing parameters of video assets.

        The parameters given replace the ones the asset has: a parameter left out is no longer
        set. The rest of the metadata of the asset is kept. The metadata is read, then written
        whole: two calls at once on the same asset may lose the changes of one of them.

        Args:
            asset_id: Id of the asset to change.
            asset_ids: Ids of the assets to change.
            processing_parameter: Processing parameters of the asset.
            processing_parameters: Processing parameters of each asset, in the order of
                `asset_ids` or `external_ids`.
            external_id: External id of the asset to change.
            external_ids: External ids of the assets to change. They are matched exactly.
            project_id: Id of the project. Only required with `external_id` or `external_ids`.

        Returns:
            The assets changed, with their `id`.

        Raises:
            ValueError: no processing parameter is given.
            MissingArgumentError: neither ids nor external ids are given, or both, or external
                ids without a project.
            IncompatibleArgumentsError: there are not as many processing parameters as assets.
            NotFound: an id or an external id is the one of no asset, or an external id the
                one of several.

        Examples:
            >>> kili.assets.update_processing_parameter(
            ...     asset_id="ckg22d81r0jrg0885unmuswj8",
            ...     processing_parameter={"frames_played_per_second": 25},
            ... )
            >>> kili.assets.update_processing_parameter(
            ...     project_id="my_project",
            ...     external_ids=["video_1", "video_2"],
            ...     processing_parameters=[
            ...         {"frames_played_per_second": 25, "should_keep_native_frame_rate": False},
            ...         {"should_keep_native_frame_rate": True},
            ...     ],
            ... )
        """
        asset_ids = one_or_several(asset_id, asset_ids, "asset_id", "asset_ids")
        external_ids = one_or_several(external_id, external_ids, "external_id", "external_ids")
        processing_parameters = one_or_several(
            processing_parameter,
            processing_parameters,
            "processing_parameter",
            "processing_parameters",
        )
        if processing_parameters is None:
            raise ValueError(
                "Give the processing parameters: `processing_parameter` or"
                " `processing_parameters`."
            )
        if is_empty_list_with_warning(
            "update_processing_parameter", "asset_ids", asset_ids
        ) or is_empty_list_with_warning(
            "update_processing_parameter", "external_ids", external_ids
        ):
            return []
        ids, stored = metadata_targets(
            self._api,
            project_id or None,
            asset_ids,
            external_ids,
            len(processing_parameters),
            "processing_parameters",
            "dictionary of processing parameters",
        )
        metadata = [processing_parameters_metadata(item) for item in processing_parameters]
        return write_metadata(
            self._api,
            added_metadata(ids, metadata, stored),
            disable_tqdm=self._disable_tqdm(None),
            description="Updating processing parameters",
        )

    @overload
    def update_external_id(
        self, *, new_external_id: str, asset_id: str, project_id: str = ""
    ) -> List[Asset]:
        ...

    @overload
    def update_external_id(
        self, *, new_external_ids: List[str], asset_ids: List[str], project_id: str = ""
    ) -> List[Asset]:
        ...

    @overload
    def update_external_id(
        self, *, new_external_id: str, external_id: str, project_id: str
    ) -> List[Asset]:
        ...

    @overload
    def update_external_id(
        self, *, new_external_ids: List[str], external_ids: List[str], project_id: str
    ) -> List[Asset]:
        ...

    @typechecked
    def update_external_id(
        self,
        *,
        new_external_id: Optional[str] = None,
        new_external_ids: Optional[List[str]] = None,
        asset_id: Optional[str] = None,
        asset_ids: Optional[List[str]] = None,
        external_id: Optional[str] = None,
        external_ids: Optional[List[str]] = None,
        project_id: str = "",
    ) -> List[Asset]:
        """Change the external id of assets.

        Args:
            new_external_id: New external id of the asset.
            new_external_ids: New external id of each asset, in the order of `asset_ids` or
                `external_ids`.
            asset_id: Id of the asset to change.
            asset_ids: Ids of the assets to change.
            external_id: Current external id of the asset to change.
            external_ids: Current external ids of the assets to change.
            project_id: Id of the project. Only required with `external_id` or `external_ids`.

        Returns:
            The assets changed, in the order given, with their `id`.

        Raises:
            ValueError: no new external id is given, or not as many as assets.
            IncompatibleArgumentsError: ids and external ids are both given.
            MissingArgumentError: neither ids, nor external ids with a project, are given.
            NotFound: an external id is the one of no asset of the project.
            GraphQLError: the API refused a batch of assets. Its message gives the position of
                the first asset of that batch: the assets before it were changed.
            MutationOutcomeUnknownError: a batch of assets failed without telling whether it
                was applied. Its `index` is the position of the first asset of that batch.

        Examples:
            >>> kili.assets.update_external_id(
            ...     asset_id="ckg22d81r0jrg0885unmuswj8", new_external_id="image_1"
            ... )
            >>> kili.assets.update_external_id(
            ...     project_id="my_project",
            ...     external_ids=["asset1", "asset2"],
            ...     new_external_ids=["image_1", "image_2"],
            ... )
        """
        asset_ids = one_or_several(asset_id, asset_ids, "asset_id", "asset_ids")
        external_ids = one_or_several(external_id, external_ids, "external_id", "external_ids")
        new_external_ids = one_or_several(
            new_external_id,
            new_external_ids,
            "new_external_id",
            "new_external_ids",
        )
        if new_external_ids is None:
            raise ValueError("Give the new external ids: `new_external_id` or `new_external_ids`.")
        if is_empty_list_with_warning("update_external_id", "new_external_ids", new_external_ids):
            return []
        ids = resolve_asset_ids(self._api, asset_ids, external_ids, project_id or None)
        return update_assets(
            self._api,
            ids,
            [AssetData(external_id=new_id) for new_id in new_external_ids],
            disable_tqdm=self._disable_tqdm(None),
            description="Updating external ids",
        )

    @overload
    def add_metadata(
        self, *, json_metadata: dict[str, Any], project_id: str, asset_id: str
    ) -> List[Asset]:
        ...

    @overload
    def add_metadata(
        self, *, json_metadata: List[dict[str, Any]], project_id: str, asset_ids: List[str]
    ) -> List[Asset]:
        ...

    @overload
    def add_metadata(
        self, *, json_metadata: dict[str, Any], project_id: str, external_id: str
    ) -> List[Asset]:
        ...

    @overload
    def add_metadata(
        self, *, json_metadata: List[dict[str, Any]], project_id: str, external_ids: List[str]
    ) -> List[Asset]:
        ...

    @typechecked
    def add_metadata(
        self,
        *,
        json_metadata: Union[dict[str, Any], List[dict[str, Any]]],
        project_id: str,
        asset_id: Optional[str] = None,
        asset_ids: Optional[List[str]] = None,
        external_id: Optional[str] = None,
        external_ids: Optional[List[str]] = None,
    ) -> List[Asset]:
        """Add metadata to assets, keeping the metadata they have.

        Each dictionary is merged into the metadata of the asset given at the same position: its
        keys are added, or changed when the asset already has them, and the other keys are kept.
        The OCR of an asset is not metadata: it is unchanged. The metadata is read, then written
        whole: two calls at once on the same asset may lose the keys of one of them.

        Args:
            json_metadata: The metadata to add to the asset, or the metadata to add to each
                asset, in the order of `asset_ids` or `external_ids`. Values can be nested
                dictionaries and lists.
            project_id: Id of the project.
            asset_id: Id of the asset to change.
            asset_ids: Ids of the assets to change.
            external_id: External id of the asset to change.
            external_ids: External ids of the assets to change. They are matched exactly.

        Returns:
            The assets changed, with their `id`.

        Raises:
            MissingArgumentError: neither ids nor external ids are given, or both.
            IncompatibleArgumentsError: there are not as many dictionaries as assets.
            NotFound: an id or an external id is the one of no asset of the project, or an
                external id the one of several.

        Examples:
            >>> kili.assets.add_metadata(
            ...     json_metadata={"key1": "value1", "key2": "value2"},
            ...     project_id="cm92to3cx012u7l0w6kij9qvx",
            ...     asset_id="ckg22d81r0jrg0885unmuswj8",
            ... )
            >>> kili.assets.add_metadata(
            ...     json_metadata=[{"key1": "value1"}, {"key3": "value3"}],
            ...     project_id="cm92to3cx012u7l0w6kij9qvx",
            ...     external_ids=["asset1", "asset2"],
            ... )
        """
        asset_ids = one_or_several(asset_id, asset_ids, "asset_id", "asset_ids")
        external_ids = one_or_several(external_id, external_ids, "external_id", "external_ids")
        metadata = [json_metadata] if isinstance(json_metadata, dict) else json_metadata
        if is_empty_list_with_warning("add_metadata", "json_metadata", metadata):
            return []
        ids, stored = metadata_targets(
            self._api, project_id, asset_ids, external_ids, len(metadata)
        )
        return write_metadata(
            self._api,
            added_metadata(ids, metadata, stored),
            disable_tqdm=self._disable_tqdm(None),
            description="Adding metadata",
        )

    @overload
    def set_metadata(
        self, *, json_metadata: dict[str, Any], project_id: str, asset_id: str
    ) -> List[Asset]:
        ...

    @overload
    def set_metadata(
        self, *, json_metadata: List[dict[str, Any]], project_id: str, asset_ids: List[str]
    ) -> List[Asset]:
        ...

    @overload
    def set_metadata(
        self, *, json_metadata: dict[str, Any], project_id: str, external_id: str
    ) -> List[Asset]:
        ...

    @overload
    def set_metadata(
        self, *, json_metadata: List[dict[str, Any]], project_id: str, external_ids: List[str]
    ) -> List[Asset]:
        ...

    @typechecked
    def set_metadata(
        self,
        *,
        json_metadata: Union[dict[str, Any], List[dict[str, Any]]],
        project_id: str,
        asset_id: Optional[str] = None,
        asset_ids: Optional[List[str]] = None,
        external_id: Optional[str] = None,
        external_ids: Optional[List[str]] = None,
    ) -> List[Asset]:
        """Set the metadata of assets, replacing the metadata they have.

        Each dictionary replaces the metadata of the asset given at the same position, except
        the keys `text`, `imageUrl`, `url` and `processingParameters`, which the asset keeps
        unless the dictionary gives them. The OCR of an asset is not metadata: it is unchanged.
        The metadata is read, then written whole: two calls at once on the same asset may lose
        the keys of one of them.

        Args:
            json_metadata: The metadata of the asset, or the metadata of each asset, in the
                order of `asset_ids` or `external_ids`. Values can be nested dictionaries and
                lists.
            project_id: Id of the project.
            asset_id: Id of the asset to change.
            asset_ids: Ids of the assets to change.
            external_id: External id of the asset to change.
            external_ids: External ids of the assets to change. They are matched exactly.

        Returns:
            The assets changed, with their `id`.

        Raises:
            MissingArgumentError: neither ids nor external ids are given, or both.
            IncompatibleArgumentsError: there are not as many dictionaries as assets.
            NotFound: an id or an external id is the one of no asset of the project, or an
                external id the one of several.

        Examples:
            >>> kili.assets.set_metadata(
            ...     json_metadata={"key1": "value1", "key2": "value2"},
            ...     project_id="cm92to3cx012u7l0w6kij9qvx",
            ...     asset_id="ckg22d81r0jrg0885unmuswj8",
            ... )
            >>> kili.assets.set_metadata(
            ...     json_metadata=[{"key1": "value1"}, {"key3": "value3"}],
            ...     project_id="cm92to3cx012u7l0w6kij9qvx",
            ...     asset_ids=["ckg22d81r0jrg0885unmuswj8", "ckg22d81s0jrh0885pdxfd03n"],
            ... )
        """
        asset_ids = one_or_several(asset_id, asset_ids, "asset_id", "asset_ids")
        external_ids = one_or_several(external_id, external_ids, "external_id", "external_ids")
        metadata = [json_metadata] if isinstance(json_metadata, dict) else json_metadata
        if is_empty_list_with_warning("set_metadata", "json_metadata", metadata):
            return []
        ids, stored = metadata_targets(
            self._api, project_id, asset_ids, external_ids, len(metadata)
        )
        return write_metadata(
            self._api,
            replaced_metadata(ids, metadata, stored),
            disable_tqdm=self._disable_tqdm(None),
            description="Setting metadata",
        )

    @overload
    def remove_metadata(self, *, keys: List[str], project_id: str, asset_id: str) -> List[Asset]:
        ...

    @overload
    def remove_metadata(
        self, *, keys: List[str], project_id: str, asset_ids: List[str]
    ) -> List[Asset]:
        ...

    @overload
    def remove_metadata(self, *, keys: List[str], project_id: str, external_id: str) -> List[Asset]:
        ...

    @overload
    def remove_metadata(
        self, *, keys: List[str], project_id: str, external_ids: List[str]
    ) -> List[Asset]:
        ...

    @typechecked
    def remove_metadata(
        self,
        *,
        keys: List[str],
        project_id: str,
        asset_id: Optional[str] = None,
        asset_ids: Optional[List[str]] = None,
        external_id: Optional[str] = None,
        external_ids: Optional[List[str]] = None,
    ) -> List[Asset]:
        """Remove metadata keys from assets, keeping their other keys.

        The OCR of an asset is not metadata: it is unchanged. The metadata is read, then written
        whole: two calls at once on the same asset may lose the keys of one of them.

        Args:
            keys: The metadata keys to remove from each asset. A key an asset does not have is
                ignored.
            project_id: Id of the project.
            asset_id: Id of the asset to change.
            asset_ids: Ids of the assets to change.
            external_id: External id of the asset to change.
            external_ids: External ids of the assets to change. They are matched exactly.

        Returns:
            The assets changed, with their `id`.

        Raises:
            ValueError: `keys` holds `processingParameters`, which Kili keeps to process the
                asset: change it with `update_processing_parameter()`.
            MissingArgumentError: neither ids nor external ids are given, or both.
            NotFound: an id or an external id is the one of no asset of the project, or an
                external id the one of several.

        Examples:
            >>> kili.assets.remove_metadata(
            ...     keys=["reviewed_by"],
            ...     project_id="cm92to3cx012u7l0w6kij9qvx",
            ...     asset_id="ckg22d81r0jrg0885unmuswj8",
            ... )
            >>> kili.assets.remove_metadata(
            ...     keys=["reviewed_by", "split"],
            ...     project_id="cm92to3cx012u7l0w6kij9qvx",
            ...     external_ids=["asset1", "asset2"],
            ... )
        """
        asset_ids = one_or_several(asset_id, asset_ids, "asset_id", "asset_ids")
        external_ids = one_or_several(external_id, external_ids, "external_id", "external_ids")
        if (
            is_empty_list_with_warning("remove_metadata", "keys", keys)
            or is_empty_list_with_warning("remove_metadata", "asset_ids", asset_ids)
            or is_empty_list_with_warning("remove_metadata", "external_ids", external_ids)
        ):
            return []
        if PROCESSING_PARAMETERS in keys:
            raise ValueError(
                f"`{PROCESSING_PARAMETERS}` cannot be removed: Kili keeps it to process the"
                " asset. Change it with `kili.assets.update_processing_parameter()`, which keeps"
                " the asset's other metadata."
            )
        ids, stored = metadata_targets(self._api, project_id, asset_ids, external_ids)
        return write_metadata(
            self._api,
            pruned_metadata(ids, keys, stored),
            disable_tqdm=self._disable_tqdm(None),
            description="Removing metadata",
        )

    @typechecked
    def skip(self, *, asset_id: str, project_id: str, reason: str) -> Asset:
        """Skip an asset.

        An asset used for consensus cannot be skipped: skipping it would remove the asset from
        the queue of every labeler assigned to it, not just of the one who skips it.

        Args:
            asset_id: Id of the asset to skip.
            project_id: Id of the project.
            reason: Why the asset is skipped.

        Returns:
            The asset skipped, with its `id`.

        Raises:
            GraphQLError: the API refused to skip the asset.

        Examples:
            >>> kili.assets.skip(
            ...     project_id="ckg22d81r0jrg0885unmuswj8",
            ...     asset_id="ckg22d81s0jrh0885pdxfd03n",
            ...     reason="The image is blurry",
            ... )
        """
        where = AssetWhere(id=asset_id, project=ProjectWhere(id=project_id))
        skipped = self._api.operations.skip_asset(where, reason).skip_asset
        if skipped is None:
            return Asset(id=asset_id)
        return Asset.model_validate(skipped, from_attributes=True)

    @typechecked
    def unskip(self, *, asset_id: str, project_id: str) -> Asset:
        """Put a skipped asset back in the queue of its step.

        Args:
            asset_id: Id of the asset to unskip.
            project_id: Id of the project.

        Returns:
            The asset unskipped, with its `id`.

        Raises:
            GraphQLError: the API refused to unskip the asset.

        Examples:
            >>> kili.assets.unskip(
            ...     project_id="ckg22d81r0jrg0885unmuswj8", asset_id="ckg22d81s0jrh0885pdxfd03n"
            ... )
        """
        self._api.operations.unskip_asset(project_id, asset_id)
        return Asset(id=asset_id)

    @overload
    def invalidate(self, *, asset_id: str, project_id: str = "") -> AssetActionOutput:
        ...

    @overload
    def invalidate(self, *, asset_ids: List[str], project_id: str = "") -> AssetActionOutput:
        ...

    @overload
    def invalidate(self, *, external_id: str, project_id: str) -> AssetActionOutput:
        ...

    @overload
    def invalidate(self, *, external_ids: List[str], project_id: str) -> AssetActionOutput:
        ...

    @typechecked
    def invalidate(
        self,
        *,
        asset_id: Optional[str] = None,
        asset_ids: Optional[List[str]] = None,
        external_id: Optional[str] = None,
        external_ids: Optional[List[str]] = None,
        project_id: str = "",
    ) -> AssetActionOutput:
        """Send assets back to the queue: what was done on them in their step is invalidated.

        Args:
            asset_id: Id of the asset to send back.
            asset_ids: Ids of the assets to send back.
            external_id: External id of the asset to send back.
            external_ids: External ids of the assets to send back.
            project_id: Id of the project. Only required with `external_id` or `external_ids`.

        Returns:
            What became of every asset given, in three lists:

            - `succeeded`: the assets that ended up in the state that was asked for.
            - `declined`: the assets the request could not be applied to.
            - `failed`: the assets whose write failed, with the `details` of the failure.
              Unlike a declined asset, these are worth retrying as is.

        Raises:
            IncompatibleArgumentsError: ids and external ids are both given.
            MissingArgumentError: neither ids, nor external ids with a project, are given.
            NotFound: an external id is the one of no asset of the project.
            MutationOutcomeUnknownError: a batch of assets failed without telling whether it
                was applied. Its `index` is the position of the first asset of that batch.

        Examples:
            >>> outcome = kili.assets.invalidate(asset_id="ckg22d81r0jrg0885unmuswj8")
            >>> outcome = kili.assets.invalidate(
            ...     external_ids=["asset1", "asset2"], project_id="my_project"
            ... )
            >>> [ref.external_id for ref in outcome.declined]
        """
        return self._act(
            "invalidate",
            lambda where: self._api.operations.send_assets_back_to_queue(
                where
            ).send_assets_back_to_queue,
            "Sending assets back to the queue",
            asset_id,
            asset_ids,
            external_id,
            external_ids,
            project_id,
        )

    @overload
    def move_to_next_step(self, *, asset_id: str, project_id: str = "") -> AssetActionOutput:
        ...

    @overload
    def move_to_next_step(self, *, asset_ids: List[str], project_id: str = "") -> AssetActionOutput:
        ...

    @overload
    def move_to_next_step(self, *, external_id: str, project_id: str) -> AssetActionOutput:
        ...

    @overload
    def move_to_next_step(self, *, external_ids: List[str], project_id: str) -> AssetActionOutput:
        ...

    @typechecked
    def move_to_next_step(
        self,
        *,
        asset_id: Optional[str] = None,
        asset_ids: Optional[List[str]] = None,
        external_id: Optional[str] = None,
        external_ids: Optional[List[str]] = None,
        project_id: str = "",
    ) -> AssetActionOutput:
        """Move assets to the step that follows theirs in the workflow, typically a review.

        Args:
            asset_id: Id of the asset to move.
            asset_ids: Ids of the assets to move.
            external_id: External id of the asset to move.
            external_ids: External ids of the assets to move.
            project_id: Id of the project. Only required with `external_id` or `external_ids`.

        Returns:
            What became of every asset given, in three lists:

            - `succeeded`: the assets that ended up in the state that was asked for.
            - `declined`: the assets the request could not be applied to.
            - `failed`: the assets whose write failed, with the `details` of the failure.
              Unlike a declined asset, these are worth retrying as is.

        Raises:
            IncompatibleArgumentsError: ids and external ids are both given.
            MissingArgumentError: neither ids, nor external ids with a project, are given.
            NotFound: an external id is the one of no asset of the project.
            MutationOutcomeUnknownError: a batch of assets failed without telling whether it
                was applied. Its `index` is the position of the first asset of that batch.

        Examples:
            >>> outcome = kili.assets.move_to_next_step(asset_id="ckg22d81r0jrg0885unmuswj8")
            >>> outcome = kili.assets.move_to_next_step(
            ...     external_ids=["asset1", "asset2"], project_id="my_project"
            ... )
            >>> len(outcome.succeeded)
        """
        return self._act(
            "move_to_next_step",
            lambda where: self._api.operations.add_assets_to_review(where).add_assets_to_review,
            "Moving assets to the next step",
            asset_id,
            asset_ids,
            external_id,
            external_ids,
            project_id,
        )

    @overload
    def assign(
        self, *, to_be_labeled_by: List[str], asset_id: str, project_id: str = ""
    ) -> AssetActionOutput:
        ...

    @overload
    def assign(
        self, *, to_be_labeled_by_array: List[List[str]], asset_ids: List[str], project_id: str = ""
    ) -> AssetActionOutput:
        ...

    @overload
    def assign(
        self, *, to_be_labeled_by: List[str], external_id: str, project_id: str
    ) -> AssetActionOutput:
        ...

    @overload
    def assign(
        self, *, to_be_labeled_by_array: List[List[str]], external_ids: List[str], project_id: str
    ) -> AssetActionOutput:
        ...

    @typechecked
    def assign(
        self,
        *,
        to_be_labeled_by: Optional[List[str]] = None,
        to_be_labeled_by_array: Optional[List[List[str]]] = None,
        asset_id: Optional[str] = None,
        asset_ids: Optional[List[str]] = None,
        external_id: Optional[str] = None,
        external_ids: Optional[List[str]] = None,
        project_id: str = "",
    ) -> AssetActionOutput:
        """Assign assets to labelers.

        Assigning an asset to nobody unassigns it. A labeler who has a label in progress on an
        asset stays assigned to it whatever this asks for: unassigning them would leave them
        with an interface they can no longer submit from, and the asset in progress with nobody
        to finish it. Those assets are reported under `declined`.

        Args:
            to_be_labeled_by: Ids of the users to assign the asset to.
            to_be_labeled_by_array: For each asset, in the order of `asset_ids` or
                `external_ids`, the ids of the users to assign it to.
            asset_id: Id of the asset to assign.
            asset_ids: Ids of the assets to assign.
            external_id: External id of the asset to assign.
            external_ids: External ids of the assets to assign.
            project_id: Id of the project. Only required with `external_id` or `external_ids`.

        Returns:
            What became of every asset given, in three lists:

            - `succeeded`: the assets that ended up in the state that was asked for.
            - `declined`: the assets the request could not be applied to.
            - `failed`: the assets whose write failed, with the `details` of the failure.
              Unlike a declined asset, these are worth retrying as is.

        Raises:
            ValueError: no user is given, or not as many lists of users as assets.
            IncompatibleArgumentsError: ids and external ids are both given.
            MissingArgumentError: neither ids, nor external ids with a project, are given.
            NotFound: an external id is the one of no asset of the project.
            MutationOutcomeUnknownError: a batch of assets failed without telling whether it
                was applied. Its `index` is the position of the first asset of that batch.

        Examples:
            >>> outcome = kili.assets.assign(
            ...     asset_id="ckg22d81r0jrg0885unmuswj8",
            ...     to_be_labeled_by=["cm3yja6kv0i698697gcil9rtk", "cm3yja6kv0i000000gcil9rtk"],
            ... )
            >>> outcome = kili.assets.assign(
            ...     asset_ids=["ckg22d81r0jrg0885unmuswj8", "ckg22d81s0jrh0885pdxfd03n"],
            ...     to_be_labeled_by_array=[
            ...         ["cm3yja6kv0i698697gcil9rtk", "cm3yja6kv0i000000gcil9rtk"],
            ...         ["cm3yja6kv0i698697gcil9rtk"],
            ...     ],
            ... )
            >>> # Unassign an asset
            >>> outcome = kili.assets.assign(
            ...     asset_id="ckg22d81r0jrg0885unmuswj8", to_be_labeled_by=[]
            ... )
        """
        asset_ids = one_or_several(asset_id, asset_ids, "asset_id", "asset_ids")
        external_ids = one_or_several(external_id, external_ids, "external_id", "external_ids")
        to_be_labeled_by_array = one_or_several(
            to_be_labeled_by,
            to_be_labeled_by_array,
            "to_be_labeled_by",
            "to_be_labeled_by_array",
        )
        if to_be_labeled_by_array is None:
            raise ValueError(
                "Give the users to assign the assets to: `to_be_labeled_by` or"
                " `to_be_labeled_by_array`."
            )
        ids = action_target_ids(self._api, "assign", asset_ids, external_ids, project_id or None)
        if ids is None:
            return empty_action_outcome()
        return assign_assets(
            self._api, ids, to_be_labeled_by_array, disable_tqdm=self._disable_tqdm(None)
        )

    @overload
    def update_priority(self, *, asset_id: str, priority: int, project_id: str = "") -> List[Asset]:
        ...

    @overload
    def update_priority(
        self, *, asset_ids: List[str], priorities: List[int], project_id: str = ""
    ) -> List[Asset]:
        ...

    @overload
    def update_priority(self, *, external_id: str, priority: int, project_id: str) -> List[Asset]:
        ...

    @overload
    def update_priority(
        self, *, external_ids: List[str], priorities: List[int], project_id: str
    ) -> List[Asset]:
        ...

    @typechecked
    def update_priority(
        self,
        *,
        asset_id: Optional[str] = None,
        asset_ids: Optional[List[str]] = None,
        priority: Optional[int] = None,
        priorities: Optional[List[int]] = None,
        external_id: Optional[str] = None,
        external_ids: Optional[List[str]] = None,
        project_id: str = "",
    ) -> List[Asset]:
        """Give assets a priority each.

        !!! warning "Deprecated"
            Use `kili.assets.set_priority()` instead, which reports the assets it could not be
            applied to.

        Args:
            asset_id: Id of the asset to change.
            asset_ids: Ids of the assets to change.
            priority: Priority of the asset.
            priorities: Priority of each asset, in the order of `asset_ids` or `external_ids`.
            external_id: External id of the asset to change.
            external_ids: External ids of the assets to change.
            project_id: Id of the project. Only required with `external_id` or `external_ids`.

        Returns:
            The assets changed, in the order given, with their `id`.

        Raises:
            ValueError: no priority is given, or not as many as assets.
            IncompatibleArgumentsError: ids and external ids are both given.
            MissingArgumentError: neither ids, nor external ids with a project, are given.
            NotFound: an external id is the one of no asset of the project.

        Examples:
            >>> kili.assets.update_priority(asset_id="ckg22d81r0jrg0885unmuswj8", priority=1)
            >>> kili.assets.update_priority(
            ...     asset_ids=["ckg22d81r0jrg0885unmuswj8", "ckg22d81s0jrh0885pdxfd03n"],
            ...     priorities=[1, 2],
            ... )
        """
        warnings.warn(
            "update_priority is deprecated: it does not report the assets it could not be applied"
            " to. Please use `kili.assets.set_priority()` method instead to prioritize assets",
            DeprecationWarning,
            stacklevel=3,
        )
        asset_ids = one_or_several(asset_id, asset_ids, "asset_id", "asset_ids")
        external_ids = one_or_several(external_id, external_ids, "external_id", "external_ids")
        priorities = one_or_several(priority, priorities, "priority", "priorities")
        if priorities is None:
            raise ValueError("Give the priorities: `priority` or `priorities`.")
        ids = action_target_ids(
            self._api, "update_priority", asset_ids, external_ids, project_id or None
        )
        if ids is None:
            return []
        return update_assets(
            self._api,
            ids,
            [AssetData(priority=value) for value in priorities],
            disable_tqdm=self._disable_tqdm(None),
            description="Updating priorities",
        )

    @overload
    def set_priority(
        self, *, priority: int, asset_id: str, project_id: str = ""
    ) -> AssetActionOutput:
        ...

    @overload
    def set_priority(
        self, *, priority: int, asset_ids: List[str], project_id: str = ""
    ) -> AssetActionOutput:
        ...

    @overload
    def set_priority(
        self, *, priority: int, external_id: str, project_id: str
    ) -> AssetActionOutput:
        ...

    @overload
    def set_priority(
        self, *, priority: int, external_ids: List[str], project_id: str
    ) -> AssetActionOutput:
        ...

    @typechecked
    def set_priority(
        self,
        *,
        priority: int,
        asset_id: Optional[str] = None,
        asset_ids: Optional[List[str]] = None,
        external_id: Optional[str] = None,
        external_ids: Optional[List[str]] = None,
        project_id: str = "",
    ) -> AssetActionOutput:
        """Give assets a priority: the higher, the sooner they are labeled.

        An asset whose current step is not waiting for work (in progress, done or skipped) is
        reported under `declined`.

        Args:
            priority: The priority to give every asset. An asset has a priority of 0 by default.
            asset_id: Id of the asset to prioritize.
            asset_ids: Ids of the assets to prioritize.
            external_id: External id of the asset to prioritize.
            external_ids: External ids of the assets to prioritize.
            project_id: Id of the project. Only required with `external_id` or `external_ids`.

        Returns:
            What became of every asset given, in three lists:

            - `succeeded`: the assets that ended up in the state that was asked for.
            - `declined`: the assets the request could not be applied to.
            - `failed`: the assets whose write failed, with the `details` of the failure.
              Unlike a declined asset, these are worth retrying as is.

        Raises:
            IncompatibleArgumentsError: ids and external ids are both given.
            MissingArgumentError: neither ids, nor external ids with a project, are given.
            NotFound: an external id is the one of no asset of the project.
            MutationOutcomeUnknownError: a batch of assets failed without telling whether it
                was applied. Its `index` is the position of the first asset of that batch.

        Examples:
            >>> outcome = kili.assets.set_priority(asset_id="ckg22d81r0jrg0885unmuswj8", priority=1)
            >>> outcome = kili.assets.set_priority(
            ...     asset_ids=["ckg22d81r0jrg0885unmuswj8", "ckg22d81s0jrh0885pdxfd03n"],
            ...     priority=2,
            ... )
            >>> [ref.asset_id for ref in outcome.declined]
        """
        return self._act(
            "set_priority",
            lambda where: self._api.operations.set_assets_priority(
                where, priority
            ).set_assets_priority,
            "Setting the priority of assets",
            asset_id,
            asset_ids,
            external_id,
            external_ids,
            project_id,
        )

    @typechecked
    def update_consensus(
        self,
        *,
        project_id: str,
        is_consensus: bool,
        asset_id: Optional[str] = None,
        external_id: Optional[str] = None,
    ) -> bool:
        """Activate or deactivate consensus on an asset.

        Args:
            project_id: Id of the project.
            is_consensus: Whether the asset is labeled by several labelers, for consensus.
            asset_id: Id of the asset. Either `asset_id` or `external_id` is required.
            external_id: External id of the asset.

        Returns:
            Whether the asset is now used for consensus.

        Raises:
            ValueError: neither `asset_id` nor `external_id` is given.
            GraphQLError: the API refused. It accepts the call only while the asset sits on a
                labeling step where consensus is enabled, in the status `TO_DO`, and when you
                are an admin or a team manager of the project. The asset leaves `TO_DO` as soon
                as a labeler starts working on it, at their first save, not at their submission.

        Examples:
            >>> kili.assets.update_consensus(
            ...     project_id="my_project", is_consensus=True, asset_id="ckg22d81r0jrg0885unmuswj8"
            ... )
            >>> kili.assets.update_consensus(
            ...     project_id="my_project", is_consensus=False, external_id="my_asset_001"
            ... )
        """
        if asset_id is None and external_id is None:
            raise ValueError(
                "At least one of asset_id or external_id must be provided to update_consensus"
            )
        target: dict[str, str] = {}
        if asset_id is not None:
            target["asset_id"] = asset_id
        if external_id is not None:
            target["external_id"] = external_id
        return self._api.operations.set_asset_consensus(
            project_id, is_consensus, **target
        ).set_asset_consensus

    def _act(
        self,
        method: str,
        action: AssetAction,
        description: str,
        asset_id: Optional[str],
        asset_ids: Optional[List[str]],
        external_id: Optional[str],
        external_ids: Optional[List[str]],
        project_id: str,
    ) -> AssetActionOutput:
        """Apply an action to the assets a method is given, by id or by external id."""
        asset_ids = one_or_several(asset_id, asset_ids, "asset_id", "asset_ids")
        external_ids = one_or_several(external_id, external_ids, "external_id", "external_ids")
        ids = action_target_ids(self._api, method, asset_ids, external_ids, project_id or None)
        if ids is None:
            return empty_action_outcome()
        return run_asset_action(
            action, ids, disable_tqdm=self._disable_tqdm(None), description=description
        )
