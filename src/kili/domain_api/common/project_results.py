"""What the mutations on a project answer."""

from typing import Optional, TypeVar

from kili.exceptions import NotFound

ResultT = TypeVar("ResultT")


def project_returned(result: Optional[ResultT], project_id: str) -> ResultT:
    """The project a mutation returned.

    Raises:
        NotFound: the mutation returned no project.
    """
    if result is None:
        raise NotFound(f"project ID: {project_id}. The API returned no project.")
    return result
