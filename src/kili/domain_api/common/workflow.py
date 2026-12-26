"""The steps of a project's workflow, as the filters of several namespaces name them."""

from collections.abc import Sequence
from typing import Optional

from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.enums import WorkflowVersion
from kili.domain_api.graphql.generated.input_types import ProjectWhere
from kili.domain_api.graphql.generated.project_steps import ProjectStepsProjectsSteps
from kili.exceptions import NotFound


def get_project_steps(
    api: GraphQLApi, project_id: str
) -> tuple[list[ProjectStepsProjectsSteps], Optional[WorkflowVersion]]:
    """The current steps of a project, with the version of its workflow.

    Raises:
        NotFound: the API returns no project for this id.
        GraphQLError: the API refuses the request. Recent versions of Kili answer `[notFound]`
            themselves for a project that does not exist, or that the user cannot see.
    """
    projects = api.operations.project_steps(ProjectWhere(id=project_id)).projects
    if not projects:
        raise NotFound(
            f"project ID: {project_id}. The project does not exist or you do not have access to it."
        )
    return projects[0].steps, projects[0].workflow_version


def step_ids_of_names(
    steps: Sequence[ProjectStepsProjectsSteps],
    step_names: Sequence[str],
    unknown_name_hint: str = "",
) -> list[str]:
    """The ids of the steps bearing one of the names, in the order of the project's steps.

    Raises:
        ValueError: a name is the name of no step.
    """
    known_names = {step.name for step in steps}
    unmatched_names = [name for name in step_names if name not in known_names]
    if unmatched_names:
        raise ValueError(
            f"The following step names match no current step of the project: {unmatched_names}."
            f"{unknown_name_hint}"
        )
    return [step.id for step in steps if step.name in step_names]
