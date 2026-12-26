"""The jsonResponse of the label GeoJSON files describe."""

import json
from collections.abc import Sequence
from typing import Any, Optional

from kili_formats.format.geojson import geojson_feature_collection_to_kili_json_response

from kili.utils.labels.geojson import (
    enrich_geojson_with_kili_properties,
    enrich_geojson_with_specific_mapping,
)


def check_geojson_arguments(
    file_paths: Sequence[str],
    job_names: Optional[Sequence[str]],
    category_names: Optional[Sequence[str]],
) -> None:
    """Refuse a job and a category that are not given together, for each file.

    Raises:
        ValueError: one of `job_names` and `category_names` is missing, or does not have one
            item per file.
    """
    if job_names is None and category_names is None:
        return
    if job_names is None or category_names is None:
        raise ValueError(
            "Both job_names and category_names must be provided together, or both must be None"
        )
    if len(job_names) != len(file_paths):
        raise ValueError("job_names must have the same length as geojson_file_paths")
    if len(category_names) != len(file_paths):
        raise ValueError("category_names must have the same length as geojson_file_paths")


def json_response_from_geojson_files(
    file_paths: Sequence[str],
    job_names: Optional[Sequence[str]],
    category_names: Optional[Sequence[str]],
    json_interface: dict[str, Any],
) -> dict[str, Any]:
    """Read GeoJSON files as one jsonResponse of a project.

    The features of a file go to the job and the category given for that file. Without them, a
    feature goes where its `kili` property says, else to the first job of the project that has
    a tool for its geometry.

    Args:
        file_paths: the files, each holding a feature collection.
        job_names: for each file, the job its features belong to.
        category_names: for each file, the category of its features.
        json_interface: the ontology of the project.

    Raises:
        ValueError: a job or a category is not in the ontology, or a feature cannot be read.
    """
    merged: dict[str, Any] = {}
    for index, file_path in enumerate(file_paths):
        with open(file_path, encoding="utf-8") as file:
            feature_collection = json.load(file)
        if job_names is not None and category_names is not None:
            feature_collection = enrich_geojson_with_specific_mapping(
                feature_collection, json_interface, job_names[index], category_names[index]
            )
        else:
            feature_collection = enrich_geojson_with_kili_properties(
                feature_collection, json_interface
            )
        json_response = geojson_feature_collection_to_kili_json_response(feature_collection)
        for job_name, job_response in json_response.items():
            if job_name not in merged:
                merged[job_name] = job_response
                continue
            for key, value in job_response.items():
                if key == "annotations":
                    merged[job_name].setdefault("annotations", []).extend(value)
                else:
                    merged[job_name][key] = value
    return merged
