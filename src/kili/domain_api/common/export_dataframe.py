"""The labels of a project as a pandas DataFrame."""

from collections.abc import Sequence
from enum import Enum
from typing import TYPE_CHECKING, Any, Optional

from pydantic import BaseModel

from kili.adapters.http_client import HttpClient
from kili.domain_api.common.asset_listing import fetch_assets
from kili.domain_api.common.listing import read_objects
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.base_operation import GraphQLField
from kili.domain_api.graphql.generated.custom_fields import (
    AssetFields,
    AssetSelector,
    LabelFields,
    LabelSelector,
    UserFields,
)
from kili.domain_api.graphql.generated.fragments import Asset, Label
from kili.domain_api.graphql.generated.input_types import AssetWhere, ProjectWhere
from kili.domain_api.graphql.selection import response_key

if TYPE_CHECKING:
    import pandas as pd

DEFAULT_DATAFRAME_LABEL_FIELDS: tuple[LabelSelector, ...] = (
    LabelFields.author().fields(UserFields.email, UserFields.id),
    LabelFields.created_at,
    LabelFields.id,
    LabelFields.label_type,
)
DEFAULT_DATAFRAME_ASSET_FIELDS: tuple[AssetSelector, ...] = (AssetFields.external_id,)

_LABELS = "labels"


def _plain(value: Any) -> Any:
    """A value of a model as a DataFrame holds it: the member of an enum as its name."""
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_plain(item) for item in value]
    if isinstance(value, Enum):
        return value.value
    return value


def _names(model: type[BaseModel], selection: Sequence[GraphQLField]) -> list[str]:
    """The names the objects of a model give the fields of a selection, in its order."""
    names = {
        str(field.validation_alias or name): name for name, field in model.model_fields.items()
    }
    keys = dict.fromkeys(response_key(field) for field in selection)
    return [names.get(key, key) for key in keys]


def labels_dataframe(
    api: GraphQLApi,
    http_client: HttpClient,
    project_id: str,
    label_fields: Optional[Sequence[LabelSelector]],
    asset_fields: Optional[Sequence[AssetSelector]],
    disable_tqdm: Optional[bool],
) -> "pd.DataFrame":
    """The labels of a project, one per row, each with fields of its asset.

    A column is named after a field of the label, or after a field of the asset with the
    `asset_` prefix. A field that is an object, such as the author of a label, is a dict. The
    columns are in the order of the fields: the ones of the label, then the ones of the asset.

    Raises:
        ImportError: pandas is not installed.
        ValueError: no label field is selected, or the labels are selected among the fields of
            the asset.
    """
    try:
        import pandas as pd  # pylint: disable=import-outside-toplevel
    except ImportError as error:
        raise ImportError("Install with `pip install kili[pandas]` to use this feature.") from error

    label_selection = (
        DEFAULT_DATAFRAME_LABEL_FIELDS if label_fields is None else tuple(label_fields)
    )
    asset_selection = (
        DEFAULT_DATAFRAME_ASSET_FIELDS if asset_fields is None else tuple(asset_fields)
    )
    if not label_selection:
        raise ValueError("`label_fields` is empty: select at least one field.")
    if any(response_key(field) == _LABELS for field in asset_selection):
        raise ValueError(
            "`asset_fields` selects the labels: give the fields of the labels in `label_fields`."
        )

    rows = fetch_assets(
        api,
        http_client,
        project_id,
        AssetWhere(project=ProjectWhere(id=project_id)),
        fields=[*asset_selection, AssetFields.labels().fields(*label_selection)],
        view=None,
        first=None,
        skip=0,
        with_progress=True,
        disable_tqdm=disable_tqdm,
    )
    labels = []
    for asset in read_objects(rows, Asset):
        of_asset = {
            f"asset_{name}": value
            for name, value in _plain(asset.model_dump()).items()
            if name != _LABELS
        }
        labels.extend({**_plain(label.model_dump()), **of_asset} for label in asset.labels or [])
    columns = [
        *_names(Label, label_selection),
        *(f"asset_{name}" for name in _names(Asset, asset_selection)),
    ]
    return pd.DataFrame(labels, columns=pd.Index(list(dict.fromkeys(columns))))
