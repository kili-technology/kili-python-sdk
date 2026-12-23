"""Creating labels on assets: what the methods of the labels namespace that create them share."""

import json
import mimetypes
from collections.abc import Sequence
from itertools import repeat
from pathlib import Path
from typing import Any, Optional, TypeVar

from kili.adapters.http_client import HttpClient
from kili.domain_api.common.assets import resolve_asset_ids
from kili.domain_api.common.batching import mutation_batches, refused_at
from kili.domain_api.common.label_llm import is_llm_label, to_llm_annotations
from kili.domain_api.common.project_info import get_project_interface
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.asset_chat_items import AssetChatItemsChatItems
from kili.domain_api.graphql.generated.enums import InputType, LabelType, WorkflowVersion
from kili.domain_api.graphql.generated.fragments import Label
from kili.domain_api.graphql.generated.input_types import (
    AnnotationLocalChanges,
    AppendLabelData,
    AppendManyLabelsData,
    AssetWhere,
    ChatItemsWhere,
    ProjectWhere,
)
from kili.exceptions import GraphQLError, MutationOutcomeUnknownError, NotFound
from kili.utils.tqdm import tqdm

T = TypeVar("T")

# on a video, the jobs that are not answered frame by frame are under this key
ASSET_LEVEL_KEY = "assetLevel"

APPEND_TIMEOUT_SECONDS = 120
FILE_UPLOAD_TIMEOUT_SECONDS = 300

# why the state of an asset does not let its user add a label to it, as the API names it
LOCK_ERRORS = {
    "AlreadyHaveLabelOnCurrentStep": (
        "You cannot edit this asset as you've already submitted a label."
    ),
    "AlreadyAssigned": "This asset is assigned to someone else. You cannot edit it.",
    "AlreadyLocked": "This asset is currently being edited by another user.",
    "AssetAlreadyAssigned": "This asset is assigned to someone else. You cannot edit it.",
    "AssetAlreadyLocked": "This asset is currently being edited by another user.",
    "AssetInDoneStepStatus": "This asset is already labeled or reviewed and cannot be edited.",
    "AssetInDoneStepStatusWithCorrectAction": (
        "You already labeled this asset, but you can still correct it."
    ),
    "AssetInDoneStepStatusWithReviewAction": (
        "This asset is completed. Take it for review to make changes."
    ),
    "AssetInNextStepWithCorrectAction": (
        "This asset is awaiting to be reviewed but can still be corrected."
    ),
    "AssetLockedNoReason": "This asset is currently locked. You cannot edit it.",
    "BlockedByEnforceStepSeparation": (
        "You can't edit this asset as you already worked on another step."
    ),
    "LabelNotEditable": "This label was created in another step and is read-only.",
    "LockedInAnotherSession": "This asset is currently being edited in another tab or device.",
    "NotAssignedWithAssignAction": (
        "This asset is in read-only mode because you are not assigned to it."
        " To make edits, add yourself as an assignee."
    ),
    "NotInStepAssignees": "You cannot edit this asset in its current step.",
}


def lock_error_message(error: GraphQLError) -> Optional[str]:
    """Why the API refused a label, in words, when the state of its asset is the reason.

    The API gives its reasons in the context of the error: all of them under `reasons`, or
    one under `reason`. The first one that is known is told.
    """
    context = error.context if isinstance(error.context, dict) else {}
    reasons = context.get("reasons")
    for reason in [*(reasons if isinstance(reasons, list) else []), context.get("reason")]:
        if isinstance(reason, str) and reason in LOCK_ERRORS:
            return LOCK_ERRORS[reason]
    return None


def check_model_name(label_type: LabelType, model_name: Optional[str]) -> None:
    """Refuse labels a model makes that do not name it: the API takes none.

    Raises:
        ValueError: a `PREDICTION` or `INFERENCE` label has no model name.
    """
    if label_type in (LabelType.PREDICTION, LabelType.INFERENCE) and not model_name:
        raise ValueError(
            f"You must provide `model_name` when uploading `{label_type.value}` labels."
        )


def check_step_arguments(
    step_id: Optional[str], step_name: Optional[str], group_name: Optional[str]
) -> bool:
    """Whether a step is given, by its id, or by its name and the name of its group.

    Raises:
        ValueError: the arguments do not name a step in one way.
    """
    if step_id is None and step_name is None and group_name is None:
        return False
    if (step_id is None) == (step_name is None):
        raise ValueError(
            "Provide either step_id, or step_name (with group_name when several groups use it),"
            " but not both"
        )
    if step_id is not None and group_name is not None:
        raise ValueError("group_name goes with step_name only, not with step_id")
    return True


def find_step_id(
    api: GraphQLApi,
    project_id: str,
    step_id: Optional[str],
    step_name: Optional[str],
    group_name: Optional[str],
) -> str:
    """The id of the step of a project given by its id, or by its name and its group's.

    A step name is unique in its group only: the group is needed when several groups have a
    step of that name.

    Raises:
        ValueError: no step of the project, or several, match.
        NotFound: the project does not exist, or the user cannot see it.
    """
    projects = api.operations.project_steps_and_groups(ProjectWhere(id=project_id)).projects
    if not projects:
        raise NotFound(
            f"project ID: {project_id}. The project does not exist or you do not have access to it."
        )
    project = projects[0]
    if step_id is not None:
        if all(step.id != step_id for step in project.steps):
            raise ValueError(f"Step '{step_id}' not found in project workflow")
        return step_id
    steps = [step for step in project.steps if step.name == step_name]
    if group_name is not None:
        if project.workflow_version != WorkflowVersion.V3:
            raise ValueError("group_name is only supported in the multi-group workflow")
        group = next((group for group in project.step_groups if group.name == group_name), None)
        if group is None:
            raise ValueError(f"Group '{group_name}' not found in project workflow")
        steps = [step for step in steps if step.step_group_id == group.id]
        if not steps:
            raise ValueError(f"Step '{step_name}' not found in group '{group_name}'")
        return steps[0].id
    if not steps:
        raise ValueError(f"Step '{step_name}' not found in project workflow")
    if len(steps) > 1:
        raise ValueError(
            f"Multiple steps named '{step_name}' exist across groups; please provide group_name,"
            " or the step_id"
        )
    return steps[0].id


def upload_annotation_file(
    api: GraphQLApi, http_client: HttpClient, project_id: str, asset_id: str, file_path: Path
) -> dict[str, str]:
    """Upload a file for an asset, and return what a file job is answered with.

    Nothing refers to the file until the answer is saved in a label.

    Raises:
        GraphQLError: the storage refused the file.
    """
    size = file_path.stat().st_size
    upload = api.operations.create_annotation_file_upload(
        project_id=project_id, asset_id=asset_id
    ).create_annotation_file_upload
    # the API guesses the type of a file from its name when it is given none
    mime_type = mimetypes.guess_type(file_path.name)[0] or ""
    headers = {"Content-Length": str(size)}
    if mime_type:
        headers["Content-Type"] = mime_type
    with file_path.open("rb") as file:
        response = http_client.put(
            upload.upload_url, data=file, headers=headers, timeout=FILE_UPLOAD_TIMEOUT_SECONDS
        )
    # the storage says why it refuses a file in the body, which `raise_for_status` drops,
    # leaving the signed URL in the message
    if not response.ok:
        raise GraphQLError(
            f"Uploading {file_path.name} failed with {response.status_code}: {response.text[:500]}"
        )
    return {"fileId": upload.file_id, "fileName": file_path.name, "fileMimeType": mime_type}


def _with_uploaded_files(
    api: GraphQLApi,
    http_client: HttpClient,
    project_id: str,
    asset_id: str,
    json_response: dict[str, Any],
) -> dict[str, Any]:
    """Upload the files a jsonResponse names by their path, and put their answers in place.

    A job answered with a bare string is a file job naming a local file: no other job is
    answered so. An answer that already holds a `fileId` is left as it is, so a label read from
    Kili can be created again.
    """

    def with_files(jobs: dict[str, Any]) -> dict[str, Any]:
        return {
            job_name: upload_annotation_file(api, http_client, project_id, asset_id, Path(answer))
            if isinstance(answer, str)
            else answer
            for job_name, answer in jobs.items()
        }

    # the other keys of the jsonResponse of a video are frame numbers: a file has no frame
    asset_level = json_response.get(ASSET_LEVEL_KEY)
    if isinstance(asset_level, dict):
        return {**json_response, ASSET_LEVEL_KEY: with_files(asset_level)}
    return with_files(json_response)


def _llm_static_jobs(
    api: GraphQLApi, project_id: str, json_responses: Sequence[dict[str, Any]]
) -> Optional[dict[str, Any]]:
    """The jobs of the project, when it is an LLM static one given labels grouped by level."""
    if not any(is_llm_label(json_response) for json_response in json_responses):
        return None
    project = get_project_interface(api, project_id)
    if project.input_type != InputType.LLM_STATIC:
        return None
    return project.json_interface.get("jobs", {})


def _labels_data(
    api: GraphQLApi,
    http_client: HttpClient,
    project_id: str,
    asset_ids: Sequence[str],
    asset_names: Sequence[str],
    json_responses: Sequence[dict[str, Any]],
    reviewed_label_ids: Optional[Sequence[str]],
    model_name: Optional[str],
) -> list[AppendLabelData]:
    """What the API takes for each label, the files their jsonResponse names being uploaded."""
    llm_jobs = _llm_static_jobs(api, project_id, json_responses)
    chat_items: dict[str, list[AssetChatItemsChatItems]] = {}
    labels_data: list[AppendLabelData] = []
    for asset_id, asset_name, json_response, reviewed_label_id in zip(
        asset_ids, asset_names, json_responses, reviewed_label_ids or repeat(None), strict=False
    ):
        annotations = None
        if llm_jobs is not None and is_llm_label(json_response):
            if asset_id not in chat_items:
                chat_items[asset_id] = api.operations.asset_chat_items(
                    ChatItemsWhere(asset_id=asset_id)
                ).chat_items
            try:
                annotations = to_llm_annotations(json_response, chat_items[asset_id], llm_jobs)
            except ValueError as error:
                raise ValueError(f"Label of asset '{asset_name}': {error}") from error
        labels_data.append(
            AppendLabelData(
                asset_id=asset_id,
                # a label of an LLM static project is its annotations
                json_response=json.dumps(
                    {}
                    if annotations is not None
                    else _with_uploaded_files(api, http_client, project_id, asset_id, json_response)
                ),
                model_name=model_name,
                referenced_label_id=reviewed_label_id,
                annotation_changes=(
                    None if annotations is None else AnnotationLocalChanges(creates=annotations)
                ),
            )
        )
    return labels_data


def append_labels(
    api: GraphQLApi,
    http_client: HttpClient,
    project_id: str,
    *,
    label_type: LabelType,
    json_responses: Optional[Sequence[dict[str, Any]]],
    asset_ids: Optional[Sequence[str]],
    external_ids: Optional[Sequence[str]],
    reviewed_label_ids: Optional[Sequence[str]] = None,
    model_name: Optional[str] = None,
    overwrite: bool = False,
    step_id: Optional[str] = None,
    step_name: Optional[str] = None,
    group_name: Optional[str] = None,
    disable_tqdm: Optional[bool],
) -> list[Label]:
    """Create one label per asset, in batches, and return the labels with their id and asset id.

    The assets are given by id, or by external id. A file a jsonResponse names by its path is
    uploaded, and a label grouped by level becomes annotations on an LLM static project.

    Raises:
        ValueError: the arguments do not go together, a step is not found, a label of an LLM
            static project does not fit its conversation, or the state of an asset does not
            let the user add a label to it.
        NotFound: an external id is the one of no asset of the project, or the project is not
            found.
        GraphQLError: the API refused a batch of labels, or the storage refused a file. For a
            batch, its message gives the position of the first label of that batch: the ones
            before it were created.
        MutationOutcomeUnknownError: a batch failed without telling whether it was applied.
            Its `index` is the position of the first label of that batch: the ones before it
            were created.
    """
    if not json_responses:
        raise ValueError(
            "json_response_array is empty, you must provide at least one label to upload"
        )
    arrays = (json_responses, asset_ids or None, external_ids or None, reviewed_label_ids)
    if len({len(array) for array in arrays if array is not None}) > 1:
        raise ValueError("All arrays should have the same length")
    check_model_name(label_type, model_name)
    has_step = check_step_arguments(step_id, step_name, group_name)

    ids = resolve_asset_ids(api, asset_ids or None, external_ids or None, project_id)
    if has_step:
        step_id = find_step_id(api, project_id, step_id, step_name, group_name)
    labels_data = _labels_data(
        api,
        http_client,
        project_id,
        ids,
        external_ids or ids,
        json_responses,
        reviewed_label_ids,
        model_name,
    )

    created: list[Label] = []
    sent = 0
    with tqdm(total=len(labels_data), desc="Adding labels", disable=disable_tqdm) as progress:
        for batch in mutation_batches(labels_data):
            data = AppendManyLabelsData(
                label_type=label_type, overwrite=overwrite, labels_data=batch, step_id=step_id
            )
            where = AssetWhere(
                id_in=[label.asset_id for label in batch], project=ProjectWhere(id=project_id)
            )
            try:
                result = api.operations.append_many_labels(
                    data, where, timeout=APPEND_TIMEOUT_SECONDS
                )
            except MutationOutcomeUnknownError as err:
                raise err.at_index(sent) from err.cause
            except GraphQLError as err:
                message = lock_error_message(err)
                if message is None:
                    raise refused_at(err, sent) from err
                if sent:
                    message += f" The first {sent} labels of the call were created."
                raise ValueError(message) from err
            created.extend(
                Label.model_validate(label, from_attributes=True)
                for label in result.append_many_labels or []
            )
            sent += len(batch)
            progress.update(len(batch))
    return created
