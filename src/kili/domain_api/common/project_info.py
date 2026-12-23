"""What several namespaces need to know of a project before they act on it."""

import json
from typing import Any, NamedTuple

from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.enums import InputType
from kili.domain_api.graphql.generated.input_types import ProjectWhere
from kili.exceptions import NotFound


class ProjectInterface(NamedTuple):
    """The type of the assets of a project, and its ontology."""

    input_type: InputType
    json_interface: dict[str, Any]


def get_project_interface(api: GraphQLApi, project_id: str) -> ProjectInterface:
    """The input type and the ontology of a project.

    Raises:
        NotFound: the API returns no project for this id.
        GraphQLError: the API refuses the request. Recent versions of Kili answer `[notFound]`
            themselves for a project that does not exist, or that the user cannot see.
    """
    projects = api.operations.project_interface(ProjectWhere(id=project_id)).projects
    if not projects:
        raise NotFound(
            f"project ID: {project_id}. The project does not exist or you do not have access to it."
        )
    project = projects[0]
    return ProjectInterface(
        input_type=project.input_type,
        json_interface=json.loads(project.json_interface) if project.json_interface else {},
    )
