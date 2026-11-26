"""Build the synthetic mock-io fixtures for the four io tasks.

Writes per-case fixtures in dev/fixtures/ (<task-dashed>.<case>.parquet) that test-cases.yaml
points the mock runner at, for:
- ecoscope.platform.tasks.io.fetch_arcgis_features
- ecoscope.platform.tasks.io.get_er_feature_group_features
- ecoscope_workflows_ext_custom.tasks.io.count_other_group_memberships
- ecoscope_workflows_ext_custom.tasks.io.apply_feature_sync

Everything is generated: field names follow a real reforestation layer (GridID,
PlantingStatus, NTreesNeeded, ...) but every value, id and coordinate is invented, in a made-up
box. Each fixture is the task's own output: the real chain (read -> plan -> count -> apply) runs
against a fake ArcGIS layer and a fake EarthRanger, so the fixtures agree with each other
(sync keys, actions) the way a live run would.

Planted cases (ArcGIS A-F; ER group "Synthetic Reforestation Grid"):
- A, B, C, E: synced before, unchanged         -> unchanged x4
- D: PlantingStatus changed in ArcGIS          -> update (base: the update fails, to show a failure)
- F: new in ArcGIS                             -> create
- G: gone from ArcGIS, also in another group   -> remove_from_group (shared_group: only here -> delete)
- H: drawn by hand in ER (no GlobalID)         -> skipped_manual
- I: synced from another ArcGIS layer          -> skipped_other_source
Cases: base, shared_group, empty_source (ArcGIS returns nothing), new_group (the ER group
doesn't exist yet), dry_run (base data, apply ran as a dry run).

Run from the compiled workflow's default env:
    ecoscope-workflows-esri-er-feature-sync-workflow/.pixi/envs/default/bin/python dev/fixtures/build_fixtures.py
"""

import json
import uuid
from pathlib import Path
from typing import Any

import geopandas as gpd
from shapely.geometry import MultiPolygon, Polygon, mapping

from ecoscope.platform.connections import EarthRangerBackends
from ecoscope.platform.tasks.io import get_er_feature_group_features
from ecoscope.platform.tasks.io._arcgis import features_to_frame
from ecoscope_workflows_ext_custom.tasks.io import apply_feature_sync, count_other_group_memberships
from ecoscope_workflows_ext_custom.tasks.transformation import plan_feature_sync

REPO = Path(__file__).resolve().parents[2]
CASES = REPO / "dev/fixtures"
NAMESPACE = uuid.UUID("3b7f4a10-2c55-4e9e-8a31-0f6d5c2b9e11")
SOURCE_ID = "arcgis:0000synthetic0000/0"
OTHER_SOURCE_ID = "arcgis:0000anotherlayer00/0"
GROUP = "Synthetic Reforestation Grid"
EDIT_MS = 1767225600000  # 2026-01-01T00:00:00Z

LAYER_INFO = {
    "id": 0,
    "displayField": "GridID",
    "serviceItemId": "0000synthetic0000",
    "globalIdField": "GlobalID",
    "objectIdField": "OBJECTID",
    "editFieldsInfo": {"editDateField": "EditDate"},
    "fields": [
        {"name": "OBJECTID", "type": "esriFieldTypeOID"},
        {"name": "GlobalID", "type": "esriFieldTypeGlobalID"},
        {"name": "GridID", "type": "esriFieldTypeString"},
        {"name": "SpeciesMixture", "type": "esriFieldTypeString"},
        {"name": "AreaAvailable_ha", "type": "esriFieldTypeDouble"},
        {"name": "NTreesNeeded", "type": "esriFieldTypeInteger"},
        {"name": "PlantingStatus", "type": "esriFieldTypeString"},
        {"name": "PlantingDate", "type": "esriFieldTypeDate"},
        {"name": "NTreesPlanted", "type": "esriFieldTypeInteger"},
        {"name": "EditDate", "type": "esriFieldTypeDate"},
        {"name": "Shape__Area", "type": "esriFieldTypeDouble"},
    ],
}

# letter, grid index, PlantingStatus in ArcGIS, trees planted
ESRI = [("A", 0, "Haijapandwa", 0), ("B", 1, "Haijapandwa", 0), ("C", 2, "Imepandwa", 310),
        ("D", 3, "Imepandwa", 120), ("E", 4, "Haijapandwa", 0), ("F", 5, "Haijapandwa", 0)]


def _gid(letter: str) -> str:
    return str(uuid.uuid5(NAMESPACE, letter))


def _cell(i: int) -> Polygon:
    """A 100 m grid cell in a made-up box."""
    x, y, d = 20.0 + (i % 3) * 0.0009, -10.0 - (i // 3) * 0.0009, 0.0009
    return Polygon([(x, y), (x + d, y), (x + d, y - d), (x, y - d), (x, y)])


def _esri_feature(letter: str, i: int, status: str, planted: int) -> dict[str, Any]:
    return {
        "type": "Feature",
        "geometry": mapping(_cell(i)),
        "properties": {
            "OBJECTID": i + 1,
            "GlobalID": "{" + _gid(letter).upper() + "}",
            "GridID": f"Synthetic{i + 1:02d}",
            "SpeciesMixture": "Mix_A",
            "AreaAvailable_ha": 1.0,
            "NTreesNeeded": 400,
            "PlantingStatus": status,
            "PlantingDate": EDIT_MS if planted else None,
            "NTreesPlanted": planted,
            "EditDate": EDIT_MS,
            "Shape__Area": 10000.0,
        },
    }


def _er_member(er_id: str, name: str, attrs: dict[str, Any], i: int) -> dict[str, Any]:
    return {
        "type": "Feature",
        "id": er_id,
        "properties": {"name": name, "feature_type": "synthetic-type", "attributes": attrs, "pk": er_id},
        "geometry": json.loads(json.dumps(mapping(MultiPolygon([_cell(i)])))),
    }


def _synced_member(letter: str, i: int, status: str, planted: int, source: str = SOURCE_ID) -> dict[str, Any]:
    """An ER feature exactly as an earlier sync of this ArcGIS feature would have written it."""
    source_row = features_to_frame([_esri_feature(letter, i, status, planted)], LAYER_INFO, source, filtered=False)
    empty = get_er_feature_group_features(client=_backends(FakeER({})), feature_group_name=GROUP)
    written = plan_feature_sync(source_row, empty, name_field="GridID").iloc[0]
    return _er_member(f"er-{letter.lower()}", written["name"], json.loads(written["attributes_json"]), i)


class FakeER:
    """Just enough of the EarthRanger client for the four io tasks (v2 feature endpoints)."""

    def __init__(self, groups: dict[str, dict[str, Any]], fail_names: set[str] = frozenset()):  # type: ignore[assignment]
        self.groups, self.fail_names, self._next = groups, fail_names, 0

    def get_feature_groups(self) -> list[dict[str, Any]]:
        return [{"id": k, "name": g["name"], "feature_count": len(g["members"])} for k, g in self.groups.items()]

    def get_feature_group(self, group_id: str) -> dict[str, Any]:
        members = self.groups[group_id]["members"]
        return {"features": [{"type": "FeatureCollection", "features": members}] if members else []}

    def get_feature_group_member_ids(self, group_id: str) -> list[str]:
        return [m["id"] for m in self.groups[group_id]["members"]]

    def get_feature_types(self) -> list[dict[str, Any]]:
        return [{"id": "synthetic-type", "name": "Reforestation Grid"}]

    def _new_id(self) -> str:
        self._next += 1
        return str(uuid.uuid5(NAMESPACE, f"created-{self._next}"))

    def create_feature_type(self, name: str) -> dict[str, Any]:
        return {"id": self._new_id()}

    def create_feature_group(self, name: str, description: str = "") -> dict[str, Any]:
        new_id = self._new_id()
        self.groups[new_id] = {"name": name, "members": []}
        return {"id": new_id}

    def create_spatial_feature(self, name: str, type_id: str, geometry: Any, attributes: Any) -> dict[str, Any]:
        return {"id": self._new_id()}

    def update_spatial_feature(self, er_id: str, **fields: Any) -> dict[str, Any]:
        if fields.get("name") in self.fail_names:
            raise RuntimeError("500 Server Error (synthetic failure)")
        return fields

    def delete_spatial_feature(self, er_id: str) -> bool:
        return True

    def set_feature_group_members(self, group_id: str, members: list[str]) -> None:
        pass


def _backends(client: FakeER) -> EarthRangerBackends:
    return EarthRangerBackends(api=client, warehouse=None)  # type: ignore[arg-type]


def _groups(g_in_other_group: bool, include_existing: bool = True) -> dict[str, dict[str, Any]]:
    if not include_existing:
        return {}
    members = [_synced_member(letter, i, "Haijapandwa" if letter == "D" else status, 0 if letter == "D" else planted)
               for letter, i, status, planted in ESRI if letter != "F"]
    members += [
        _synced_member("G", 6, "Haijapandwa", 0),
        _er_member("er-h", "Hand-drawn nursery plot", {"note": "drawn in EarthRanger"}, 7),
        _synced_member("I", 8, "Haijapandwa", 0, source=OTHER_SOURCE_ID),
    ]
    groups = {"group-main": {"name": GROUP, "members": members}}
    if g_in_other_group:
        groups["group-other"] = {"name": "Synthetic Survey Blocks", "members": [members[5]]}
    return groups


def _write(frame: Any, path: Path) -> None:
    frame.to_parquet(path)
    print(f"wrote {path.relative_to(REPO)} ({len(frame)} rows)")


def main() -> None:
    source = features_to_frame([_esri_feature(*row) for row in ESRI], LAYER_INFO, SOURCE_ID, filtered=False)
    empty_source = features_to_frame([], LAYER_INFO, SOURCE_ID, filtered=False)

    scenarios = {
        # case: (source, groups, failing names)
        "base": (source, _groups(g_in_other_group=True), {"Synthetic04"}),
        "shared_group": (source, _groups(g_in_other_group=False), set()),
        "empty_source": (empty_source, _groups(g_in_other_group=True), set()),
        "new_group": (source, _groups(False, include_existing=False), set()),
        "dry_run": (source, _groups(g_in_other_group=True), set()),
    }
    for case, (src, groups, failing) in scenarios.items():
        existing = get_er_feature_group_features(client=_backends(FakeER(groups)), feature_group_name=GROUP)
        plan = plan_feature_sync(src, existing, name_field="GridID")
        counted = count_other_group_memberships(client=FakeER(groups), plan=plan, feature_group_name=GROUP)  # type: ignore[arg-type]
        applied = apply_feature_sync(
            client=FakeER(groups, failing), plan=counted, feature_group_name=GROUP,  # type: ignore[arg-type]
            feature_type_name="Reforestation Grid", max_workers=1, dry_run=case == "dry_run",
        )
        print(case, dict(counted.action.value_counts()), dict(applied.status.value_counts()))
        # dry_run reuses base's fetch, existing and count fixtures; shared_group reuses base's fetch
        if case in ("base", "empty_source"):
            _write(src, CASES / f"fetch-arcgis-features.{case}.parquet")
        if case != "dry_run":
            _write(existing, CASES / f"get-er-feature-group-features.{case}.parquet")
            _write(counted, CASES / f"count-other-group-memberships.{case}.parquet")
        _write(applied, CASES / f"apply-feature-sync.{case}.parquet")


if __name__ == "__main__":
    main()
