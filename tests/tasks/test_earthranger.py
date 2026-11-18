"""get_er_feature_group_features and apply_feature_sync against a fake erclient."""

import json
from typing import Any

import pytest

from esri_er_sync_tasks.tasks import apply_feature_sync, get_er_feature_group_features, plan_feature_sync

from ._frames import existing_frame, gid, source_frame, square


def _member(er_id: str, name: str, attrs: dict[str, Any], i: int) -> dict[str, Any]:
    from shapely.geometry import MultiPolygon, mapping

    return {
        "type": "Feature",
        "id": er_id,
        "properties": {"name": name, "feature_type": "type-1", "attributes": attrs, "pk": er_id},
        "geometry": json.loads(json.dumps(mapping(MultiPolygon([square(i)])))),
    }


class FakeER:
    """Just enough of erclient's _get/_post/_patch/_delete, recording every write."""

    server = "https://fake.example.org"
    token = "t"

    def __init__(self, groups: dict[str, dict[str, Any]], feature_classes: list[dict[str, Any]] | None = None,
                 fail_on: set[str] | None = None, fail_group_patch: bool = False):
        self.groups = groups  # id -> {"name", "members": [GeoJSON features]}
        self.feature_classes = feature_classes or [{"id": "type-1", "name": "Synthetic Grid"}]
        self.fail_on = fail_on or set()
        self.fail_group_patch = fail_group_patch
        self.writes: list[tuple[str, str, Any]] = []
        self.reads: list[str] = []
        self._next = 0

    def _get(self, path: str, **kwargs: Any) -> Any:
        self.reads.append(path)
        if path == "spatialfeaturegroup":
            return [{"id": gid_, "name": g["name"], "feature_count": len(g["members"])} for gid_, g in self.groups.items()]
        if path == "featureclass":
            return self.feature_classes
        group_id = path.split("/")[1]
        members = self.groups[group_id]["members"]
        return {"id": group_id, "features": [{"type": "FeatureCollection", "features": members}] if members else []}

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        self.writes.append(("POST", path, payload))
        if payload.get("name") in self.fail_on:
            raise RuntimeError("400 Bad Request")
        self._next += 1
        new_id = f"new-{self._next}"
        if path == "spatialfeaturegroup/":
            self.groups[new_id] = {"name": payload["name"], "members": []}
        return {"id": new_id}

    def _patch(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        self.writes.append(("PATCH", path, payload))
        if path.startswith("spatialfeaturegroup/"):
            if self.fail_group_patch:
                raise RuntimeError("500 Server Error")
            return {"features": payload["features"]}
        return {}

    def _delete(self, path: str) -> bool:
        self.writes.append(("DELETE", path, None))
        return True


def _synced(letter: str, i: int, er_id: str) -> dict[str, Any]:
    attrs = {"GridID": f"Grid-{letter}", "PlantingStatus": "Planned", "NTreesNeeded": 100,
             "esri_source": "arcgis:synthetic/0", "esri_globalid": gid(letter), "esri_edit_date": "2026-01-01T00:00:00Z"}
    return _member(er_id, f"Grid-{letter}", attrs, i)


def test_get_reads_group_and_counts_other_memberships() -> None:
    er = FakeER(
        {
            "g1": {"name": "Planting Grid", "members": [_synced("A", 0, "er-a"), _synced("G", 6, "er-g"), _member("er-h", "Hand", {}, 7)]},
            "g2": {"name": "Other", "members": [_synced("G", 6, "er-g")]},
        }
    )

    existing = get_er_feature_group_features(client=er, feature_group_name="Planting Grid")

    assert list(existing.er_id) == ["er-a", "er-g", "er-h"]
    assert list(existing.other_group_count) == [0, 1, 0]
    assert existing.loc[0, "esri_globalid"] == gid("A")
    assert existing.loc[2, "esri_globalid"] is None
    assert existing.geometry.iloc[0].geom_type == "MultiPolygon"
    assert er.writes == []


def test_get_missing_group_is_empty() -> None:
    existing = get_er_feature_group_features(client=FakeER({}), feature_group_name="Nope")

    assert len(existing) == 0
    assert "esri_globalid" in existing.columns


def test_get_ambiguous_group_name_raises() -> None:
    er = FakeER({"g1": {"name": "Dup", "members": []}, "g2": {"name": "Dup", "members": []}})

    with pytest.raises(ValueError, match="2 EarthRanger feature groups are named 'Dup'"):
        get_er_feature_group_features(client=er, feature_group_name="Dup")


def _plan():
    source = source_frame([{"letter": "A", "i": 0, "status": "Planted"}, {"letter": "F", "i": 5}])
    existing = existing_frame(
        [
            {"er_id": "er-a", "letter": "A", "i": 0},
            {"er_id": "er-g", "letter": "G", "i": 6},
            {"er_id": "er-h", "i": 7},
            {"er_id": "er-j", "letter": "J", "i": 9, "others": 1},
        ]
    )
    return plan_feature_sync(source, existing, name_field="GridID")


def _group_er() -> FakeER:
    return FakeER({"g1": {"name": "Planting Grid", "members": [
        _synced("A", 0, "er-a"), _synced("G", 6, "er-g"), _member("er-h", "Hand", {}, 7), _synced("J", 9, "er-j")]}})


def test_dry_run_sends_nothing() -> None:
    er = _group_er()

    out = apply_feature_sync(client=er, plan=_plan(), feature_group_name="Planting Grid", feature_type_name="Synthetic Grid", dry_run=True)

    assert er.writes == [] and er.reads == []
    assert dict(zip(out.action, out.status)) == {
        "create": "dry_run", "update": "dry_run", "delete": "dry_run", "remove_from_group": "dry_run", "skipped_manual": "skipped",
    }


def test_apply_writes_verified_payloads_and_membership() -> None:
    er = _group_er()

    out = apply_feature_sync(client=er, plan=_plan(), feature_group_name="Planting Grid", feature_type_name="Synthetic Grid", max_workers=1)

    assert set(out.status) == {"ok", "skipped"}
    post = next(w for w in er.writes if w[0] == "POST")
    assert post[1] == "spatialfeature/"
    assert set(post[2]) == {"name", "feature_type", "feature_geometry", "description", "attributes"}
    assert post[2]["feature_type"] == "type-1"
    assert post[2]["feature_geometry"]["type"] == "Polygon"
    assert post[2]["attributes"]["esri_globalid"] == gid("F")
    patch_a = next(w for w in er.writes if w[1] == "spatialfeature/er-a/")
    assert patch_a[2]["attributes"]["PlantingStatus"] == "Planted"
    assert ("DELETE", "spatialfeature/er-g/", None) in er.writes
    assert not any("er-j" in w[1] for w in er.writes)  # removed from the group, not deleted
    group_patch = [w for w in er.writes if w[1] == "spatialfeaturegroup/g1/"]
    assert group_patch == [("PATCH", "spatialfeaturegroup/g1/", {"features": ["er-a", "er-h", "new-1"]})]
    assert out.loc[out.action == "create", "er_id"].item() == "new-1"


def test_apply_creates_missing_type_and_group() -> None:
    er = FakeER({}, feature_classes=[])
    plan = plan_feature_sync(source_frame([{"letter": "A", "i": 0}]), existing_frame([]), name_field="GridID")

    apply_feature_sync(client=er, plan=plan, feature_group_name="New Group", feature_type_name="Reforestation Grid")

    posts = [(w[1], w[2].get("name")) for w in er.writes if w[0] == "POST"]
    assert posts == [("featureclass/", "Reforestation Grid"), ("spatialfeaturegroup/", "New Group"), ("spatialfeature/", "Grid-A")]
    assert er.writes[-1] == ("PATCH", "spatialfeaturegroup/new-2/", {"features": ["new-3"]})


def test_one_failed_create_does_not_stop_the_rest() -> None:
    er = FakeER({}, fail_on={"Grid-B"})
    plan = plan_feature_sync(source_frame([{"letter": "A", "i": 0}, {"letter": "B", "i": 1}]), existing_frame([]), name_field="GridID")

    out = apply_feature_sync(client=er, plan=plan, feature_group_name="G", feature_type_name="Synthetic Grid", max_workers=1)

    status = dict(zip(out.esri_globalid, out.status))
    assert status == {gid("A"): "ok", gid("B"): "failed"}
    assert "400 Bad Request" in out.loc[out.status == "failed", "error"].item()
    assert er.writes[-1][2] == {"features": ["new-2"]}  # only the created feature joins the group


def test_failed_membership_write_marks_creates_failed() -> None:
    er = _group_er()
    er.fail_group_patch = True

    out = apply_feature_sync(client=er, plan=_plan(), feature_group_name="Planting Grid", feature_type_name="Synthetic Grid", max_workers=1)

    status = dict(zip(out.action, out.status))
    assert status["create"] == "failed" and status["remove_from_group"] == "failed"
    assert status["update"] == "ok" and status["delete"] == "ok"
    assert "group membership not updated" in out.loc[out.action == "create", "error"].item()


def test_nothing_to_write_sends_nothing() -> None:
    er = _group_er()
    plan = plan_feature_sync(source_frame([]), existing_frame([{"er_id": "er-a", "letter": "A", "i": 0}]), name_field="GridID")

    apply_feature_sync(client=er, plan=plan, feature_group_name="Planting Grid", feature_type_name="Synthetic Grid")

    assert er.writes == [] and er.reads == []
