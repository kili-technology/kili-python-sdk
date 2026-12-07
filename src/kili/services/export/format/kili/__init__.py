"""Common code for the Kili exporter."""

import json
from collections.abc import Sequence
from pathlib import Path, PurePosixPath

from kili_formats import clean_json_response, convert_to_pixel_coords
from kili_formats.exceptions import MissingAssetSizeError
from kili_formats.layout import left_out_note, size_not_stored
from kili_formats.media.video import cut_video
from kili_formats.types import Job, ProjectDict

from kili.domain.asset import AssetId
from kili.domain.project import ProjectId
from kili.services.export.format.base import AbstractExporter
from kili.services.export.format.pixel_labeling import (
    convert_to_pixel_coords as convert_to_pixel_coords_for_pixel_labeling,
)
from kili.services.export.format.pixel_labeling import is_pixel_labeling_project
from kili.use_cases.label import LabelUseCases

# Why an asset whose labels the converter could not read is left out, and what the user can do,
# worded as Kili's own export words it
NOT_CONVERTED = (
    "as Kili could not convert their labels to this format",
    "Contact Kili support with the name of this project and these assets.",
)


class KiliExporter(AbstractExporter):
    """Common code for Kili exporters."""

    project: ProjectDict  # Ensure self.project is typed as ProjectDict

    ASSETS_DIR_NAME = "assets"

    def _download_annotation_files(self, assets: list[dict], labels_folder: Path) -> None:
        """Put the files a label\'s file jobs answer with in a folder of their own, one per asset.

        A file job stores an id, so without this the archive says a render exists and does not
        contain it. Each asset gets `labels/<externalId>/`, beside its `labels/<externalId>.json`,
        so the deliverables of one asset stay together however many jobs produced them.

        The job name prefixes the file because two jobs may answer with the same file name, and
        reading which job produced what is worth more than a bare name.

        The answer gains a `filePath` relative to the archive root, the way an asset\'s `content`
        becomes a path once downloaded.
        """
        if not any(self._file_answers_of(asset) for asset in assets):
            return

        use_cases = LabelUseCases(self.kili.kili_api_gateway)

        for asset in assets:
            external_id = str(asset.get("externalId", asset["id"])).replace(" ", "_")
            asset_folder = labels_folder / external_id

            for job_name, answer in self._file_answers_of(asset):
                file_name = f"{job_name}_{answer.get('fileName', answer['fileId'])}"
                use_cases.download_annotation_file(
                    project_id=ProjectId(self.project_id),
                    asset_id=AssetId(asset["id"]),
                    asset_external_id=None,
                    file_id=answer["fileId"],
                    output_path=asset_folder / file_name,
                )
                # Posix, not the host's separator: this names an entry of the archive, which
                # a reader on another platform has to be able to follow.
                answer["filePath"] = str(PurePosixPath("labels") / external_id / file_name)

    @staticmethod
    def _file_answers_of(asset: dict) -> list[tuple[str, dict]]:
        """Every file job answer of every label on the asset, with the job it answers."""
        labels = [
            asset.get("latestLabel"),
            *(asset.get("labels") or asset.get("latestLabels") or []),
        ]
        answers = []
        for label in labels:
            if not isinstance(label, dict):
                continue
            json_response = label.get("jsonResponse") or {}
            # A file has no frame, so on video a file job sits under `assetLevel`.
            asset_level = json_response.get("assetLevel")
            jobs = asset_level if isinstance(asset_level, dict) else json_response
            answers.extend(
                (job_name, answer)
                for job_name, answer in jobs.items()
                if isinstance(answer, dict) and "fileId" in answer
            )
        return answers

    def _check_arguments_compatibility(self) -> None:
        """Check if the export label format is compatible with the export options."""

    def _check_project_compatibility(self) -> None:
        """Check if the export label format is compatible with the project."""

    def _is_job_compatible(self, job: Job) -> bool:
        """Check if the export label format is compatible with the job."""
        _ = job
        return True  # kili format is compatible with all jobs

    def _save_assets_export(
        self, assets: list[dict], output_filename: Path, notes: Sequence[str] = ()
    ) -> None:
        """Save the assets to a file and return the link to that file; `notes` go in the README."""
        self.logger.info("Exporting to kili format...")

        if self.with_assets:
            if self.project["inputType"] == "VIDEO":
                assets = self._cut_video_assets(assets)

            assets = self._clean_filepaths(assets)

        # Before the json is written, so that each answer carries the path of the file beside it.
        # A label holding no file downloads nothing, so this costs an export without them nothing.
        labels_folder = self.base_folder / "labels"
        self._download_annotation_files(assets, labels_folder)

        if self.single_file:
            project_json = json.dumps(assets, sort_keys=True, indent=4)
            self.base_folder.mkdir(parents=True, exist_ok=True)
            with (self.base_folder / "data.json").open("wb") as output_file:
                output_file.write(project_json.encode("utf-8"))
        else:
            labels_folder.mkdir(parents=True, exist_ok=True)
            for asset in assets:
                external_id = asset["externalId"].replace(" ", "_")
                asset_json = json.dumps(asset, sort_keys=True, indent=4)
                file_path = labels_folder / f"{external_id}.json"
                file_path.parent.mkdir(parents=True, exist_ok=True)
                with file_path.open("wb") as output_file:
                    output_file.write(asset_json.encode("utf-8"))

        self.create_readme_kili_file(self.export_root_folder, notes)

        self.make_archive(self.export_root_folder, output_filename)

        self.logger.warning(output_filename)

    def _clean_filepaths(self, assets: list[dict]) -> list[dict]:
        """Remove TemporaryDirectory() prefix from filepaths in "jsonContent" and "content" fields."""
        for asset in assets:
            if Path(asset["content"]).is_file():
                asset["content"] = str(Path(self.ASSETS_DIR_NAME) / Path(asset["content"]).name)

            json_content_list = []
            if isinstance(asset["jsonContent"], list) and not any(
                isinstance(path, dict) for path in asset["jsonContent"]
            ):
                json_content_list = [
                    str(Path(self.ASSETS_DIR_NAME) / Path(filepath).name)
                    for filepath in asset["jsonContent"]
                    if Path(filepath).is_file()
                ]

                asset["jsonContent"] = json_content_list
        return assets

    def _cut_video_assets(self, assets: list[dict]) -> list[dict]:
        """Cut video assets into frames."""
        for asset in assets:
            if asset["jsonContent"] == "" and Path(asset["content"]).is_file():
                label_for_frames = asset.get("latestLabel") or next(
                    (label for label in asset.get("latestLabels", []) if label), None
                )
                nbr_frames = len((label_for_frames or {}).get("jsonResponse", {}))
                if nbr_frames == 0:
                    continue
                leading_zeros = len(str(nbr_frames))
                try:
                    asset["jsonContent"] = cut_video(
                        video_path=asset["content"],
                        asset=asset,
                        leading_zeros=leading_zeros,
                        output_dir=self.images_folder,
                    )
                except ImportError as e:
                    raise ImportError(
                        "Install with `pip install kili[video]` to use this feature."
                    ) from e
        return assets

    def process_and_save(self, assets: list[dict], output_filename: Path) -> None:
        """Extract formatted annotations from labels and save the json in the buckets."""
        clean_assets = self.preprocess_assets(assets)
        notes: list[str] = []
        if is_pixel_labeling_project(self.project):
            # Labels were stored in the image's own pixel grid, normalized as for an
            # image asset: unnormalize them rather than leaving geographic coordinates.
            # `normalized_coordinates=True` asks for the fractions alone, and is the one
            # value that skips it — the pixel coordinates are what this mode exists for,
            # so they stay the default, unlike on an image project.
            keep_normalized_only = self.normalized_coordinates is True
            for i, asset in enumerate(clean_assets):
                if not keep_normalized_only:
                    clean_assets[i] = convert_to_pixel_coords_for_pixel_labeling(asset)
                clean_json_response(clean_assets[i])
        elif self.project["inputType"] in ["IMAGE", "PDF", "VIDEO"]:
            clean_assets, notes = self._convert_coordinates(clean_assets)
        # Once the assets the conversion leaves out are gone: the manifest counts the labels written
        clean_assets = self._count_ontology_versions(clean_assets)
        return self._save_assets_export(clean_assets, output_filename, notes)

    def _convert_coordinates(self, assets: list[dict]) -> tuple[list[dict], list[str]]:
        """The assets, their labels in pixel coordinates beside the normalized ones, or in the
        normalized ones alone with `normalized_coordinates=True`, which need no asset size.

        An asset whose conversion raises is left out, with a warning, as Kili's own export does: in
        pixel coordinates, one without the size its labels need (a PDF's page sizes, an image's or
        a video's resolution), or any asset whose labels the converter cannot read. The README's
        notes, returned with the assets, list it and say what to do.
        """
        normalized_only = self.normalized_coordinates is True
        converted = []
        left_out: dict[tuple[str, str], list[str]] = {}
        left_out_media: set[Path] = set()
        for asset in assets:
            try:
                convert_to_pixel_coords(asset, self.project, normalized_coordinates=normalized_only)
            except Exception as error:  # pylint: disable=broad-exception-caught
                self.logger.warning(
                    "Asset %s left out of the export: %s", asset["externalId"], error
                )
                reason = (
                    size_not_stored(error)
                    if isinstance(error, MissingAssetSizeError)
                    else NOT_CONVERTED
                )
                left_out.setdefault(reason, []).append(asset["externalId"])
                left_out_media |= self._downloaded_media(asset)
                continue
            clean_json_response(asset)
            converted.append(asset)
        # Assets sharing an external id share their downloaded media: an exported one keeps it
        for path in left_out_media.difference(*map(self._downloaded_media, converted)):
            path.unlink()
        notes = [
            note
            for (reason, advice), external_ids in left_out.items()
            for note in left_out_note(external_ids, reason, advice)
        ]
        return converted, notes

    def _downloaded_media(self, asset: dict) -> set[Path]:
        """The media the export downloaded for an asset, in its folder."""
        if not self.with_assets:
            return set()
        media_folder = self.images_folder.resolve()
        json_content = asset.get("jsonContent")
        return {
            Path(path).resolve()
            for path in [
                asset.get("content"),
                *(json_content if isinstance(json_content, list) else []),
            ]
            if isinstance(path, str)
            and Path(path).is_file()
            and Path(path).resolve().is_relative_to(media_folder)
        }

    @property
    def images_folder(self) -> Path:
        """Export images folder."""
        return self.base_folder / self.ASSETS_DIR_NAME
