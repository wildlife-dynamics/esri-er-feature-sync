"""Synthetic source (Esri) and existing (ER) frames shaped like the tasks' real returns."""

import json
from typing import Any

import geopandas as gpd
from shapely.geometry import MultiPolygon, Polygon

SOURCE_ID = "arcgis:synthetic/0"
OTHER_SOURCE_ID = "arcgis:another-layer/0"


def square(i: int, size: float = 0.001) -> Polygon:
    x, y = 30.0 + i * 0.01, -5.0
    return Polygon([(x, y), (x + size, y), (x + size, y - size), (x, y - size), (x, y)])


def gid(letter: str) -> str:
    return f"00000000-0000-4000-8000-0000000000{ord(letter):02x}"


def source_frame(rows: list[dict[str, Any]], filtered: bool = False) -> gpd.GeoDataFrame:
    """Rows: {letter, i, status?, trees?, size?}. Columns as fetch_arcgis_features returns them."""
    records, geometries = [], []
    for r in rows:
        records.append(
            {
                "GridID": f"Grid-{r['letter']}",
                "PlantingStatus": r.get("status", "Planned"),
                "NTreesNeeded": r.get("trees", 100),
                "esri_source": SOURCE_ID,
                "esri_globalid": gid(r["letter"]),
                "esri_edit_date": "2026-01-01T00:00:00Z",
                "esri_filtered": filtered,
            }
        )
        geometries.append(square(r["i"], r.get("size", 0.001)))
    columns = ["GridID", "PlantingStatus", "NTreesNeeded", "esri_source", "esri_globalid", "esri_edit_date", "esri_filtered"]
    return gpd.GeoDataFrame(records, columns=columns, geometry=geometries, crs="EPSG:4326")


def er_attributes(letter: str, source: str = SOURCE_ID, status: str = "Planned", trees: int = 100) -> dict[str, Any]:
    """What a previous sync of source_frame's row would have written to ER."""
    return {
        "GridID": f"Grid-{letter}",
        "PlantingStatus": status,
        "NTreesNeeded": trees,
        "esri_source": source,
        "esri_globalid": gid(letter),
        "esri_edit_date": "2026-01-01T00:00:00Z",
    }


def existing_frame(rows: list[dict[str, Any]]) -> gpd.GeoDataFrame:
    """Rows: {er_id, i, letter? (None = made in ER), source?, status?, trees?, name?, others?}."""
    records, geometries = [], []
    for r in rows:
        letter = r.get("letter")
        attrs = er_attributes(letter, r.get("source", SOURCE_ID), r.get("status", "Planned"), r.get("trees", 100)) if letter else {"note": "drawn in ER"}
        records.append(
            {
                "er_id": r["er_id"],
                "name": r.get("name", f"Grid-{letter}" if letter else "Hand-drawn"),
                "feature_type": "type-1",
                "esri_source": attrs.get("esri_source"),
                "esri_globalid": attrs.get("esri_globalid"),
                "esri_edit_date": attrs.get("esri_edit_date"),
                "attributes_json": json.dumps(attrs, sort_keys=True),
                "other_group_count": r.get("others", 0),
            }
        )
        # ER returns MultiPolygons.
        geometries.append(MultiPolygon([square(r["i"], r.get("size", 0.001))]))
    columns = ["er_id", "name", "feature_type", "esri_source", "esri_globalid", "esri_edit_date", "attributes_json", "other_group_count"]
    return gpd.GeoDataFrame(records, columns=columns, geometry=geometries, crs="EPSG:4326")
