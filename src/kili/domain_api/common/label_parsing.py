"""Labels read as objects that know the jobs of their project."""

from collections.abc import Iterable
from typing import Any, cast

from kili.domain.project import InputType
from kili.domain_api.common.project_info import get_project_interface
from kili.domain_api.graphql.api import GraphQLApi
from kili.utils.labels.parsing import ParsedLabel


def parse_json_responses(
    api: GraphQLApi, project_id: str, json_responses: Iterable[dict[str, Any]]
) -> list[ParsedLabel]:
    """Parse the jsonResponse of labels of a project, whose ontology is read once.

    Each parsed label holds its jsonResponse and nothing else of its label.

    Raises:
        NotFound: the project does not exist, or the user cannot see it.
    """
    project = get_project_interface(api, project_id)
    json_interface = {"jobs": project.json_interface.get("jobs", {})}
    # the parser names the input types as the API does
    input_type = cast(InputType, project.input_type.value)
    return [
        ParsedLabel({"jsonResponse": json_response}, json_interface, input_type)
        for json_response in json_responses
    ]
