"""Creating a project: from scratch, from a demo project, or with the settings of another one."""

import json
import time
import warnings
from collections.abc import Iterable, Sequence
from typing import Any, Optional

from kili.domain_api.common.tag_ids import tag_ids_of_labels
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.enums import ComplianceTag, DemoProjectType, InputType
from kili.domain_api.graphql.generated.input_types import (
    CheckedTagData,
    CreateProjectData,
    ProjectData,
    ProjectWhere,
)
from kili.domain_api.graphql.generated.project_template import ProjectTemplateProjects
from kili.exceptions import NotFound

# the labeling CRS of a geospatial project labeled in the pixel grid of its images
PIXEL_LABELING_CRS_CODE = "PIXEL"

# how long a project just created is waited for, and the time between two reads, in seconds
READABLE_TIMEOUT = 60
READABLE_POLL_INTERVAL = 1

# the frames from the warning about a tag that is not copied up to the caller of `projects.create`
CALLER_OF_CREATE = 5


def validate_creation(
    *,
    input_type: Optional[InputType],
    json_interface: Optional[dict[str, Any]],
    project_id: Optional[str],
    from_demo_project: Optional[DemoProjectType],
    pixel_labeling: bool,
) -> None:
    """Raise when the arguments of a creation do not go together.

    Raises:
        ValueError: the labeling in pixels is asked on a project that cannot have it, the
            project to take the settings of is given with settings, or neither the settings
            nor where to take them from are given.
    """
    if pixel_labeling:
        # The mode can only be set at creation: a project created without it cannot be repaired.
        if project_id is not None:
            raise ValueError(
                "`pixel_labeling` cannot be set when copying a project: the copy keeps"
                " the labeling mode of the project it is copied from."
            )
        if from_demo_project is not None:
            raise ValueError(
                "`pixel_labeling` cannot be set when creating a project from a demo project:"
                " none of them is geospatial."
            )
        if input_type != InputType.GEOSPATIAL:
            raise ValueError("`pixel_labeling` is only available for `GEOSPATIAL` projects.")
    if project_id is not None:
        if input_type is not None or json_interface is not None or from_demo_project is not None:
            raise ValueError(
                "Arguments `input_type`, `json_interface` and `from_demo_project` cannot be set"
                " with `project_id`: the project takes the input type and the interface of the"
                " project it is copied from."
            )
    elif from_demo_project is None and (input_type is None or json_interface is None):
        raise ValueError(
            "Arguments `input_type` and `json_interface` must be set if neither "
            "`from_demo_project` nor `project_id` is provided."
        )


def create_project(
    api: GraphQLApi,
    *,
    title: str,
    description: str,
    input_type: Optional[InputType],
    json_interface: Optional[dict[str, Any]],
    project_id: Optional[str],
    tags: Optional[Sequence[str]],
    compliance_tags: Optional[Sequence[ComplianceTag]],
    from_demo_project: Optional[DemoProjectType],
    pixel_labeling: bool,
) -> str:
    """Create a project, wait until it can be read, tag it, and return its id.

    With `project_id`, the project takes the input type, the interface, the labeling mode, the
    instructions and the tags of that project. The tags given by their label are found before
    anything is created.

    Raises:
        ValueError: the arguments do not go together, or a tag label is the label of no tag of
            the organization, or of several.
        NotFound: the project to take the settings of is not found, or the project created
            cannot be read after a minute.
    """
    validate_creation(
        input_type=input_type,
        json_interface=json_interface,
        project_id=project_id,
        from_demo_project=from_demo_project,
        pixel_labeling=pixel_labeling,
    )
    tag_ids = tag_ids_of_labels(api, tags) if tags else []

    instructions = None
    encoded_interface = None if json_interface is None else json.dumps(json_interface)
    if project_id is not None:
        template = _project_template(api, project_id)
        input_type = template.input_type
        encoded_interface = template.json_interface
        pixel_labeling = (template.geospatial_settings or {}).get(
            "labelingCRSCode"
        ) == PIXEL_LABELING_CRS_CODE
        instructions = template.instructions
        tag_ids = [*_copiable_tag_ids(api, project_id), *tag_ids]

    created = api.operations.create_project(
        CreateProjectData(
            title=title,
            description=description,
            input_type=input_type,
            json_interface=encoded_interface,
            from_demo_project=from_demo_project,
            compliance_tags=list(compliance_tags) if compliance_tags else None,
            # sent only when asked: an API that does not know the mode yet would refuse it
            pixel_labeling=True if pixel_labeling else None,
        )
    ).create_project
    if created is None:
        raise NotFound(f"project {title}: the API returned no project for its creation.")
    new_project_id = created.id
    _wait_until_readable(api, new_project_id)

    if instructions:
        api.operations.update_project_info(
            ProjectData(instructions=instructions), ProjectWhere(id=new_project_id)
        )
    _assign_tags(api, new_project_id, tag_ids)
    return new_project_id


def _project_template(api: GraphQLApi, project_id: str) -> ProjectTemplateProjects:
    """What a project created from another one takes of it.

    Raises NotFound without it.
    """
    projects = api.operations.project_template(ProjectWhere(id=project_id)).projects
    if not projects:
        raise NotFound(
            f"project ID: {project_id}. The project does not exist or you do not have access to it."
        )
    return projects[0]


def _copiable_tag_ids(api: GraphQLApi, project_id: str) -> list[str]:
    """The ids of the tags of a project that are tags of the organization of the user.

    The project may belong to another organization: its tags cannot be given to a project of
    this one, and a warning names them.
    """
    project_tags = api.operations.project_tags(project_id).list_tags_by_project
    if not project_tags:
        return []
    organization_tag_ids = {tag.id for tag in api.operations.organization_tags().list_tags_by_org}
    tag_ids: list[str] = []
    for tag in project_tags:
        if tag.id in organization_tag_ids:
            tag_ids.append(tag.id)
        else:
            warnings.warn(
                f"Tag {tag.id} doesn't belong to your organization and was not copied.",
                stacklevel=CALLER_OF_CREATE,
            )
    return tag_ids


def _wait_until_readable(api: GraphQLApi, project_id: str) -> None:
    """Wait for a project just created: it cannot be read at once. Raises NotFound in the end."""
    deadline = time.monotonic() + READABLE_TIMEOUT
    while not api.operations.project_is_readable(ProjectWhere(id=project_id)).projects:
        if time.monotonic() >= deadline:
            raise NotFound(
                f"project ID: {project_id}. The project was created, and could not be read"
                f" {READABLE_TIMEOUT} seconds later."
            )
        time.sleep(READABLE_POLL_INTERVAL)


def _assign_tags(api: GraphQLApi, project_id: str, tag_ids: Iterable[str]) -> None:
    """Give a project that has no tag yet each of the tags, once."""
    for tag_id in dict.fromkeys(tag_ids):
        api.operations.assign_tag(CheckedTagData(project_id=project_id, tag_id=tag_id))
