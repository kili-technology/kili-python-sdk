"""Questions domain namespace for the Kili Python SDK."""

from collections.abc import Iterator, Sequence
from itertools import repeat
from typing import List, Optional, Union, overload

from typeguard import typechecked

from kili.domain_api.base import DomainNamespace
from kili.domain_api.common.arguments import one_or_several
from kili.domain_api.common.assets import resolve_asset_ids
from kili.domain_api.common.issues import DEFAULT_ISSUE_FIELDS as DEFAULT_QUESTION_FIELDS
from kili.domain_api.common.issues import (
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

__all__ = ["DEFAULT_QUESTION_FIELDS", "QuestionFilter", "QuestionsNamespace"]

# A question is an issue of the type QUESTION: it is filtered as an issue is.
QuestionFilter = IssueFilter


def _assets_and_texts(
    asset_ids: Optional[Sequence[str]],
    asset_external_ids: Optional[Sequence[str]],
    texts: Optional[Sequence[Optional[str]]],
) -> None:
    """Check the assets and the texts of the questions to create, before any request.

    Raises:
        ValueError: no asset is given, ids and external ids are both given, or the arrays
            have different lengths.
    """
    if asset_ids is not None and asset_external_ids is not None:
        raise ValueError(
            "Give the assets by their ids or by their external ids, not both at the same time."
        )
    assets = asset_ids if asset_ids is not None else asset_external_ids
    if not assets:
        raise ValueError(
            "Give the assets to ask questions on: `asset_id`, `asset_id_array`,"
            " `asset_external_id` or `asset_external_id_array`."
        )
    if texts is not None and len(texts) != len(assets):
        raise ValueError("All arrays should have the same length")


class QuestionsNamespace(DomainNamespace):
    """The questions of a project: what a labeler asks on an asset.

    A question is an issue of the type `QUESTION`: it is read as an `Issue` object, with the
    fields of `IssueFields`. The issues reviewers raise on labels are apart, in `kili.issues`.

    Examples:
        >>> kili = Kili()
        >>> questions = kili.questions.list(project_id="my_project")
        >>> kili.questions.count(project_id="my_project")
        >>> created = kili.questions.create(
        ...     project_id="my_project", asset_id_array=["asset_123"], text_array=["Is it a car?"]
        ... )
        >>> kili.questions.solve(question_ids=[question.id for question in created])
    """

    def __init__(self, client) -> None:
        """Initialize the questions namespace.

        Args:
            client: The Kili client instance
        """
        super().__init__(client, "questions")

    @overload
    def list(
        self,
        project_id: str,
        *,
        fields: Optional[Sequence[IssueSelector]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[QuestionFilter] = None,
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
        filter: Optional[QuestionFilter] = None,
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
        filter: Optional[QuestionFilter] = None,
    ) -> Union[List[Issue], List[IssueViewT]]:
        """Get the questions of a project that match a set of criteria.

        !!! Info "Issues vs Questions"
            This method returns only questions. For issues, use `kili.issues.list()` instead.

        Args:
            project_id: Id of the project the questions belong to.
            fields: The fields to fetch, among `IssueFields`. By default: the id, the date of
                creation, the status, the type, the asset id and the comments.
            view: A view of the questions, an `IssueView`, which lists the fields to fetch: the
                questions are returned as instances of it. Exclusive with `fields`.
            first: Maximum number of questions to return.
            skip: Number of questions to skip (they are ordered by their date of creation,
                first to last).
            disable_tqdm: If `True`, the progress bar will be disabled.
            filter: The questions to keep. See `QuestionFilter`.

        Returns:
            The questions, with the fields asked for. Reading another field raises
            `FieldNotSelectedError`.

        Examples:
            >>> questions = kili.questions.list(project_id="my_project")

            >>> # Open questions of two assets, with the email of their author
            >>> questions = kili.questions.list(
            ...     project_id="my_project",
            ...     filter={"asset_id_in": ["asset_1", "asset_2"], "status": IssueStatus.OPEN},
            ...     fields=[
            ...         IssueFields.id,
            ...         IssueFields.status,
            ...         IssueFields.author_user().fields(UserFields.email),
            ...     ],
            ... )
            >>> questions[0].author_user.email

            >>> # The questions asked in a step, as a view
            >>> class Question(IssueView):
            ...     id: str
            ...     status: IssueStatus
            ...     asset_id: str
            >>> questions = kili.questions.list(
            ...     project_id="my_project", filter={"step_name_in": ["Labeling"]}, view=Question
            ... )
        """
        rows = fetch_issues(
            self._api,
            self._client.http_client,
            issue_where(self._api, project_id, filter, IssueType.QUESTION),
            fields=fields,
            view=view,
            first=first,
            skip=skip,
            with_progress=True,
            disable_tqdm=self._disable_tqdm(disable_tqdm),
            description="Retrieving questions",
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
        filter: Optional[QuestionFilter] = None,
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
        filter: Optional[QuestionFilter] = None,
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
        filter: Optional[QuestionFilter] = None,
    ) -> Union[Iterator[Issue], Iterator[IssueViewT]]:
        """Iterate over the questions of a project that match a set of criteria.

        The questions are fetched page after page, as the iteration goes: nothing is requested
        before the first one is read, apart from the steps `step_name_in` names.

        !!! Info "Issues vs Questions"
            This method returns only questions. For issues, use
            `kili.issues.list_as_generator()` instead.

        Args:
            project_id: Id of the project the questions belong to.
            fields: The fields to fetch, among `IssueFields`. By default: the id, the date of
                creation, the status, the type, the asset id and the comments.
            view: A view of the questions, an `IssueView`, which lists the fields to fetch: the
                questions are returned as instances of it. Exclusive with `fields`.
            first: Maximum number of questions to return.
            skip: Number of questions to skip (they are ordered by their date of creation,
                first to last).
            filter: The questions to keep. See `QuestionFilter`.

        Returns:
            An iterator over the questions, with the fields asked for.

        Examples:
            >>> for question in kili.questions.list_as_generator(
            ...     project_id="my_project", filter={"status": IssueStatus.OPEN}
            ... ):
            ...     print(question.id)
        """
        rows = fetch_issues(
            self._api,
            self._client.http_client,
            issue_where(self._api, project_id, filter, IssueType.QUESTION),
            fields=fields,
            view=view,
            first=first,
            skip=skip,
            with_progress=False,
            disable_tqdm=True,
            description="Retrieving questions",
        )
        return read_objects(rows, Issue, view)

    @typechecked
    def count(self, project_id: str, filter: Optional[QuestionFilter] = None) -> int:
        """Count the questions of a project that match a set of criteria.

        Args:
            project_id: Id of the project the questions belong to.
            filter: The questions to count. See `QuestionFilter`.

        Returns:
            The number of questions that match.

        Examples:
            >>> kili.questions.count(project_id="my_project")
            >>> kili.questions.count(project_id="my_project", filter={"status": IssueStatus.OPEN})
        """
        where = issue_where(self._api, project_id, filter, IssueType.QUESTION)
        return self._api.operations.count_issues(where).count_issues

    @overload
    def create(
        self,
        *,
        project_id: str,
        asset_id: str,
        text: Optional[str] = None,
    ) -> List[Issue]:
        ...

    @overload
    def create(
        self,
        *,
        project_id: str,
        asset_external_id: str,
        text: Optional[str] = None,
    ) -> List[Issue]:
        ...

    @overload
    def create(
        self,
        *,
        project_id: str,
        asset_id_array: List[str],
        text_array: Optional[List[Optional[str]]] = None,
    ) -> List[Issue]:
        ...

    @overload
    def create(
        self,
        *,
        project_id: str,
        asset_external_id_array: List[str],
        text_array: Optional[List[Optional[str]]] = None,
    ) -> List[Issue]:
        ...

    @typechecked
    def create(
        self,
        *,
        project_id: str,
        asset_id: Optional[str] = None,
        asset_id_array: Optional[List[str]] = None,
        asset_external_id: Optional[str] = None,
        asset_external_id_array: Optional[List[str]] = None,
        text: Optional[str] = None,
        text_array: Optional[List[Optional[str]]] = None,
    ) -> List[Issue]:
        """Create questions on assets.

        The assets are given by their ids, or by their external ids, not both. Give one
        question with `asset_id` or `asset_external_id`, and `text`, or several with the
        `_array` arguments, which then have the same length.

        Args:
            project_id: Id of the project.
            asset_id: Id of the asset to ask a question on.
            asset_id_array: Ids of the assets to ask a question on.
            asset_external_id: External id of the asset to ask a question on.
            asset_external_id_array: External ids of the assets to ask a question on.
            text: Text of the question.
            text_array: For each asset, the text of its question.

        Returns:
            The created questions, in the order given, with their `id`.

        Raises:
            ValueError: no asset is given, ids and external ids are both given, the arguments
                of one question are given with `_array` arguments, or the arrays have
                different lengths.
            NotFound: an external id is the one of no asset of the project.
            MutationOutcomeUnknownError: a batch of questions failed without telling whether it
                was applied. Its `index` is the position of the first question of that batch.

        Examples:
            >>> question = kili.questions.create(
            ...     project_id="my_project", asset_id="asset_123", text="Is it a car or a truck?"
            ... )[0]
            >>> questions = kili.questions.create(
            ...     project_id="my_project",
            ...     asset_external_id_array=["image_1.jpg", "image_2.jpg"],
            ...     text_array=["Is it a car or a truck?", "What is hidden behind the tree?"],
            ... )
        """
        if any(value is not None for value in (asset_id, asset_external_id, text)):
            if any(
                value is not None for value in (asset_id_array, asset_external_id_array, text_array)
            ):
                raise ValueError(
                    "Give one question, with `asset_id` or `asset_external_id` and `text`, or"
                    " several, with the `_array` arguments: not both."
                )
            asset_id_array = None if asset_id is None else [asset_id]
            asset_external_id_array = None if asset_external_id is None else [asset_external_id]
            text_array = None if text is None else [text]
        _assets_and_texts(asset_id_array, asset_external_id_array, text_array)
        asset_ids = resolve_asset_ids(
            self._api, asset_id_array, asset_external_id_array, project_id
        )
        questions = [
            IssueToCreate(type_=IssueType.QUESTION, asset_id=asset, text=question_text)
            for asset, question_text in zip(asset_ids, text_array or repeat(None), strict=False)
        ]
        return create_issues(
            self._api,
            project_id,
            questions,
            disable_tqdm=self._disable_tqdm(None),
            description="Creating questions",
        )

    @overload
    def cancel(self, *, question_id: str, disable_tqdm: Optional[bool] = None) -> List[Issue]:
        ...

    @overload
    def cancel(
        self, *, question_ids: List[str], disable_tqdm: Optional[bool] = None
    ) -> List[Issue]:
        ...

    @typechecked
    def cancel(
        self,
        *,
        question_id: Optional[str] = None,
        question_ids: Optional[List[str]] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> List[Issue]:
        """Cancel questions: give them the status `CANCELLED`.

        Args:
            question_id: Id of the question to cancel.
            question_ids: Ids of the questions to cancel.
            disable_tqdm: If `True`, the progress bar will be disabled.

        Returns:
            The questions, in the order given, with their `id` and `status`.

        Raises:
            ValueError: no question is given.

        Examples:
            >>> kili.questions.cancel(question_id="question_123")
            >>> kili.questions.cancel(question_ids=["question_123", "question_456"])
        """
        return self._set_status(
            question_id, question_ids, IssueStatus.CANCELLED, disable_tqdm, "Cancelling"
        )

    @overload
    def open(self, *, question_id: str, disable_tqdm: Optional[bool] = None) -> List[Issue]:
        ...

    @overload
    def open(self, *, question_ids: List[str], disable_tqdm: Optional[bool] = None) -> List[Issue]:
        ...

    @typechecked
    def open(
        self,
        *,
        question_id: Optional[str] = None,
        question_ids: Optional[List[str]] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> List[Issue]:
        """Open questions again: give them the status `OPEN`.

        Args:
            question_id: Id of the question to open.
            question_ids: Ids of the questions to open.
            disable_tqdm: If `True`, the progress bar will be disabled.

        Returns:
            The questions, in the order given, with their `id` and `status`.

        Raises:
            ValueError: no question is given.

        Examples:
            >>> kili.questions.open(question_id="question_123")
            >>> kili.questions.open(question_ids=["question_123", "question_456"])
        """
        return self._set_status(
            question_id, question_ids, IssueStatus.OPEN, disable_tqdm, "Opening"
        )

    @overload
    def solve(self, *, question_id: str, disable_tqdm: Optional[bool] = None) -> List[Issue]:
        ...

    @overload
    def solve(self, *, question_ids: List[str], disable_tqdm: Optional[bool] = None) -> List[Issue]:
        ...

    @typechecked
    def solve(
        self,
        *,
        question_id: Optional[str] = None,
        question_ids: Optional[List[str]] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> List[Issue]:
        """Solve questions: give them the status `SOLVED`.

        Args:
            question_id: Id of the question to solve.
            question_ids: Ids of the questions to solve.
            disable_tqdm: If `True`, the progress bar will be disabled.

        Returns:
            The questions, in the order given, with their `id` and `status`.

        Raises:
            ValueError: no question is given.

        Examples:
            >>> kili.questions.solve(question_id="question_123")
            >>> kili.questions.solve(question_ids=["question_123", "question_456"])
        """
        return self._set_status(
            question_id, question_ids, IssueStatus.SOLVED, disable_tqdm, "Solving"
        )

    def _set_status(
        self,
        question_id: Optional[str],
        question_ids: Optional[List[str]],
        status: IssueStatus,
        disable_tqdm: Optional[bool],
        verb: str,
    ) -> List[Issue]:
        question_ids = one_or_several(question_id, question_ids, "question_id", "question_ids")
        if question_ids is None:
            raise ValueError("Give the questions: `question_id` or `question_ids`.")
        return set_issues_status(
            self._api,
            question_ids,
            status,
            disable_tqdm=self._disable_tqdm(disable_tqdm),
            description=f"{verb} questions",
        )
