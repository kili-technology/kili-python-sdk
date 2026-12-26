"""The import of assets into one project: what it asks the API, its batches and their outcome."""

import time
from collections import Counter
from collections.abc import Sequence
from typing import Optional

from kili.core.utils.pagination import batcher
from kili.domain_api.common.asset_import_types import (
    AssetToImport,
    BatchImportError,
    ImportValidationError,
    UploadFromLocalDataForbiddenError,
)
from kili.domain_api.common.asset_import_upload import BucketUploader, ImportRow, Transfer
from kili.domain_api.common.batching import mutation_batches, refused_at
from kili.domain_api.common.caller_warning import warn_caller
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.enums import InputType, NotificationStatus, UploadType
from kili.domain_api.graphql.generated.fragments import Asset
from kili.domain_api.graphql.generated.input_types import (
    AppendManyAssetsAsynchronouslyData,
    AppendManyAssetsData,
    NotificationWhere,
    ProjectWhere,
)
from kili.exceptions import GraphQLError, MutationOutcomeUnknownError
from kili.utils.tqdm import tqdm

IMPORT_BATCH_SIZE = 100
# more external ids in one request make it heavy
EXTERNAL_IDS_PER_QUERY = 1000
EXTERNAL_IDS_IN_A_WARNING = 20
# the end of an asynchronous import is asked after 1 s, then 2 s, 4 s... and every 16 s
LONGEST_WAIT_SECONDS = 16


def _warn_external_ids_in_project(external_ids: Sequence[str]) -> None:
    if len(external_ids) == 0:
        return
    if len(external_ids) <= EXTERNAL_IDS_IN_A_WARNING:
        message = (
            "The following assets were not imported because their external_id are already in"
            f" the project: {', '.join(external_ids)}"
        )
    else:
        message = (
            f"{len(external_ids)} assets were not imported because their external_id are"
            " already in the project"
        )
    warn_caller(message)


class ImportSession:  # pylint: disable=too-many-instance-attributes
    """One import of assets into a project.

    The assets are sent group after group with `send`, then `finish` waits for the ones Kili
    processes before it creates them, and gives the assets created.
    """

    # one argument per option of an import
    # pylint: disable-next=too-many-arguments
    def __init__(
        self,
        api: GraphQLApi,
        uploader: BucketUploader,
        project_id: str,
        input_type: InputType,
        *,
        api_endpoint: str,
        wait: bool,
        progress: tqdm,
    ) -> None:
        """Start an import.

        Args:
            api: the access to the Kili API.
            uploader: uploads files to the bucket of the project.
            project_id: the project the assets are created in.
            input_type: the type of the assets of the project.
            api_endpoint: the endpoint of the Kili API.
            wait: whether `finish` waits for the assets Kili processes before it creates them.
            progress: the progress bar of the import, whose total is the number of assets.
        """
        self.uploader = uploader
        self.project_id = project_id
        self.input_type = input_type
        self.api_endpoint = api_endpoint
        self._api = api
        self._wait = wait
        self._progress = progress
        self._created: list[tuple[int, Asset]] = []
        # the notification of each batch handed to the import service, with its number of assets
        self._processing: list[tuple[str, int]] = []

    def check_local_upload_allowed(self) -> None:
        """Check that the user's organization may upload the data of this machine.

        Raises:
            UploadFromLocalDataForbiddenError: its license does not allow it.
        """
        viewer = self._api.operations.asset_import_license().viewer
        organization = None if viewer is None else viewer.organization
        license_ = None if organization is None else organization.license
        if license_ is None or not license_.upload_local_data:
            raise UploadFromLocalDataForbiddenError("Cannot upload content from local data")

    def without_known_external_ids(self, assets: Sequence[AssetToImport]) -> list[AssetToImport]:
        """Leave out the assets that cannot be created for their external id, with a warning.

        They are the assets that share an external id in the call, all of them, and the ones
        whose external id an asset of the project already has.

        Raises:
            ImportValidationError: every asset has the external id of an asset of the project.
        """
        given = [asset.external_id for asset in assets if asset.has_given_external_id]
        occurrences = Counter(given)
        repeated = [external_id for external_id, count in occurrences.items() if count > 1]
        if 0 < len(repeated) <= EXTERNAL_IDS_IN_A_WARNING:
            warn_caller(
                "The following input assets have been ignored because of duplicated external_id: "
                + ", ".join(repeated)
            )
        elif repeated:
            warn_caller("Some input assets have been ignored because of duplicated external_id")

        in_project: list[str] = []
        unique = [external_id for external_id in given if occurrences[external_id] == 1]
        for external_ids in batcher(unique, EXTERNAL_IDS_PER_QUERY):
            answer = self._api.operations.existing_asset_external_ids(self.project_id, external_ids)
            in_project.extend(answer.filter_existing_assets or [])
        if len(in_project) == len(assets):
            raise ImportValidationError(
                "No assets to import, all given external_ids already exist in the project"
            )
        _warn_external_ids_in_project(in_project)

        left_out = {*repeated, *in_project}
        kept = [
            asset
            for asset in assets
            if not (asset.has_given_external_id and asset.external_id in left_out)
        ]
        self._progress.total -= len(assets) - len(kept)
        self._progress.refresh()
        return kept

    def send(
        self,
        assets: Sequence[AssetToImport],
        transfer: Transfer,
        *,
        upload_type: Optional[UploadType] = None,
        max_items: int = IMPORT_BATCH_SIZE,
    ) -> None:
        """Create a group of assets, batch after batch.

        Args:
            assets: the assets to create.
            transfer: how their content reaches Kili.
            upload_type: for the assets Kili processes before it creates them, what they are.
                They are handed to the import service, which creates them later.
            max_items: the number of assets a batch holds at most.

        Raises:
            MutationOutcomeUnknownError: a batch failed without telling whether it was applied.
                Its `external_ids` are the external ids of the assets of that batch.
        """
        sent = 0
        for batch in mutation_batches([transfer.draft(asset) for asset in assets], max_items):
            rows = transfer.rows(assets[sent : sent + len(batch)])
            sent += len(batch)
            try:
                if upload_type is None:
                    self._create(rows)
                else:
                    self._hand_over(rows, upload_type)
            except MutationOutcomeUnknownError as err:
                # located by the external ids sent: the assets were filtered and grouped
                # before the batches were cut, so an index would not find the batch
                raise err.for_assets([row.external_id for row in rows]) from err.cause

    def finish(self) -> list[Asset]:
        """Wait for the assets handed to the import service, and give the assets created.

        Returns:
            The assets, with their `id` and `external_id`, in the order of the call.

        Raises:
            BatchImportError: the import service could not create some assets.
        """
        if self._wait:
            for notification_id, count in self._processing:
                self._wait_for(notification_id)
                self._progress.update(count)
        return [asset for _, asset in sorted(self._created, key=lambda created: created[0])]

    def _create(self, rows: Sequence[ImportRow]) -> None:
        data = AppendManyAssetsData(
            content_array=[row.content for row in rows],
            external_id_array=[row.external_id for row in rows],
            id_array=[row.id for row in rows],
            is_honeypot_array=[row.is_honeypot for row in rows],
            json_content_array=[row.json_content for row in rows],
            json_metadata_array=[row.json_metadata for row in rows],
        )
        # The API skips an external id another import created since the project was read, and
        # refuses the batch when that leaves nothing to create
        try:
            result = self._api.operations.create_assets(data, ProjectWhere(id=self.project_id))
            created = {asset.id: asset for asset in result.append_many_assets or []}
        except GraphQLError as error:
            if "[duplicatedExternalId]" not in str(error):
                # the batches before this one were created
                raise refused_at(error, rows[0].position) from error
            created = {}
        _warn_external_ids_in_project([row.external_id for row in rows if row.id not in created])
        self._created.extend(
            (row.position, Asset.model_validate(created[row.id], from_attributes=True))
            for row in rows
            if row.id in created
        )
        self._progress.update(len(rows))

    def _hand_over(self, rows: Sequence[ImportRow], upload_type: UploadType) -> None:
        layered = all(row.layers is not None for row in rows)
        data = AppendManyAssetsAsynchronouslyData(
            content_array=None if layered else [row.content for row in rows],
            multi_layer_content_array=[list(row.layers or ()) for row in rows] if layered else None,
            json_content_array=[row.json_content for row in rows] if layered else None,
            external_id_array=[row.external_id for row in rows],
            id_array=[row.id for row in rows],
            json_metadata_array=[row.json_metadata for row in rows],
            upload_type=upload_type,
        )
        result = self._api.operations.create_assets_asynchronously(
            data, ProjectWhere(id=self.project_id)
        )
        self._created.extend(
            (row.position, Asset(id=row.id, external_id=row.external_id)) for row in rows
        )
        if self._wait:
            self._processing.append((result.append_many_assets_asynchronously.id, len(rows)))
        else:
            self._progress.update(len(rows))

    def _wait_for(self, notification_id: str) -> None:
        delay = 1
        while True:
            notifications = self._api.operations.asset_import_status(
                NotificationWhere(id=notification_id)
            ).notifications
            if not notifications:
                raise BatchImportError(
                    f"The import cannot be followed: its notification, {notification_id}, is not"
                    " found. Check the assets of the project."
                )
            if notifications[0].status == NotificationStatus.SUCCESS:
                return
            if notifications[0].status == NotificationStatus.FAILURE:
                raise BatchImportError(
                    "Some assets were not imported. Please check the notification report in the"
                    " application for more information."
                )
            time.sleep(delay)
            delay = min(2 * delay, LONGEST_WAIT_SECONDS)
