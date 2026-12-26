"""The export in the COCO format."""

import json
import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any, ClassVar

from kili_formats import convert_from_kili_to_coco_format
from kili_formats.exceptions import NoCompatibleJobError, NotCompatibleInputType
from kili_formats.layout import exported_jobs, one_asset_per_label

from kili.domain_api.common.export_base import Exporter, image_named_apart

logger = logging.getLogger(__name__)


class CocoExporter(Exporter):
    """The export in the COCO format.

    The archive holds `labels.json`, or one per job in a folder named after the job, and the
    media in `data/`.
    """

    names_files_apart: ClassVar[bool] = True
    media_folder: ClassVar[str] = "data"

    def check_project(self) -> None:
        """Check that the project has images or videos, and a job with boxes or segmentations."""
        if self.project.input_type not in ("IMAGE", "VIDEO"):
            raise NotCompatibleInputType(
                f"Project with input type '{self.project.input_type}' not compatible with COCO"
                " export format."
            )
        if not self._exported_jobs():
            raise NoCompatibleJobError(
                "Project needs at least one OBJECT_DETECTION task with bounding boxes or"
                " segmentations."
            )

    def _exported_jobs(self) -> dict[str, Any]:
        """The jobs the format takes: the ones of shapes, polygons included."""
        return {
            name: job
            for name, job in self.project.jobs.items()
            if exported_jobs({"jobs": {"job": job}}, "coco")
        }

    def write(self, assets: list[dict[str, Any]]) -> Sequence[str]:
        """Write the COCO files, and remove the videos once their frames are archived."""
        assets = self.count_ontology_versions(self.preprocess_assets(assets))
        if self.project.input_type == "IMAGE":
            # each image named apart from the others in the data folder, as labels.json names it
            assets = [image_named_apart(asset, self.images_folder, self.names) for asset in assets]
        # an asset with several labels is exported once per label
        assets = [copy for asset in assets for copy in one_asset_per_label(asset)]
        try:
            self._write_labels(assets)
        except ImportError as error:
            raise ImportError(
                "Install with `pip install kili[coco]` to use this feature."
            ) from error
        for asset in assets:
            # the frames of a video are archived, the video itself is not
            video = Path(str(asset.get("content", "")))
            if (
                self.project.input_type == "VIDEO"
                and not isinstance(asset.get("jsonContent"), list)
                and video.is_file()
            ):
                video.unlink()
        return self.names.readme_notes()

    def _write_labels(self, assets: list[dict[str, Any]]) -> None:
        jobs = self._exported_jobs()
        if self.options.split_option == "split":
            for job_name in self.project.jobs:
                if job_name in jobs:
                    self._write_labels_file(
                        {job_name: jobs[job_name]},
                        assets,
                        self.base_folder / job_name / "labels.json",
                        merged=False,
                    )
                else:
                    logger.warning("Job %s is not compatible with the COCO format.", job_name)
        else:
            self._write_labels_file(jobs, assets, self.base_folder / "labels.json", merged=True)

    def _write_labels_file(
        self, jobs: dict[str, Any], assets: list[dict[str, Any]], file: Path, *, merged: bool
    ) -> None:
        labels = convert_from_kili_to_coco_format(
            jobs=jobs,
            assets=assets,
            title=self.project.row["title"],
            project_input_type=self.project.input_type,
            annotation_modifier=self.options.annotation_modifier,
            merged=merged,
        )
        file.parent.mkdir(parents=True, exist_ok=True)
        # ASCII only: json escapes the rest
        file.write_text(json.dumps(labels), encoding="ascii")
