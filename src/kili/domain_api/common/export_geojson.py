"""The export in the GeoJSON format."""

import json
import logging
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from kili_formats.exceptions import NotCompatibleInputType
from kili_formats.format.geojson import convert_from_kili_to_geojson_format
from kili_formats.layout import safe_path

from kili.domain_api.common.export_base import Exporter
from kili.domain_api.common.export_fetch import LABELS, LATEST_LABEL, LATEST_LABELS
from kili.domain_api.common.export_media import is_geotiff_with_geographic_coordinates
from kili.utils.tqdm import tqdm

logger = logging.getLogger(__name__)


def _latest_labels(asset: dict[str, Any]) -> list[dict[str, Any]]:
    """The latest labels of an asset, the ones the format writes."""
    labels = [asset[LATEST_LABEL]] if asset.get(LATEST_LABEL) else []
    labels.extend(label for label in asset.get(LATEST_LABELS) or [] if label is not None)
    return labels


def _with_export_metadata(
    feature_collection: dict[str, Any], asset: dict[str, Any], author: Optional[str], date: str
) -> dict[str, Any]:
    """The feature collection of a label, with what describes its asset and the export.

    It holds once, at its root, the id of the asset, the email of the author of the label and
    the date of the export.
    """
    properties = {"assetId": asset.get("id"), "author": author, "exportDate": date}
    geospatial_metadata = asset.get("geospatialExportMetadata")
    if geospatial_metadata:
        properties["geospatialExportMetadata"] = geospatial_metadata
    feature_collection.setdefault("properties", {})["kili"] = properties
    return feature_collection


class GeoJsonExporter(Exporter):
    """The export in the GeoJSON format.

    The archive holds a file per latest label of an asset, `labels/<external id>.geojson`, the
    ones of an asset with several labels being numbered.
    """

    def check_project(self) -> None:
        """Check that the assets of the project have geographic coordinates."""
        if self.project.input_type not in ("IMAGE", "GEOSPATIAL"):
            raise NotCompatibleInputType(
                f"Project with input type '{self.project.input_type}' not compatible with"
                " GeoJson export format."
            )
        if self.project.labels_in_pixels:
            raise NotCompatibleInputType(
                "GeoJson export is not available for projects labeled in image pixel"
                " coordinates. Use the Kili format, which exports pixel coordinates."
            )

    def write(self, assets: list[dict[str, Any]]) -> Sequence[str]:
        """Write the GeoJSON file of each latest label of the GeoTIFF assets."""
        labels_folder = self.base_folder / "labels"
        labels_folder.mkdir(parents=True, exist_ok=True)
        geotiffs = [
            asset
            for asset in assets
            if self.project.input_type == "GEOSPATIAL"
            or is_geotiff_with_geographic_coordinates(asset, self.http_client)
        ]
        # the latest labels are the only ones written: the others are not counted either
        self.count_ontology_versions([{**asset, LABELS: None} for asset in geotiffs])
        if len(geotiffs) < len(assets):
            logger.warning(
                "Among %s assets, only %s are geotiff assets and will be exported.",
                len(assets),
                len(geotiffs),
            )
        date = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        for asset in tqdm(geotiffs, disable=self.disable_tqdm):
            self._write_asset(asset, labels_folder, date)
        return ()

    def _write_asset(self, asset: dict[str, Any], labels_folder: Path, date: str) -> None:
        labels = _latest_labels(asset)
        for index, label in enumerate(labels, start=1):
            suffix = f"_label{index}" if len(labels) > 1 else ""
            feature_collection = _with_export_metadata(
                convert_from_kili_to_geojson_format(
                    label["jsonResponse"], self.project.json_interface, True
                ),
                asset,
                (label.get("author") or {}).get("email"),
                date,
            )
            # an external id is chosen by whoever added the asset: its file stays in the folder
            file = labels_folder / f"{safe_path(asset['externalId'])}{suffix}.geojson"
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(json.dumps(feature_collection), encoding="utf-8")
