# pylint: disable=too-many-lines
"""Labels domain namespace for the Kili Python SDK."""

import warnings
from collections.abc import Iterable, Iterator, Sequence
from typing import Any, List, Optional, TypeVar, Union, overload

from typeguard import typechecked

from kili.adapters.http_client import HttpClient
from kili.core.constants import QUERY_BATCH_SIZE
from kili.domain_api.base import DomainNamespace
from kili.domain_api.common.arguments import one_or_several
from kili.domain_api.common.batching import mutation_batches, refused_at
from kili.domain_api.common.label_append import (
    append_labels,
    check_model_name,
    check_step_arguments,
)
from kili.domain_api.common.label_filter import LabelFilter, label_where
from kili.domain_api.common.label_geojson import (
    check_geojson_arguments,
    json_response_from_geojson_files,
)
from kili.domain_api.common.label_json import JsonResponseDownloadError, LabelJsonReader
from kili.domain_api.common.label_parsing import parse_json_responses
from kili.domain_api.common.label_shapefile import (
    check_shapefile_arguments,
    json_response_from_shapefiles,
)
from kili.domain_api.common.listing import list_objects, read_objects, resolve_selection
from kili.domain_api.common.project_info import get_project_interface
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.custom_fields import (
    LabelFields,
    LabelSelector,
    UserFields,
)
from kili.domain_api.graphql.generated.custom_queries import Query
from kili.domain_api.graphql.generated.enums import LabelType
from kili.domain_api.graphql.generated.fragments import Label
from kili.domain_api.graphql.generated.input_types import LabelWhere
from kili.domain_api.graphql.generated.views import LabelView
from kili.exceptions import GraphQLError, MutationOutcomeUnknownError
from kili.utils.labels.parsing import ParsedLabel
from kili.utils.tqdm import tqdm

__all__ = ["DEFAULT_LABEL_FIELDS", "JsonResponseDownloadError", "LabelFilter", "LabelsNamespace"]

LabelViewT = TypeVar("LabelViewT", bound=LabelView)

DEFAULT_LABEL_FIELDS: tuple[LabelSelector, ...] = (
    LabelFields.author().fields(UserFields.email, UserFields.id),
    LabelFields.id,
    LabelFields.json_response,
    LabelFields.label_type,
    LabelFields.seconds_to_label,
    LabelFields.is_latest_label_for_user,
    LabelFields.asset_id,
)


def _fetch_labels(
    api: GraphQLApi,
    http_client: HttpClient,
    project_id: str,
    where: LabelWhere,
    selection: Sequence[LabelSelector],
    *,
    first: Optional[int],
    skip: int,
    with_progress: bool,
    disable_tqdm: Optional[bool],
) -> Iterator[dict[str, Any]]:
    """Fetch the labels matching a filter, page after page, as they are iterated over.

    They are given as the API returns them, with the jsonResponse their selection asks for.
    Nothing is requested before the first one is read.
    """
    root = Query.labels(where=where, first=0, skip=0).fields(*selection)
    reader = LabelJsonReader(api, http_client, project_id, root)
    rows = api.paginate(
        reader.root,
        "labels",
        first=first,
        skip=skip,
        count=(lambda: api.operations.count_labels(where).count_labels) if with_progress else None,
        disable_tqdm=disable_tqdm,
        description="Retrieving labels",
        max_page_size=reader.labels_per_page(QUERY_BATCH_SIZE),
    )
    yield from reader.read(rows)


class LabelsNamespace(DomainNamespace):
    """The labels of the assets of a project.

    In the multi-group workflow, the jobs a step group allows are enforced by the labeling
    interface only: the labels created here are not checked against them.

    Examples:
        >>> kili = Kili()
        >>> labels = kili.labels.list(project_id="my_project")
        >>> kili.labels.count(project_id="my_project")
        >>> created = kili.labels.create_default(
        ...     project_id="my_project",
        ...     asset_id="asset_123",
        ...     json_response={"JOB_0": {"categories": [{"name": "CAR"}]}},
        ... )
        >>> created[0].id
    """

    def __init__(self, client) -> None:
        """Initialize the labels namespace.

        Args:
            client: The Kili client instance
        """
        super().__init__(client, "labels")

    @overload
    def list(
        self,
        project_id: str,
        *,
        fields: Optional[Sequence[LabelSelector]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[LabelFilter] = None,
    ) -> list[Label]:
        ...

    @overload
    def list(
        self,
        project_id: str,
        *,
        view: type[LabelViewT],
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[LabelFilter] = None,
    ) -> List[LabelViewT]:
        ...

    @typechecked
    def list(
        self,
        project_id: str,
        *,
        fields: Optional[Sequence[LabelSelector]] = None,
        view: Optional[type[LabelViewT]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        disable_tqdm: Optional[bool] = None,
        filter: Optional[LabelFilter] = None,
    ) -> Union[List[Label], List[LabelViewT]]:
        """Get the labels of a project that match a set of criteria.

        Args:
            project_id: Id of the project the labels belong to.
            fields: The fields to fetch, among `LabelFields`. By default: the id, the
                jsonResponse, the type, the time spent labeling, whether it is the latest
                label of its author on the asset, the asset id, and the id and email of the
                author.
            view: A view of the labels, which lists the fields to fetch: the labels are
                returned as instances of it. Exclusive with `fields`.
            first: Maximum number of labels to return.
            skip: Number of labels to skip (they are ordered by their date of creation, first
                to last).
            disable_tqdm: If `True`, the progress bar will be disabled.
            filter: The labels to keep. See `LabelFilter`.

        Returns:
            The labels, with the fields asked for. Reading another field raises
            `FieldNotSelectedError`.

        Raises:
            ValueError: `fields` and `view` are both given, or the filter is not valid.
            GraphQLError: the API refuses the request, as it does for a project that does not
                exist.
            JsonResponseDownloadError: the jsonResponse of a label could not be downloaded.

        Examples:
            >>> labels = kili.labels.list(project_id="my_project")
            >>> labels[0].json_response

            >>> # The labels and the reviews of an asset, with the email of their author
            >>> labels = kili.labels.list(
            ...     project_id="my_project",
            ...     filter={
            ...         "asset_id": "asset_123",
            ...         "type_in": [LabelType.DEFAULT, LabelType.REVIEW],
            ...     },
            ...     fields=[
            ...         LabelFields.id,
            ...         LabelFields.label_type,
            ...         LabelFields.author().fields(UserFields.email),
            ...     ],
            ... )
            >>> labels[0].author.email

            >>> # The labels of the assets waiting in a step, as objects of your own
            >>> class StepLabel(LabelView):
            ...     id: str
            ...     asset_id: str
            ...     json_response: dict
            >>> step_labels = kili.labels.list(
            ...     project_id="my_project",
            ...     filter={
            ...         "asset_step_name_in": ["Review"],
            ...         "asset_step_status_in": [StepStatus.TO_DO],
            ...     },
            ...     view=StepLabel,
            ... )
        """
        rows = _fetch_labels(
            self._api,
            self._client.http_client,
            project_id,
            label_where(self._api, project_id, filter),
            resolve_selection(fields, view, DEFAULT_LABEL_FIELDS),
            first=first,
            skip=skip,
            with_progress=True,
            disable_tqdm=self._disable_tqdm(disable_tqdm),
        )
        return list_objects(rows, Label, view)

    @overload
    def list_as_generator(
        self,
        project_id: str,
        *,
        fields: Optional[Sequence[LabelSelector]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[LabelFilter] = None,
    ) -> Iterator[Label]:
        ...

    @overload
    def list_as_generator(
        self,
        project_id: str,
        *,
        view: type[LabelViewT],
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[LabelFilter] = None,
    ) -> Iterator[LabelViewT]:
        ...

    @typechecked
    def list_as_generator(
        self,
        project_id: str,
        *,
        fields: Optional[Sequence[LabelSelector]] = None,
        view: Optional[type[LabelViewT]] = None,
        first: Optional[int] = None,
        skip: int = 0,
        filter: Optional[LabelFilter] = None,
    ) -> Union[Iterator[Label], Iterator[LabelViewT]]:
        """Iterate over the labels of a project that match a set of criteria.

        The labels are fetched page after page, as the iteration goes: nothing is requested
        before the first one is read, apart from the project when the filter is on the steps,
        the step groups or the statuses of the assets.

        Args:
            project_id: Id of the project the labels belong to.
            fields: The fields to fetch, among `LabelFields`. By default: the id, the
                jsonResponse, the type, the time spent labeling, whether it is the latest
                label of its author on the asset, the asset id, and the id and email of the
                author.
            view: A view of the labels, which lists the fields to fetch: the labels are
                returned as instances of it. Exclusive with `fields`.
            first: Maximum number of labels to return.
            skip: Number of labels to skip (they are ordered by their date of creation, first
                to last).
            filter: The labels to keep. See `LabelFilter`.

        Returns:
            An iterator over the labels, with the fields asked for.

        Raises:
            ValueError: `fields` and `view` are both given, or the filter is not valid.
            GraphQLError: the API refuses the request, as it does for a project that does not
                exist.
            JsonResponseDownloadError: the jsonResponse of a label could not be downloaded.

        Examples:
            >>> for label in kili.labels.list_as_generator(project_id="my_project"):
            ...     print(label.id)

            >>> for label in kili.labels.list_as_generator(
            ...     project_id="my_project",
            ...     filter={"type_in": [LabelType.PREDICTION]},
            ...     fields=[LabelFields.id, LabelFields.model_name],
            ... ):
            ...     print(label.id, label.model_name)
        """
        rows = _fetch_labels(
            self._api,
            self._client.http_client,
            project_id,
            label_where(self._api, project_id, filter),
            resolve_selection(fields, view, DEFAULT_LABEL_FIELDS),
            first=first,
            skip=skip,
            with_progress=False,
            disable_tqdm=True,
        )
        return read_objects(rows, Label, view)

    @typechecked
    def count(self, project_id: str, filter: Optional[LabelFilter] = None) -> int:
        """Count the labels of a project that match a set of criteria.

        Args:
            project_id: Id of the project the labels belong to.
            filter: The labels to count. See `LabelFilter`.

        Returns:
            The number of labels that match.

        Raises:
            ValueError: the filter is not valid.
            GraphQLError: the API refuses the request, as it does for a project that does not
                exist.

        Examples:
            >>> kili.labels.count(project_id="my_project")
            >>> kili.labels.count(
            ...     project_id="my_project",
            ...     filter={"type_in": [LabelType.DEFAULT], "author_in": ["Jane Doe"]},
            ... )
        """
        where = label_where(self._api, project_id, filter)
        return self._api.operations.count_labels(where).count_labels

    @typechecked
    def parse(
        self, labels: Iterable[Union[Label, LabelView]], *, project_id: str
    ) -> List[ParsedLabel]:
        """Parse the jsonResponse of labels, to read them job by job.

        A parsed label knows the jobs of the project: `parsed_label.jobs["JOB_0"]` gives the
        answer to a job as an object with attributes, such as `.categories`, `.text` or
        `.annotations`. It holds the jsonResponse of its label and nothing else: read the
        other fields on the label it comes from, which is at the same position.

        The parser does not read every label, and raises its own error on one it cannot
        read: a label of an LLM project that answers one job for several chat items, for
        instance, or a semantic annotation made of several polygons.

        Args:
            labels: The labels to parse, fetched with their `json_response`.
            project_id: Id of the project the labels belong to.

        Returns:
            One parsed label per label, in the same order.

        Raises:
            ValueError: a label was fetched without its `json_response`.
            GraphQLError: the API refuses the request, as it does for a project that does not
                exist.

        Examples:
            >>> labels = kili.labels.list(project_id="my_project")
            >>> parsed_labels = kili.labels.parse(labels, project_id="my_project")
            >>> for label, parsed_label in zip(labels, parsed_labels):
            ...     print(label.id, parsed_label.jobs["JOB_0"].categories[0].name)
        """
        json_responses = []
        for label in labels:
            json_response = getattr(label, "json_response", None)
            if not isinstance(json_response, dict):
                raise ValueError(
                    "A label to parse does not hold its `json_response`: add"
                    " `LabelFields.json_response` to the `fields` of the call that fetches the"
                    " labels, or `json_response` to their view."
                )
            json_responses.append(json_response)
        return parse_json_responses(self._api, project_id, json_responses)

    @overload
    def create_default(
        self,
        *,
        project_id: str,
        asset_id: str,
        json_response: dict[str, Any],
        step_name: Optional[str] = None,
        step_id: Optional[str] = None,
        group_name: Optional[str] = None,
    ) -> List[Label]:
        ...

    @overload
    def create_default(
        self,
        *,
        project_id: str,
        asset_id_array: List[str],
        json_response_array: Sequence[dict[str, Any]],
        disable_tqdm: Optional[bool] = None,
        step_name: Optional[str] = None,
        step_id: Optional[str] = None,
        group_name: Optional[str] = None,
    ) -> List[Label]:
        ...

    @overload
    def create_default(
        self,
        *,
        project_id: str,
        external_id: str,
        json_response: dict[str, Any],
        step_name: Optional[str] = None,
        step_id: Optional[str] = None,
        group_name: Optional[str] = None,
    ) -> List[Label]:
        ...

    @overload
    def create_default(
        self,
        *,
        project_id: str,
        external_id_array: List[str],
        json_response_array: Sequence[dict[str, Any]],
        disable_tqdm: Optional[bool] = None,
        step_name: Optional[str] = None,
        step_id: Optional[str] = None,
        group_name: Optional[str] = None,
    ) -> List[Label]:
        ...

    @typechecked
    def create_default(
        self,
        *,
        project_id: str,
        asset_id: Optional[str] = None,
        asset_id_array: Optional[List[str]] = None,
        external_id: Optional[str] = None,
        external_id_array: Optional[List[str]] = None,
        json_response: Optional[dict[str, Any]] = None,
        json_response_array: Optional[Sequence[dict[str, Any]]] = None,
        disable_tqdm: Optional[bool] = None,
        step_name: Optional[str] = None,
        step_id: Optional[str] = None,
        group_name: Optional[str] = None,
    ) -> List[Label]:
        """Create `DEFAULT` labels on assets: the labels a labeler makes.

        Give one label with `asset_id` or `external_id` and `json_response`, or several with
        the `_array` arguments, which then have the same length.

        A job answered with a path, as a string, is a file job: the file is uploaded. On an
        LLM static project, a label groups its answers by level:
        `{"completion": {job: {chat item external id: answer}}, "round": {job: {round index:
        answer}}, "conversation": {job: answer}}`, each answer being `{"categories": [...]}`
        for a classification or `{"text": "..."}` for a transcription.

        Args:
            project_id: Id of the project.
            asset_id: Id of the asset to label.
            asset_id_array: Ids of the assets to label.
            external_id: External id of the asset to label.
            external_id_array: External ids of the assets to label.
            json_response: The label.
            json_response_array: For each asset, its label.
            disable_tqdm: If `True`, the progress bar will be disabled.
            step_name: Name of the labeling step the labels belong to. Exclusive with
                `step_id`.
            step_id: Id of the labeling step the labels belong to. Exclusive with `step_name`
                and `group_name`.
            group_name: Name of the step group of the step named `step_name`, in the
                multi-group workflow. Needed when several groups have a step of that name.

        Returns:
            The created labels, with their `id` and `asset_id`.

        Raises:
            ValueError: no label is given, an argument is given with its `_array`, the arrays
                have different lengths, the step is not found, or the state of an asset does
                not let you add a label to it.
            IncompatibleArgumentsError: the assets are given both by id and by external id.
            MissingArgumentError: the assets are given neither by id nor by external id.
            NotFound: an external id is the one of no asset of the project.
            GraphQLError: the API refuses the labels: one does not fit the ontology for
                instance, or an asset or the project does not exist. Its message gives the
                position of the first label of the batch refused: the labels before it were
                created.
            MutationOutcomeUnknownError: a batch of labels failed without telling whether it
                was applied. Its `index` is the position of the first label of that batch.

        Examples:
            >>> label = kili.labels.create_default(
            ...     project_id="my_project",
            ...     external_id="image_1.jpg",
            ...     json_response={"JOB_0": {"categories": [{"name": "CAR"}]}},
            ... )[0]
            >>> labels = kili.labels.create_default(
            ...     project_id="my_project",
            ...     asset_id_array=["asset_123", "asset_456"],
            ...     json_response_array=[
            ...         {"JOB_0": {"categories": [{"name": "CAR"}]}},
            ...         {"JOB_0": {"categories": [{"name": "BUS"}]}},
            ...     ],
            ...     step_name="Labeling",
            ... )
        """
        return append_labels(
            self._api,
            self._client.http_client,
            project_id,
            label_type=LabelType.DEFAULT,
            json_responses=one_or_several(
                json_response, json_response_array, "json_response", "json_response_array"
            ),
            asset_ids=one_or_several(asset_id, asset_id_array, "asset_id", "asset_id_array"),
            external_ids=one_or_several(
                external_id, external_id_array, "external_id", "external_id_array"
            ),
            step_id=step_id,
            step_name=step_name,
            group_name=group_name,
            disable_tqdm=self._disable_tqdm(disable_tqdm),
        )

    @overload
    def create_review(
        self,
        *,
        project_id: str,
        asset_id: str,
        json_response: dict[str, Any],
        reviewed_label_id: Optional[str] = None,
        model_name: Optional[str] = None,
        step_name: Optional[str] = None,
        step_id: Optional[str] = None,
        group_name: Optional[str] = None,
    ) -> List[Label]:
        ...

    @overload
    def create_review(
        self,
        *,
        project_id: str,
        asset_id_array: List[str],
        json_response_array: Sequence[dict[str, Any]],
        reviewed_label_id_array: Optional[List[str]] = None,
        model_name: Optional[str] = None,
        disable_tqdm: Optional[bool] = None,
        step_name: Optional[str] = None,
        step_id: Optional[str] = None,
        group_name: Optional[str] = None,
    ) -> List[Label]:
        ...

    @overload
    def create_review(
        self,
        *,
        project_id: str,
        external_id: str,
        json_response: dict[str, Any],
        reviewed_label_id: Optional[str] = None,
        model_name: Optional[str] = None,
        step_name: Optional[str] = None,
        step_id: Optional[str] = None,
        group_name: Optional[str] = None,
    ) -> List[Label]:
        ...

    @overload
    def create_review(
        self,
        *,
        project_id: str,
        external_id_array: List[str],
        json_response_array: Sequence[dict[str, Any]],
        reviewed_label_id_array: Optional[List[str]] = None,
        model_name: Optional[str] = None,
        disable_tqdm: Optional[bool] = None,
        step_name: Optional[str] = None,
        step_id: Optional[str] = None,
        group_name: Optional[str] = None,
    ) -> List[Label]:
        ...

    @typechecked
    def create_review(
        self,
        *,
        project_id: str,
        asset_id: Optional[str] = None,
        asset_id_array: Optional[List[str]] = None,
        external_id: Optional[str] = None,
        external_id_array: Optional[List[str]] = None,
        json_response: Optional[dict[str, Any]] = None,
        json_response_array: Optional[Sequence[dict[str, Any]]] = None,
        reviewed_label_id: Optional[str] = None,
        reviewed_label_id_array: Optional[List[str]] = None,
        model_name: Optional[str] = None,
        disable_tqdm: Optional[bool] = None,
        step_name: Optional[str] = None,
        step_id: Optional[str] = None,
        group_name: Optional[str] = None,
    ) -> List[Label]:
        """Create `REVIEW` labels on assets: the labels a reviewer makes.

        Give one label with `asset_id` or `external_id`, `json_response` and
        `reviewed_label_id`, or several with the `_array` arguments, which then have the same
        length.

        A job answered with a path, as a string, is a file job: the file is uploaded.

        Args:
            project_id: Id of the project.
            asset_id: Id of the asset to review.
            asset_id_array: Ids of the assets to review.
            external_id: External id of the asset to review.
            external_id_array: External ids of the assets to review.
            json_response: The label.
            json_response_array: For each asset, its label.
            reviewed_label_id: Id of the label that is reviewed.
            reviewed_label_id_array: For each asset, the id of the label that is reviewed.
            model_name: Name of the model that made the labels, when one did.
            disable_tqdm: If `True`, the progress bar will be disabled.
            step_name: Name of the review step the labels belong to. Exclusive with `step_id`.
            step_id: Id of the review step the labels belong to. Exclusive with `step_name`
                and `group_name`.
            group_name: Name of the step group of the step named `step_name`, in the
                multi-group workflow. Needed when several groups have a step of that name.

        Returns:
            The created labels, with their `id` and `asset_id`.

        Raises:
            ValueError: no label is given, an argument is given with its `_array`, the arrays
                have different lengths, the step is not found, or the state of an asset does
                not let you add a label to it.
            IncompatibleArgumentsError: the assets are given both by id and by external id.
            MissingArgumentError: the assets are given neither by id nor by external id.
            NotFound: an external id is the one of no asset of the project.
            GraphQLError: the API refuses the labels: one does not fit the ontology for
                instance, or an asset or the project does not exist. Its message gives the
                position of the first label of the batch refused: the labels before it were
                created.
            MutationOutcomeUnknownError: a batch of labels failed without telling whether it
                was applied. Its `index` is the position of the first label of that batch.

        Examples:
            >>> review = kili.labels.create_review(
            ...     project_id="my_project",
            ...     asset_id="asset_123",
            ...     json_response={"JOB_0": {"categories": [{"name": "BUS"}]}},
            ...     reviewed_label_id="label_123",
            ... )[0]
        """
        return append_labels(
            self._api,
            self._client.http_client,
            project_id,
            label_type=LabelType.REVIEW,
            json_responses=one_or_several(
                json_response, json_response_array, "json_response", "json_response_array"
            ),
            asset_ids=one_or_several(asset_id, asset_id_array, "asset_id", "asset_id_array"),
            external_ids=one_or_several(
                external_id, external_id_array, "external_id", "external_id_array"
            ),
            reviewed_label_ids=one_or_several(
                reviewed_label_id,
                reviewed_label_id_array,
                "reviewed_label_id",
                "reviewed_label_id_array",
            ),
            model_name=model_name,
            step_id=step_id,
            step_name=step_name,
            group_name=group_name,
            disable_tqdm=self._disable_tqdm(disable_tqdm),
        )

    @overload
    def create_inference(
        self,
        *,
        project_id: str,
        asset_id: str,
        json_response: dict[str, Any],
        model_name: str,
        overwrite: bool = False,
    ) -> List[Label]:
        ...

    @overload
    def create_inference(
        self,
        *,
        project_id: str,
        asset_id_array: List[str],
        json_response_array: Sequence[dict[str, Any]],
        model_name: str,
        overwrite: bool = False,
        disable_tqdm: Optional[bool] = None,
    ) -> List[Label]:
        ...

    @overload
    def create_inference(
        self,
        *,
        project_id: str,
        external_id: str,
        json_response: dict[str, Any],
        model_name: str,
        overwrite: bool = False,
    ) -> List[Label]:
        ...

    @overload
    def create_inference(
        self,
        *,
        project_id: str,
        external_id_array: List[str],
        json_response_array: Sequence[dict[str, Any]],
        model_name: str,
        overwrite: bool = False,
        disable_tqdm: Optional[bool] = None,
    ) -> List[Label]:
        ...

    @typechecked
    def create_inference(
        self,
        *,
        project_id: str,
        asset_id: Optional[str] = None,
        asset_id_array: Optional[List[str]] = None,
        external_id: Optional[str] = None,
        external_id_array: Optional[List[str]] = None,
        json_response: Optional[dict[str, Any]] = None,
        json_response_array: Optional[Sequence[dict[str, Any]]] = None,
        model_name: str,
        overwrite: bool = False,
        disable_tqdm: Optional[bool] = None,
    ) -> List[Label]:
        """Create `INFERENCE` labels on assets: what a model answers, to compare with labels.

        Give one label with `asset_id` or `external_id` and `json_response`, or several with
        the `_array` arguments, which then have the same length.

        Args:
            project_id: Id of the project.
            asset_id: Id of the asset the label is for.
            asset_id_array: Ids of the assets the labels are for.
            external_id: External id of the asset the label is for.
            external_id_array: External ids of the assets the labels are for.
            json_response: The label.
            json_response_array: For each asset, its label.
            model_name: Name of the model that made the labels.
            overwrite: If `True`, the inference labels of the same model on these assets are
                replaced.
            disable_tqdm: If `True`, the progress bar will be disabled.

        Returns:
            The created labels, with their `id` and `asset_id`.

        Raises:
            ValueError: no label is given, an argument is given with its `_array`,
                `model_name` is empty, or the arrays have different lengths.
            IncompatibleArgumentsError: the assets are given both by id and by external id.
            MissingArgumentError: the assets are given neither by id nor by external id.
            NotFound: an external id is the one of no asset of the project.
            GraphQLError: the API refuses the labels: one does not fit the ontology for
                instance, or an asset or the project does not exist. Its message gives the
                position of the first label of the batch refused: the labels before it were
                created.
            MutationOutcomeUnknownError: a batch of labels failed without telling whether it
                was applied. Its `index` is the position of the first label of that batch.

        Examples:
            >>> inferences = kili.labels.create_inference(
            ...     project_id="my_project",
            ...     external_id_array=["image_1.jpg", "image_2.jpg"],
            ...     json_response_array=[
            ...         {"JOB_0": {"categories": [{"name": "CAR", "confidence": 90}]}},
            ...         {"JOB_0": {"categories": [{"name": "BUS", "confidence": 55}]}},
            ...     ],
            ...     model_name="my_model",
            ... )
        """
        return append_labels(
            self._api,
            self._client.http_client,
            project_id,
            label_type=LabelType.INFERENCE,
            json_responses=one_or_several(
                json_response, json_response_array, "json_response", "json_response_array"
            ),
            asset_ids=one_or_several(asset_id, asset_id_array, "asset_id", "asset_id_array"),
            external_ids=one_or_several(
                external_id, external_id_array, "external_id", "external_id_array"
            ),
            model_name=model_name,
            overwrite=overwrite,
            disable_tqdm=self._disable_tqdm(disable_tqdm),
        )

    @overload
    def create_prediction(
        self,
        *,
        project_id: str,
        asset_id: str,
        json_response: dict[str, Any],
        model_name: str,
        overwrite: bool = False,
    ) -> List[Label]:
        ...

    @overload
    def create_prediction(
        self,
        *,
        project_id: str,
        asset_id_array: List[str],
        json_response_array: Sequence[dict[str, Any]],
        model_name: str,
        overwrite: bool = False,
        disable_tqdm: Optional[bool] = None,
    ) -> List[Label]:
        ...

    @overload
    def create_prediction(
        self,
        *,
        project_id: str,
        external_id: str,
        json_response: dict[str, Any],
        model_name: str,
        overwrite: bool = False,
    ) -> List[Label]:
        ...

    @overload
    def create_prediction(
        self,
        *,
        project_id: str,
        external_id_array: List[str],
        json_response_array: Sequence[dict[str, Any]],
        model_name: str,
        overwrite: bool = False,
        disable_tqdm: Optional[bool] = None,
    ) -> List[Label]:
        ...

    @typechecked
    def create_prediction(
        self,
        *,
        project_id: str,
        model_name: str,
        asset_id: Optional[str] = None,
        asset_id_array: Optional[List[str]] = None,
        external_id: Optional[str] = None,
        external_id_array: Optional[List[str]] = None,
        json_response: Optional[dict[str, Any]] = None,
        json_response_array: Optional[Sequence[dict[str, Any]]] = None,
        overwrite: bool = False,
        disable_tqdm: Optional[bool] = None,
    ) -> List[Label]:
        """Create `PREDICTION` labels on assets: what a model answers, for labelers to start from.

        Give one prediction with `asset_id` or `external_id` and `json_response`, or several
        with the `_array` arguments, which then have the same length.

        Args:
            project_id: Id of the project.
            model_name: Name of the model that made the predictions.
            asset_id: Id of the asset the prediction is for.
            asset_id_array: Ids of the assets the predictions are for.
            external_id: External id of the asset the prediction is for.
            external_id_array: External ids of the assets the predictions are for.
            json_response: The prediction.
            json_response_array: For each asset, its prediction.
            overwrite: If `True`, the predictions of the same model on these assets are
                replaced.
            disable_tqdm: If `True`, the progress bar will be disabled.

        Returns:
            The created labels, with their `id` and `asset_id`.

        Raises:
            ValueError: no prediction is given, an argument is given with its `_array`,
                `model_name` is empty, or the arrays have different lengths.
            IncompatibleArgumentsError: the assets are given both by id and by external id.
            MissingArgumentError: the assets are given neither by id nor by external id.
            NotFound: an external id is the one of no asset of the project.
            GraphQLError: the API refuses the labels: one does not fit the ontology for
                instance, or an asset or the project does not exist. Its message gives the
                position of the first label of the batch refused: the labels before it were
                created.
            MutationOutcomeUnknownError: a batch of labels failed without telling whether it
                was applied. Its `index` is the position of the first label of that batch.

        Examples:
            >>> predictions = kili.labels.create_prediction(
            ...     project_id="my_project",
            ...     external_id_array=["image_1.jpg", "image_2.jpg"],
            ...     json_response_array=[
            ...         {"JOB_0": {"categories": [{"name": "CAR", "confidence": 90}]}},
            ...         {"JOB_0": {"categories": [{"name": "BUS", "confidence": 55}]}},
            ...     ],
            ...     model_name="my_model",
            ... )
        """
        return append_labels(
            self._api,
            self._client.http_client,
            project_id,
            label_type=LabelType.PREDICTION,
            json_responses=one_or_several(
                json_response, json_response_array, "json_response", "json_response_array"
            ),
            asset_ids=one_or_several(asset_id, asset_id_array, "asset_id", "asset_id_array"),
            external_ids=one_or_several(
                external_id, external_id_array, "external_id", "external_id_array"
            ),
            model_name=model_name,
            overwrite=overwrite,
            disable_tqdm=self._disable_tqdm(disable_tqdm),
        )

    @overload
    def delete(self, *, id: str, disable_tqdm: Optional[bool] = None) -> List[str]:
        ...

    @overload
    def delete(self, *, ids: List[str], disable_tqdm: Optional[bool] = None) -> List[str]:
        ...

    @typechecked
    def delete(
        self,
        *,
        id: Optional[str] = None,
        ids: Optional[List[str]] = None,
        disable_tqdm: Optional[bool] = None,
    ) -> List[str]:
        """Delete labels.

        The API deletes `PREDICTION` and `INFERENCE` labels only.

        Args:
            id: Id of the label to delete.
            ids: Ids of the labels to delete.
            disable_tqdm: If `True`, the progress bar will be disabled.

        Returns:
            The ids of the deleted labels.

        Raises:
            ValueError: no label is given, or `id` is given with `ids`.
            GraphQLError: the API refuses to delete a label: it is of another type, or it
                does not exist. Its message gives the position of the first label of the batch
                refused: the labels before it were deleted.
            MutationOutcomeUnknownError: a batch of labels failed without telling whether it
                was deleted. Its `index` is the position of the first label of that batch.

        Examples:
            >>> kili.labels.delete(id="label_123")
            >>> kili.labels.delete(ids=["label_123", "label_456"])
        """
        ids = one_or_several(id, ids, "id", "ids")
        if ids is None:
            raise ValueError("Give the labels to delete: `id` or `ids`.")
        if len(ids) == 0:
            warnings.warn("No label to delete: `ids` is empty.", stacklevel=3)
            return []
        deleted: list[str] = []
        sent = 0
        with tqdm(
            total=len(ids), desc="Deleting labels", disable=self._disable_tqdm(disable_tqdm)
        ) as progress:
            for batch in mutation_batches(ids):
                try:
                    result = self._api.operations.delete_labels(batch)
                except MutationOutcomeUnknownError as err:
                    raise err.at_index(sent) from err.cause
                except GraphQLError as err:
                    raise refused_at(err, sent) from err
                deleted.extend(result.delete_labels)
                sent += len(batch)
                progress.update(len(batch))
        return deleted

    @typechecked
    def create_default_from_geojson(
        self,
        *,
        project_id: str,
        asset_external_id: str,
        geojson_file_paths: List[str],
        job_names: Optional[List[str]] = None,
        category_names: Optional[List[str]] = None,
        step_name: Optional[str] = None,
        step_id: Optional[str] = None,
        group_name: Optional[str] = None,
    ) -> List[Label]:
        """Create a `DEFAULT` label on an asset from GeoJSON files.

        Each file holds a feature collection. Its features become annotations in one of
        three ways:

        - with `job_names` and `category_names`, the features of a file go to the job and
          the category given for that file;
        - else a feature that has a `kili` property goes where it says:
          `{"job": "JOB_0", "type": "polygon", "categories": [{"name": "ROAD"}]}`;
        - else a feature goes to the first job of the project that has a tool for its
          geometry, with the first category of that job.

        A point is drawn with the `marker` tool, a line with `polyline`, a polygon with
        `polygon` or else `semantic`, a multi-polygon with `semantic`. A feature no job can
        hold is left out.

        Args:
            project_id: Id of the project.
            asset_external_id: External id of the asset to label.
            geojson_file_paths: Paths of the GeoJSON files.
            job_names: For each file, the job its features belong to. Goes with
                `category_names`.
            category_names: For each file, the category of its features. Goes with
                `job_names`.
            step_name: Name of the labeling step the label belongs to. Exclusive with
                `step_id`.
            step_id: Id of the labeling step the label belongs to. Exclusive with `step_name`
                and `group_name`.
            group_name: Name of the step group of the step named `step_name`, in the
                multi-group workflow. Needed when several groups have a step of that name.

        Returns:
            The created label, in a list, with its `id` and `asset_id`.

        Raises:
            ValueError: `job_names` and `category_names` do not go together or do not have
                one item per file, a job or a category is not in the project, the step is not
                found, or the state of the asset does not let you add a label to it.
            NotFound: the asset is not found in the project.
            GraphQLError: the API refuses the label, which does not fit the ontology for
                instance, or the project does not exist.

        Examples:
            >>> # Features placed by their `kili` property, or by their geometry
            >>> kili.labels.create_default_from_geojson(
            ...     project_id="my_project",
            ...     asset_external_id="city.tif",
            ...     geojson_file_paths=["annotations.geojson"],
            ... )

            >>> # One job and one category per file
            >>> kili.labels.create_default_from_geojson(
            ...     project_id="my_project",
            ...     asset_external_id="city.tif",
            ...     geojson_file_paths=["buildings.geojson", "roads.geojson"],
            ...     job_names=["POLYGON_JOB", "POLYLINE_JOB"],
            ...     category_names=["BUILDING", "ROAD"],
            ... )
        """
        return self._create_from_geojson(
            LabelType.DEFAULT,
            project_id,
            asset_external_id,
            (geojson_file_paths, job_names, category_names),
            step_name=step_name,
            step_id=step_id,
            group_name=group_name,
        )

    @typechecked
    def create_prediction_from_geojson(
        self,
        *,
        project_id: str,
        asset_external_id: str,
        geojson_file_paths: List[str],
        model_name: str,
        job_names: Optional[List[str]] = None,
        category_names: Optional[List[str]] = None,
    ) -> List[Label]:
        """Create a `PREDICTION` label on an asset from GeoJSON files.

        The features of the files become annotations as `create_default_from_geojson`
        describes.

        Args:
            project_id: Id of the project.
            asset_external_id: External id of the asset the prediction is for.
            geojson_file_paths: Paths of the GeoJSON files.
            model_name: Name of the model that made the prediction.
            job_names: For each file, the job its features belong to. Goes with
                `category_names`.
            category_names: For each file, the category of its features. Goes with
                `job_names`.

        Returns:
            The created label, in a list, with its `id` and `asset_id`.

        Raises:
            ValueError: `model_name` is empty, `job_names` and `category_names` do not go
                together or do not have one item per file, or a job or a category is not in
                the project.
            NotFound: the asset is not found in the project.
            GraphQLError: the API refuses the label, which does not fit the ontology for
                instance, or the project does not exist.

        Examples:
            >>> kili.labels.create_prediction_from_geojson(
            ...     project_id="my_project",
            ...     asset_external_id="city.tif",
            ...     geojson_file_paths=["predicted_buildings.geojson"],
            ...     job_names=["POLYGON_JOB"],
            ...     category_names=["BUILDING"],
            ...     model_name="my_model",
            ... )
        """
        return self._create_from_geojson(
            LabelType.PREDICTION,
            project_id,
            asset_external_id,
            (geojson_file_paths, job_names, category_names),
            model_name=model_name,
        )

    @typechecked
    def create_inference_from_geojson(
        self,
        *,
        project_id: str,
        asset_external_id: str,
        geojson_file_paths: List[str],
        job_names: Optional[List[str]] = None,
        category_names: Optional[List[str]] = None,
        model_name: str,
    ) -> List[Label]:
        """Create an `INFERENCE` label on an asset from GeoJSON files.

        The features of the files become annotations as `create_default_from_geojson`
        describes.

        Args:
            project_id: Id of the project.
            asset_external_id: External id of the asset the label is for.
            geojson_file_paths: Paths of the GeoJSON files.
            job_names: For each file, the job its features belong to. Goes with
                `category_names`.
            category_names: For each file, the category of its features. Goes with
                `job_names`.
            model_name: Name of the model that made the label.

        Returns:
            The created label, in a list, with its `id` and `asset_id`.

        Raises:
            ValueError: `model_name` is empty, `job_names` and `category_names` do not go
                together or do not have one item per file, or a job or a category is not in
                the project.
            NotFound: the asset is not found in the project.
            GraphQLError: the API refuses the label, which does not fit the ontology for
                instance, or the project does not exist.

        Examples:
            >>> kili.labels.create_inference_from_geojson(
            ...     project_id="my_project",
            ...     asset_external_id="city.tif",
            ...     geojson_file_paths=["predicted_buildings.geojson"],
            ...     model_name="my_model",
            ... )
        """
        return self._create_from_geojson(
            LabelType.INFERENCE,
            project_id,
            asset_external_id,
            (geojson_file_paths, job_names, category_names),
            model_name=model_name,
        )

    @typechecked
    def create_default_from_shapefile(
        self,
        *,
        project_id: str,
        asset_external_id: str,
        shapefile_paths: List[str],
        job_names: List[str],
        category_names: List[str],
        from_epsgs: Optional[List[int]] = None,
        step_name: Optional[str] = None,
        step_id: Optional[str] = None,
        group_name: Optional[str] = None,
    ) -> List[Label]:
        """Create a `DEFAULT` label on an asset from shapefiles.

        The shapes of a file become annotations of the job given for that file, drawn with
        the first tool of the job: its points for a `marker` job, its polylines for a
        `polyline` job, its polygons for a `rectangle`, `polygon` or `semantic` job. Their
        coordinates are moved to WGS 84 (EPSG:4326), which Kili uses.

        This method needs the `gis` extra: `pip install kili[gis]`.

        Args:
            project_id: Id of the project.
            asset_external_id: External id of the asset to label.
            shapefile_paths: Paths of the `.shp` files.
            job_names: For each file, the job its shapes belong to.
            category_names: For each file, the category of its shapes.
            from_epsgs: For each file, the EPSG code of its coordinate reference system.
                EPSG:4326 for all by default.
            step_name: Name of the labeling step the label belongs to. Exclusive with
                `step_id`.
            step_id: Id of the labeling step the label belongs to. Exclusive with `step_name`
                and `group_name`.
            group_name: Name of the step group of the step named `step_name`, in the
                multi-group workflow. Needed when several groups have a step of that name.

        Returns:
            The created label, in a list, with its `id` and `asset_id`.

        Raises:
            ValueError: the lists do not have one item per file, a job is not in the project
                or has no tool that draws shapes, the step is not found, or the state of the
                asset does not let you add a label to it.
            ImportError: the `gis` extra is not installed.
            NotFound: the asset is not found in the project.
            GraphQLError: the API refuses the label, which does not fit the ontology for
                instance, or the project does not exist.

        Examples:
            >>> kili.labels.create_default_from_shapefile(
            ...     project_id="my_project",
            ...     asset_external_id="city.tif",
            ...     shapefile_paths=["buildings.shp", "roads.shp"],
            ...     job_names=["POLYGON_JOB", "POLYLINE_JOB"],
            ...     category_names=["BUILDING", "ROAD"],
            ...     from_epsgs=[2154, 2154],
            ... )
        """
        return self._create_from_shapefile(
            LabelType.DEFAULT,
            project_id,
            asset_external_id,
            (shapefile_paths, job_names, category_names, from_epsgs),
            step_name=step_name,
            step_id=step_id,
            group_name=group_name,
        )

    @typechecked
    def create_prediction_from_shapefile(
        self,
        *,
        project_id: str,
        asset_external_id: str,
        shapefile_paths: List[str],
        job_names: List[str],
        category_names: List[str],
        model_name: str,
        from_epsgs: Optional[List[int]] = None,
    ) -> List[Label]:
        """Create a `PREDICTION` label on an asset from shapefiles.

        The shapes of the files become annotations as `create_default_from_shapefile`
        describes. This method needs the `gis` extra: `pip install kili[gis]`.

        Args:
            project_id: Id of the project.
            asset_external_id: External id of the asset the prediction is for.
            shapefile_paths: Paths of the `.shp` files.
            job_names: For each file, the job its shapes belong to.
            category_names: For each file, the category of its shapes.
            model_name: Name of the model that made the prediction.
            from_epsgs: For each file, the EPSG code of its coordinate reference system.
                EPSG:4326 for all by default.

        Returns:
            The created label, in a list, with its `id` and `asset_id`.

        Raises:
            ValueError: `model_name` is empty, the lists do not have one item per file, or a
                job is not in the project or has no tool that draws shapes.
            ImportError: the `gis` extra is not installed.
            NotFound: the asset is not found in the project.
            GraphQLError: the API refuses the label, which does not fit the ontology for
                instance, or the project does not exist.

        Examples:
            >>> kili.labels.create_prediction_from_shapefile(
            ...     project_id="my_project",
            ...     asset_external_id="city.tif",
            ...     shapefile_paths=["predicted_buildings.shp"],
            ...     job_names=["POLYGON_JOB"],
            ...     category_names=["BUILDING"],
            ...     model_name="my_model",
            ... )
        """
        return self._create_from_shapefile(
            LabelType.PREDICTION,
            project_id,
            asset_external_id,
            (shapefile_paths, job_names, category_names, from_epsgs),
            model_name=model_name,
        )

    @typechecked
    def create_inference_from_shapefile(
        self,
        *,
        project_id: str,
        asset_external_id: str,
        shapefile_paths: List[str],
        job_names: List[str],
        category_names: List[str],
        from_epsgs: Optional[List[int]] = None,
        model_name: str,
    ) -> List[Label]:
        """Create an `INFERENCE` label on an asset from shapefiles.

        The shapes of the files become annotations as `create_default_from_shapefile`
        describes. This method needs the `gis` extra: `pip install kili[gis]`.

        Args:
            project_id: Id of the project.
            asset_external_id: External id of the asset the label is for.
            shapefile_paths: Paths of the `.shp` files.
            job_names: For each file, the job its shapes belong to.
            category_names: For each file, the category of its shapes.
            from_epsgs: For each file, the EPSG code of its coordinate reference system.
                EPSG:4326 for all by default.
            model_name: Name of the model that made the label.

        Returns:
            The created label, in a list, with its `id` and `asset_id`.

        Raises:
            ValueError: `model_name` is empty, the lists do not have one item per file, or a
                job is not in the project or has no tool that draws shapes.
            ImportError: the `gis` extra is not installed.
            NotFound: the asset is not found in the project.
            GraphQLError: the API refuses the label, which does not fit the ontology for
                instance, or the project does not exist.

        Examples:
            >>> kili.labels.create_inference_from_shapefile(
            ...     project_id="my_project",
            ...     asset_external_id="city.tif",
            ...     shapefile_paths=["predicted_buildings.shp"],
            ...     job_names=["POLYGON_JOB"],
            ...     category_names=["BUILDING"],
            ...     model_name="my_model",
            ... )
        """
        return self._create_from_shapefile(
            LabelType.INFERENCE,
            project_id,
            asset_external_id,
            (shapefile_paths, job_names, category_names, from_epsgs),
            model_name=model_name,
        )

    def _create_from_geojson(
        self,
        label_type: LabelType,
        project_id: str,
        asset_external_id: str,
        geojson_files: tuple[List[str], Optional[List[str]], Optional[List[str]]],
        **label_arguments: Optional[str],
    ) -> List[Label]:
        # what the arguments alone tell is checked before the project is read
        check_geojson_arguments(*geojson_files)
        self._check_label_arguments(label_type, label_arguments)
        json_interface = get_project_interface(self._api, project_id).json_interface
        json_response = json_response_from_geojson_files(*geojson_files, json_interface)
        return self._create_on_asset(
            label_type, project_id, asset_external_id, json_response, label_arguments
        )

    def _create_from_shapefile(
        self,
        label_type: LabelType,
        project_id: str,
        asset_external_id: str,
        shapefiles: tuple[List[str], List[str], List[str], Optional[List[int]]],
        **label_arguments: Optional[str],
    ) -> List[Label]:
        # what the arguments alone tell is checked before the project is read
        check_shapefile_arguments(*shapefiles)
        self._check_label_arguments(label_type, label_arguments)
        json_interface = get_project_interface(self._api, project_id).json_interface
        json_response = json_response_from_shapefiles(*shapefiles, json_interface)
        return self._create_on_asset(
            label_type, project_id, asset_external_id, json_response, label_arguments
        )

    @staticmethod
    def _check_label_arguments(
        label_type: LabelType, label_arguments: dict[str, Optional[str]]
    ) -> None:
        check_model_name(label_type, label_arguments.get("model_name"))
        check_step_arguments(
            label_arguments.get("step_id"),
            label_arguments.get("step_name"),
            label_arguments.get("group_name"),
        )

    def _create_on_asset(
        self,
        label_type: LabelType,
        project_id: str,
        asset_external_id: str,
        json_response: dict[str, Any],
        label_arguments: dict[str, Optional[str]],
    ) -> List[Label]:
        return append_labels(
            self._api,
            self._client.http_client,
            project_id,
            label_type=label_type,
            json_responses=[json_response],
            asset_ids=None,
            external_ids=[asset_external_id],
            model_name=label_arguments.get("model_name"),
            step_id=label_arguments.get("step_id"),
            step_name=label_arguments.get("step_name"),
            group_name=label_arguments.get("group_name"),
            disable_tqdm=self._disable_tqdm(None),
        )
