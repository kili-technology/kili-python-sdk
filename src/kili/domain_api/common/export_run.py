"""Runs an export of labels: reads the project, and hands it to the exporter of the format."""

from pathlib import Path
from typing import Optional

from kili.adapters.http_client import HttpClient
from kili.domain_api.common.export_base import Exporter
from kili.domain_api.common.export_coco import CocoExporter
from kili.domain_api.common.export_fetch import ProjectToExport, read_project
from kili.domain_api.common.export_geojson import GeoJsonExporter
from kili.domain_api.common.export_kili import KiliExporter
from kili.domain_api.common.export_options import ExportOptions
from kili.domain_api.common.export_voc import VocExporter
from kili.domain_api.common.export_yolo import YoloExporter
from kili.domain_api.graphql.api import GraphQLApi


def _exporter(
    api: GraphQLApi,
    http_client: HttpClient,
    api_endpoint: str,
    options: ExportOptions,
    project: ProjectToExport,
    disable_tqdm: Optional[bool],
) -> Exporter:
    label_format = options.label_format
    if label_format == "kili":
        return KiliExporter(api, http_client, api_endpoint, options, project, disable_tqdm)
    if label_format == "coco":
        return CocoExporter(api, http_client, api_endpoint, options, project, disable_tqdm)
    if label_format == "pascal_voc":
        return VocExporter(api, http_client, api_endpoint, options, project, disable_tqdm)
    if label_format == "geojson":
        return GeoJsonExporter(api, http_client, api_endpoint, options, project, disable_tqdm)
    return YoloExporter(
        api, http_client, api_endpoint, options, project, disable_tqdm, label_format
    )


def export_labels(
    api: GraphQLApi,
    http_client: HttpClient,
    api_endpoint: str,
    options: ExportOptions,
    disable_tqdm: Optional[bool],
) -> Path:
    """Export the labels of a project into an archive, and give the path of the archive.

    Args:
        api: the access to the Kili API.
        http_client: downloads the files.
        api_endpoint: the URL of the Kili API.
        options: the export to make.
        disable_tqdm: whether to hide the progress bars.

    Raises:
        NotFound: the API returns no project for this id.
        GraphQLError: the API refuses the request, as it does for a project that does not exist.
        NotCompatibleInputType: the format does not export the assets of the project.
        NoCompatibleJobError: the format exports none of the jobs of the project.
        NotCompatibleOptions: the options do not go with the project or its assets.
        JsonResponseDownloadError: the jsonResponse of a label could not be downloaded.
        AssetFileDownloadError: a file of an asset could not be downloaded.
    """
    project = read_project(api, options.project_id)
    return _exporter(api, http_client, api_endpoint, options, project, disable_tqdm).export()
