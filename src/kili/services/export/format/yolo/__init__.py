"""Common code for the yolo exporter, laid out by kili-formats as the app's export lays it out."""

import shutil
from pathlib import Path

from kili_formats.layout import (
    LabelFile,
    asset_label_files,
    exported_jobs,
    labels_of,
    safe_path,
    yolo_class_file,
    yolo_folders,
    yolo_label_file,
    yolo_label_filename,
    yolo_readme_notes,
)
from kili_formats.media.video import cut_video
from kili_formats.types import Job

from kili.services.export.exceptions import (
    NoCompatibleJobError,
    NotCompatibleInputType,
    NotCompatibleOptions,
)
from kili.services.export.format.base import (
    AbstractExporter,
    downloaded_name,
    keep_only_images,
)
from kili.utils.tqdm import tqdm


class YoloExporter(AbstractExporter):
    """Common code for Yolo exporters.

    The export writes a dataset per Ultralytics task the project's jobs give: the bounding boxes'
    task with a bounding box job, detect, obb or segment by `bbox_as`; segment with a polygon or
    semantic job. Merged, with two, each goes in its own folder, named after its task, beside the
    shared `images/`; with one, at the export's root. Split, each job's folder is written for its
    own task. The deprecated YOLO v4 has detect only.
    """

    names_files_apart = True

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.folders = yolo_folders(
            self.project["jsonInterface"],
            self.label_format,  # pyright: ignore[reportArgumentType]
            split=self.split_option != "merged",
            bounding_boxes=self.bbox_as,
        )

    def _check_arguments_compatibility(self) -> None:
        """Checks if the export label format is compatible with the export options."""
        if self.single_file:
            raise NotCompatibleOptions(
                f"The label format {self.label_format} can not be exported into a single file."
            )

        if self.normalized_coordinates is False:
            raise NotCompatibleOptions(
                "The YOLO annotation format does not support pixel coordinates."
            )

    def _check_project_compatibility(self) -> None:
        """Checks if the export label format is compatible with the project."""
        if self.project["inputType"] not in ("IMAGE", "VIDEO"):
            raise NotCompatibleInputType(
                f"Project with input type '{self.project['inputType']}' not compatible with YOLO"
                " export format."
            )

        if len(self.compatible_jobs) == 0:
            raise NoCompatibleJobError("Project needs at least one compatible job.")

        if not any(folder.categories for folder in self.folders.values()):
            raise NoCompatibleJobError(
                f"Error: There is no job in project {self.project_id} "
                f"that can be converted to the {self.label_format} format."
            )

    def _is_job_compatible(self, job: Job) -> bool:
        """The jobs the format exports, as the app's export takes them."""
        return bool(
            exported_jobs(
                {"jobs": {"job": job}},
                self.label_format,  # pyright: ignore[reportArgumentType]
            )
        )

    def process_and_save(self, assets: list[dict], output_filename: Path) -> None:
        """Write each asset's label files into every folder, as kili-formats lays them out, the
        images shared: an image is named after its label file when its asset has several labels,
        and the downloaded images no label file describes are left out.
        """
        self.logger.info(f"Exporting to yolo format {self.split_option}...")
        job_ids = sorted(
            {
                category.job_id
                for folder in self.folders.values()
                for category in folder.categories.values()
            }
        )
        assets = self._count_ontology_versions(self.preprocess_assets(assets), job_ids)

        for path, folder in self.folders.items():
            class_file, content = yolo_class_file(
                folder,
                self.label_format,  # pyright: ignore[reportArgumentType]
            )
            (self.base_folder / path).mkdir(parents=True, exist_ok=True)
            (self.base_folder / path / class_file).write_text(content, encoding="utf8", newline="")

        # A remote image is listed once, whichever folders' label files point to it
        remote_rows: dict[tuple[str, str, str], None] = {}
        video_frames: dict[str, dict[str, list[str]]] = {path: {} for path in self.folders}
        images: set[Path] = set()
        several_labels = False
        for asset in tqdm(assets, disable=self.disable_tqdm):
            asset_remote_rows, frames_by_folder, asset_images = self._write_asset(asset)
            remote_rows.update(dict.fromkeys(asset_remote_rows))
            images |= asset_images
            several_labels = several_labels or len(labels_of(asset)) > 1
            for path, frame_names in frames_by_folder.items():
                if frame_names:
                    video_frames[path][asset["externalId"]] = frame_names

        for path, frames_by_asset in video_frames.items():
            if frames_by_asset:
                self.write_video_metadata_file(frames_by_asset, self.base_folder / path)
        if self.with_assets:
            self._keep_images(images)
        if remote_rows:
            self.images_folder.mkdir(parents=True, exist_ok=True)
            self.write_remote_content_file([list(row) for row in remote_rows], self.images_folder)

        self.create_readme_kili_file(
            self.export_root_folder,
            [*yolo_readme_notes(self.folders, several_labels), *self.names.readme_notes()],
        )
        self.make_archive(self.export_root_folder, output_filename)

        self.logger.warning(output_filename)

    def _write_asset(
        self, asset: dict
    ) -> tuple[list[tuple[str, str, str]], dict[str, list[str]], set[Path]]:
        """Write an asset's label files into every folder.

        An image asset's are named apart from the other assets' (`ExportNames.take_yolo_name`).

        Return the rows of the remote images they point to, each folder's video frames, and the
        downloaded images they describe.
        """
        input_type = self.project["inputType"]
        # A video's frames are named after its external id and their index; an image asset with no
        # label writes nothing and takes no name
        named = asset
        if input_type != "VIDEO" and labels_of(asset):
            named = {
                **asset,
                "externalId": self.names.take_yolo_name(asset["externalId"], len(labels_of(asset))),
            }
        # Downloaded, a video's jsonContent is its frames' paths; a big image's, its tile layers
        content_frames = (
            [Path(path) for path in asset["jsonContent"]]
            if input_type == "VIDEO" and isinstance(asset.get("jsonContent"), list)
            else []
        )
        # A downloaded native video is cut into frames, named as kili-formats names them
        if (
            input_type == "VIDEO"
            and not content_frames
            and self.with_assets
            and Path(str(asset["content"])).is_file()
        ):
            try:
                content_frames = cut_video(Path(asset["content"]), asset, 0, self.images_folder)
            except ImportError as e:
                raise ImportError(
                    "Install with `pip install kili[video]` to use this feature."
                ) from e

        # Not downloaded, a video's frames are listed by url, as the app lists them: the frame count
        # names them
        frame_urls = (
            self.content_repository.get_frames(asset["jsonContent"])
            if input_type == "VIDEO"
            and not self.with_assets
            and isinstance(asset.get("jsonContent"), str)
            and asset["jsonContent"]
            else []
        )

        remote_rows = []
        images: set[Path] = set()
        frames_by_folder: dict[str, list[str]] = {}
        for path, folder in self.folders.items():
            files = asset_label_files(
                named,
                input_type,
                [category.job_id for category in folder.categories.values()],
                len(content_frames) or len(frame_urls),
                self.project["jsonInterface"],
            )
            for file in files:
                label_filename = yolo_label_filename(file.stem)
                _write_labels_to_file(
                    self.base_folder / path / "labels",
                    label_filename,
                    yolo_label_file(file.json_response, folder),
                )
                if self.with_assets:
                    if file.frame is None:
                        image = Path(asset["content"])
                        images.add(
                            self._image_of(
                                file, label_filename, image, _extension(image, asset["externalId"])
                            )
                        )
                    elif file.frame < len(content_frames):
                        frame = content_frames[file.frame]
                        images.add(self._image_of(file, label_filename, frame, frame.suffix))
                else:
                    url = (
                        frame_urls[file.frame]
                        if file.frame is not None and file.frame < len(frame_urls)
                        else asset["content"]
                    )
                    if not self.content_repository.is_serving(url):
                        remote_rows.append((asset["externalId"], url, label_filename))
            # A frame is listed under the name its image and its label file are written with
            frames_by_folder[path] = sorted({file.stem for file in files if file.frame is not None})
        return remote_rows, frames_by_folder, images

    def _image_of(self, file: LabelFile, label_filename: str, image: Path, extension: str) -> Path:
        """The image `file` labels, named after its label file, `extension` after it.

        YOLO pairs an image with the label file of its name. The image is moved there, or copied
        when `file` is one of its asset's several labels.
        """
        name = f"{label_filename.removesuffix('.txt')}{extension}"
        if (self.images_folder / name).resolve() == image.resolve():
            return image
        copy = self._copies_folder / name
        if self.names.holds_folder(str(self.images_folder / name)) and image.is_file():
            raise FileExistsError(
                f"An asset's image would be exported as {name}, the folder of another asset's"
                " external id: rename one of the two assets' external ids."
            )
        # Each dataset folder has a label file of this name: one copy serves them all
        if not copy.exists():
            if not image.is_file():
                return image
            copy.parent.mkdir(parents=True, exist_ok=True)
            if file.stem == file.image:
                shutil.move(image, copy)
            else:
                shutil.copyfile(image, copy)
        return self.images_folder / name

    @property
    def _copies_folder(self) -> Path:
        # Out of images/ until the downloads are pruned: a copy can take another asset's name
        return self.base_folder / "copies"

    def _keep_images(self, images: set[Path]) -> None:
        """Remove the downloaded images no label file describes, then add the copies."""
        keep_only_images(self.images_folder, images)
        if self._copies_folder.is_dir():
            shutil.copytree(
                self._copies_folder,
                self.images_folder,
                copy_function=shutil.move,
                dirs_exist_ok=True,
            )
            shutil.rmtree(self._copies_folder)


def _extension(image: Path, external_id: str) -> str:
    """The extension of an image asset's downloaded image, as its YOLO label file drops it.

    The external id's image extension, or the one its content type gave.
    """
    stem = yolo_label_filename(safe_path(external_id)).removesuffix(".txt")
    return downloaded_name(image, external_id)[len(stem) :]


def _write_labels_to_file(labels_folder: Path, filename: str, content: str) -> None:
    """Write a label file, its folder created: an external id can hold a slash."""
    file_path = labels_folder / filename
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(content, encoding="utf8", newline="")
