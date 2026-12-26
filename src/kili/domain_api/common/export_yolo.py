"""The export in the YOLO formats, laid out by kili_formats as the Kili app lays it out."""

import shutil
from collections.abc import Sequence
from pathlib import Path
from typing import Any, ClassVar, Optional

from kili_formats.exceptions import NoCompatibleJobError, NotCompatibleInputType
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

from kili.adapters.http_client import HttpClient
from kili.domain_api.common.export_base import Exporter, downloaded_name, keep_only_images
from kili.domain_api.common.export_fetch import ProjectToExport
from kili.domain_api.common.export_media import video_frame_urls
from kili.domain_api.common.export_options import ExportOptions, YoloFormat
from kili.domain_api.graphql.api import GraphQLApi
from kili.utils.tqdm import tqdm

# what an asset gives the export: the rows of the remote images its label files point to, the
# frames of each folder, and the downloaded images its label files describe
_AssetFiles = tuple[list[tuple[str, str, str]], dict[str, list[str]], set[Path]]


def _extension(image: Path, external_id: str) -> str:
    """The extension of the downloaded image of an asset, as its YOLO label file drops it.

    The image extension of the external id, or the one its content type gave.
    """
    stem = yolo_label_filename(safe_path(external_id)).removesuffix(".txt")
    return downloaded_name(image, external_id)[len(stem) :]


def _write_label_file(labels_folder: Path, filename: str, content: str) -> None:
    """Write a label file, its folder created: an external id can hold a slash."""
    file = labels_folder / filename
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(content, encoding="utf8", newline="")


class YoloExporter(Exporter):
    """The export in a YOLO format.

    The export writes a dataset per Ultralytics task the jobs of the project give: the task of
    the bounding boxes with a bounding box job (detect, obb or segment, by `bbox_as`), segment
    with a polygon or semantic job. Merged, with two tasks, each goes in a folder named after
    it, beside the shared `images/`; with one, at the root of the archive. Split, the folder of
    each job is written for its own task. The deprecated YOLO v4 has detect only.
    """

    names_files_apart: ClassVar[bool] = True

    # one argument per option of an export
    # pylint: disable-next=too-many-arguments
    def __init__(
        self,
        api: GraphQLApi,
        http_client: HttpClient,
        api_endpoint: str,
        options: ExportOptions,
        project: ProjectToExport,
        disable_tqdm: Optional[bool],
        label_format: YoloFormat,
    ) -> None:
        """Prepare the export, and the folders it writes.

        Args:
            api: the access to the Kili API.
            http_client: downloads the files.
            api_endpoint: the URL of the Kili API.
            options: the export to make.
            project: the project to export.
            disable_tqdm: whether to hide the progress bars.
            label_format: the YOLO format to write.
        """
        super().__init__(api, http_client, api_endpoint, options, project, disable_tqdm)
        self.label_format: YoloFormat = label_format
        self.folders = yolo_folders(
            project.json_interface,
            label_format,
            split=options.split_option != "merged",
            bounding_boxes=options.bbox_as,
        )

    def check_project(self) -> None:
        """Check that the project has images or videos, and a job the format takes."""
        if self.project.input_type not in ("IMAGE", "VIDEO"):
            raise NotCompatibleInputType(
                f"Project with input type '{self.project.input_type}' not compatible with YOLO"
                " export format."
            )
        if not any(
            exported_jobs({"jobs": {"job": job}}, self.label_format)
            for job in self.project.jobs.values()
        ):
            raise NoCompatibleJobError("Project needs at least one compatible job.")
        if not any(folder.categories for folder in self.folders.values()):
            raise NoCompatibleJobError(
                f"Error: There is no job in project {self.project.id} "
                f"that can be converted to the {self.label_format} format."
            )

    def write(self, assets: list[dict[str, Any]]) -> Sequence[str]:
        """Write the label files of each asset into every folder, the images shared.

        An image is named after its label file when its asset has several labels, and the
        downloaded images no label file describes are left out.
        """
        job_ids = sorted(
            {
                category.job_id
                for folder in self.folders.values()
                for category in folder.categories.values()
            }
        )
        assets = self.count_ontology_versions(self.preprocess_assets(assets), job_ids)

        for path, folder in self.folders.items():
            class_file, content = yolo_class_file(folder, self.label_format)
            (self.base_folder / path).mkdir(parents=True, exist_ok=True)
            (self.base_folder / path / class_file).write_text(content, encoding="utf8", newline="")

        # a remote image is listed once, whichever folders' label files point to it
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
        if self.options.with_assets:
            self._keep_images(images)
        if remote_rows:
            self.write_remote_content_file(remote_rows)
        return [*yolo_readme_notes(self.folders, several_labels), *self.names.readme_notes()]

    def _write_asset(self, asset: dict[str, Any]) -> _AssetFiles:
        """Write the label files of an asset into every folder.

        The ones of an image asset are named apart from the other assets'.
        """
        input_type = self.project.input_type
        with_assets = self.options.with_assets
        # the frames of a video are named after its external id and their index; an image asset
        # with no label writes nothing and takes no name
        named = asset
        if input_type != "VIDEO" and labels_of(asset):
            named = {
                **asset,
                "externalId": self.names.take_yolo_name(asset["externalId"], len(labels_of(asset))),
            }
        # downloaded, the jsonContent of a video is the paths of its frames
        content_frames = (
            [Path(path) for path in asset["jsonContent"]]
            if input_type == "VIDEO" and isinstance(asset.get("jsonContent"), list)
            else []
        )
        if (
            input_type == "VIDEO"
            and not content_frames
            and with_assets
            and Path(str(asset["content"])).is_file()
        ):
            # a downloaded video that was not imported as frames is cut into frames
            try:
                content_frames = cut_video(Path(asset["content"]), asset, 0, self.images_folder)
            except ImportError as error:
                raise ImportError(
                    "Install with `pip install kili[video]` to use this feature."
                ) from error
        # not downloaded, the frames of a video are listed by URL: their number names them
        frame_urls = (
            video_frame_urls(self.http_client, asset)
            if input_type == "VIDEO"
            and not with_assets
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
                self.project.json_interface,
            )
            for file in files:
                label_filename = yolo_label_filename(file.stem)
                _write_label_file(
                    self.base_folder / path / "labels",
                    label_filename,
                    yolo_label_file(file.json_response, folder),
                )
                if with_assets:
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
                    if not url.startswith(self.api_endpoint):
                        remote_rows.append((asset["externalId"], url, label_filename))
            # a frame is listed under the name its image and its label file are written with
            frames_by_folder[path] = sorted({file.stem for file in files if file.frame is not None})
        return remote_rows, frames_by_folder, images

    def _image_of(self, file: LabelFile, label_filename: str, image: Path, extension: str) -> Path:
        """The image `file` labels, named after its label file, `extension` after it.

        YOLO pairs an image with the label file of its name. The image is moved there, or copied
        when `file` is one of the several labels of its asset.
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
        # each dataset folder has a label file of this name: one copy serves them all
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
        # out of images/ until the downloads are pruned: a copy can take the name of another asset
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
