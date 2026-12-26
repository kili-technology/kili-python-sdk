"""The assets a method is given, by id or by external id."""

from collections.abc import Sequence
from typing import Optional

from kili.core.utils.pagination import batcher
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.custom_fields import AssetFields
from kili.domain_api.graphql.generated.custom_queries import Query
from kili.domain_api.graphql.generated.input_types import AssetWhere, ProjectWhere
from kili.exceptions import IncompatibleArgumentsError, MissingArgumentError, NotFound

# more external ids in one filter make the query fail
EXTERNAL_IDS_PER_QUERY = 1000


def asset_ids_by_external_id(
    api: GraphQLApi,
    project_id: str,
    external_ids: Sequence[str],
    *,
    refuse_duplicates: bool = False,
) -> dict[str, str]:
    """The id of each asset of a project, by its external id.

    When several assets of the project share an external id, the last one read is kept.

    Args:
        api: the access to the Kili API.
        project_id: the project of the assets.
        external_ids: the external ids to look for.
        refuse_duplicates: raise when several assets share one of the external ids.

    Raises:
        NotFound: an external id is the one of no asset of the project.
    """
    wanted = set(external_ids)
    ids: dict[str, str] = {}
    for batch in batcher(list(dict.fromkeys(external_ids)), EXTERNAL_IDS_PER_QUERY):
        where = AssetWhere(project=ProjectWhere(id=project_id), external_id_strictly_in=batch)
        root = Query.assets(where=where, first=0, skip=0).fields(
            AssetFields.id, AssetFields.external_id
        )
        for asset in api.paginate(root, "assets"):
            external_id = asset["externalId"]
            if external_id not in wanted:
                continue
            if refuse_duplicates and ids.get(external_id, asset["id"]) != asset["id"]:
                raise NotFound(
                    f"Several assets of the project of Id {project_id} have the external_id"
                    f" {external_id!r}: use their asset ids instead."
                )
            ids[external_id] = asset["id"]
    not_found = [external_id for external_id in wanted if external_id not in ids]
    if not_found:
        raise NotFound(
            f"The assets whose external_id are: {not_found} have not been found in the project of"
            f" Id {project_id}"
        )
    return ids


def resolve_asset_ids(
    api: GraphQLApi,
    asset_ids: Optional[Sequence[str]],
    external_ids: Optional[Sequence[str]],
    project_id: Optional[str],
    *,
    refuse_duplicates: bool = False,
) -> list[str]:
    """The ids of the assets a method was given by id, or by external id with their project.

    Raises:
        IncompatibleArgumentsError: ids and external ids are both given.
        MissingArgumentError: neither ids, nor external ids with a project, are given.
        NotFound: an external id is the one of no asset of the project.
    """
    if asset_ids is not None and external_ids is not None:
        raise IncompatibleArgumentsError(
            "Either provide asset IDs or asset external IDs. Not both at the same time."
        )
    if asset_ids is not None:
        return list(asset_ids)
    if not project_id or external_ids is None:
        raise MissingArgumentError(
            "Either provide asset IDs or project ID with asset external IDs."
        )
    ids = asset_ids_by_external_id(
        api, project_id, external_ids, refuse_duplicates=refuse_duplicates
    )
    return [ids[external_id] for external_id in external_ids]
