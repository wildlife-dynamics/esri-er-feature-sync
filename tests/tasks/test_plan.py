"""plan_feature_sync: matching, change detection and every delete safeguard."""

import json

import pytest

from esri_er_sync_tasks.tasks import plan_feature_sync

from ._frames import OTHER_SOURCE_ID, existing_frame, gid, source_frame

# Esri A–F; ER has A–E from an earlier sync, D edited since, plus G (stale), H (hand-drawn),
# I (another layer's), J (stale but also in another group).
SOURCE = [
    {"letter": "A", "i": 0},
    {"letter": "B", "i": 1},
    {"letter": "C", "i": 2},
    {"letter": "D", "i": 3, "status": "Planted"},
    {"letter": "E", "i": 4},
    {"letter": "F", "i": 5},
]
EXISTING = [
    {"er_id": "er-a", "letter": "A", "i": 0},
    {"er_id": "er-b", "letter": "B", "i": 1},
    {"er_id": "er-c", "letter": "C", "i": 2},
    {"er_id": "er-d", "letter": "D", "i": 3},
    {"er_id": "er-e", "letter": "E", "i": 4},
    {"er_id": "er-g", "letter": "G", "i": 6},
    {"er_id": "er-h", "i": 7},
    {"er_id": "er-i", "letter": "I", "i": 8, "source": OTHER_SOURCE_ID},
    {"er_id": "er-j", "letter": "J", "i": 9, "others": 2},
]


def _actions(plan) -> dict[str, str]:
    return {(row.er_id if isinstance(row.er_id, str) else row.name): row.action for row in plan.itertuples()}


def test_base_plan() -> None:
    plan = plan_feature_sync(source_frame(SOURCE), existing_frame(EXISTING), name_field="GridID")

    assert _actions(plan) == {
        "Grid-F": "create",
        "er-d": "update",
        "er-a": "unchanged",
        "er-b": "unchanged",
        "er-c": "unchanged",
        "er-e": "unchanged",
        "er-g": "delete",
        "er-j": "remove_from_group",
        "er-h": "skipped_manual",
        "er-i": "skipped_other_source",
    }
    d = plan[plan.er_id == "er-d"].iloc[0]
    assert d.reason == "changed: attributes"
    assert json.loads(d.attributes_json)["PlantingStatus"] == "Planted"
    # Output is ordered create, update, delete, remove, unchanged, …
    assert list(plan.action[:4]) == ["create", "update", "delete", "remove_from_group"]


def test_created_feature_carries_match_key_in_attributes() -> None:
    plan = plan_feature_sync(source_frame(SOURCE), existing_frame(EXISTING), name_field="GridID")

    f = plan[plan.action == "create"].iloc[0]
    attrs = json.loads(f.attributes_json)
    assert f["name"] == "Grid-F"
    assert attrs["esri_globalid"] == gid("F")
    assert attrs["esri_source"] == "arcgis:synthetic/0"
    assert "esri_filtered" not in attrs


def test_empty_source_never_deletes() -> None:
    plan = plan_feature_sync(source_frame([]), existing_frame(EXISTING), name_field="GridID")

    assert not plan.action.isin(["delete", "remove_from_group", "create", "update"]).any()
    assert set(plan.loc[plan.er_id != "er-h", "action"]) == {"kept"}
    assert plan.loc[plan.er_id == "er-h", "action"].item() == "skipped_manual"


def test_filtered_source_never_deletes() -> None:
    plan = plan_feature_sync(source_frame(SOURCE, filtered=True), existing_frame(EXISTING), name_field="GridID")

    assert plan.loc[plan.er_id == "er-g", "action"].item() == "kept"
    assert plan.loc[plan.er_id == "er-j", "action"].item() == "kept"
    assert "filtered" in plan.loc[plan.er_id == "er-g", "reason"].item()


def test_delete_missing_off_keeps_stale() -> None:
    plan = plan_feature_sync(source_frame(SOURCE), existing_frame(EXISTING), name_field="GridID", delete_missing=False)

    assert plan.loc[plan.er_id == "er-g", "action"].item() == "kept"


def test_duplicate_er_features_are_deleted_once_matched() -> None:
    existing = existing_frame([{"er_id": "er-a1", "letter": "A", "i": 0}, {"er_id": "er-a2", "letter": "A", "i": 0}])

    plan = plan_feature_sync(source_frame([{"letter": "A", "i": 0}]), existing, name_field="GridID")

    assert _actions(plan) == {"er-a1": "unchanged", "er-a2": "delete"}


def test_geometry_change_is_an_update_and_polygon_matches_multipolygon() -> None:
    existing = existing_frame([{"er_id": "er-a", "letter": "A", "i": 0}, {"er_id": "er-b", "letter": "B", "i": 1}])
    source = source_frame([{"letter": "A", "i": 0}, {"letter": "B", "i": 1, "size": 0.002}])

    plan = plan_feature_sync(source, existing, name_field="GridID")

    assert _actions(plan) == {"er-a": "unchanged", "er-b": "update"}
    assert plan.loc[plan.er_id == "er-b", "reason"].item() == "changed: geometry"


def test_rename_is_an_update() -> None:
    existing = existing_frame([{"er_id": "er-a", "letter": "A", "i": 0, "name": "Old name"}])

    plan = plan_feature_sync(source_frame([{"letter": "A", "i": 0}]), existing, name_field="GridID")

    assert plan.loc[0, "reason"] == "changed: name"


def test_new_group_creates_everything() -> None:
    plan = plan_feature_sync(source_frame(SOURCE), existing_frame([]), name_field="GridID")

    assert list(plan.action) == ["create"] * 6


def test_unknown_name_field_raises() -> None:
    with pytest.raises(ValueError, match="Name field 'Plot' is not a field"):
        plan_feature_sync(source_frame(SOURCE), existing_frame([]), name_field="Plot")


def test_second_run_after_sync_changes_nothing() -> None:
    """Idempotency: store what the first plan writes (as ER does, JSON), plan again → all unchanged."""
    import geopandas as gpd
    import numpy as np
    from shapely.geometry import MultiPolygon

    source = source_frame(SOURCE)
    # An integer field with a gap arrives from pandas as float64 + NaN.
    source["NTreesPlanted"] = np.array([0, 12, np.nan, 40, 0, np.nan])
    first = plan_feature_sync(source, existing_frame([]), name_field="GridID")
    stored = [json.loads(json.dumps(json.loads(a))) for a in first.attributes_json]  # ER stores JSON
    existing = gpd.GeoDataFrame(
        {
            "er_id": [f"er-{i}" for i in range(len(first))],
            "name": first.name,
            "feature_type": "type-1",
            "esri_source": [a["esri_source"] for a in stored],
            "esri_globalid": [a["esri_globalid"] for a in stored],
            "esri_edit_date": [a["esri_edit_date"] for a in stored],
            "attributes_json": [json.dumps(a, sort_keys=True) for a in stored],
            "other_group_count": 0,
        },
        geometry=[MultiPolygon([g]) for g in first.geometry],
        crs="EPSG:4326",
    )

    second = plan_feature_sync(source, existing, name_field="GridID")

    assert set(second.action) == {"unchanged"}
    assert json.loads(first.attributes_json[0])["NTreesPlanted"] in (0, 0.0)
    assert any(json.loads(a)["NTreesPlanted"] is None for a in first.attributes_json)
