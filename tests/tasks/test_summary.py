"""merge_feature_sync_results and summarize_feature_sync."""

import pandas as pd

from esri_er_sync_tasks.tasks import merge_feature_sync_results, plan_feature_sync, summarize_feature_sync

from ._frames import existing_frame, source_frame


def _plan():
    return plan_feature_sync(
        source_frame([{"letter": "A", "i": 0}, {"letter": "B", "i": 1, "status": "Planted"}, {"letter": "F", "i": 5}]),
        existing_frame([{"er_id": "er-a", "letter": "A", "i": 0}, {"er_id": "er-b", "letter": "B", "i": 1}, {"er_id": "er-h", "i": 7}]),
        name_field="GridID",
    )


def _applied(plan, statuses: dict[str, tuple[str, str | None, str | None]]) -> pd.DataFrame:
    rows = []
    for row in plan.itertuples():
        status, er_id, error = statuses.get(row.action, ("skipped", None, None))
        rows.append({"sync_key": row.sync_key, "esri_globalid": row.esri_globalid, "action": row.action,
                     "status": status, "er_id": er_id or row.er_id, "error": error})
    return pd.DataFrame(rows)


def test_merge_fills_new_ids_and_statuses() -> None:
    plan = _plan()
    applied = _applied(plan, {"create": ("ok", "new-1", None), "update": ("failed", None, "500 Server Error")})

    merged = merge_feature_sync_results(plan, applied)

    by_action = merged.set_index("action")
    assert by_action.loc["create", "er_id"] == "new-1"
    assert by_action.loc["create", "status"] == "ok"
    assert by_action.loc["update", "status"] == "failed"
    assert by_action.loc["update", "error"] == "500 Server Error"
    assert by_action.loc["unchanged", "status"] == "skipped"
    assert by_action.loc["create", "action_label"] == "Created"
    assert merged.crs.to_epsg() == 4326
    assert list(merged.columns) == ["name", "action_label", "action", "status", "reason", "error", "esri_globalid", "er_id", "esri_source", "geometry"]


def test_merge_marks_rows_without_a_result() -> None:
    plan = _plan()

    merged = merge_feature_sync_results(plan, _applied(plan, {}).iloc[:0])

    assert set(merged.status) == {"not_applied"}


def test_summary_counts_and_failures() -> None:
    plan = _plan()
    merged = merge_feature_sync_results(plan, _applied(plan, {"create": ("ok", "new-1", None), "update": ("failed", None, "500 Server Error")}))

    text = summarize_feature_sync(merged, feature_group_name="Planting Grid")

    assert "**Feature group:** Planting Grid" in text
    assert "| Created | 1 |" in text
    assert "| Updated | 1 |" in text
    assert "| Unchanged | 1 |" in text
    assert "| Skipped — made in EarthRanger | 1 |" in text
    assert "| **Failed** | **1** |" in text
    assert "| Total | 4 |" in text
    assert "- Grid-B (update): 500 Server Error" in text
    assert "Dry run" not in text


def test_summary_dry_run_banner() -> None:
    plan = _plan()
    merged = merge_feature_sync_results(plan, _applied(plan, {"create": ("dry_run", None, None), "update": ("dry_run", None, None)}))

    assert "Dry run — nothing was written" in summarize_feature_sync(merged, feature_group_name="G")
