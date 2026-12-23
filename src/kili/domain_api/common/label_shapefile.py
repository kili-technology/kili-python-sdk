"""The jsonResponse of the label shapefiles describe.

Only the `.shp` file of a shapefile is read: its points, polylines and polygons.
"""

import io
import struct
from collections.abc import Callable, Iterable, Sequence
from importlib.util import find_spec
from typing import TYPE_CHECKING, Any, BinaryIO, NamedTuple, Optional, TypeVar

from cuid import cuid

if TYPE_CHECKING:
    from shapely.geometry import LinearRing, LineString, Point, Polygon
    from shapely.ops import transform

try:
    from shapely.geometry import LinearRing, LineString, Point, Polygon
    from shapely.ops import transform
except ImportError:
    # an optional dependency: `check_shapefile_arguments` tells how to install it
    pass

GIS_EXTRA_NEEDED = "Install with `pip install kili[gis]` to use GIS features."

# the coordinate reference system of the labels of Kili
WGS84_EPSG = 4326

HEADER_BYTES = 100
POINT_RECORD, POLYLINE_RECORD, POLYGON_RECORD = 1, 3, 5

POLYGON_TOOLS = ("rectangle", "polygon", "semantic")
TOOLS = ("marker", "polyline", *POLYGON_TOOLS)

Coordinates = Iterable[tuple[float, ...]]
Projection = Callable[..., Any]
GeometryT = TypeVar("GeometryT", "Point", "LineString", "Polygon")


class Shapes(NamedTuple):
    """The geometries of a shapefile, record by record."""

    points: list["Point"]
    polylines: list[list["LineString"]]
    polygons: list[list["Polygon"]]


def check_shapefile_arguments(
    shapefile_paths: Sequence[str],
    job_names: Sequence[str],
    category_names: Sequence[str],
    from_epsgs: Optional[Sequence[int]],
) -> None:
    """Refuse shapefiles that do not each have a job, a category and a reference system.

    Raises:
        ValueError: the lists do not have one item per shapefile.
        ImportError: the packages that read geometries are not installed.
    """
    if len(shapefile_paths) != len(job_names) or len(shapefile_paths) != len(category_names):
        raise ValueError("Shapefile paths, job names, and category names must have the same length")
    if from_epsgs and len(from_epsgs) != len(shapefile_paths):
        raise ValueError("from_epsgs must have the same length as shapefile_paths")
    if find_spec("shapely") is None:
        raise ImportError(GIS_EXTRA_NEEDED)


def _read_parts(record: BinaryIO) -> list[list[tuple[float, float]]]:
    """The points of each part of a polyline or of a polygon record."""
    record.read(32)  # the bounding box
    number_of_parts, number_of_points = struct.unpack("<ii", record.read(8))
    starts = struct.unpack(f"<{number_of_parts}i", record.read(4 * number_of_parts))
    points = [struct.unpack("<dd", record.read(16)) for _ in range(number_of_points)]
    ends = (*starts[1:], number_of_points)
    return [points[start:end] for start, end in zip(starts, ends, strict=False)]


def _polygons(rings: list[list[tuple[float, float]]]) -> list["Polygon"]:
    """The polygons of a record: each clockwise ring, with the holes it contains."""
    exteriors, interiors = [], []
    for points in rings:
        if len(points) < 3:
            continue
        ring = LinearRing(points)
        (interiors if ring.is_ccw else exteriors).append((ring, points))
    polygons = []
    for _, exterior_points in exteriors:
        exterior = Polygon(exterior_points)
        holes = [points for ring, points in interiors if exterior.contains(ring.centroid)]
        polygons.append(Polygon(exterior_points, holes) if holes else exterior)
    return polygons


def read_shapefile(path: str) -> Shapes:
    """Read the points, the polylines and the polygons of a `.shp` file.

    The records of another type, which hold elevations or measures, are skipped.
    """
    shapes = Shapes([], [], [])
    with open(path, "rb") as shapefile:
        shapefile.seek(HEADER_BYTES)
        while True:
            record_header = shapefile.read(8)
            if len(record_header) < 8:
                break
            # the length of a record is given in 16-bit words
            content = shapefile.read(struct.unpack(">i", record_header[4:])[0] * 2)
            if len(content) < 4:
                break
            record = io.BytesIO(content)
            record_type = struct.unpack("<i", record.read(4))[0]
            if record_type == POINT_RECORD:
                shapes.points.append(Point(*struct.unpack("<dd", record.read(16))))
            elif record_type == POLYLINE_RECORD:
                lines = [LineString(part) for part in _read_parts(record) if len(part) >= 2]
                if lines:
                    shapes.polylines.append(lines)
            elif record_type == POLYGON_RECORD:
                polygons = _polygons(_read_parts(record))
                if polygons:
                    shapes.polygons.append(polygons)
    return shapes


def _projection_to_wgs84(from_epsg: int) -> Optional[Projection]:
    """What moves coordinates of a reference system to WGS 84, when they are not in it."""
    if from_epsg == WGS84_EPSG:
        return None
    try:
        import pyproj  # pylint: disable=import-outside-toplevel
    except ImportError as error:
        raise ImportError(GIS_EXTRA_NEEDED) from error
    return pyproj.Transformer.from_crs(
        f"EPSG:{from_epsg}", f"EPSG:{WGS84_EPSG}", always_xy=True
    ).transform


def _project(geometry: GeometryT, projection: Optional[Projection]) -> GeometryT:
    return geometry if projection is None else transform(projection, geometry)


def _vertices(coordinates: Coordinates) -> list[dict[str, float]]:
    """The vertices of a line or of a ring, without the last one when it closes the shape."""
    points = list(coordinates)
    if len(points) > 1 and points[0] == points[-1]:
        points = points[:-1]
    return [{"x": point[0], "y": point[1]} for point in points]


def _bounding_poly(polygon: "Polygon", tool: str) -> list[dict[str, Any]]:
    exterior = _vertices(polygon.exterior.coords)
    if tool == "rectangle" and len(exterior) != 4:
        min_x, min_y, max_x, max_y = polygon.bounds
        exterior = [
            {"x": min_x, "y": min_y},
            {"x": min_x, "y": max_y},
            {"x": max_x, "y": max_y},
            {"x": max_x, "y": min_y},
        ]
    rings = [exterior]
    if tool == "semantic":
        rings.extend(_vertices(interior.coords) for interior in polygon.interiors)
    return [{"normalizedVertices": ring} for ring in rings]


def _annotations(
    shapes: Shapes, tool: str, category_name: str, projection: Optional[Projection]
) -> list[dict[str, Any]]:
    """The annotations of a job made with a tool, from the shapes that tool draws."""
    categories = [{"name": category_name}]
    if tool == "marker":
        points = [_project(point, projection) for point in shapes.points]
        return [
            {
                "point": {"x": point.x, "y": point.y},
                "categories": categories,
                "type": tool,
                "mid": cuid(),
                "labelVersion": "default",
                "children": {},
            }
            for point in points
        ]
    if tool == "polyline":
        return [
            {
                "polyline": _vertices(_project(line, projection).coords),
                "categories": categories,
                "type": tool,
                "mid": cuid(),
                "labelVersion": "default",
                "children": {},
            }
            for lines in shapes.polylines
            for line in lines
        ]
    annotations = []
    for polygons in shapes.polygons:
        # the polygons of a record are the parts of one object
        mid = cuid()
        annotations.extend(
            {
                "boundingPoly": _bounding_poly(_project(polygon, projection), tool),
                "categories": categories,
                "type": tool,
                "mid": mid,
                "labelVersion": "default",
            }
            for polygon in polygons
        )
    return annotations


def json_response_from_shapefiles(
    shapefile_paths: Sequence[str],
    job_names: Sequence[str],
    category_names: Sequence[str],
    from_epsgs: Optional[Sequence[int]],
    json_interface: dict[str, Any],
) -> dict[str, Any]:
    """Read shapefiles as one jsonResponse of a project.

    The shapes of a file become annotations of the job given for that file, drawn with the
    first tool of the job: its points for a marker job, its polylines for a polyline job, its
    polygons for a rectangle, polygon or semantic job. Their coordinates are moved to WGS 84.

    Args:
        shapefile_paths: the `.shp` files.
        job_names: for each file, the job its shapes belong to.
        category_names: for each file, the category of its shapes.
        from_epsgs: for each file, the EPSG code of its reference system. WGS 84 when `None`.
        json_interface: the ontology of the project.

    Raises:
        ValueError: a job is not in the ontology, or has no tool shapes can be drawn with.
        ImportError: the packages that read and reproject geometries are not installed.
    """
    check_shapefile_arguments(shapefile_paths, job_names, category_names, from_epsgs)
    jobs = json_interface.get("jobs", {})
    json_response: dict[str, Any] = {}
    for index, shapefile_path in enumerate(shapefile_paths):
        job_name = job_names[index]
        if job_name not in jobs:
            raise ValueError(f"Job '{job_name}' not found in project")
        tool = next(iter(jobs[job_name].get("tools") or []), None)
        if tool not in TOOLS:
            raise ValueError(
                f"Job '{job_name}' cannot hold the shapes of a shapefile: its first tool is"
                f" {tool!r}, not one of {', '.join(TOOLS)}"
            )
        projection = _projection_to_wgs84(from_epsgs[index] if from_epsgs else WGS84_EPSG)
        annotations = _annotations(
            read_shapefile(shapefile_path), tool, category_names[index], projection
        )
        json_response.setdefault(job_name, {"annotations": []})["annotations"].extend(annotations)
    return json_response
