"""The assets a query returns, with what the API gives apart: label JSON and OCR."""

from collections.abc import Iterator, Sequence
from typing import Any, Optional, TypeVar

from kili.adapters.http_client import HttpClient
from kili.core.constants import QUERY_BATCH_SIZE
from kili.domain_api.common.asset_files import AssetOcrReader
from kili.domain_api.common.label_json import LabelJsonReader
from kili.domain_api.common.listing import resolve_selection
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.base_operation import GraphQLField
from kili.domain_api.graphql.generated.custom_fields import (
    AssetFields,
    AssetSelector,
    AssetWorkflowStepFields,
    LabelFields,
    UserFields,
)
from kili.domain_api.graphql.generated.custom_queries import Query
from kili.domain_api.graphql.generated.input_types import AssetWhere
from kili.domain_api.graphql.generated.views import AssetView

AssetViewT = TypeVar("AssetViewT", bound=AssetView)

DEFAULT_ASSET_FIELDS: tuple[AssetSelector, ...] = (
    AssetFields.content,
    AssetFields.created_at,
    AssetFields.external_id,
    AssetFields.id,
    AssetFields.is_honeypot,
    AssetFields.json_metadata,
    AssetFields.labels().fields(
        LabelFields.author().fields(UserFields.id, UserFields.email),
        LabelFields.created_at,
        LabelFields.id,
        LabelFields.json_response,
    ),
    AssetFields.skipped,
    AssetFields.current_step().fields(
        AssetWorkflowStepFields.name,
        AssetWorkflowStepFields.status,
        AssetWorkflowStepFields.step_group_name,
    ),
)


def fetch_assets(
    api: GraphQLApi,
    http_client: HttpClient,
    project_id: str,
    where: AssetWhere,
    *,
    fields: Optional[Sequence[AssetSelector]],
    view: Optional[type[AssetView]],
    first: Optional[int],
    skip: int,
    with_progress: bool,
    disable_tqdm: Optional[bool],
    description: str = "Retrieving assets",
) -> Iterator[dict[str, Any]]:
    """Fetch the assets matching a filter, page after page, as they are iterated over.

    They are given as the API returns them, their labels holding the jsonResponse and
    themselves the OCR metadata the selection asks for: `Asset`, or the view, reads them.
    Nothing is requested before the first one is read.

    Raises:
        ValueError: `fields` and `view` are both given, or `fields` is empty.
    """
    selection = resolve_selection(fields, view, DEFAULT_ASSET_FIELDS)
    root = Query.assets(where=where, first=0, skip=0).fields(*selection)
    return _read_assets(
        api,
        http_client,
        project_id,
        where,
        root,
        first=first,
        skip=skip,
        with_progress=with_progress,
        disable_tqdm=disable_tqdm,
        description=description,
    )


def _read_assets(
    api: GraphQLApi,
    http_client: HttpClient,
    project_id: str,
    where: AssetWhere,
    root: GraphQLField,
    *,
    first: Optional[int],
    skip: int,
    with_progress: bool,
    disable_tqdm: Optional[bool],
    description: str,
) -> Iterator[dict[str, Any]]:
    # a generator: the project, which the label JSON needs, is read with the first asset
    labels = LabelJsonReader(api, http_client, project_id, root)
    ocr = AssetOcrReader(http_client, labels.root)
    rows = api.paginate(
        labels.root,
        "assets",
        first=first,
        skip=skip,
        count=(lambda: api.operations.count_assets(where).count_assets) if with_progress else None,
        disable_tqdm=disable_tqdm,
        description=description,
        max_page_size=labels.assets_per_page(QUERY_BATCH_SIZE),
    )
    yield from ocr.read(labels.read(rows))
