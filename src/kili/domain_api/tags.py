"""Tags domain namespace for the Kili Python SDK."""

from collections.abc import Sequence
from typing import List, Optional, TypeVar, Union, overload

from typeguard import typechecked

from kili.domain.types import ListOrTuple
from kili.domain_api.base import DomainNamespace
from kili.domain_api.common.arguments import one_or_several
from kili.domain_api.common.listing import list_objects, resolve_selection
from kili.domain_api.common.tag_ids import tag_ids_of_labels
from kili.domain_api.graphql.generated.custom_fields import TagFields, TagSelector
from kili.domain_api.graphql.generated.custom_queries import Query
from kili.domain_api.graphql.generated.fragments import Tag
from kili.domain_api.graphql.generated.input_types import CheckedTagData, TagData, UpdateTagData
from kili.domain_api.graphql.generated.views import TagView
from kili.exceptions import MutationOutcomeUnknownError
from kili.utils.tqdm import tqdm

__all__ = ["DEFAULT_TAG_FIELDS", "TagsNamespace"]

TagViewT = TypeVar("TagViewT", bound=TagView)

DEFAULT_TAG_FIELDS: tuple[TagSelector, ...] = (
    TagFields.id,
    TagFields.organization_id,
    TagFields.label,
    TagFields.checked_for_projects,
)


def _each_once(tag_ids: Sequence[str]) -> list[tuple[int, str]]:
    """Each tag id once, with the position it is first given at."""
    first_positions: dict[str, int] = {}
    for position, tag_id in enumerate(tag_ids):
        first_positions.setdefault(tag_id, position)
    return [(position, tag_id) for tag_id, position in first_positions.items()]


class TagsNamespace(DomainNamespace):
    """The tags of your organization, and the projects they are assigned to.

    A tag belongs to the organization: every project of the organization can be given it. The
    methods name a tag by its label.

    Examples:
        >>> kili = Kili()
        >>> tag = kili.tags.create(name="important", color="#ff0000")
        >>> kili.tags.assign(project_id="my_project", tags=["important"])
        >>> kili.tags.list(project_id="my_project")
        >>> kili.tags.update(tag_name="important", new_name="urgent")
        >>> kili.tags.unassign(project_id="my_project", tag="urgent")
        >>> kili.tags.delete(tag_name="urgent")
    """

    def __init__(self, client) -> None:
        """Initialize the tags namespace.

        Args:
            client: The Kili client instance
        """
        super().__init__(client, "tags")

    @overload
    def list(
        self,
        project_id: Optional[str] = None,
        *,
        fields: Optional[Sequence[TagSelector]] = None,
    ) -> list[Tag]:
        ...

    @overload
    def list(self, project_id: Optional[str] = None, *, view: type[TagViewT]) -> List[TagViewT]:
        ...

    @typechecked
    def list(
        self,
        project_id: Optional[str] = None,
        *,
        fields: Optional[Sequence[TagSelector]] = None,
        view: Optional[type[TagViewT]] = None,
    ) -> Union[List[Tag], List[TagViewT]]:
        """Get the tags of your organization, or the ones assigned to a project.

        Args:
            project_id: Id of a project, to get the tags assigned to it. Without it, all the
                tags of the organization are returned.
            fields: The fields to fetch, among `TagFields`. By default: the id, the organization
                id, the label and the ids of the projects the tag is assigned to.
            view: A view of the tags, which lists the fields to fetch: the tags are returned as
                instances of it. Exclusive with `fields`.

        Returns:
            The tags, with the fields asked for. Reading another field raises
            `FieldNotSelectedError`.

        Examples:
            >>> tags = kili.tags.list()
            >>> tags[0].label

            >>> project_tags = kili.tags.list(project_id="my_project")

            >>> tags = kili.tags.list(fields=[TagFields.id, TagFields.label, TagFields.color])
        """
        selection = resolve_selection(fields, view, DEFAULT_TAG_FIELDS)
        root = (
            Query.list_tags_by_org()
            if project_id is None
            else Query.list_tags_by_project(project_id=project_id)
        )
        return list_objects(self._api.select(root.fields(*selection), "tags"), Tag, view)

    @typechecked
    def create(self, name: str, color: Optional[str] = None) -> Tag:
        """Create a tag in your organization.

        Every project of the organization can then be assigned it.

        Args:
            name: Label of the tag.
            color: Colour of the tag, as `#rrggbb`. Without it, Kili chooses one.

        Returns:
            The tag, with its `id`, `label` and `color`.

        Raises:
            GraphQLError: the organization already has a tag of this label, or the colour is
                not written as `#rrggbb`.

        Examples:
            >>> tag = kili.tags.create(name="reviewed")
            >>> tag = kili.tags.create(name="important", color="#ff0000")
            >>> tag.id
        """
        created = self._api.operations.create_tag(TagData(label=name, color=color)).create_tag
        return Tag.model_validate(created, from_attributes=True)

    @typechecked
    def update(self, tag_name: str, new_name: str) -> Tag:
        """Rename a tag of your organization, in all the projects it is assigned to.

        Args:
            tag_name: Current label of the tag.
            new_name: Its new label.

        Returns:
            The tag, with its `id`, `label` and `color`.

        Raises:
            ValueError: no tag of the organization, or several, have the label `tag_name`.
            GraphQLError: the organization already has a tag of the label `new_name`.

        Examples:
            >>> kili.tags.update(tag_name="important", new_name="urgent")
        """
        tag_id = tag_ids_of_labels(self._api, [tag_name])[0]
        result = self._api.operations.update_tag(tag_id, UpdateTagData(label=new_name))
        return Tag.model_validate(result.update_tag.updated_tag, from_attributes=True)

    @typechecked
    def delete(self, tag_name: str) -> None:
        """Delete a tag of your organization.

        The projects it is assigned to lose it.

        Args:
            tag_name: Label of the tag to delete.

        Raises:
            ValueError: no tag of the organization, or several, have this label.

        Examples:
            >>> kili.tags.delete(tag_name="unwanted")
        """
        self._api.operations.delete_tag(tag_ids_of_labels(self._api, [tag_name])[0])

    @typechecked
    def assign(
        self,
        project_id: str,
        tag: Optional[str] = None,
        tags: Optional[ListOrTuple[str]] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> List[Tag]:
        """Assign tags of your organization to a project.

        A tag the project already has is left as it is.

        Args:
            project_id: Id of the project.
            tag: Label of the tag to assign.
            tags: Labels of the tags to assign: give them or `tag`.
            disable_tqdm: If `True`, the progress bar will be disabled.

        Returns:
            The tags, one per label given and in the same order, with their `id` and `label`.

        Raises:
            ValueError: no tag is given, `tag` is given with `tags`, or a label is the one of
                no tag of the organization, or of several.
            MutationOutcomeUnknownError: a request failed without telling whether it was
                applied. Its `index` is the position, among the tags given, of the one it was
                sent for: the project has the ones before it.

        Examples:
            >>> kili.tags.assign(project_id="my_project", tag="important")
            >>> tags = kili.tags.assign(project_id="my_project", tags=["important", "reviewed"])
            >>> [tag.id for tag in tags]
        """
        labels = one_or_several(tag, tags, "tag", "tags")
        if labels is None:
            raise ValueError("Either `tag` or `tags` must be provided.")
        if len(labels) == 0:
            return []
        tag_ids = tag_ids_of_labels(self._api, labels)
        project_tags = self._api.operations.project_tags(project_id).list_tags_by_project
        already_assigned = {project_tag.id for project_tag in project_tags}
        to_assign = [
            (position, tag_id)
            for position, tag_id in _each_once(tag_ids)
            if tag_id not in already_assigned
        ]
        progress = tqdm(to_assign, desc="Tagging project", disable=self._disable_tqdm(disable_tqdm))
        for position, tag_id in progress:
            data = CheckedTagData(tag_id=tag_id, project_id=project_id)
            try:
                self._api.operations.assign_tag(data)
            except MutationOutcomeUnknownError as err:
                raise err.at_index(position) from err.cause
        return [Tag(id=tag_id, label=label) for tag_id, label in zip(tag_ids, labels, strict=False)]

    @typechecked
    def unassign(
        self,
        project_id: str,
        tag: Optional[str] = None,
        tags: Optional[ListOrTuple[str]] = None,
        all: bool = False,  # pylint: disable=redefined-builtin
        disable_tqdm: Optional[bool] = None,
    ) -> List[Tag]:
        """Remove tags from a project.

        The tags stay in the organization, and on its other projects.

        Args:
            project_id: Id of the project.
            tag: Label of the tag to remove.
            tags: Labels of the tags to remove: give them or `tag`.
            all: `True` removes every tag of the project. Exclusive with `tag` and `tags`.
            disable_tqdm: If `True`, the progress bar will be disabled.

        Returns:
            The tags removed, with their `id` and `label`: one per label given and in the same
            order, or every tag the project had with `all`.

        Raises:
            ValueError: none of `tag`, `tags` and `all` is given, `tag` is given with `tags`,
                or tags are given with `all`;
                a label is the one of no tag of the organization, or of several; or a tag is
                not assigned to the project, in which case no tag is removed.
            MutationOutcomeUnknownError: a request failed without telling whether it was
                applied. Its `index` is the position, among the tags given or with `all` among
                the tags of the project, of the one it was sent for: the ones before it were
                removed.

        Examples:
            >>> kili.tags.unassign(project_id="my_project", tag="important")
            >>> kili.tags.unassign(project_id="my_project", tags=["important", "reviewed"])
            >>> kili.tags.unassign(project_id="my_project", all=True)
        """
        labels = one_or_several(tag, tags, "tag", "tags")
        if (labels is not None) == all:
            raise ValueError("Exactly one of `tag`, `tags`, or `all` must be provided.")
        if labels is None:
            project_tags = self._api.operations.project_tags(project_id).list_tags_by_project
            removed = [Tag(id=assigned.id, label=assigned.label) for assigned in project_tags]
        elif len(labels) == 0:
            return []
        else:
            tag_ids = tag_ids_of_labels(self._api, labels)
            project_tags = self._api.operations.project_tags(project_id).list_tags_by_project
            assigned_ids = {assigned.id for assigned in project_tags}
            for tag_id, label in zip(tag_ids, labels, strict=False):
                if tag_id not in assigned_ids:
                    raise ValueError(
                        f"Tag `{label}` (id {tag_id}) not found in project with tag ids:"
                        f" {sorted(assigned_ids)}"
                    )
            removed = [
                Tag(id=tag_id, label=label) for tag_id, label in zip(tag_ids, labels, strict=False)
            ]
        to_remove = _each_once([removed_tag.id for removed_tag in removed])
        progress = tqdm(
            to_remove, desc="Untagging project", disable=self._disable_tqdm(disable_tqdm)
        )
        for position, tag_id in progress:
            try:
                self._api.operations.unassign_tag(project_id, tag_id)
            except MutationOutcomeUnknownError as err:
                raise err.at_index(position) from err.cause
        return removed
