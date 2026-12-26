"""The export in the Pascal VOC format."""

from collections.abc import Sequence
from pathlib import Path
from typing import Any, ClassVar

from kili_formats import convert_from_kili_to_voc_format
from kili_formats.exceptions import NoCompatibleJobError, NotCompatibleInputType
from kili_formats.layout import asset_label_files, exported_jobs
from kili_formats.media.image import get_frame_dimensions, get_image_dimensions
from kili_formats.media.video import cut_video, get_video_dimensions

from kili.domain_api.common.export_base import Exporter, image_named_apart, keep_only_images
from kili.utils.tqdm import tqdm


class VocExporter(Exporter):
    """The export in the Pascal VOC format.

    The archive holds an XML file per label of an image and per labeled frame of a video, in
    `labels/`, and the media in `images/`.
    """

    names_files_apart: ClassVar[bool] = True

    def check_project(self) -> None:
        """Check that the project has images or videos, and a job with bounding boxes."""
        if self.project.input_type not in ("IMAGE", "VIDEO"):
            raise NotCompatibleInputType(
                f"Project with input type '{self.project.input_type}' not compatible with"
                " Pascal VOC export format."
            )
        if not self._exported_jobs():
            raise NoCompatibleJobError(
                "Project needs at least one OBJECT_DETECTION task with bounding boxes."
            )

    def _exported_jobs(self) -> tuple[str, ...]:
        """The names of the bounding box jobs: Pascal VOC holds rectangles only."""
        return tuple(
            name
            for name, job in self.project.jobs.items()
            if exported_jobs({"jobs": {"job": job}}, "pascal_voc")
        )

    def write(self, assets: list[dict[str, Any]]) -> Sequence[str]:
        """Write the XML files, and leave out the downloaded images none of them describes."""
        labels_folder = self.base_folder / "labels"
        labels_folder.mkdir(parents=True, exist_ok=True)
        jobs = self._exported_jobs()
        images: set[Path] = set()
        frames_by_asset: dict[str, list[str]] = {}
        assets = self.count_ontology_versions(self.preprocess_assets(assets), jobs)
        for asset in tqdm(assets, disable=self.disable_tqdm):
            asset_images, frame_names = self._write_asset(asset, labels_folder, jobs)
            images |= asset_images
            if frame_names:
                frames_by_asset[asset["externalId"]] = frame_names
        if frames_by_asset:
            self.write_video_metadata_file(frames_by_asset, self.base_folder)
        if self.options.with_assets:
            keep_only_images(self.images_folder, images)
        return self.names.readme_notes()

    def _size_and_frames(self, asset: dict[str, Any]) -> tuple[int, int, list[Path]]:
        """The width and the height of the images of an asset, and the frames of a video."""
        if self.project.input_type != "VIDEO":
            width, height = get_image_dimensions(asset)
            return width, height, []
        content = Path(str(asset["content"]))
        # downloaded, the jsonContent of a video is the paths of its frames
        frames = (
            [Path(path) for path in asset["jsonContent"]]
            if isinstance(asset.get("jsonContent"), list)
            else []
        )
        if frames and frames[0].is_file():
            width, height = get_frame_dimensions(asset)
        elif content.is_file():
            # a downloaded video that was not imported as frames
            try:
                width, height = get_video_dimensions(asset)
                frames = cut_video(content, asset, 0, content.parent)
            except ImportError as error:
                raise ImportError(
                    "Install with `pip install kili[video]` to use this feature."
                ) from error
        else:
            raise FileNotFoundError(f"Could not find frames or video for asset {asset}")
        return width, height, frames

    def _write_asset(
        self, asset: dict[str, Any], labels_folder: Path, jobs: Sequence[str]
    ) -> tuple[set[Path], list[str]]:
        """Write the XML files of an asset, each naming the image it describes.

        The image of an image asset is named apart from the names the export gave, and moved
        there once downloaded; its XML files are named apart too, after that image once it is
        numbered. The frames and the XML files of a video keep the names kili_formats gives
        them, the ones the video metadata file lists.

        Return the downloaded images they describe, and the names of the frames of the video.
        """
        input_type = self.project.input_type
        external_id = asset["externalId"]
        is_video = input_type == "VIDEO"
        if not is_video:
            asset = image_named_apart(asset, self.images_folder, self.names)
        content = Path(str(asset["content"]))
        width, height, frames = self._size_and_frames(asset)

        images: set[Path] = set()
        images_folder = self.images_folder.resolve()
        files = asset_label_files(asset, input_type, jobs, len(frames), self.project.json_interface)
        for file in files:
            if file.frame is None:
                image_name = asset["externalId"]
                if content.is_file():
                    images.add(content)
                    # its path in the images folder: an external id holding a slash puts it in
                    # a subfolder
                    image_name = (
                        content.resolve().relative_to(images_folder).as_posix()
                        if content.resolve().is_relative_to(images_folder)
                        else content.name
                    )
            elif file.frame < len(frames):
                image_name = frames[file.frame].name
                images.add(frames[file.frame])
            else:
                image_name = f"{file.image}.jpg"
            annotations = convert_from_kili_to_voc_format(
                file.json_response, width, height, {"filename": image_name}, jobs
            )
            filepath = labels_folder / f"{file.stem}.xml"
            if not is_video:
                # named apart from the XML files written, case aside: macOS and Windows extract
                # `case.jpg.xml` and `case.JPG.xml` as one file
                filepath = Path(self.names.take(str(filepath), external_id))
            filepath.parent.mkdir(parents=True, exist_ok=True)
            filepath.write_text(f"{annotations}\n", encoding="utf8", newline="")
        return images, sorted({file.image for file in files if file.frame is not None})
