"""Client presentation methods for labels."""

# pylint: disable=too-many-lines
import json
import warnings
from collections.abc import Generator, Iterable
from itertools import repeat
from typing import (
    TYPE_CHECKING,
    Any,
    Literal,
    Optional,
    Union,
    cast,
    overload,
)

from kili_formats.format.geojson import geojson_feature_collection_to_kili_json_response
from typeguard import typechecked

from kili.adapters.kili_api_gateway.helpers.queries import QueryOptions
from kili.core.helpers import (
    deprecate,
    is_empty_list_with_warning,
    validate_category_search_query,
)
from kili.domain.asset import AssetExternalId, AssetFilters, AssetId, AssetStatus
from kili.domain.asset.asset import StatusInStep
from kili.domain.asset.helpers import (
    check_asset_identifier_arguments,
    check_asset_workflow_arguments,
)
from kili.domain.label import LabelFilters, LabelId, LabelType
from kili.domain.project import ProjectId
from kili.domain.types import ListOrTuple
from kili.domain.user import UserFilter, UserId
from kili.presentation.client.helpers.common_validators import (
    assert_all_arrays_have_same_size,
    disable_tqdm_if_as_generator,
    resolve_disable_tqdm,
)
from kili.presentation.client.helpers.filter_conversion import (
    extract_step_ids_from_project_steps,
)
from kili.services.export import export_labels
from kili.services.export.exceptions import NoCompatibleJobError
from kili.services.export.types import (
    CocoAnnotationModifier,
    ExportType,
    LabelFormat,
    OntologyVersionFilter,
    SplitOption,
    YoloBoundingBoxes,
)
from kili.use_cases.asset.utils import AssetUseCasesUtils
from kili.use_cases.label import LabelUseCases
from kili.use_cases.label.process_shapefiles import get_json_response_from_shapefiles
from kili.use_cases.label.types import LabelToCreateUseCaseInput
from kili.use_cases.project.project import ProjectUseCases
from kili.utils.labels.geojson import (
    enrich_geojson_with_kili_properties,
    enrich_geojson_with_specific_mapping,
)
from kili.utils.labels.parsing import ParsedLabel
from kili.utils.logcontext import for_all_methods, log_call

from .base import BaseClientMethods

if TYPE_CHECKING:
    import pandas as pd


@for_all_methods(log_call, exclude=["__init__"])
class LabelClientMethods(BaseClientMethods):
    """Methods attached to the Kili client, to run actions on labels."""

    @typechecked
    def count_labels(
        self,
        project_id: str,
        asset_id: Optional[str] = None,
        asset_status_in: Optional[list[AssetStatus]] = None,
        asset_external_id_in: Optional[list[str]] = None,
        asset_external_id_strictly_in: Optional[list[str]] = None,
        asset_step_name_in: Optional[list[str]] = None,
        asset_step_status_in: Optional[list[StatusInStep]] = None,
        asset_group_name_in: Optional[list[str]] = None,
        asset_group_name_not_in: Optional[list[str]] = None,
        author_in: Optional[list[str]] = None,
        created_at: Optional[str] = None,
        created_at_gte: Optional[str] = None,
        created_at_lte: Optional[str] = None,
        honeypot_mark_gte: Optional[float] = None,
        honeypot_mark_lte: Optional[float] = None,
        label_id: Optional[str] = None,
        type_in: Optional[list[LabelType]] = None,
        user_id: Optional[str] = None,
        category_search: Optional[str] = None,
        id_contains: Optional[list[str]] = None,
        asset_step_id_in: Optional[list[str]] = None,
    ) -> int:
        # pylint: disable=line-too-long
        """Get the number of labels for the given parameters.

        Args:
            project_id: Identifier of the project.
            asset_id: Identifier of the asset.
            asset_status_in: Returned labels should have a status that belongs to that list, if given.
                Possible choices : `TODO`, `ONGOING`, `LABELED` or `REVIEWED`
            asset_external_id_in: Returned labels should have an external id that belongs to that list, if given.
            asset_external_id_strictly_in: Returned labels should have an external id that exactly matches one of the ids in that list, if given.
            asset_step_name_in: Returned assets are in a step whose name belong to that list, if given.
                Only applicable if the project uses the multi-step or multi-group workflow.
                Step names are unique per group only: a name several groups use matches the step
                of each of them, unless `group_name_in` narrows it down.
            asset_step_id_in: Returned assets are in a step whose id belong to that list, if given.
                Exclusive with `asset_step_name_in`.
                Only applicable if the project uses the multi-step or multi-group workflow.
            asset_step_status_in: Returned assets have the status of their step that belongs to that list, if given.
                Possible choices: `TO_DO`, `DOING`, `IN_PROGRESS`, `PARTIALLY_DONE`, `REWORK`, `REDO`, `DONE`, `SKIPPED`.
                Only applicable if the project uses the multi-step or multi-group workflow. Note that `DOING` and `REDO` are deprecated, use `IN_PROGRESS` and `REWORK` instead.
            asset_group_name_in: Returned assets belong to a workflow step group whose name is in the list, if given.
                Only applicable if the project uses the multi-group workflow.
            asset_group_name_not_in: Returned assets do not belong to a workflow step group whose name is in the list, if given.
                Only applicable if the project uses the multi-group workflow.
            author_in: Returned labels should have been made by authors in that list, if given.
                An author can be designated by the first name, the last name, or the first name + last name.
            created_at: Returned labels should have a label whose creation date is equal to this date.
            created_at_gte: Returned labels should have a label whose creation date is greater than this date.
            created_at_lte: Returned labels should have a label whose creation date is lower than this date.
            honeypot_mark_gte: Returned labels should have a label whose honeypot is greater than this number.
            honeypot_mark_lte: Returned labels should have a label whose honeypot is lower than this number.
            label_id: Identifier of the label.
            type_in: Returned labels should have a label whose type belongs to that list, if given.
            user_id: Identifier of the user.
            category_search: Query to filter labels based on the content of their jsonResponse
            id_contains: Filters out labels not belonging to that list. If empty, no filtering is applied.

        !!! info "Dates format"
            Date strings should have format: "YYYY-MM-DD"

        Returns:
            The number of labels with the parameters provided
        """
        if category_search:
            validate_category_search_query(category_search)

        if asset_step_status_in is not None and "DOING" in asset_step_status_in:
            warnings.warn(
                "Step status 'DOING' is deprecated, use 'IN_PROGRESS' instead",
                DeprecationWarning,
                stacklevel=1,
            )
        if asset_step_status_in is not None and "REDO" in asset_step_status_in:
            warnings.warn(
                "Step status 'REDO' is deprecated, use 'REWORK' instead",
                DeprecationWarning,
                stacklevel=1,
            )

        if asset_step_id_in is not None and asset_step_name_in is not None:
            raise ValueError(
                "Filters asset_step_id_in and asset_step_name_in both given: use only one of them."
            )
        if (
            asset_status_in is not None
            or asset_step_name_in is not None
            or asset_step_status_in is not None
            or asset_group_name_in is not None
            or asset_group_name_not_in is not None
        ):
            project_use_cases = ProjectUseCases(self.kili_api_gateway)
            (
                project_steps,
                project_workflow_version,
            ) = project_use_cases.get_project_steps_and_version(project_id)
            check_asset_workflow_arguments(
                project_workflow_version=project_workflow_version,
                asset_workflow_filters={
                    "skipped": None,
                    "step_name_in": asset_step_name_in,
                    "has_step_id_filter": asset_step_id_in is not None,
                    "step_status_in": asset_step_status_in,
                    "status_in": asset_status_in,
                    "group_name_in": asset_group_name_in,
                    "group_name_not_in": asset_group_name_not_in,
                },
            )
            if project_workflow_version in ("V2", "V3") and asset_step_name_in is not None:
                asset_step_id_in = extract_step_ids_from_project_steps(
                    project_steps=project_steps,
                    step_name_in=asset_step_name_in,
                )

        filters = LabelFilters(
            project_id=ProjectId(project_id),
            asset=AssetFilters(
                project_id=ProjectId(project_id),
                asset_id=AssetId(asset_id) if asset_id else None,
                status_in=asset_status_in,
                external_id_in=(
                    cast(ListOrTuple[AssetExternalId], asset_external_id_in)
                    if asset_external_id_in
                    else None
                ),
                external_id_strictly_in=(
                    cast(ListOrTuple[AssetExternalId], asset_external_id_strictly_in)
                    if asset_external_id_strictly_in
                    else None
                ),
                step_id_in=asset_step_id_in,
                step_status_in=asset_step_status_in,
                group_name_in=asset_group_name_in if asset_group_name_in else None,
                group_name_not_in=asset_group_name_not_in if asset_group_name_not_in else None,
            ),
            author_in=author_in,
            created_at=created_at,
            created_at_gte=created_at_gte,
            created_at_lte=created_at_lte,
            honeypot_mark_gte=honeypot_mark_gte,
            honeypot_mark_lte=honeypot_mark_lte,
            id_in=cast(list[LabelId], id_contains) if id_contains else None,
            id=LabelId(label_id) if label_id else None,
            type_in=type_in,
            user=UserFilter(id=UserId(user_id)) if user_id else None,
            search=category_search,
            consensus_mark_gte=None,
            consensus_mark_lte=None,
            labeler_in=None,
            reviewer_in=None,
        )

        return LabelUseCases(self.kili_api_gateway).count_labels(filters=filters)

    @overload
    def labels(
        self,
        project_id: str,
        asset_id: Optional[str] = None,
        asset_status_in: Optional[ListOrTuple[AssetStatus]] = None,
        asset_external_id_in: Optional[list[str]] = None,
        asset_external_id_strictly_in: Optional[list[str]] = None,
        asset_step_name_in: Optional[list[str]] = None,
        asset_step_status_in: Optional[list[StatusInStep]] = None,
        asset_group_name_in: Optional[list[str]] = None,
        asset_group_name_not_in: Optional[list[str]] = None,
        author_in: Optional[list[str]] = None,
        created_at: Optional[str] = None,
        created_at_gte: Optional[str] = None,
        created_at_lte: Optional[str] = None,
        fields: ListOrTuple[str] = (
            "author.email",
            "author.id",
            "id",
            "jsonResponse",
            "labelType",
            "secondsToLabel",
            "isLatestLabelForUser",
            "assetId",
        ),
        first: Optional[int] = None,
        honeypot_mark_gte: Optional[float] = None,
        honeypot_mark_lte: Optional[float] = None,
        id_contains: Optional[list[str]] = None,
        label_id: Optional[str] = None,
        skip: int = 0,
        type_in: Optional[list[LabelType]] = None,
        user_id: Optional[str] = None,
        disable_tqdm: Optional[bool] = None,
        category_search: Optional[str] = None,
        output_format: Literal["dict"] = "dict",
        *,
        as_generator: Literal[True],
        asset_step_id_in: Optional[list[str]] = None,
    ) -> Generator[dict, None, None]:
        ...

    @overload
    def labels(
        self,
        project_id: str,
        asset_id: Optional[str] = None,
        asset_status_in: Optional[ListOrTuple[AssetStatus]] = None,
        asset_external_id_in: Optional[list[str]] = None,
        asset_external_id_strictly_in: Optional[list[str]] = None,
        asset_step_name_in: Optional[list[str]] = None,
        asset_step_status_in: Optional[list[StatusInStep]] = None,
        asset_group_name_in: Optional[list[str]] = None,
        asset_group_name_not_in: Optional[list[str]] = None,
        author_in: Optional[list[str]] = None,
        created_at: Optional[str] = None,
        created_at_gte: Optional[str] = None,
        created_at_lte: Optional[str] = None,
        fields: ListOrTuple[str] = (
            "author.email",
            "author.id",
            "id",
            "jsonResponse",
            "labelType",
            "secondsToLabel",
            "isLatestLabelForUser",
            "assetId",
        ),
        first: Optional[int] = None,
        honeypot_mark_gte: Optional[float] = None,
        honeypot_mark_lte: Optional[float] = None,
        id_contains: Optional[list[str]] = None,
        label_id: Optional[str] = None,
        skip: int = 0,
        type_in: Optional[list[LabelType]] = None,
        user_id: Optional[str] = None,
        disable_tqdm: Optional[bool] = None,
        category_search: Optional[str] = None,
        output_format: Literal["dict"] = "dict",
        *,
        as_generator: Literal[False] = False,
        asset_step_id_in: Optional[list[str]] = None,
    ) -> list[dict]:
        ...

    @overload
    def labels(
        self,
        project_id: str,
        asset_id: Optional[str] = None,
        asset_status_in: Optional[ListOrTuple[AssetStatus]] = None,
        asset_external_id_in: Optional[list[str]] = None,
        asset_external_id_strictly_in: Optional[list[str]] = None,
        asset_step_name_in: Optional[list[str]] = None,
        asset_step_status_in: Optional[list[StatusInStep]] = None,
        asset_group_name_in: Optional[list[str]] = None,
        asset_group_name_not_in: Optional[list[str]] = None,
        author_in: Optional[list[str]] = None,
        created_at: Optional[str] = None,
        created_at_gte: Optional[str] = None,
        created_at_lte: Optional[str] = None,
        fields: ListOrTuple[str] = (
            "author.email",
            "author.id",
            "id",
            "jsonResponse",
            "labelType",
            "secondsToLabel",
            "isLatestLabelForUser",
            "assetId",
        ),
        first: Optional[int] = None,
        honeypot_mark_gte: Optional[float] = None,
        honeypot_mark_lte: Optional[float] = None,
        id_contains: Optional[list[str]] = None,
        label_id: Optional[str] = None,
        skip: int = 0,
        type_in: Optional[list[LabelType]] = None,
        user_id: Optional[str] = None,
        disable_tqdm: Optional[bool] = None,
        category_search: Optional[str] = None,
        output_format: Literal["parsed_label"] = "parsed_label",
        *,
        as_generator: Literal[False] = False,
        asset_step_id_in: Optional[list[str]] = None,
    ) -> list[ParsedLabel]:
        ...

    @overload
    def labels(
        self,
        project_id: str,
        asset_id: Optional[str] = None,
        asset_status_in: Optional[ListOrTuple[AssetStatus]] = None,
        asset_external_id_in: Optional[list[str]] = None,
        asset_external_id_strictly_in: Optional[list[str]] = None,
        asset_step_name_in: Optional[list[str]] = None,
        asset_step_status_in: Optional[list[StatusInStep]] = None,
        asset_group_name_in: Optional[list[str]] = None,
        asset_group_name_not_in: Optional[list[str]] = None,
        author_in: Optional[list[str]] = None,
        created_at: Optional[str] = None,
        created_at_gte: Optional[str] = None,
        created_at_lte: Optional[str] = None,
        fields: ListOrTuple[str] = (
            "author.email",
            "author.id",
            "id",
            "jsonResponse",
            "labelType",
            "secondsToLabel",
            "isLatestLabelForUser",
            "assetId",
        ),
        first: Optional[int] = None,
        honeypot_mark_gte: Optional[float] = None,
        honeypot_mark_lte: Optional[float] = None,
        id_contains: Optional[list[str]] = None,
        label_id: Optional[str] = None,
        skip: int = 0,
        type_in: Optional[list[LabelType]] = None,
        user_id: Optional[str] = None,
        disable_tqdm: Optional[bool] = None,
        category_search: Optional[str] = None,
        output_format: Literal["parsed_label"] = "parsed_label",
        *,
        as_generator: Literal[True] = True,
        asset_step_id_in: Optional[list[str]] = None,
    ) -> Generator[ParsedLabel, None, None]:
        ...

    @typechecked
    def labels(
        self,
        project_id: str,
        asset_id: Optional[str] = None,
        asset_status_in: Optional[ListOrTuple[AssetStatus]] = None,
        asset_external_id_in: Optional[list[str]] = None,
        asset_external_id_strictly_in: Optional[list[str]] = None,
        asset_step_name_in: Optional[list[str]] = None,
        asset_step_status_in: Optional[list[StatusInStep]] = None,
        asset_group_name_in: Optional[list[str]] = None,
        asset_group_name_not_in: Optional[list[str]] = None,
        author_in: Optional[list[str]] = None,
        created_at: Optional[str] = None,
        created_at_gte: Optional[str] = None,
        created_at_lte: Optional[str] = None,
        fields: ListOrTuple[str] = (
            "author.email",
            "author.id",
            "id",
            "jsonResponse",
            "labelType",
            "secondsToLabel",
            "isLatestLabelForUser",
            "assetId",
        ),
        first: Optional[int] = None,
        honeypot_mark_gte: Optional[float] = None,
        honeypot_mark_lte: Optional[float] = None,
        id_contains: Optional[list[str]] = None,
        label_id: Optional[str] = None,
        skip: int = 0,
        type_in: Optional[list[LabelType]] = None,
        user_id: Optional[str] = None,
        disable_tqdm: Optional[bool] = None,
        category_search: Optional[str] = None,
        output_format: Literal["dict", "parsed_label"] = "dict",
        *,
        as_generator: bool = False,
        asset_step_id_in: Optional[list[str]] = None,
    ) -> Iterable[Union[dict, ParsedLabel]]:
        # pylint: disable=line-too-long
        """Get a label list or a label generator from a project based on a set of criteria.

        Args:
            project_id: Identifier of the project.
            asset_id: Identifier of the asset.
            asset_status_in: Returned labels should have a status that belongs to that list, if given.
                Possible choices : `TODO`, `ONGOING`, `LABELED`, `TO REVIEW` or `REVIEWED`.
            asset_external_id_in: Returned labels should have an external id that belongs to that list, if given.
            asset_external_id_strictly_in: Returned labels should have an external id that exactly matches one of the ids in that list, if given.
            asset_step_name_in: Returned assets are in a step whose name belong to that list, if given.
                Only applicable if the project uses the multi-step or multi-group workflow.
                Step names are unique per group only: a name several groups use matches the step
                of each of them, unless `group_name_in` narrows it down.
            asset_step_id_in: Returned assets are in a step whose id belong to that list, if given.
                Exclusive with `asset_step_name_in`.
                Only applicable if the project uses the multi-step or multi-group workflow.
            asset_step_status_in: Returned assets have the status of their step that belongs to that list, if given.
                Possible choices: `TO_DO`, `DOING`, `IN_PROGRESS`, `PARTIALLY_DONE`, `REWORK`, `REDO`, `DONE`, `SKIPPED`.
                Only applicable if the project uses the multi-step or multi-group workflow. Note that `DOING` and `REDO` are deprecated, use `IN_PROGRESS` and `REWORK` instead.
            asset_group_name_in: Returned assets belong to a workflow step group whose name is in the list, if given.
                Only applicable if the project uses the multi-group workflow.
            asset_group_name_not_in: Returned assets do not belong to a workflow step group whose name is in the list, if given.
                Only applicable if the project uses the multi-group workflow.
            author_in: Returned labels should have been made by authors in that list, if given.
                An author can be designated by the first name, the last name, or the first name + last name.
            created_at: Returned labels should have their creation date equal to this date.
            created_at_gte: Returned labels should have their creation date greater or equal to this date.
            created_at_lte: Returned labels should have their creation date lower or equal to this date.
            fields: All the fields to request among the possible fields for the labels.
                See [the documentation](https://api-docs.kili-technology.com/types/objects/label) for all possible fields.
            first: Maximum number of labels to return.
            honeypot_mark_gte: Returned labels should have a label whose honeypot is greater than this number.
            honeypot_mark_lte: Returned labels should have a label whose honeypot is lower than this number.
            id_contains: Filters out labels not belonging to that list. If empty, no filtering is applied.
            label_id: Identifier of the label.
            skip: Number of labels to skip (they are ordered by their date of creation, first to last).
            type_in: Returned labels should have a label whose type belongs to that list, if given.
            user_id: Identifier of the user.
            disable_tqdm: If `True`, the progress bar will be disabled.
            as_generator: If `True`, a generator on the labels is returned.
            category_search: Query to filter labels based on the content of their jsonResponse.
            output_format: If `dict`, the output is an iterable of Python dictionaries.
                If `parsed_label`, the output is an iterable of parsed labels objects. More information on parsed labels in the [documentation](https://python-sdk-docs.kili-technology.com/latest/sdk/tutorials/label_parsing/).

        !!! info "Dates format"
            Date strings should have format: "YYYY-MM-DD"

        Returns:
            An iterable of labels.

        Examples:
            >>> kili.labels(project_id=project_id, fields=['jsonResponse', 'labelOf.externalId']) # returns a list of all labels of a project and their assets external ID
            >>> kili.labels(project_id=project_id, fields=['jsonResponse'], as_generator=True) # returns a generator of all labels of a project

        !!! example "How to filter based on label categories"
            The search query is composed of logical expressions following this format:

                [job_name].[category_name].count [comparaison_operator] [value]
            where:

            - `[job_name]` is the name of the job in the interface
            - `[category_name]` is the name of the category in the interface for this job
            - `[comparaison_operator]` can be one of: [`==`, `>=`, `<=`, `<`, `>`]
            - `[value]` is an integer that represents the count of such objects of the given category in the label

            These operations can be separated by OR and AND operators

        Example:
                category_search = `JOB_CLASSIF.CATEGORY_A.count > 0`
                category_search = `JOB_CLASSIF.CATEGORY_A.count > 0 OR JOB_NER.CATEGORY_B.count > 0`
                category_search = `(JOB_CLASSIF.CATEGORY_A.count > 0 OR JOB_NER.CATEGORY_B.count > 0) AND JOB_BBOX.CATEGORY_C.count > 10`
        """
        if category_search:
            validate_category_search_query(category_search)

        if asset_step_status_in is not None and "DOING" in asset_step_status_in:
            warnings.warn(
                "Step status 'DOING' is deprecated, use 'IN_PROGRESS' instead",
                DeprecationWarning,
                stacklevel=1,
            )
        if asset_step_status_in is not None and "REDO" in asset_step_status_in:
            warnings.warn(
                "Step status 'REDO' is deprecated, use 'REWORK' instead",
                DeprecationWarning,
                stacklevel=1,
            )

        disable_tqdm = resolve_disable_tqdm(disable_tqdm, getattr(self, "disable_tqdm", None))
        disable_tqdm = disable_tqdm_if_as_generator(as_generator, disable_tqdm)
        options = QueryOptions(disable_tqdm, first, skip)

        if asset_step_id_in is not None and asset_step_name_in is not None:
            raise ValueError(
                "Filters asset_step_id_in and asset_step_name_in both given: use only one of them."
            )
        if (
            asset_status_in is not None
            or asset_step_name_in is not None
            or asset_step_status_in is not None
            or asset_group_name_in is not None
            or asset_group_name_not_in is not None
        ):
            project_use_cases = ProjectUseCases(self.kili_api_gateway)
            (
                project_steps,
                project_workflow_version,
            ) = project_use_cases.get_project_steps_and_version(project_id)
            check_asset_workflow_arguments(
                project_workflow_version=project_workflow_version,
                asset_workflow_filters={
                    "skipped": None,
                    "step_name_in": asset_step_name_in,
                    "has_step_id_filter": asset_step_id_in is not None,
                    "step_status_in": asset_step_status_in,
                    "status_in": asset_status_in,
                    "group_name_in": asset_group_name_in,
                    "group_name_not_in": asset_group_name_not_in,
                },
            )
            if project_workflow_version in ("V2", "V3") and asset_step_name_in is not None:
                asset_step_id_in = extract_step_ids_from_project_steps(
                    project_steps=project_steps,
                    step_name_in=asset_step_name_in,
                )

        filters = LabelFilters(
            project_id=ProjectId(project_id),
            asset=AssetFilters(
                project_id=ProjectId(project_id),
                asset_id=AssetId(asset_id) if asset_id else None,
                status_in=asset_status_in,
                external_id_in=(
                    cast(ListOrTuple[AssetExternalId], asset_external_id_in)
                    if asset_external_id_in
                    else None
                ),
                external_id_strictly_in=(
                    cast(ListOrTuple[AssetExternalId], asset_external_id_strictly_in)
                    if asset_external_id_strictly_in
                    else None
                ),
                step_id_in=asset_step_id_in,
                step_status_in=asset_step_status_in,
                group_name_in=asset_group_name_in if asset_group_name_in else None,
                group_name_not_in=asset_group_name_not_in if asset_group_name_not_in else None,
            ),
            author_in=author_in,
            created_at=created_at,
            created_at_gte=created_at_gte,
            created_at_lte=created_at_lte,
            honeypot_mark_gte=honeypot_mark_gte,
            honeypot_mark_lte=honeypot_mark_lte,
            id_in=cast(list[LabelId], id_contains) if id_contains else None,
            id=LabelId(label_id) if label_id else None,
            type_in=type_in,
            user=UserFilter(id=UserId(user_id)) if user_id else None,
            search=category_search,
            consensus_mark_gte=None,
            consensus_mark_lte=None,
            labeler_in=None,
            reviewer_in=None,
        )

        labels_gen = LabelUseCases(self.kili_api_gateway).list_labels(
            filters=filters,
            options=options,
            fields=fields,
            output_format=output_format,
            project_id=ProjectId(project_id),
        )

        if as_generator:
            return labels_gen
        return list(labels_gen)

    @overload
    def predictions(
        self,
        project_id: str,
        asset_id: Optional[str] = None,
        asset_status_in: Optional[ListOrTuple[AssetStatus]] = None,
        asset_external_id_in: Optional[list[str]] = None,
        asset_step_name_in: Optional[list[str]] = None,
        asset_step_status_in: Optional[list[StatusInStep]] = None,
        author_in: Optional[list[str]] = None,
        created_at: Optional[str] = None,
        created_at_gte: Optional[str] = None,
        created_at_lte: Optional[str] = None,
        fields: ListOrTuple[str] = (
            "author.email",
            "author.id",
            "id",
            "jsonResponse",
            "labelType",
            "modelName",
        ),
        first: Optional[int] = None,
        honeypot_mark_gte: Optional[float] = None,
        honeypot_mark_lte: Optional[float] = None,
        id_contains: Optional[list[str]] = None,
        label_id: Optional[str] = None,
        skip: int = 0,
        user_id: Optional[str] = None,
        disable_tqdm: Optional[bool] = None,
        category_search: Optional[str] = None,
        *,
        as_generator: Literal[True],
        asset_step_id_in: Optional[list[str]] = None,
    ) -> Generator[dict, None, None]:
        ...

    @overload
    def predictions(
        self,
        project_id: str,
        asset_id: Optional[str] = None,
        asset_status_in: Optional[ListOrTuple[AssetStatus]] = None,
        asset_external_id_in: Optional[list[str]] = None,
        asset_step_name_in: Optional[list[str]] = None,
        asset_step_status_in: Optional[list[StatusInStep]] = None,
        author_in: Optional[list[str]] = None,
        created_at: Optional[str] = None,
        created_at_gte: Optional[str] = None,
        created_at_lte: Optional[str] = None,
        fields: ListOrTuple[str] = (
            "author.email",
            "author.id",
            "id",
            "jsonResponse",
            "labelType",
            "modelName",
        ),
        first: Optional[int] = None,
        honeypot_mark_gte: Optional[float] = None,
        honeypot_mark_lte: Optional[float] = None,
        id_contains: Optional[list[str]] = None,
        label_id: Optional[str] = None,
        skip: int = 0,
        user_id: Optional[str] = None,
        disable_tqdm: Optional[bool] = None,
        category_search: Optional[str] = None,
        *,
        as_generator: Literal[False] = False,
        asset_step_id_in: Optional[list[str]] = None,
    ) -> list[dict]:
        ...

    @typechecked
    def predictions(
        self,
        project_id: str,
        asset_id: Optional[str] = None,
        asset_status_in: Optional[ListOrTuple[AssetStatus]] = None,
        asset_external_id_in: Optional[list[str]] = None,
        asset_step_name_in: Optional[list[str]] = None,
        asset_step_status_in: Optional[list[StatusInStep]] = None,
        author_in: Optional[list[str]] = None,
        created_at: Optional[str] = None,
        created_at_gte: Optional[str] = None,
        created_at_lte: Optional[str] = None,
        fields: ListOrTuple[str] = (
            "author.email",
            "author.id",
            "id",
            "jsonResponse",
            "labelType",
            "modelName",
        ),
        first: Optional[int] = None,
        honeypot_mark_gte: Optional[float] = None,
        honeypot_mark_lte: Optional[float] = None,
        id_contains: Optional[list[str]] = None,
        label_id: Optional[str] = None,
        skip: int = 0,
        user_id: Optional[str] = None,
        disable_tqdm: Optional[bool] = None,
        category_search: Optional[str] = None,
        *,
        as_generator: bool = False,
        asset_step_id_in: Optional[list[str]] = None,
    ) -> Iterable[dict]:
        # pylint: disable=line-too-long
        """Get prediction labels from a project based on a set of criteria.

        This method is equivalent to the `kili.labels()` method, but it only returns label of type "PREDICTION".

        Args:
            project_id: Identifier of the project.
            asset_id: Identifier of the asset.
            asset_status_in: Returned labels should have a status that belongs to that list, if given.
                Possible choices : `TODO`, `ONGOING`, `LABELED`, `TO REVIEW` or `REVIEWED`
            asset_external_id_in: Returned labels should have an external id that belongs to that list, if given.
            asset_step_name_in: Returned assets are in a step whose name belong to that list, if given.
                Only applicable if the project uses the multi-step or multi-group workflow.
                Step names are unique per group only: a name several groups use matches the step
                of each of them, unless `group_name_in` narrows it down.
            asset_step_id_in: Returned assets are in a step whose id belong to that list, if given.
                Exclusive with `asset_step_name_in`.
                Only applicable if the project uses the multi-step or multi-group workflow.
            asset_step_status_in: Returned assets have the status of their step that belongs to that list, if given.
                Possible choices: `TO_DO`, `DOING`, `IN_PROGRESS`, `PARTIALLY_DONE`, `REWORK`, `REDO`, `DONE`, `SKIPPED`.
                Only applicable if the project uses the multi-step or multi-group workflow. Note that `DOING` and `REDO` are deprecated, use `IN_PROGRESS` and `REWORK` instead.
            author_in: Returned labels should have been made by authors in that list, if given.
                An author can be designated by the first name, the last name, or the first name + last name.
            created_at: Returned labels should have a label whose creation date is equal to this date.
            created_at_gte: Returned labels should have a label whose creation date is greater than this date.
            created_at_lte: Returned labels should have a label whose creation date is lower than this date.
            fields: All the fields to request among the possible fields for the labels.
                See [the documentation](https://api-docs.kili-technology.com/types/objects/label) for all possible fields.
            first: Maximum number of labels to return.
            honeypot_mark_gte: Returned labels should have a label whose honeypot is greater than this number.
            honeypot_mark_lte: Returned labels should have a label whose honeypot is lower than this number.
            id_contains: Filters out labels not belonging to that list. If empty, no filtering is applied.
            label_id: Identifier of the label.
            skip: Number of labels to skip (they are ordered by their date of creation, first to last).
            user_id: Identifier of the user.
            disable_tqdm: If `True`, the progress bar will be disabled
            as_generator: If `True`, a generator on the labels is returned.
            category_search: Query to filter labels based on the content of their jsonResponse

        Returns:
            An iterable of labels.

        Examples:
            >>> kili.predictions(project_id=project_id) # returns a list of prediction labels of a project
        """
        if asset_step_status_in is not None and "DOING" in asset_step_status_in:
            warnings.warn(
                "Step status 'DOING' is deprecated, use 'IN_PROGRESS' instead",
                DeprecationWarning,
                stacklevel=1,
            )
        if asset_step_status_in is not None and "REDO" in asset_step_status_in:
            warnings.warn(
                "Step status 'REDO' is deprecated, use 'REWORK' instead",
                DeprecationWarning,
                stacklevel=1,
            )

        if as_generator:
            return self.labels(
                project_id=project_id,
                asset_id=asset_id,
                asset_status_in=asset_status_in,
                asset_external_id_in=asset_external_id_in,
                asset_step_name_in=asset_step_name_in,
                asset_step_id_in=asset_step_id_in,
                asset_step_status_in=asset_step_status_in,
                author_in=author_in,
                created_at=created_at,
                created_at_gte=created_at_gte,
                created_at_lte=created_at_lte,
                fields=fields,
                first=first,
                honeypot_mark_gte=honeypot_mark_gte,
                honeypot_mark_lte=honeypot_mark_lte,
                id_contains=id_contains,
                label_id=label_id,
                skip=skip,
                type_in=["PREDICTION"],
                user_id=user_id,
                disable_tqdm=disable_tqdm,
                category_search=category_search,
                as_generator=True,
            )
        return self.labels(
            project_id=project_id,
            asset_id=asset_id,
            asset_status_in=asset_status_in,
            asset_external_id_in=asset_external_id_in,
            asset_step_name_in=asset_step_name_in,
            asset_step_id_in=asset_step_id_in,
            asset_step_status_in=asset_step_status_in,
            author_in=author_in,
            created_at=created_at,
            created_at_gte=created_at_gte,
            created_at_lte=created_at_lte,
            fields=fields,
            first=first,
            honeypot_mark_gte=honeypot_mark_gte,
            honeypot_mark_lte=honeypot_mark_lte,
            id_contains=id_contains,
            label_id=label_id,
            skip=skip,
            type_in=["PREDICTION"],
            user_id=user_id,
            disable_tqdm=disable_tqdm,
            category_search=category_search,
            as_generator=False,
        )

    @overload
    def inferences(
        self,
        project_id: str,
        asset_id: Optional[str] = None,
        asset_status_in: Optional[ListOrTuple[AssetStatus]] = None,
        asset_external_id_in: Optional[list[str]] = None,
        asset_step_name_in: Optional[list[str]] = None,
        asset_step_status_in: Optional[list[StatusInStep]] = None,
        author_in: Optional[list[str]] = None,
        created_at: Optional[str] = None,
        created_at_gte: Optional[str] = None,
        created_at_lte: Optional[str] = None,
        fields: ListOrTuple[str] = (
            "author.email",
            "author.id",
            "id",
            "jsonResponse",
            "labelType",
            "modelName",
        ),
        first: Optional[int] = None,
        honeypot_mark_gte: Optional[float] = None,
        honeypot_mark_lte: Optional[float] = None,
        id_contains: Optional[list[str]] = None,
        label_id: Optional[str] = None,
        skip: int = 0,
        user_id: Optional[str] = None,
        disable_tqdm: Optional[bool] = None,
        category_search: Optional[str] = None,
        *,
        as_generator: Literal[True],
        asset_step_id_in: Optional[list[str]] = None,
    ) -> Generator[dict, None, None]:
        ...

    @overload
    def inferences(
        self,
        project_id: str,
        asset_id: Optional[str] = None,
        asset_status_in: Optional[ListOrTuple[AssetStatus]] = None,
        asset_external_id_in: Optional[list[str]] = None,
        asset_step_name_in: Optional[list[str]] = None,
        asset_step_status_in: Optional[list[StatusInStep]] = None,
        author_in: Optional[list[str]] = None,
        created_at: Optional[str] = None,
        created_at_gte: Optional[str] = None,
        created_at_lte: Optional[str] = None,
        fields: ListOrTuple[str] = (
            "author.email",
            "author.id",
            "id",
            "jsonResponse",
            "labelType",
            "modelName",
        ),
        first: Optional[int] = None,
        honeypot_mark_gte: Optional[float] = None,
        honeypot_mark_lte: Optional[float] = None,
        id_contains: Optional[list[str]] = None,
        label_id: Optional[str] = None,
        skip: int = 0,
        user_id: Optional[str] = None,
        disable_tqdm: Optional[bool] = None,
        category_search: Optional[str] = None,
        *,
        as_generator: Literal[False] = False,
        asset_step_id_in: Optional[list[str]] = None,
    ) -> list[dict]:
        ...

    @typechecked
    def inferences(
        self,
        project_id: str,
        asset_id: Optional[str] = None,
        asset_status_in: Optional[ListOrTuple[AssetStatus]] = None,
        asset_external_id_in: Optional[list[str]] = None,
        asset_step_name_in: Optional[list[str]] = None,
        asset_step_status_in: Optional[list[StatusInStep]] = None,
        author_in: Optional[list[str]] = None,
        created_at: Optional[str] = None,
        created_at_gte: Optional[str] = None,
        created_at_lte: Optional[str] = None,
        fields: ListOrTuple[str] = (
            "author.email",
            "author.id",
            "id",
            "jsonResponse",
            "labelType",
            "modelName",
        ),
        first: Optional[int] = None,
        honeypot_mark_gte: Optional[float] = None,
        honeypot_mark_lte: Optional[float] = None,
        id_contains: Optional[list[str]] = None,
        label_id: Optional[str] = None,
        skip: int = 0,
        user_id: Optional[str] = None,
        disable_tqdm: Optional[bool] = None,
        category_search: Optional[str] = None,
        *,
        as_generator: bool = False,
        asset_step_id_in: Optional[list[str]] = None,
    ) -> Iterable[dict]:
        # pylint: disable=line-too-long
        """Get inference labels from a project based on a set of criteria.

        This method is equivalent to the `kili.labels()` method, but it only returns label of type "INFERENCE".

        Args:
            project_id: Identifier of the project.
            asset_id: Identifier of the asset.
            asset_status_in: Returned labels should have a status that belongs to that list, if given.
                Possible choices : `TODO`, `ONGOING`, `LABELED`, `TO REVIEW` or `REVIEWED`
            asset_external_id_in: Returned labels should have an external id that belongs to that list, if given.
            asset_step_name_in: Returned assets are in a step whose name belong to that list, if given.
                Only applicable if the project uses the multi-step or multi-group workflow.
                Step names are unique per group only: a name several groups use matches the step
                of each of them, unless `group_name_in` narrows it down.
            asset_step_id_in: Returned assets are in a step whose id belong to that list, if given.
                Exclusive with `asset_step_name_in`.
                Only applicable if the project uses the multi-step or multi-group workflow.
            asset_step_status_in: Returned assets have the status of their step that belongs to that list, if given.
                Possible choices: `TO_DO`, `DOING`, `IN_PROGRESS`, `PARTIALLY_DONE`, `REWORK`, `REDO`, `DONE`, `SKIPPED`.
                Only applicable if the project uses the multi-step or multi-group workflow. Note that `DOING` and `REDO` are deprecated, use `IN_PROGRESS` and `REWORK` instead.
            author_in: Returned labels should have been made by authors in that list, if given.
                An author can be designated by the first name, the last name, or the first name + last name.
            created_at: Returned labels should have a label whose creation date is equal to this date.
            created_at_gte: Returned labels should have a label whose creation date is greater than this date.
            created_at_lte: Returned labels should have a label whose creation date is lower than this date.
            fields: All the fields to request among the possible fields for the labels.
                See [the documentation](https://api-docs.kili-technology.com/types/objects/label) for all possible fields.
            first: Maximum number of labels to return.
            honeypot_mark_gte: Returned labels should have a label whose honeypot is greater than this number.
            honeypot_mark_lte: Returned labels should have a label whose honeypot is lower than this number.
            id_contains: Filters out labels not belonging to that list. If empty, no filtering is applied.
            label_id: Identifier of the label.
            skip: Number of labels to skip (they are ordered by their date of creation, first to last).
            user_id: Identifier of the user.
            disable_tqdm: If `True`, the progress bar will be disabled
            as_generator: If `True`, a generator on the labels is returned.
            category_search: Query to filter labels based on the content of their jsonResponse

        Returns:
            An iterable of inference labels.

        Examples:
            >>> kili.inferences(project_id=project_id) # returns a list of inference labels of a project
        """
        if asset_step_status_in is not None and "DOING" in asset_step_status_in:
            warnings.warn(
                "Step status 'DOING' is deprecated, use 'IN_PROGRESS' instead",
                DeprecationWarning,
                stacklevel=1,
            )
        if asset_step_status_in is not None and "REDO" in asset_step_status_in:
            warnings.warn(
                "Step status 'REDO' is deprecated, use 'REWORK' instead",
                DeprecationWarning,
                stacklevel=1,
            )

        if as_generator:
            return self.labels(
                project_id=project_id,
                asset_id=asset_id,
                asset_status_in=asset_status_in,
                asset_external_id_in=asset_external_id_in,
                asset_step_name_in=asset_step_name_in,
                asset_step_id_in=asset_step_id_in,
                asset_step_status_in=asset_step_status_in,
                author_in=author_in,
                created_at=created_at,
                created_at_gte=created_at_gte,
                created_at_lte=created_at_lte,
                fields=fields,
                first=first,
                honeypot_mark_gte=honeypot_mark_gte,
                honeypot_mark_lte=honeypot_mark_lte,
                id_contains=id_contains,
                label_id=label_id,
                skip=skip,
                type_in=["INFERENCE"],
                user_id=user_id,
                disable_tqdm=disable_tqdm,
                category_search=category_search,
                as_generator=True,
            )
        return self.labels(
            project_id=project_id,
            asset_id=asset_id,
            asset_status_in=asset_status_in,
            asset_external_id_in=asset_external_id_in,
            asset_step_name_in=asset_step_name_in,
            asset_step_id_in=asset_step_id_in,
            asset_step_status_in=asset_step_status_in,
            author_in=author_in,
            created_at=created_at,
            created_at_gte=created_at_gte,
            created_at_lte=created_at_lte,
            fields=fields,
            first=first,
            honeypot_mark_gte=honeypot_mark_gte,
            honeypot_mark_lte=honeypot_mark_lte,
            id_contains=id_contains,
            label_id=label_id,
            skip=skip,
            type_in=["INFERENCE"],
            user_id=user_id,
            disable_tqdm=disable_tqdm,
            category_search=category_search,
            as_generator=False,
        )

    @typechecked
    def delete_labels(
        self,
        ids: ListOrTuple[str],
        disable_tqdm: Optional[bool] = None,
    ) -> list[str]:
        """Delete labels.

        Currently, only `PREDICTION` and `INFERENCE` labels can be deleted.

        Args:
            ids: List of label ids to delete.
            disable_tqdm: If `True`, the progress bar will be disabled.

        Returns:
            The deleted label ids.
        """
        if is_empty_list_with_warning("delete_labels", "ids", ids):
            return []

        deleted_label_ids = LabelUseCases(self.kili_api_gateway).delete_labels(
            ids=cast(ListOrTuple[LabelId], ids),
            disable_tqdm=disable_tqdm,
        )
        return cast(list[str], deleted_label_ids)

    @typechecked
    def append_labels(
        self,
        asset_id_array: Optional[list[str]] = None,
        json_response_array: ListOrTuple[dict] = (),
        author_id_array: Optional[list[str]] = None,
        seconds_to_label_array: Optional[list[int]] = None,
        model_name: Optional[str] = None,
        label_type: LabelType = "DEFAULT",
        project_id: Optional[str] = None,
        asset_external_id_array: Optional[list[str]] = None,
        disable_tqdm: Optional[bool] = None,
        overwrite: bool = False,
        step_name: Optional[str] = None,
        reviewed_label_id_array: Optional[list[str]] = None,
        step_id: Optional[str] = None,
        group_name: Optional[str] = None,
    ) -> list[dict[Literal["id"], str]]:
        """Append labels to assets.

        Note:
            In the multi-group workflow, the jobs a step group allows are enforced by the
            labeling app only: labels created through the SDK are not checked against them.

        Args:
            asset_id_array: list of asset internal ids to append labels on.
            json_response_array: list of labels to append.
                On an LLM static project, a label takes the shape `kili.llm.export` returns:
                `{"completion": {job: {chat item externalId: answer}}, "round": {job: {round
                index: answer}}, "conversation": {job: answer}}`, each answer a classification's
                `{"categories": [...]}` or a transcription's `{"text": "..."}`; a comparison
                answer is not taken. The answers to the sub-jobs a classification opens go in it,
                under `"children": {sub-job: answer}`, or under `"childrenByCategory": {category:
                {sub-job: answer}}` when several picked categories open the same sub-job, to give
                it an answer under each. A label in any other shape creates an empty label there.
            author_id_array: list of the author id of the labels.
            seconds_to_label_array: list of times taken to produce the label, in seconds.
            model_name: Name of the model that generated the labels.
                Only useful when uploading PREDICTION or INFERENCE labels.
            label_type: Can be one of `AUTOSAVE`, `DEFAULT`, `PREDICTION`, `REVIEW` or `INFERENCE`.
                A honeypot is created with `create_honeypot`.
            project_id: Identifier of the project.
            asset_external_id_array: list of asset external ids to append labels on.
            disable_tqdm: Disable tqdm progress bar.
            overwrite: when uploading prediction or inference labels, if True,
                it will overwrite existing labels with the same model name
                and of the same label type, on the targeted assets.
            reviewed_label_id_array: list of IDs of labels being reviewed.
                Only useful when uploading REVIEW labels.
            step_name: Name of the step to which the labels belong.
                The label_type must match accordingly. Exclusive with `step_id`.
            step_id: Id of the step to which the labels belong.
                Exclusive with `step_name` and `group_name`.
            group_name: Name of the group containing the step named `step_name`, in the multi-group
                workflow.
                Required when several groups have a step with the same name.

        Returns:
            A list of dictionaries with the label ids.

        Examples:
            >>> kili.append_labels(
                    asset_id_array=['cl9wmlkuc00050qsz6ut39g8h', 'cl9wmlkuw00080qsz2kqh8aiy'],
                    json_response_array=[{...}, {...}]
                )
        """
        if len(json_response_array) == 0:
            raise ValueError(
                "json_response_array is empty, you must provide at least one label to upload"
            )

        check_asset_identifier_arguments(
            ProjectId(project_id) if project_id else None,
            cast(ListOrTuple[AssetId], asset_id_array) if asset_id_array else None,
            (
                cast(ListOrTuple[AssetExternalId], asset_external_id_array)
                if asset_external_id_array
                else None
            ),
        )

        assert_all_arrays_have_same_size(
            [
                seconds_to_label_array,
                author_id_array,
                json_response_array,
                asset_external_id_array,
                asset_id_array,
                reviewed_label_id_array,
            ]
        )

        labels = [
            LabelToCreateUseCaseInput(
                asset_id=AssetId(asset_id) if asset_id else None,
                asset_external_id=AssetExternalId(asset_external_id) if asset_external_id else None,
                json_response=json_response,
                seconds_to_label=seconds_to_label,
                author_id=UserId(author_id) if author_id else None,
                label_type=label_type,
                model_name=model_name,
                referenced_label_id=reviewed_label_id,
            )
            for (
                asset_id,
                asset_external_id,
                json_response,
                seconds_to_label,
                author_id,
                reviewed_label_id,
            ) in zip(
                asset_id_array or repeat(None),
                asset_external_id_array or repeat(None),
                json_response_array,
                seconds_to_label_array or repeat(None),
                author_id_array or repeat(None),
                reviewed_label_id_array or repeat(None),
                strict=False,
            )
        ]

        return LabelUseCases(self.kili_api_gateway).append_labels(
            fields=("id",),
            disable_tqdm=disable_tqdm,
            label_type=label_type,
            step_name=step_name,
            step_id=step_id,
            group_name=group_name,
            labels=labels,
            overwrite=overwrite,
            project_id=ProjectId(project_id) if project_id else None,
        )

    @typechecked
    def create_predictions(
        self,
        project_id: str,
        external_id_array: Optional[list[str]] = None,
        model_name_array: Optional[list[str]] = None,
        json_response_array: Optional[list[dict]] = None,
        model_name: Optional[str] = None,
        asset_id_array: Optional[list[str]] = None,
        disable_tqdm: Optional[bool] = None,
        overwrite: bool = False,
    ) -> dict[Literal["id"], str]:
        # pylint: disable=line-too-long
        """Create predictions for specific assets.

        Args:
            project_id: Identifier of the project.
            external_id_array: The external IDs of the assets for which we want to add predictions.
            model_name_array: Deprecated, use `model_name` instead.
            json_response_array: The predictions are given here. For examples,
                see [the recipe](https://docs.kili-technology.com/recipes/importing-labels-and-predictions).
            model_name: The name of the model that generated the predictions
            asset_id_array: The internal IDs of the assets for which we want to add predictions.
            disable_tqdm: Disable tqdm progress bar.
            overwrite: if True, it will overwrite existing predictions of
                the same model name on the targeted assets.

        Returns:
            A dictionary with the project `id`.

        !!! example "Recipe"
            For more detailed examples on how to create predictions, see [the recipe](https://docs.kili-technology.com/recipes/importing-labels-and-predictions).

        !!! warning "model name"
            The use of `model_name_array` is deprecated. Creating predictions from different
            models is not supported anymore. Please use `model_name` argument instead to
            provide the predictions model name.
        """
        if json_response_array is None or len(json_response_array) == 0:
            raise ValueError(
                "json_response_array is empty, you must provide at least one prediction to upload"
            )

        assert_all_arrays_have_same_size(
            [external_id_array, json_response_array, model_name_array, asset_id_array]
        )
        nb_labels_to_add = len(json_response_array)

        if model_name is None:
            if model_name_array is None:
                raise ValueError("You must provide a model name with the `model_name` argument.")

            if len(set(model_name_array)) > 1:
                raise ValueError(
                    "Creating predictions from different models is not supported anymore. Separate"
                    " your calls by models."
                )

            warnings.warn(
                "The use of `model_name_array` is deprecated. Creating predictions from"
                " different models is not supported anymore. Please use `model_name` argument"
                " instead to provide the predictions model name.",
                DeprecationWarning,
                stacklevel=1,
            )
            model_name = model_name_array[0]

        labels = [
            LabelToCreateUseCaseInput(
                asset_id=AssetId(asset_id) if asset_id else None,
                asset_external_id=AssetExternalId(asset_external_id) if asset_external_id else None,
                json_response=json_response,
                label_type="PREDICTION",
                model_name=model_name,
                seconds_to_label=None,
                author_id=None,
                referenced_label_id=None,
            )
            for (asset_id, asset_external_id, json_response) in zip(
                asset_id_array or repeat(None, nb_labels_to_add),
                external_id_array or repeat(None, nb_labels_to_add),
                json_response_array,
                strict=False,
            )
        ]

        LabelUseCases(self.kili_api_gateway).append_labels(
            fields=("id",),
            disable_tqdm=disable_tqdm,
            label_type="PREDICTION",
            labels=labels,
            overwrite=overwrite,
            project_id=ProjectId(project_id) if project_id else None,
        )
        return {"id": project_id}

    @typechecked
    def create_honeypot(
        self,
        json_response: dict,
        asset_external_id: Optional[str] = None,
        asset_id: Optional[str] = None,
        project_id: Optional[str] = None,
    ) -> dict:
        """Create honeypot for an asset.

        !!! info
            Uses the given `json_response` to create a `REVIEW` label.
            This enables Kili to compute a`honeypotMark`,
            which measures the similarity between this label and other labels.

        Args:
            json_response: The JSON response of the honeypot label of the asset.
            asset_id: Identifier of the asset.
                Either provide `asset_id` or `asset_external_id` and `project_id`.
            asset_external_id: External identifier of the asset.
                Either provide `asset_id` or `asset_external_id` and `project_id`.
            project_id: Identifier of the project.
                Either provide `asset_id` or `asset_external_id` and `project_id`.

        Returns:
            A dictionary-like object representing the created label.
        """
        return LabelUseCases(self.kili_api_gateway).create_honeypot_label(
            json_response=json_response,
            asset_id=AssetId(asset_id) if asset_id else None,
            asset_external_id=AssetExternalId(asset_external_id) if asset_external_id else None,
            project_id=ProjectId(project_id) if project_id else None,
            fields=("id",),
        )

    @deprecate(
        msg=(
            "append_to_labels method is deprecated. Please use append_labels instead. This new"
            " function allows to import several labels 10 times faster."
        )
    )
    @typechecked
    def append_to_labels(
        self,
        json_response: dict,
        author_id: Optional[str] = None,
        label_asset_external_id: Optional[str] = None,
        label_asset_id: Optional[str] = None,
        label_type: LabelType = "DEFAULT",
        project_id: Optional[str] = None,
        seconds_to_label: Optional[int] = 0,
    ) -> dict[Literal["id"], str]:
        """!!! danger "[DEPRECATED]".

        append_to_labels method is deprecated. Please use append_labels instead.
            This new function allows to import several labels 10 times faster.

        Append a label to an asset.

        Args:
            json_response: Label is given here.
            author_id: ID of the author of the label.
            label_asset_external_id: External identifier of the asset.
            label_asset_id: Identifier of the asset.
            project_id: Identifier of the project.
            label_type: Can be one of `AUTOSAVE`, `DEFAULT`, `PREDICTION`, `REVIEW` or `INFERENCE`.
                A honeypot is created with `create_honeypot`.
            seconds_to_label: Time to create the label.

        !!! warning
            Either provide `label_asset_id` or `label_asset_external_id` and `project_id`

        Returns:
            A result object which indicates if the mutation was successful,
                or an error message.

        Examples:
            >>> kili.append_to_labels(label_asset_id=asset_id, json_response={...})
        """
        check_asset_identifier_arguments(
            ProjectId(project_id) if project_id else None,
            cast(ListOrTuple[AssetId], [label_asset_id]) if label_asset_id else None,
            (
                cast(ListOrTuple[AssetExternalId], [label_asset_external_id])
                if label_asset_external_id
                else None
            ),
        )

        if (
            label_asset_id is None
            and label_asset_external_id is not None
            and project_id is not None
        ):
            label_asset_id = AssetUseCasesUtils(self.kili_api_gateway).infer_ids_from_external_ids(
                cast(list[AssetExternalId], [label_asset_external_id]), ProjectId(project_id)
            )[AssetExternalId(label_asset_external_id)]

        return LabelUseCases(self.kili_api_gateway).append_to_labels(
            author_id=UserId(author_id) if author_id else None,
            json_response=json_response,
            label_type=label_type,
            asset_id=AssetId(label_asset_id),  # pyright: ignore[reportArgumentType]
            seconds_to_label=seconds_to_label,
            fields=("id",),
        )

    @typechecked
    def export_labels_as_df(
        self,
        project_id: str,
        fields: ListOrTuple[str] = ("author.email", "author.id", "createdAt", "id", "labelType"),
        asset_fields: ListOrTuple[str] = ("externalId",),
    ) -> "pd.DataFrame":
        # pylint: disable=line-too-long
        """Get the labels of a project as a pandas DataFrame.

        Args:
            project_id: Identifier of the project
            fields: All the fields to request among the possible fields for the labels.
                See [the documentation](https://api-docs.kili-technology.com/types/objects/label) for all possible fields.
            asset_fields: All the fields to request among the possible fields for the assets.
                See [the documentation](https://api-docs.kili-technology.com/types/objects/asset) for all possible fields.

        Returns:
            A pandas DataFrame containing the labels.
        """
        return LabelUseCases(self.kili_api_gateway).export_labels_as_df(
            project_id=ProjectId(project_id), label_fields=fields, asset_fields=asset_fields
        )

    def export_labels(
        self,
        project_id: str,
        filename: Optional[str],
        fmt: LabelFormat,
        asset_ids: Optional[list[str]] = None,
        layout: SplitOption = "split",
        single_file: bool = False,
        disable_tqdm: Optional[bool] = None,
        with_assets: bool = True,
        external_ids: Optional[list[str]] = None,
        annotation_modifier: Optional[CocoAnnotationModifier] = None,
        asset_filter_kwargs: Optional[dict[str, Any]] = None,
        normalized_coordinates: Optional[bool] = None,
        label_type_in: Optional[list[str]] = None,
        include_sent_back_labels: Optional[bool] = None,
        export_type: ExportType = "latest",
        bbox_as: YoloBoundingBoxes = "box",
        ontology_version: OntologyVersionFilter = "all",
    ) -> Optional[list[dict[str, Union[list[str], str]]]]:
        # pylint: disable=line-too-long
        """Export the project labels with the requested format into the requested output path.

        Args:
            project_id: Identifier of the project.
            filename: Relative or full path of the archive that will contain
                the exported data.
            fmt: Format of the exported labels.
            asset_ids: Optional list of the assets internal IDs from which to export the labels.
            layout: Layout of the exported files. "split" means there is one folder
                per job, "merged" that there is one folder with every labels.
            single_file: Layout of the exported labels. Single file mode is
                only available for some specific formats (COCO and Kili).
            disable_tqdm: Disable the progress bar if True.
            with_assets: Download the assets in the export.
            external_ids: Optional list of the assets external IDs from which to export the labels.
            annotation_modifier: (For COCO export only) function that takes the COCO annotation, the
                COCO image, and the Kili annotation, and should return an updated COCO annotation.
                This can be used if you want to add a new attribute to the COCO annotation. For
                example, you can add a method that computes if the annotation is a rectangle or not
                and add it to the COCO annotation (see example).
            asset_filter_kwargs: Optional dictionary of arguments to pass to `kili.assets()` in order to filter the assets the labels are exported from. The supported arguments are:

                - `consensus_mark_gte`
                - `consensus_mark_lte`
                - `external_id_strictly_in`
                - `external_id_in`
                - `honeypot_mark_gte`
                - `honeypot_mark_lte`
                - `label_author_in`
                - `label_labeler_in`
                - `label_labeler_not_in`
                - `label_reviewer_in`
                - `label_reviewer_not_in`
                - `assignee_in`
                - `assignee_not_in`
                - `skipped`: only applicable if the project uses the legacy workflow.
                - `status_in`: only applicable if the project uses the legacy workflow.
                - `label_category_search`
                - `created_at_gte`
                - `created_at_lte`
                - `issue_type`
                - `issue_status`
                - `inference_mark_gte`
                - `inference_mark_lte`
                - `metadata_where`
                - `step_name_in`: only applicable if the project uses the multi-step or multi-group workflow.
                - `step_status_in`: only applicable if the project uses the multi-step or multi-group workflow.

                See the documentation of [`kili.assets()`](https://python-sdk-docs.kili-technology.com/latest/sdk/asset/#kili.queries.asset.__init__.QueriesAsset.assets) for more information.
            normalized_coordinates: This parameter is only effective on the Kili (a.k.a raw) format.
                If True, the coordinates of the `(x, y)` vertices are normalized between 0 and 1.
                If False or None, the json response will contain additional fields with coordinates in absolute values, that is, in pixels.
                These need the asset's size: on an `IMAGE`, `VIDEO` or `PDF` project, an asset without
                its resolution or page sizes is left out, with a warning, and listed in the archive's README.
                On a `GEOSPATIAL` project labeled in image pixel coordinates the absolute values are
                the default, since they are what that mode exists for: `None` and `False` both add
                them, and only `True` leaves the fractions alone.
            label_type_in: Optional list of label type. Exported assets should have a label whose type belongs to that list.
                By default, only `DEFAULT` and `REVIEW` labels are exported.
            include_sent_back_labels: If True, the export will include the labels that have been sent back.
            export_type: Type of export. Options are:
                - `"latest"`: Export only the latest label for each asset (deprecated, use `"latest_from_last_step"` instead).
                - `"latest_from_last_step"`: Export the latest label from each annotator for the last step.
                - `"latest_from_all_steps"`: Export the latest label from each annotator for all steps.
                - `"normal"`: Export all labels.
            bbox_as: How the YOLO format writes the bounding boxes:
                - `"box"`: the upright box around each, for the Detect task.
                - `"obb"`: their four corners, for the OBB task: a rotated box keeps its angle.
                - `"polygon"`: their four corners, in the Segment task, beside the polygons and
                    semantic segmentations.
            ontology_version: With ontology versioning on for the project, `"all"` exports the
                labels of every ontology version and `"current"` those of the project's current
                one, with, in `ontologies/`, the ontology of each version used and a manifest of
                the labels written: for `"normal"`, each step's latest labels, or each labeler's on
                a legacy workflow project, where an export from the app also holds those replaced.

        Raises:
            ValueError: `step_id_in` and `step_name_in` both given in `asset_filter_kwargs`.
            JsonResponseDownloadError: A label's jsonResponse could not be downloaded from the
                storage, even after retries. Running the call again downloads it with a new link.

        !!! Info
            The supported formats are:

            - `"yolo"` for object detection, the YOLO format the Kili app exports: a dataset per
                Ultralytics task the project's jobs give: the bounding boxes' task, Detect, OBB or
                Segment by `bbox_as`, and Segment (polygons and semantic segmentations). Split by
                job, each job's folder holds its own task; merged, a project with two gets a folder
                per task, `detect/` or `obb/`, and `segment/`. Points, lines, pose and
                classification are not exported.
            - `"yolo_v4"`, `"yolo_v5"`, `"yolo_v7"` and `"yolo_v8"` are deprecated: use `"yolo"`.
                They still work, each as before (`"yolo_v7"` and `"yolo_v8"` write the files of
                `"yolo"`, `"yolo_v4"` Detect only), with a `DeprecationWarning`.
            - Kili (a.k.a raw) for all tasks.
            - COCO for object detection tasks (bounding box, polygon and semantic segmentation).
            - Pascal VOC for object detection tasks (bounding box only: polygons and semantic
                segmentations are not exported).
            An asset with several labels gets a file per label, suffixed `_label<n>`: in YOLO,
            each beside a copy of the image named after it; in the other formats, beside the
            image, written once. A video gets a file per frame holding a shape.

        !!! warning "Cloud storage"
            Export with asset download (`with_assets=True`) is not allowed for projects connected to a cloud storage.

        !!! Example
            ```python
            kili.export_labels("your_project_id", "export.zip", "yolo")
            ```

        !!! Example
            ```python
            def is_rectangle(coco_annotation, coco_image, kili_annotation):
                is_rectangle = ...
                return {**coco_annotation, "attributes": {"is_rectangle": is_rectangle}}

            kili.export_labels(
                "your_project_id",
                "export.zip",
                "coco",
                annotation_modifier=add_is_rectangle
            )
            ```
        """
        if external_ids is not None and asset_ids is None:
            id_map = AssetUseCasesUtils(self.kili_api_gateway).infer_ids_from_external_ids(
                asset_external_ids=cast(list[AssetExternalId], external_ids),
                project_id=ProjectId(project_id),
            )
            resolved_asset_ids = [id_map[AssetExternalId(i)] for i in external_ids]
        else:
            resolved_asset_ids = cast(list[AssetId], asset_ids)

        if (
            asset_filter_kwargs
            and asset_filter_kwargs.get("step_name_in") is not None
            and asset_filter_kwargs.get("step_id_in") is not None
        ):
            raise ValueError(
                "Filters step_id_in and step_name_in both given: use only one of them."
            )
        if asset_filter_kwargs and (
            asset_filter_kwargs.get("step_name_in") is not None
            or asset_filter_kwargs.get("step_status_in") is not None
            or asset_filter_kwargs.get("status_in") is not None
            or asset_filter_kwargs.get("skipped") is not None
        ):
            skipped = asset_filter_kwargs.get("skipped")
            status_in = asset_filter_kwargs.get("status_in")
            step_name_in = asset_filter_kwargs.get("step_name_in")
            step_status_in = asset_filter_kwargs.get("step_status_in")

            project_use_cases = ProjectUseCases(self.kili_api_gateway)
            (
                project_steps,
                project_workflow_version,
            ) = project_use_cases.get_project_steps_and_version(project_id)

            check_asset_workflow_arguments(
                project_workflow_version=project_workflow_version,
                asset_workflow_filters={
                    "skipped": skipped,
                    "status_in": status_in,
                    "step_name_in": step_name_in,
                    "step_status_in": step_status_in,
                },
            )

            if project_workflow_version in ("V2", "V3") and step_name_in is not None:
                step_id_in = extract_step_ids_from_project_steps(
                    project_steps=project_steps,
                    step_name_in=step_name_in,
                )
                asset_filter_kwargs.pop("step_name_in", None)
                asset_filter_kwargs["step_id_in"] = step_id_in

        try:
            return export_labels(
                self,  # pyright: ignore[reportArgumentType]
                asset_ids=resolved_asset_ids,
                project_id=ProjectId(project_id),
                export_type=export_type,
                label_format=fmt,
                split_option=layout,
                single_file=single_file,
                output_file=filename,
                disable_tqdm=disable_tqdm,
                log_level="WARNING",
                with_assets=with_assets,
                annotation_modifier=annotation_modifier,
                asset_filter_kwargs=asset_filter_kwargs,
                normalized_coordinates=normalized_coordinates,
                label_type_in=label_type_in,
                include_sent_back_labels=include_sent_back_labels,
                bbox_as=bbox_as,
                ontology_version=ontology_version,
            )
        except NoCompatibleJobError as excp:
            warnings.warn(str(excp), stacklevel=2)
            return None

    @typechecked
    def append_labels_from_shapefiles(
        self,
        project_id: str,
        asset_external_id: str,
        shapefile_paths: list[str],
        job_names: list[str],
        category_names: list[str],
        from_epsgs: Optional[list[int]] = None,
        label_type: LabelType = "DEFAULT",
        step_name: Optional[str] = None,
        model_name: Optional[str] = None,
        step_id: Optional[str] = None,
        group_name: Optional[str] = None,
    ):
        """Import and convert shapefiles into annotations for a specific asset in a Kili project.

        This method processes shapefile geometries (points, polylines, and polygons), converts them
        to the appropriate Kili annotation format, and appends them as labels to the specified asset.
        Each shapefile's geometries are associated with a job and category name in the Kili project.

        Args:
            project_id: The ID of the Kili project to add the labels to.
            asset_external_id: The external ID of the asset to label.
            shapefile_paths: List of file paths to the shapefiles to be processed.
            job_names: List of job names in the Kili project, corresponding to each shapefile.
                      Each job name must match an existing job in the project.
            category_names: List of category names corresponding to each shapefile.
                           Each category name must exist in the corresponding job's ontology.
            from_epsgs: Optional list of EPSG codes specifying the coordinate reference systems
                       of the shapefiles. If not provided, EPSG:4326 (WGS84) is assumed for all files.
                       All geometries will be transformed to EPSG:4326 before being added to Kili.
            label_type: Can be one of `AUTOSAVE`, `DEFAULT`, `PREDICTION`, `REVIEW` or `INFERENCE`.
                A honeypot is created with `create_honeypot`.
            step_name: Name of the step to which the labels belong.
                The label_type must match accordingly. Exclusive with `step_id`.
            step_id: Id of the step to which the labels belong.
                Exclusive with `step_name` and `group_name`.
            group_name: Name of the group containing the step named `step_name`, in the multi-group
                workflow.
                Required when several groups have a step with the same name.
            model_name: Name of the model that generated the labels.
                Only useful when uploading PREDICTION or INFERENCE labels.

        Note:
            This function requires the 'gis' extra dependencies.
            Install them with: pip install kili[gis] or pip install 'kili[gis]'
        """
        json_interface = self.kili_api_gateway.get_project(
            ProjectId(project_id), ("jsonInterface",)
        )["jsonInterface"]

        json_response = get_json_response_from_shapefiles(
            shapefile_paths=shapefile_paths,
            job_names=job_names,
            category_names=category_names,
            json_interface=json_interface,
            from_epsgs=from_epsgs,
        )

        self.append_labels(
            project_id=project_id,
            json_response_array=[json_response],
            asset_external_id_array=[asset_external_id],
            label_type=label_type,
            step_name=step_name,
            step_id=step_id,
            group_name=group_name,
            model_name=model_name,
        )

    # pylint: disable=too-many-branches
    @typechecked
    def append_labels_from_geojson_files(
        self,
        project_id: str,
        asset_external_id: str,
        geojson_file_paths: list[str],
        job_names: Optional[list[str]] = None,
        category_names: Optional[list[str]] = None,
        label_type: LabelType = "DEFAULT",
        step_name: Optional[str] = None,
        model_name: Optional[str] = None,
        step_id: Optional[str] = None,
        group_name: Optional[str] = None,
    ):
        """Import and convert GeoJSON files into annotations for a specific asset in a Kili project.

        This method processes GeoJSON feature collections, converts them to the appropriate
        Kili annotation format, and appends them as labels to the specified asset.

        Three modes of import are supported:

        1. **With `kili` properties**: GeoJSON features contain 'kili' metadata in their properties
           with job, type, and category information.

        2. **With specific job/category names**: Provide `job_names` and `category_names` to map
           all compatible geometries from each file to the specified job and category.

        3. **Automatic mapping**: When no 'kili' properties or specific names are provided,
           geometries are automatically mapped based on type and available jobs.

        Args:
            project_id: The ID of the Kili project to add the labels to.
            asset_external_id: The external ID of the asset to label.
            geojson_file_paths: List of file paths to the GeoJSON files to be processed.
                Each file should contain a FeatureCollection with features.
            job_names: Optional list of job names in the Kili project, one for each GeoJSON file.
                When provided, all compatible geometries from the corresponding file will be
                mapped to this job. Must have the same length as `geojson_file_paths`.
            category_names: Optional list of category names, one for each GeoJSON file.
                When provided, all geometries from the corresponding file will be assigned
                to this category. Must have the same length as `geojson_file_paths`.
                Each category must exist in the corresponding job's ontology.
            label_type: Can be one of `AUTOSAVE`, `DEFAULT`, `PREDICTION`, `REVIEW` or `INFERENCE`.
                A honeypot is created with `create_honeypot`.
            step_name: Name of the step to which the labels belong.
                The label_type must match accordingly. Exclusive with `step_id`.
            step_id: Id of the step to which the labels belong.
                Exclusive with `step_name` and `group_name`.
            group_name: Name of the group containing the step named `step_name`, in the multi-group
                workflow.
                Required when several groups have a step with the same name.
            model_name: Name of the model that generated the labels.
                Only useful when uploading PREDICTION or INFERENCE labels.


        Note:
            **Geometry-to-job compatibility:**
            - Point geometries → jobs with 'marker' tool
            - LineString geometries → jobs with 'polyline' tool
            - Polygon geometries → jobs with 'polygon' or 'semantic' tool
            - MultiPolygon geometries → jobs with 'semantic' tool

            **GeoJSON 'kili' properties structure (Mode 1):**
            ```json
            {
                "properties": {
                    "kili": {
                        "job": "job_name",
                        "type": "marker|polyline|polygon|semantic",
                        "categories": [{"name": "category_name"}]
                    }
                }
            }
            ```

            **Automatic mapping priority (Mode 3):**
            - Point → first available 'marker' job
            - LineString → first available 'polyline' job
            - Polygon → first available 'polygon' job, fallback to 'semantic'
            - MultiPolygon → first available 'semantic' job

        Examples:
            Mode 1 - With kili properties in GeoJSON:
            >>> kili.append_labels_from_geojson_files(
                    project_id="project_id",
                    asset_external_id="asset_1",
                    geojson_file_paths=["annotations.geojson"]
                )

            Mode 2 - With specific job/category mapping:
            >>> kili.append_labels_from_geojson_files(
                    project_id="project_id",
                    asset_external_id="asset_1",
                    geojson_file_paths=["points.geojson", "polygons.geojson"],
                    job_names=["MARKERS", "POLYGONS"],
                    category_names=["BUILDING", "ROAD"]
                )

            Mode 3 - Automatic mapping:
            >>> kili.append_labels_from_geojson_files(
                    project_id="project_id",
                    asset_external_id="asset_1",
                    geojson_file_paths=["mixed_geometries.geojson"]
                )
        """
        if job_names is not None and category_names is not None:
            if len(job_names) != len(geojson_file_paths):
                raise ValueError("job_names must have the same length as geojson_file_paths")
            if len(category_names) != len(geojson_file_paths):
                raise ValueError("category_names must have the same length as geojson_file_paths")
            if len(job_names) != len(category_names):
                raise ValueError("job_names and category_names must have the same length")
        elif job_names is not None or category_names is not None:
            raise ValueError(
                "Both job_names and category_names must be provided together, or both must be None"
            )

        json_interface = self.kili_api_gateway.get_project(
            ProjectId(project_id), ("jsonInterface",)
        )["jsonInterface"]

        merged_json_response = {}

        for file_index, file_path in enumerate(geojson_file_paths):
            with open(file_path, encoding="utf-8") as file:
                feature_collection = json.load(file)

            if job_names is not None and category_names is not None:
                enriched_feature_collection = enrich_geojson_with_specific_mapping(
                    feature_collection,
                    json_interface,
                    job_names[file_index],
                    category_names[file_index],
                )
            else:
                enriched_feature_collection = enrich_geojson_with_kili_properties(
                    feature_collection, json_interface
                )

            json_response = geojson_feature_collection_to_kili_json_response(
                enriched_feature_collection
            )

            for job_name, job_data in json_response.items():
                if job_name not in merged_json_response:
                    merged_json_response[job_name] = job_data
                else:
                    for key, value in job_data.items():
                        if key == "annotations":
                            merged_json_response[job_name].setdefault("annotations", []).extend(
                                value
                            )
                        else:
                            merged_json_response[job_name][key] = value

        self.append_labels(
            project_id=project_id,
            json_response_array=[merged_json_response],
            asset_external_id_array=[asset_external_id],
            label_type=label_type,
            step_name=step_name,
            step_id=step_id,
            group_name=group_name,
            model_name=model_name,
        )
