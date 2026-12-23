"""The jsonResponse of the labels a query returns.

The API does not return it in the answer of the query: it gives the URL of the file that holds
it, which is downloaded. A label of an LLM project has no such file: its jsonResponse is built
from its annotations, which are read with the label.
"""

import copy
import json
import re
from collections.abc import Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Optional
from urllib.parse import unquote

import requests
from kili_formats.tool.annotations_to_json_response import AnnotationsToJsonResponseConverter

from kili.adapters.http_client import HttpClient
from kili.core.helpers import is_url
from kili.core.utils.pagination import batcher
from kili.domain_api.common.downloads import download_attempts
from kili.domain_api.common.project_info import get_project_interface
from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.graphql.generated.base_operation import GraphQLField
from kili.domain_api.graphql.generated.custom_fields import LabelFields
from kili.domain_api.graphql.generated.custom_typing_fields import LabelGraphQLField
from kili.domain_api.graphql.generated.enums import InputType
from kili.domain_api.graphql.selection import (
    find_subfield,
    remove_subfield,
    response_key,
    subfields,
)
from kili.exceptions import JsonResponseDownloadError

JSON_RESPONSE = "jsonResponse"
JSON_RESPONSE_URL = "jsonResponseUrl"
# the annotations of a label, as JSON: a field the reader selects itself, which no caller can
ANNOTATIONS = "annotationsScalar"

# the input types whose labels have their jsonResponse built from their annotations
LLM_INPUT_TYPES = frozenset({InputType.LLM_INSTR_FOLLOWING, InputType.LLM_STATIC})

DOWNLOADS_AT_ONCE = 10
DOWNLOAD_TIMEOUT_SECONDS = 30
# the objects whose labels are downloaded together
OBJECTS_PER_DOWNLOAD_ROUND = 50

# the jsonResponse of the labels of a video is heavy: fewer objects per page
LABELS_PER_PAGE_VIDEO = 20
ASSETS_PER_PAGE = 50
ASSETS_PER_PAGE_VIDEO = 10

# the path a label's jsonResponse is stored at: projects/<p>/assets/<a>/labels/<l>.json
_LABEL_JSON_RESPONSE_PATH = re.compile(r"assets/([^/?&#]+)/labels/([^/?&#]+)\.json")


def _get_json(url: str, http_client: HttpClient) -> dict[str, Any]:
    response = http_client.get(url, timeout=DOWNLOAD_TIMEOUT_SECONDS)
    response.raise_for_status()
    return response.json()


def download_json_response(url: str, http_client: HttpClient) -> dict[str, Any]:
    """Download the jsonResponse of a label, trying again on an error that may not last.

    Raises:
        JsonResponseDownloadError: the download failed on an error that lasts, or too many times.
    """
    retrying = download_attempts()
    try:
        return retrying(_get_json, url, http_client)
    except (requests.RequestException, json.JSONDecodeError) as error:
        match = _LABEL_JSON_RESPONSE_PATH.search(unquote(url.split("?", 1)[0]))
        asset_id, label_id = match.groups() if match else (None, None)
        attempts = retrying.statistics.get("attempt_number", 1)
        # not chained: the message of requests holds the signed URL, query included
        raise JsonResponseDownloadError(label_id, asset_id, error, attempts) from None


def _label_paths(field: GraphQLField, path: tuple[str, ...] = ()) -> list[tuple[str, ...]]:
    """The paths, from an object of the response, of the labels whose jsonResponse is selected."""
    paths = []
    if isinstance(field, LabelFields) and find_subfield(field, JSON_RESPONSE) is not None:
        paths.append(path)
    for subfield in subfields(field):
        if subfields(subfield):
            paths.extend(_label_paths(subfield, (*path, response_key(subfield))))
    return paths


def _field_at(root: GraphQLField, path: tuple[str, ...]) -> GraphQLField:
    field = root
    for key in path:
        field = next(sub for sub in subfields(field) if response_key(sub) == key)
    return field


def _labels_at(value: Any, path: tuple[str, ...]) -> Iterator[dict[str, Any]]:
    """The labels an object of the response holds at a path, through the lists on the way."""
    if value is None:
        return
    if isinstance(value, list):
        for item in value:
            yield from _labels_at(item, path)
    elif not path:
        yield value
    else:
        yield from _labels_at(value.get(path[0]), path[1:])


class LabelJsonReader:
    """Gives the labels of a query the jsonResponse its caller selected.

        reader = LabelJsonReader(api, http_client, project_id, root)
        rows = api.paginate(reader.root, ..., max_page_size=reader.labels_per_page())
        for row in reader.read(rows): ...

    Nothing is asked of the API, and the rows are returned as they are, when the query selects
    the jsonResponse of no label.
    """

    def __init__(
        self, api: GraphQLApi, http_client: HttpClient, project_id: str, root: GraphQLField
    ) -> None:
        """Prepare the query of a root field, which is left as it is: see `root`.

        Args:
            api: the access to the Kili API.
            http_client: downloads the files.
            project_id: the project of the labels.
            root: the root field of the query, with the caller's selection.

        Raises:
            NotFound: a jsonResponse is selected and the project is not found.
        """
        self._http_client = http_client
        self._paths = _label_paths(root)
        self.root = root
        """The root field to query in place of the one given."""
        self._is_llm = False
        self._is_video = False
        self._converter: Optional[AnnotationsToJsonResponseConverter] = None
        # for each path, the field added to the selection, to take out of the labels
        self._added: dict[tuple[str, ...], str] = {}
        if not self._paths:
            return

        project = get_project_interface(api, project_id)
        self._is_llm = project.input_type in LLM_INPUT_TYPES
        self._is_video = project.input_type == InputType.VIDEO
        if self._is_llm:
            self._converter = AnnotationsToJsonResponseConverter(
                json_interface=project.json_interface, project_input_type=project.input_type.value
            )
        # the caller's selection may be used again: the query is made on a copy
        self.root = copy.deepcopy(root)
        for path in self._paths:
            labels = _field_at(self.root, path)
            if self._is_llm:
                # the API refuses the URL of a label that has no file
                remove_subfield(labels, JSON_RESPONSE_URL)
                subfields(labels).append(LabelGraphQLField(ANNOTATIONS))
                self._added[path] = ANNOTATIONS
            elif find_subfield(labels, JSON_RESPONSE_URL) is None:
                subfields(labels).append(LabelFields.json_response_url)
                self._added[path] = JSON_RESPONSE_URL

    @property
    def active(self) -> bool:
        """Whether the query selects the jsonResponse of labels."""
        return bool(self._paths)

    @property
    def from_annotations(self) -> bool:
        """Whether the jsonResponse of the labels is built from their annotations.

        The query then reads `annotationsScalar` on the labels, and not their `jsonResponseUrl`,
        which the API refuses.
        """
        return self._is_llm

    def labels_per_page(self, default: int) -> int:
        """The most labels to ask for in a page of a query on labels."""
        return min(default, LABELS_PER_PAGE_VIDEO) if self._is_video else default

    def assets_per_page(self, default: int) -> int:
        """The most assets to ask for in a page of a query on assets."""
        if not self.active:
            return default
        return min(default, ASSETS_PER_PAGE_VIDEO if self._is_video else ASSETS_PER_PAGE)

    def read(self, rows: Iterable[dict[str, Any]]) -> Iterator[dict[str, Any]]:
        """Give the objects of the response, their labels holding their jsonResponse.

        Raises:
            JsonResponseDownloadError: the jsonResponse of a label could not be downloaded.
        """
        if not self.active:
            yield from rows
            return
        for batch in batcher(rows, OBJECTS_PER_DOWNLOAD_ROUND):
            labels_by_path = [
                (path, [label for row in batch for label in _labels_at(row, path)])
                for path in self._paths
            ]
            labels = [label for _, labels_of_path in labels_by_path for label in labels_of_path]
            if self._is_llm:
                self._build_from_annotations(labels)
            else:
                self._download(labels)
            for path, labels_of_path in labels_by_path:
                added = self._added.get(path)
                if added is not None:
                    for label in labels_of_path:
                        label.pop(added, None)
            yield from batch

    def _download(self, labels: list[dict[str, Any]]) -> None:
        stored = [label for label in labels if is_url(label.get(JSON_RESPONSE_URL))]
        for label in labels:
            if not is_url(label.get(JSON_RESPONSE_URL)):
                # a label that is not stored apart yet: the API gives its jsonResponse
                label[JSON_RESPONSE] = _stored_json_response(label)
        if not stored:
            return
        with ThreadPoolExecutor(max_workers=DOWNLOADS_AT_ONCE) as pool:
            downloads = pool.map(
                lambda label: download_json_response(label[JSON_RESPONSE_URL], self._http_client),
                stored,
            )
            for label, json_response in zip(stored, downloads, strict=False):
                label[JSON_RESPONSE] = json_response

    def _build_from_annotations(self, labels: list[dict[str, Any]]) -> None:
        assert self._converter is not None
        for label in labels:
            # a label without annotation keeps the jsonResponse the API stores for it
            label[JSON_RESPONSE] = _stored_json_response(label)
            annotations: Any = label.get(ANNOTATIONS) or []
            self._converter.patch_label_json_response(None, label, annotations)


def _stored_json_response(label: dict[str, Any]) -> dict[str, Any]:
    """The jsonResponse the API gives in the answer, which is JSON in a string."""
    try:
        stored = json.loads(label.get(JSON_RESPONSE) or "{}")
    except json.JSONDecodeError:
        return {}
    return stored if isinstance(stored, dict) else {}
