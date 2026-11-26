"""Live check of the EarthRanger endpoints the sync uses, through the real tasks.

Creates a throwaway feature type and group, syncs synthetic features through three runs
(create → update/create/delete → unchanged), then deletes everything it made.

Run with (the argument is a named EarthRanger connection; point it at a dev site only):
  ecoscope-workflows-esri-er-feature-sync-workflow/.pixi/envs/default/bin/python .scripts/check_er_endpoints.py mep

Use the compiled env's python directly: `pixi run` against the compiled manifest re-syncs it and drops the editable installs.
"""

import sys
import time

import geopandas as gpd
from shapely.geometry import Polygon

from ecoscope.platform.connections import EarthRangerConnection
from ecoscope.platform.tasks.io import ESRI_EDIT_DATE, ESRI_FILTERED, ESRI_GLOBALID, ESRI_SOURCE, get_er_feature_group_features
from ecoscope_workflows_ext_custom.tasks.io import apply_feature_sync, count_other_group_memberships
from ecoscope_workflows_ext_custom.tasks.transformation import plan_feature_sync


def source_frame(rows: list[dict]) -> gpd.GeoDataFrame:
    """Synthetic layer shaped like fetch_arcgis_features' return. Rows: {letter, i, status?}."""
    records = [
        {
            "GridID": f"Grid-{r['letter']}",
            "PlantingStatus": r.get("status", "Planned"),
            ESRI_SOURCE: "arcgis:synthetic/0",
            ESRI_GLOBALID: f"00000000-0000-4000-8000-0000000000{ord(r['letter']):02x}",
            ESRI_EDIT_DATE: "2026-01-01T00:00:00Z",
            ESRI_FILTERED: False,
        }
        for r in rows
    ]
    squares = [Polygon([(x, -5), (x + 0.001, -5), (x + 0.001, -5.001), (x, -5.001)]) for x in (30 + r["i"] * 0.01 for r in rows)]
    return gpd.GeoDataFrame(records, geometry=squares, crs="EPSG:4326")


client = EarthRangerConnection.from_named_connection(sys.argv[1]).get_client()
print(f"Connected to {client.server}\n")

stamp = time.strftime("%Y%m%d-%H%M%S")
group_name, type_name = f"zz esri-er-sync endpoint test {stamp}", f"zz esri-er-sync test {stamp}"


def sync(rows: list[dict], expect: dict[str, int]) -> None:
    existing = get_er_feature_group_features(client=client, feature_group_name=group_name)
    plan = plan_feature_sync(source=source_frame(rows), existing=existing, name_field="GridID")
    plan = count_other_group_memberships(client=client, plan=plan, feature_group_name=group_name)
    applied = apply_feature_sync(client=client, plan=plan, feature_group_name=group_name, feature_type_name=type_name, dry_run=False)
    got = plan["action"].value_counts().to_dict()
    print(f"plan {got}; statuses {applied['status'].value_counts().to_dict()}")
    assert got == expect, f"expected {expect}"
    failed = applied[applied["status"] == "failed"]
    assert failed.empty, failed[["action", "error"]].to_string()


def cleanup(client, group_name: str, type_name: str) -> None:
    """Delete the throwaway group's features, the group and the type (no public delete for the last two)."""
    group = next((g for g in client.get_feature_groups() or [] if g["name"] == group_name), None)
    if group:
        for er_id in get_er_feature_group_features(client=client, feature_group_name=group_name)["er_id"]:
            client.delete_spatial_feature(er_id)
        client._delete(f"featuregroup/{group['id']}/")
    ftype = next((t for t in client.get_feature_types() or [] if t["name"] == type_name), None)
    if ftype:
        client._delete(f"featuretype/{ftype['id']}/")


try:
    sync([{"letter": "A", "i": 0}, {"letter": "B", "i": 1}], {"create": 2})
    sync([{"letter": "A", "i": 0, "status": "Planted"}, {"letter": "C", "i": 2}], {"update": 1, "create": 1, "delete": 1})
    sync([{"letter": "A", "i": 0, "status": "Planted"}, {"letter": "C", "i": 2}], {"unchanged": 2})
    print("OK: all three runs passed")
finally:
    cleanup(client, group_name, type_name)
    print("cleaned up", group_name, type_name)
