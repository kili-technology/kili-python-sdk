"""Projects domain namespace for the Kili Python SDK."""

import json
from collections.abc import Iterator, Sequence
from functools import cached_property
from typing import Any, List, Optional, TypedDict, TypeVar, Union, overload

from typeguard import typechecked

from kili.domain_api.base import DomainNamespace
from kili.domain_api.common.listing import list_objects, read_objects, resolve_selection
from kili.domain_api.common.project_copy import copy_project
from kili.domain_api.common.project_creation import create_project
from kili.domain_api.common.project_results import project_returned
from kili.domain_api.common.tag_ids import tag_ids_of_labels
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.custom_fields import (
    ProjectFields,
    ProjectSelector,
    ProjectUserFields,
    UserFields,
)
from kili.domain_api.graphql.generated.custom_queries import Query
from kili.domain_api.graphql.generated.enums import ComplianceTag, DemoProjectType, InputType
from kili.domain_api.graphql.generated.fragments import Project
from kili.domain_api.graphql.generated.input_types import (
    ProjectData,
    ProjectWhere,
    UpdateProjectAnonymizationInput,
)
from kili.domain_api.graphql.generated.views import ProjectView
from kili.domain_api.project_users import ProjectUsersNamespace
from kili.domain_api.project_workflow import ProjectWorkflowNamespace

__all__ = ["DEFAULT_PROJECT_FIELDS", "ProjectFilter", "ProjectsNamespace"]

ProjectViewT = TypeVar("ProjectViewT", bound=ProjectView)

DEFAULT_PROJECT_FIELDS: tuple[ProjectSelector, ...] = (
    ProjectFields.id,
    ProjectFields.title,
    ProjectFields.input_type,
    ProjectFields.json_interface,
    ProjectFields.consensus_tot_coverage,
    ProjectFields.min_consensus_size,
    ProjectFields.review_coverage,
    ProjectFields.roles().fields(
        ProjectUserFields.id,
        ProjectUserFields.role,
        ProjectUserFields.user().fields(UserFields.id, UserFields.email),
    ),
)

# what a metadata property is given when it does not say
METADATA_PROPERTY_DEFAULTS = {
    "filterable": True,
    "type": "string",
    "visibleByLabeler": True,
    "visibleByReviewer": True,
}


class ProjectFilter(TypedDict, total=False):
    """The projects to keep.

    Attributes:
        archived: `True` keeps the archived projects only, `False` the ones that are not.
        deleted: `True` also returns the deleted projects.
        organization_id: id of the organization the projects belong to.
        project_id: id of the project to return.
        search_query: PostgreSQL ILIKE pattern the title or the description of the projects
            match: `%` stands for any text.
        starred: `True` keeps the projects you starred only, `False` the ones you did not.
        tags_in: labels of tags: the projects that have one of them at least are kept.
        updated_at_gte: keeps the projects whose labels changed at this date or after.
            Formatted string: "YYYY-MM-DD".
        updated_at_lte: keeps the projects whose labels changed at this date or before.
            Formatted string: "YYYY-MM-DD".
    """

    archived: Optional[bool]
    deleted: Optional[bool]
    organization_id: Optional[str]
    project_id: Optional[str]
    search_query: Optional[str]
    starred: Optional[bool]
    tags_in: Optional[Sequence[str]]
    updated_at_gte: Optional[str]
    updated_at_lte: Optional[str]


def _project_where(api: GraphQLApi, options: Optional[ProjectFilter]) -> ProjectWhere:
    """The filter the API takes: the labels of `tags_in` are looked up, to give tag ids."""
    options = options or {}
    tags_in = options.get("tags_in")
    return ProjectWhere(
        id=options.get("project_id"),
        archived=options.get("archived"),
        deleted=options.get("deleted"),
        organization_id=options.get("organization_id"),
        search_query=options.get("search_query"),
        starred=options.get("starred"),
        tag_ids=tag_ids_of_labels(api, tags_in) if tags_in else None,
        updated_at_gte=options.get("updated_at_gte"),
        updated_at_lte=options.get("updated_at_lte"),
    )


def _set_archived(api: GraphQLApi, project_id: str, *, archived: bool) -> Project:
    result = api.operations.set_project_archived(
        ProjectData(archived=archived), ProjectWhere(id=project_id)
    ).update_properties_in_project
    return Project.model_validate(project_returned(result, project_id), from_attributes=True)


class ProjectsNamespace(DomainNamespace):
    """The projects: their creation, their settings and their copy.

    The members of a project are in `kili.projects.users`, and its workflow, with its steps and
    their assignees, in `kili.projects.workflow`.

    Examples:
        >>> kili = Kili()
        >>> projects = kili.projects.list(filter={"archived": False})
        >>> project = kili.projects.create(
        ...     title="My project",
        ...     input_type=InputType.IMAGE,
        ...     json_interface={"jobs": {}},
        ... )
        >>> kili.projects.update_info(project_id=project.id, description="Cats and dogs")
        >>> kili.projects.archive(project_id=project.id)
    """

    def __init__(self, client) -> None:
        """Initialize the projects namespace.

        Args:
            client: The Kili client instance
        """
        super().__init__(client, "projects")

    @cached_property
    def users(self) -> ProjectUsersNamespace:
        """The members of a project: `kili.projects.users`."""
        return ProjectUsersNamespace(self._client)

    @cached_property
    def workflow(self) -> ProjectWorkflowNamespace:
        """The workflow of a project, its steps and their assignees: `kili.projects.workflow`."""
        return ProjectWorkflowNamespace(self._client)

    @overload
    def list(
        self,
        *,
        fields: Optional[Sequence[ProjectSelector]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[ProjectFilter] = None,
    ) -> list[Project]:
        ...

    @overload
    def list(
        self,
        *,
        view: type[ProjectViewT],
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[ProjectFilter] = None,
    ) -> List[ProjectViewT]:
        ...

    @typechecked
    def list(
        self,
        *,
        fields: Optional[Sequence[ProjectSelector]] = None,
        view: Optional[type[ProjectViewT]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[ProjectFilter] = None,
    ) -> Union[List[Project], List[ProjectViewT]]:
        """Get the projects that match a set of criteria.

        Args:
            fields: The fields to fetch, among `ProjectFields`. By default: the id, the title,
                the input type, the interface, the consensus and review settings, and the
                members with their id, their role and the id and the email of their user.
            view: A view of the projects, which lists the fields to fetch: the projects are
                returned as instances of it. Exclusive with `fields`.
            first: Maximum number of projects to return.
            skip: Number of projects to skip (they are ordered by their date of creation).
            disable_tqdm: If `True`, the progress bar will be disabled.
            filter: The projects to keep. See `ProjectFilter`.

        Returns:
            The projects, with the fields asked for. Reading another field raises
            `FieldNotSelectedError`.

        Raises:
            ValueError: a label of `tags_in` is the label of no tag of the organization, or of
                several.

        Examples:
            >>> projects = kili.projects.list()
            >>> [(project.id, project.title) for project in projects]

            >>> # The archived projects, with their number of assets
            >>> projects = kili.projects.list(
            ...     filter={"archived": True},
            ...     fields=[ProjectFields.id, ProjectFields.title, ProjectFields.number_of_assets],
            ... )

            >>> # The projects whose title or description starts with "Invoices"
            >>> projects = kili.projects.list(filter={"search_query": "Invoices%"})
        """
        where = _project_where(self._api, filter)
        selection = resolve_selection(fields, view, DEFAULT_PROJECT_FIELDS)
        rows = self._api.paginate(
            Query.projects(where=where, first=0, skip=0).fields(*selection),
            "projects",
            first=first,
            skip=skip,
            count=lambda: self._api.operations.count_projects(where).count_projects,
            disable_tqdm=self._disable_tqdm(disable_tqdm),
            description="Retrieving projects",
        )
        return list_objects(rows, Project, view)

    @overload
    def list_as_generator(
        self,
        *,
        fields: Optional[Sequence[ProjectSelector]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[ProjectFilter] = None,
    ) -> Iterator[Project]:
        ...

    @overload
    def list_as_generator(
        self,
        *,
        view: type[ProjectViewT],
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[ProjectFilter] = None,
    ) -> Iterator[ProjectViewT]:
        ...

    @typechecked
    def list_as_generator(
        self,
        *,
        fields: Optional[Sequence[ProjectSelector]] = None,
        view: Optional[type[ProjectViewT]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[ProjectFilter] = None,
    ) -> Union[Iterator[Project], Iterator[ProjectViewT]]:
        """Iterate over the projects that match a set of criteria.

        The projects are fetched page after page, as the iteration goes: nothing is requested
        before the first one is read, apart from the tags `tags_in` names.

        Args:
            fields: The fields to fetch, among `ProjectFields`. By default: the id, the title,
                the input type, the interface, the consensus and review settings, and the
                members with their id, their role and the id and the email of their user.
            view: A view of the projects, which lists the fields to fetch: the projects are
                returned as instances of it. Exclusive with `fields`.
            first: Maximum number of projects to return.
            skip: Number of projects to skip (they are ordered by their date of creation).
            filter: The projects to keep. See `ProjectFilter`.

        Returns:
            An iterator over the projects, with the fields asked for.

        Raises:
            ValueError: a label of `tags_in` is the label of no tag of the organization, or of
                several.

        Examples:
            >>> for project in kili.projects.list_as_generator(filter={"archived": False}):
            ...     print(project.title)
        """
        where = _project_where(self._api, filter)
        selection = resolve_selection(fields, view, DEFAULT_PROJECT_FIELDS)
        rows = self._api.paginate(
            Query.projects(where=where, first=0, skip=0).fields(*selection),
            "projects",
            first=first,
            skip=skip,
        )
        return read_objects(rows, Project, view)

    @typechecked
    def count(self, filter: Optional[ProjectFilter] = None) -> int:
        """Count the projects that match a set of criteria.

        Args:
            filter: The projects to count. See `ProjectFilter`.

        Returns:
            The number of projects that match.

        Raises:
            ValueError: a label of `tags_in` is the label of no tag of the organization, or of
                several.

        Examples:
            >>> kili.projects.count()
            >>> kili.projects.count(filter={"archived": False, "tags_in": ["production"]})
        """
        return self._api.operations.count_projects(_project_where(self._api, filter)).count_projects

    @typechecked
    def create(
        self,
        title: str,
        description: str = "",
        input_type: Optional[InputType] = None,
        json_interface: Optional[dict[str, Any]] = None,
        project_id: Optional[str] = None,
        tags: Optional[Sequence[str]] = None,
        compliance_tags: Optional[Sequence[ComplianceTag]] = None,
        from_demo_project: Optional[DemoProjectType] = None,
        pixel_labeling: bool = False,
    ) -> Project:
        """Create a project.

        A project is created from its `input_type` and its `json_interface`, from a demo
        project, or with the settings of an existing project: `project_id`. The latter takes
        the input type, the interface, the labeling mode, the instructions and the tags of
        that project, and none of its members, assets or labels: see `copy` for those.

        Args:
            title: Title of the project.
            description: Description of the project.
            input_type: Type of the assets of the project.
            json_interface: The interface of the project: its jobs, and what labelers are
                asked in them.
            project_id: Id of the project to take the settings of. Exclusive with `input_type`,
                `json_interface` and `from_demo_project`.
            tags: Labels of the tags to give the project. The tags must exist in the
                organization: a label that is the label of no tag, or of several, raises a
                `ValueError` before the project is created.
            compliance_tags: Compliance tags of the project: they say how sensitive its data
                is, and the legal constraints on it.
            from_demo_project: The demo project to create the project from.
            pixel_labeling: `GEOSPATIAL` projects only. Label the images in their own sensor
                pixel grid, with no reprojection: annotations are stored and exported in pixel
                coordinates, and geographic coordinates come from your pixel-to-geo conversion
                service. It can only be set at creation time, and cannot be combined with
                `project_id` or `from_demo_project`.

        Returns:
            The project created, with its `id`.

        Raises:
            ValueError: the arguments do not go together, or a tag is not found.
            NotFound: the project `project_id` names does not exist, or you do not have access
                to it.

        Examples:
            >>> project = kili.projects.create(
            ...     title="Example",
            ...     input_type=InputType.IMAGE,
            ...     json_interface={"jobs": {}},
            ...     tags=["production"],
            ... )
            >>> project.id

            >>> # A project with the interface and the instructions of another one
            >>> kili.projects.create(title="Example 2", project_id=project.id)
        """
        new_project_id = create_project(
            self._api,
            title=title,
            description=description,
            input_type=input_type,
            json_interface=json_interface,
            project_id=project_id,
            tags=tags,
            compliance_tags=compliance_tags,
            from_demo_project=from_demo_project,
            pixel_labeling=pixel_labeling,
        )
        return Project.model_validate({"id": new_project_id})

    @typechecked
    def update_info(
        self,
        project_id: str,
        description: Optional[str] = None,
        title: Optional[str] = None,
        instructions: Optional[str] = None,
    ) -> Project:
        """Change the title, the description or the instructions of a project.

        Args:
            project_id: Id of the project.
            description: The new description of the project.
            title: The new title of the project.
            instructions: The new instructions of the project.

        Returns:
            The project, with its `id`, `title`, `description` and `instructions`.

        Raises:
            ValueError: nothing to change is given.

        Examples:
            >>> project = kili.projects.update_info(
            ...     project_id="my_project",
            ...     title="New title",
            ...     description="Updated description",
            ... )
            >>> project.title
        """
        if description is None and title is None and instructions is None:
            raise ValueError("Nothing to update: give `description`, `title` or `instructions`.")
        result = self._api.operations.update_project_info(
            ProjectData(title=title, description=description, instructions=instructions),
            ProjectWhere(id=project_id),
        ).update_properties_in_project
        return Project.model_validate(project_returned(result, project_id), from_attributes=True)

    @typechecked
    def update_interface(self, project_id: str, json_interface: dict[str, Any]) -> Project:
        """Replace the interface of a project.

        Args:
            project_id: Id of the project.
            json_interface: The new interface of the project: its jobs, and what labelers are
                asked in them.

        Returns:
            The project, with its `id` and its `json_interface`.

        Examples:
            >>> project = kili.projects.update_interface(
            ...     project_id="my_project", json_interface={"jobs": {}}
            ... )
            >>> project.json_interface
        """
        result = self._api.operations.update_project_interface(
            ProjectData(json_interface=json.dumps(json_interface)), ProjectWhere(id=project_id)
        ).update_properties_in_project
        return Project.model_validate(project_returned(result, project_id), from_attributes=True)

    @typechecked
    def update_workflow_settings(
        self,
        project_id: str,
        can_navigate_between_assets: Optional[bool] = None,
        can_skip_asset: Optional[bool] = None,
        should_auto_assign: Optional[bool] = None,
    ) -> Project:
        """Change what labelers may do in the labeling interface of a project.

        The steps of the workflow and their assignees are in `kili.projects.workflow`.

        Args:
            project_id: Id of the project.
            can_navigate_between_assets: Whether the labeling interface shows the buttons to
                go to the next and to the previous asset.
            can_skip_asset: Whether the labeling interface shows the button to skip an asset.
            should_auto_assign: Whether assets are assigned to users on their own when they
                start labeling.

        Returns:
            The project, with its `id`, `can_navigate_between_assets`, `can_skip_asset` and
            `should_auto_assign`.

        Raises:
            ValueError: nothing to change is given.

        Examples:
            >>> kili.projects.update_workflow_settings(
            ...     project_id="my_project", should_auto_assign=True, can_skip_asset=False
            ... )
        """
        settings = (can_navigate_between_assets, can_skip_asset, should_auto_assign)
        if all(setting is None for setting in settings):
            raise ValueError(
                "Nothing to update: give `can_navigate_between_assets`, `can_skip_asset` or"
                " `should_auto_assign`."
            )
        result = self._api.operations.update_project_workflow_settings(
            ProjectData(
                can_navigate_between_assets=can_navigate_between_assets,
                can_skip_asset=can_skip_asset,
                should_auto_assign=should_auto_assign,
            ),
            ProjectWhere(id=project_id),
        ).update_properties_in_project
        return Project.model_validate(project_returned(result, project_id), from_attributes=True)

    @typechecked
    def update_metadata_properties(
        self, project_id: str, metadata_properties: dict[str, dict[str, Any]]
    ) -> Project:
        """Replace the properties of the metadata of the assets of a project.

        They say, for each key of the metadata of the assets, how the interface treats it.

        Args:
            project_id: Id of the project.
            metadata_properties: For each metadata key, its properties, with the names the API
                gives them: `type` (`"string"` by default; `"number"`, `"date"`...),
                `filterable`, `visibleByLabeler` and `visibleByReviewer` (all `True` by
                default).

        Returns:
            The project, with its `id` and its `metadata_properties`.

        Examples:
            >>> project = kili.projects.update_metadata_properties(
            ...     project_id="my_project",
            ...     metadata_properties={
            ...         "customer": {},
            ...         "price": {"type": "number", "visibleByLabeler": False},
            ...     },
            ... )
            >>> project.metadata_properties["customer"]["type"]
            'string'
        """
        properties = {
            key: {**METADATA_PROPERTY_DEFAULTS, **value}
            for key, value in metadata_properties.items()
        }
        result = self._api.operations.update_project_metadata_properties(
            ProjectData(metadata_properties=properties), ProjectWhere(id=project_id)
        ).update_properties_in_project
        return Project.model_validate(project_returned(result, project_id), from_attributes=True)

    @typechecked
    def update_privacy_settings(
        self,
        project_id: str,
        compliance_tags: Optional[Sequence[ComplianceTag]] = None,
        should_anonymize: Optional[bool] = None,
    ) -> Project:
        """Change the compliance tags of a project, or whether its labelers are anonymized.

        Args:
            project_id: Id of the project.
            compliance_tags: The new compliance tags of the project: they say how sensitive
                its data is, and the legal constraints on it. An empty list removes them.
            should_anonymize: Whether the names of the labelers are hidden.

        Returns:
            The project, with its `id`, and with `is_anonymized` and `compliance_tags` for the
            ones that were given.

        Raises:
            ValueError: nothing to change is given.

        Examples:
            >>> project = kili.projects.update_privacy_settings(
            ...     project_id="my_project",
            ...     compliance_tags=[ComplianceTag.PHI],
            ...     should_anonymize=True,
            ... )
            >>> project.is_anonymized
            True
        """
        if compliance_tags is None and should_anonymize is None:
            raise ValueError("Nothing to update: give `compliance_tags` or `should_anonymize`.")
        project: dict[str, object] = {"id": project_id}
        if should_anonymize is not None:
            project["is_anonymized"] = self._api.operations.update_project_anonymization(
                UpdateProjectAnonymizationInput(id=project_id, should_anonymize=should_anonymize)
            ).update_project_anonymization.is_anonymized
        if compliance_tags is not None:
            result = self._api.operations.update_project_compliance_tags(
                ProjectData(compliance_tags=list(compliance_tags)), ProjectWhere(id=project_id)
            ).update_properties_in_project
            project["compliance_tags"] = project_returned(result, project_id).compliance_tags
        return Project.model_validate(project)

    @typechecked
    def archive(self, project_id: str) -> Project:
        """Archive a project.

        Args:
            project_id: Id of the project.

        Returns:
            The project, with its `id` and the date it was archived at, `archived_at`.

        Examples:
            >>> kili.projects.archive(project_id="my_project")
        """
        return _set_archived(self._api, project_id, archived=True)

    @typechecked
    def unarchive(self, project_id: str) -> Project:
        """Take a project out of the archives.

        Args:
            project_id: Id of the project.

        Returns:
            The project, with its `id` and `archived_at`, which is `None`.

        Examples:
            >>> kili.projects.unarchive(project_id="my_project")
        """
        return _set_archived(self._api, project_id, archived=False)

    @typechecked
    def copy(
        self,
        from_project_id: str,
        title: Optional[str] = None,
        description: Optional[str] = None,
        copy_members: bool = True,
        copy_assets: bool = False,
        copy_labels: bool = False,
        disable_tqdm: Optional[bool] = None,
    ) -> Project:
        """Create a project that is the copy of another one.

        The copy has the interface, the quality settings and the workflow of the project, and
        on demand its members, its assets and its labels.

        A project whose assets are LLM conversations cannot be copied, nor the assets of a
        project that come from a cloud storage, nor the labels of a project on the legacy
        workflow.

        Args:
            from_project_id: Id of the project to copy.
            title: Title of the copy. By default, the title of the project followed by
                `(copy)`, or by `(copy 1)`, `(copy 2)`... when that title is taken.
            description: Description of the copy. By default, the one the API gives it.
            copy_members: Whether to copy the members of the project.
            copy_assets: Whether to copy the assets of the project.
            copy_labels: Whether to copy the labels of the project, which takes copying its
                assets and its members too.
            disable_tqdm: If `True`, the progress bar of the copy of the labels will be
                disabled.

        Returns:
            The copy, with its `id`, its `title` and its `description`.

        Raises:
            ValueError: `copy_labels` is set without `copy_assets` or without `copy_members`.
            NotFound: the project does not exist, or you do not have access to it.
            NotImplementedError: the project, its assets or its labels cannot be copied.

        Examples:
            >>> copy = kili.projects.copy(from_project_id="my_project")
            >>> copy.id, copy.title

            >>> # With the assets and the labels
            >>> kili.projects.copy(
            ...     from_project_id="my_project",
            ...     title="My project, second round",
            ...     copy_assets=True,
            ...     copy_labels=True,
            ... )
        """
        return copy_project(
            self._api,
            from_project_id,
            title=title,
            description=description,
            copy_members=copy_members,
            copy_assets=copy_assets,
            copy_labels=copy_labels,
            disable_tqdm=self._disable_tqdm(disable_tqdm),
        )

    @typechecked
    def delete(self, project_id: str) -> str:
        """Delete a project, with its assets and its labels, for good.

        The deletion goes on in the background once the call returns.

        Args:
            project_id: Id of the project.

        Returns:
            The id of the project being deleted.

        Examples:
            >>> kili.projects.delete(project_id="my_project")
        """
        return self._api.operations.delete_project(
            ProjectWhere(id=project_id)
        ).delete_project_asynchronously
