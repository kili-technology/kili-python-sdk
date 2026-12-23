"""Copying a project: its settings, and on demand its members, its assets and its labels."""

import logging
from typing import Optional

from kili.domain_api.common.project_results import project_returned
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.custom_fields import AssetFields, LabelFields, ProjectFields
from kili.domain_api.graphql.generated.custom_queries import Query
from kili.domain_api.graphql.generated.enums import InputType, WorkflowVersion
from kili.domain_api.graphql.generated.fragments import Project
from kili.domain_api.graphql.generated.input_types import (
    AssetWhere,
    CopyLabelsInput,
    CopyProjectData,
    LabelWhere,
    ProjectData,
    ProjectWhere,
)
from kili.exceptions import NotFound
from kili.utils.tqdm import tqdm

logger = logging.getLogger(__name__)

# the API copies a project in one request, which takes long on a large project: in seconds
COPY_TIMEOUT = 600

LLM_INPUT_TYPES = (InputType.LLM_INSTR_FOLLOWING, InputType.LLM_RLHF, InputType.LLM_STATIC)

# the workflows whose labels the API copies
LABEL_COPY_WORKFLOW_VERSIONS = (WorkflowVersion.V2, WorkflowVersion.V3)


def validate_copy(*, copy_members: bool, copy_assets: bool, copy_labels: bool) -> None:
    """Raise when labels are to be copied without the assets, or the members, they belong to."""
    if copy_labels and not copy_assets:
        raise ValueError(
            "`copy_assets` must be set to `True` for copying the source project labels."
        )
    if copy_labels and not copy_members:
        raise ValueError(
            "`copy_members` must be set to `True` for copying the source project labels."
        )


# one argument per option of `projects.copy`
# pylint: disable-next=too-many-arguments
def copy_project(
    api: GraphQLApi,
    from_project_id: str,
    *,
    title: Optional[str],
    description: Optional[str],
    copy_members: bool,
    copy_assets: bool,
    copy_labels: bool,
    disable_tqdm: Optional[bool],
) -> Project:
    """Copy a project, and return the copy with its `id`, `title` and `description`.

    The API copies the project with its interface, its quality settings and its workflow, and
    on demand its members and its assets. The labels are then copied asset by asset.

    Raises:
        ValueError: labels are to be copied without the assets or the members.
        NotFound: the project is not found.
        NotImplementedError: the project cannot be copied: its assets are LLM conversations,
            its assets come from a cloud storage and are to be copied, or its labels are to be
            copied and it is on the legacy workflow.
    """
    validate_copy(copy_members=copy_members, copy_assets=copy_assets, copy_labels=copy_labels)
    where = ProjectWhere(id=from_project_id)
    sources = api.operations.project_copy_source(where).projects
    if not sources:
        raise NotFound(
            f"project ID: {from_project_id}. The project does not exist or you do not have"
            " access to it."
        )
    source = sources[0]
    if source.input_type in LLM_INPUT_TYPES:
        raise NotImplementedError(
            f"Copying projects with input type {source.input_type.value} is not supported."
        )
    if copy_labels and source.workflow_version not in LABEL_COPY_WORKFLOW_VERSIONS:
        raise NotImplementedError(
            "Copying the labels of a project on the legacy workflow is not supported."
        )
    if copy_assets:
        # read only then: the data connections of a project are not readable by all its members
        connections = api.operations.project_data_connections(where).projects
        if connections and connections[0].data_connections:
            raise NotImplementedError("Copying projects with cloud storage is not supported.")

    logger.info("Copying new project...")
    new_project_id = api.operations.copy_project(
        CopyProjectData(
            project_id=from_project_id,
            should_copy_assets=copy_assets,
            should_copy_users=copy_members,
        ),
        timeout=COPY_TIMEOUT,
    ).copy_project
    logger.info("Created new project %s", new_project_id)

    updated = project_returned(
        api.operations.update_project_info(
            ProjectData(
                title=title or _title_of_copy(api, source.title or ""),
                # None keeps the description the API gave the copy
                description=description,
            ),
            ProjectWhere(id=new_project_id),
        ).update_properties_in_project,
        new_project_id,
    )

    if copy_labels:
        logger.info("Copying labels...")
        _copy_labels(api, from_project_id, new_project_id, disable_tqdm)

    return Project.model_validate(
        {"id": new_project_id, "title": updated.title, "description": updated.description}
    )


def _title_of_copy(api: GraphQLApi, source_title: str) -> str:
    """A title no project of the same beginning has: `<title> (copy)`, else `<title> (copy 1)`..."""
    root = Query.projects(
        where=ProjectWhere(search_query=f"{source_title}%"), first=0, skip=0
    ).fields(ProjectFields.title)
    taken = {project["title"] for project in api.paginate(root, "projects")}
    title = f"{source_title} (copy)"
    index = 1
    while title in taken:
        title = f"{source_title} (copy {index})"
        index += 1
    return title


def _copy_labels(
    api: GraphQLApi, from_project_id: str, new_project_id: str, disable_tqdm: Optional[bool]
) -> None:
    """Copy the labels of each asset of a project to the asset of its copy of the same name.

    Raises:
        ValueError: an asset that has labels has no asset of the same external id in the copy.
    """
    label_count = api.operations.count_labels(
        LabelWhere(project=ProjectWhere(id=from_project_id))
    ).count_labels
    if label_count == 0:
        return

    source_assets = api.paginate(
        Query.assets(
            where=AssetWhere(project=ProjectWhere(id=from_project_id)), first=0, skip=0
        ).fields(
            AssetFields.id, AssetFields.external_id, AssetFields.labels().fields(LabelFields.id)
        ),
        "assets",
    )
    labeled_assets = [asset for asset in source_assets if asset["labels"]]
    new_asset_ids = {
        asset["externalId"]: asset["id"]
        for asset in api.paginate(
            Query.assets(
                where=AssetWhere(project=ProjectWhere(id=new_project_id)), first=0, skip=0
            ).fields(AssetFields.id, AssetFields.external_id),
            "assets",
        )
    }

    last = len(labeled_assets) - 1
    for index, asset in enumerate(
        tqdm(labeled_assets, desc="Copying labels", disable=disable_tqdm)
    ):
        new_asset_id = new_asset_ids.get(asset["externalId"])
        if new_asset_id is None:
            raise ValueError(
                f"Asset with externalId {asset['externalId']} not found in new project"
                f" {new_project_id}."
            )
        api.operations.copy_labels(
            CopyLabelsInput(
                src_asset_id=asset["id"],
                dst_asset_id=new_asset_id,
                project_id=new_project_id,
                # what the API computes anew after a copy is computed once, after the last one
                skip_rebuilds=index != last,
            )
        )
