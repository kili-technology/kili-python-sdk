"""Issues domain namespace for the Kili Python SDK."""

from collections.abc import Iterator, Sequence
from itertools import repeat
from typing import List, Optional, Union, overload

from typeguard import typechecked

from kili.domain_api.base import DomainNamespace
from kili.domain_api.common.arguments import one_or_several
from kili.domain_api.common.issues import (
    DEFAULT_ISSUE_FIELDS,
    IssueFilter,
    IssueViewT,
    create_issues,
    fetch_issues,
    issue_where,
    set_issues_status,
)
from kili.domain_api.common.listing import list_objects, read_objects
from kili.domain_api.graphql.generated.custom_fields import IssueSelector
from kili.domain_api.graphql.generated.enums import IssueStatus, IssueType
from kili.domain_api.graphql.generated.fragments import Issue
from kili.domain_api.graphql.generated.input_types import IssueToCreate

__all__ = ["DEFAULT_ISSUE_FIELDS", "IssueFilter", "IssuesNamespace"]


def _same_length(*arrays: Optional[Sequence[object]]) -> None:
    if len({len(array) for array in arrays if array is not None}) > 1:
        raise ValueError("All arrays should have the same length")


class IssuesNamespace(DomainNamespace):
    """The issues of a project: what a reviewer raises on a label.

    The questions labelers ask are apart, in `kili.questions`.

    Examples:
        >>> kili = Kili()
        >>> issues = kili.issues.list(project_id="my_project")
        >>> kili.issues.count(project_id="my_project")
        >>> created = kili.issues.create(project_id="my_project", label_id_array=["label_123"])
        >>> kili.issues.solve(issue_ids=[issue.id for issue in created])
    """

    def __init__(self, client) -> None:
        """Initialize the issues namespace.

        Args:
            client: The Kili client instance
        """
        super().__init__(client, "issues")

    @overload
    def list(
        self,
        project_id: str,
        *,
        fields: Optional[Sequence[IssueSelector]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[IssueFilter] = None,
    ) -> list[Issue]:
        ...

    @overload
    def list(
        self,
        project_id: str,
        *,
        view: type[IssueViewT],
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[IssueFilter] = None,
    ) -> List[IssueViewT]:
        ...

    @typechecked
    def list(
        self,
        project_id: str,
        *,
        fields: Optional[Sequence[IssueSelector]] = None,
        view: Optional[type[IssueViewT]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[IssueFilter] = None,
    ) -> Union[List[Issue], List[IssueViewT]]:
        """Get the issues of a project that match a set of criteria.

        !!! Info "Issues vs Questions"
            This method returns only issues. For questions, use `kili.questions.list()` instead.

        Args:
            project_id: Id of the project the issues belong to.
            fields: The fields to fetch, among `IssueFields`. By default: the id, the date of
                creation, the status, the type, the asset id and the comments.
            view: A view of the issues, which lists the fields to fetch: the issues are
                returned as instances of it. Exclusive with `fields`.
            first: Maximum number of issues to return.
            skip: Number of issues to skip (they are ordered by their date of creation, first
                to last).
            disable_tqdm: If `True`, the progress bar will be disabled.
            filter: The issues to keep. See `IssueFilter`.

        Returns:
            The issues, with the fields asked for. Reading another field raises
            `FieldNotSelectedError`.

        Examples:
            >>> issues = kili.issues.list(project_id="my_project")

            >>> # Open issues of two assets, with the email of their author
            >>> issues = kili.issues.list(
            ...     project_id="my_project",
            ...     filter={"asset_id_in": ["asset_1", "asset_2"], "status": IssueStatus.OPEN},
            ...     fields=[
            ...         IssueFields.id,
            ...         IssueFields.status,
            ...         IssueFields.author_user().fields(UserFields.email),
            ...     ],
            ... )
            >>> issues[0].author_user.email

            >>> # The issues raised in a step, with the label each was raised on
            >>> class ReviewIssue(IssueView):
            ...     id: str
            ...     status: IssueStatus
            ...     label_id: Optional[str]
            >>> review_issues = kili.issues.list(
            ...     project_id="my_project",
            ...     filter={"step_name_in": ["Client review"]},
            ...     view=ReviewIssue,
            ... )
        """
        rows = fetch_issues(
            self._api,
            self._client.http_client,
            issue_where(self._api, project_id, filter, IssueType.ISSUE),
            fields=fields,
            view=view,
            first=first,
            skip=skip,
            with_progress=True,
            disable_tqdm=self._disable_tqdm(disable_tqdm),
            description="Retrieving issues",
        )
        return list_objects(rows, Issue, view)

    @overload
    def list_as_generator(
        self,
        project_id: str,
        *,
        fields: Optional[Sequence[IssueSelector]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[IssueFilter] = None,
    ) -> Iterator[Issue]:
        ...

    @overload
    def list_as_generator(
        self,
        project_id: str,
        *,
        view: type[IssueViewT],
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[IssueFilter] = None,
    ) -> Iterator[IssueViewT]:
        ...

    @typechecked
    def list_as_generator(
        self,
        project_id: str,
        *,
        fields: Optional[Sequence[IssueSelector]] = None,
        view: Optional[type[IssueViewT]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[IssueFilter] = None,
    ) -> Union[Iterator[Issue], Iterator[IssueViewT]]:
        """Iterate over the issues of a project that match a set of criteria.

        The issues are fetched page after page, as the iteration goes: nothing is requested
        before the first one is read, apart from the steps `step_name_in` names.

        !!! Info "Issues vs Questions"
            This method returns only issues. For questions, use
            `kili.questions.list_as_generator()` instead.

        Args:
            project_id: Id of the project the issues belong to.
            fields: The fields to fetch, among `IssueFields`. By default: the id, the date of
                creation, the status, the type, the asset id and the comments.
            view: A view of the issues, which lists the fields to fetch: the issues are
                returned as instances of it. Exclusive with `fields`.
            first: Maximum number of issues to return.
            skip: Number of issues to skip (they are ordered by their date of creation, first
                to last).
            filter: The issues to keep. See `IssueFilter`.

        Returns:
            An iterator over the issues, with the fields asked for.

        Examples:
            >>> for issue in kili.issues.list_as_generator(
            ...     project_id="my_project", filter={"status": IssueStatus.OPEN}
            ... ):
            ...     print(issue.id)
        """
        rows = fetch_issues(
            self._api,
            self._client.http_client,
            issue_where(self._api, project_id, filter, IssueType.ISSUE),
            fields=fields,
            view=view,
            first=first,
            skip=skip,
            with_progress=False,
            disable_tqdm=True,
            description="Retrieving issues",
        )
        return read_objects(rows, Issue, view)

    @typechecked
    def count(self, project_id: str, filter: Optional[IssueFilter] = None) -> int:
        """Count the issues of a project that match a set of criteria.

        Args:
            project_id: Id of the project the issues belong to.
            filter: The issues to count. See `IssueFilter`.

        Returns:
            The number of issues that match.

        Examples:
            >>> kili.issues.count(project_id="my_project")
            >>> kili.issues.count(project_id="my_project", filter={"status": IssueStatus.OPEN})
        """
        where = issue_where(self._api, project_id, filter, IssueType.ISSUE)
        return self._api.operations.count_issues(where).count_issues

    @overload
    def create(
        self,
        *,
        project_id: str,
        label_id: str,
        object_mid: Optional[str] = None,
        text: Optional[str] = None,
    ) -> List[Issue]:
        ...

    @overload
    def create(
        self,
        *,
        project_id: str,
        label_id_array: List[str],
        object_mid_array: Optional[List[Optional[str]]] = None,
        text_array: Optional[List[Optional[str]]] = None,
    ) -> List[Issue]:
        ...

    @typechecked
    def create(
        self,
        *,
        project_id: str,
        label_id: Optional[str] = None,
        label_id_array: Optional[List[str]] = None,
        object_mid: Optional[str] = None,
        object_mid_array: Optional[List[Optional[str]]] = None,
        text: Optional[str] = None,
        text_array: Optional[List[Optional[str]]] = None,
    ) -> List[Issue]:
        """Create issues on labels.

        Give one issue with `label_id`, `object_mid` and `text`, or several with the `_array`
        arguments, which then have the same length.

        Args:
            project_id: Id of the project.
            label_id: Id of the label to raise an issue on.
            label_id_array: Ids of the labels to raise an issue on.
            object_mid: Mid of the object of the label the issue is on.
            object_mid_array: For each label, the mid of the object the issue is on.
            text: Text of the issue.
            text_array: For each label, the text of its issue.

        Returns:
            The created issues, in the order given, with their `id`.

        Raises:
            ValueError: no label is given, the arguments of one issue are given with `_array`
                arguments, or the arrays have different lengths.
            MutationOutcomeUnknownError: a batch of issues failed without telling whether it was
                applied. Its `index` is the position of the first issue of that batch.

        Examples:
            >>> issue = kili.issues.create(
            ...     project_id="my_project", label_id="label_123", text="Missing an object"
            ... )[0]
            >>> issues = kili.issues.create(
            ...     project_id="my_project",
            ...     label_id_array=["label_123", "label_456"],
            ...     text_array=["Missing an object", "Wrong category"],
            ... )
        """
        if any(value is not None for value in (label_id, object_mid, text)):
            if any(value is not None for value in (label_id_array, object_mid_array, text_array)):
                raise ValueError(
                    "Give one issue, with `label_id`, `object_mid` and `text`, or several, with"
                    " the `_array` arguments: not both."
                )
            label_id_array = None if label_id is None else [label_id]
            object_mid_array = None if object_mid is None else [object_mid]
            text_array = None if text is None else [text]
        if label_id_array is None:
            raise ValueError("Give the labels to raise issues on: `label_id` or `label_id_array`.")
        _same_length(label_id_array, object_mid_array, text_array)
        issues = [
            IssueToCreate(type_=IssueType.ISSUE, label_id=label, object_mid=mid, text=issue_text)
            for label, mid, issue_text in zip(
                label_id_array,
                object_mid_array or repeat(None),
                text_array or repeat(None),
                strict=False,
            )
        ]
        return create_issues(
            self._api,
            project_id,
            issues,
            disable_tqdm=self._disable_tqdm(None),
            description="Creating issues",
        )

    @overload
    def cancel(self, *, issue_id: str, disable_tqdm: Optional[bool] = None) -> List[Issue]:
        ...

    @overload
    def cancel(self, *, issue_ids: List[str], disable_tqdm: Optional[bool] = None) -> List[Issue]:
        ...

    @typechecked
    def cancel(
        self,
        *,
        issue_id: Optional[str] = None,
        issue_ids: Optional[List[str]] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> List[Issue]:
        """Cancel issues: give them the status `CANCELLED`.

        Args:
            issue_id: Id of the issue to cancel.
            issue_ids: Ids of the issues to cancel.
            disable_tqdm: If `True`, the progress bar will be disabled.

        Returns:
            The issues, in the order given, with their `id` and `status`.

        Raises:
            ValueError: no issue is given.

        Examples:
            >>> kili.issues.cancel(issue_id="issue_123")
            >>> kili.issues.cancel(issue_ids=["issue_123", "issue_456"])
        """
        return self._set_status(
            issue_id, issue_ids, IssueStatus.CANCELLED, disable_tqdm, "Cancelling"
        )

    @overload
    def open(self, *, issue_id: str, disable_tqdm: Optional[bool] = None) -> List[Issue]:
        ...

    @overload
    def open(self, *, issue_ids: List[str], disable_tqdm: Optional[bool] = None) -> List[Issue]:
        ...

    @typechecked
    def open(
        self,
        *,
        issue_id: Optional[str] = None,
        issue_ids: Optional[List[str]] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> List[Issue]:
        """Open issues again: give them the status `OPEN`.

        Args:
            issue_id: Id of the issue to open.
            issue_ids: Ids of the issues to open.
            disable_tqdm: If `True`, the progress bar will be disabled.

        Returns:
            The issues, in the order given, with their `id` and `status`.

        Raises:
            ValueError: no issue is given.

        Examples:
            >>> kili.issues.open(issue_id="issue_123")
            >>> kili.issues.open(issue_ids=["issue_123", "issue_456"])
        """
        return self._set_status(issue_id, issue_ids, IssueStatus.OPEN, disable_tqdm, "Opening")

    @overload
    def solve(self, *, issue_id: str, disable_tqdm: Optional[bool] = None) -> List[Issue]:
        ...

    @overload
    def solve(self, *, issue_ids: List[str], disable_tqdm: Optional[bool] = None) -> List[Issue]:
        ...

    @typechecked
    def solve(
        self,
        *,
        issue_id: Optional[str] = None,
        issue_ids: Optional[List[str]] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> List[Issue]:
        """Solve issues: give them the status `SOLVED`.

        Args:
            issue_id: Id of the issue to solve.
            issue_ids: Ids of the issues to solve.
            disable_tqdm: If `True`, the progress bar will be disabled.

        Returns:
            The issues, in the order given, with their `id` and `status`.

        Raises:
            ValueError: no issue is given.

        Examples:
            >>> kili.issues.solve(issue_id="issue_123")
            >>> kili.issues.solve(issue_ids=["issue_123", "issue_456"])
        """
        return self._set_status(issue_id, issue_ids, IssueStatus.SOLVED, disable_tqdm, "Solving")

    def _set_status(
        self,
        issue_id: Optional[str],
        issue_ids: Optional[List[str]],
        status: IssueStatus,
        disable_tqdm: Optional[bool],
        verb: str,
    ) -> List[Issue]:
        issue_ids = one_or_several(issue_id, issue_ids, "issue_id", "issue_ids")
        if issue_ids is None:
            raise ValueError("Give the issues: `issue_id` or `issue_ids`.")
        return set_issues_status(
            self._api,
            issue_ids,
            status,
            disable_tqdm=self._disable_tqdm(disable_tqdm),
            description=f"{verb} issues",
        )
