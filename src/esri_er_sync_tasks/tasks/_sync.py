"""Plan an Esri → EarthRanger feature sync, and report on it. No I/O: these run for real
under mock-io, so the delete safeguards are exercised by the workflow's mock cases.

Match key: (``esri_source``, ``esri_globalid``). Safeguards, in the order they apply:

- an ER feature without an Esri GlobalID was made by hand → ``skipped_manual``, never touched;
- an ER feature from a different Esri layer → ``skipped_other_source``, never touched;
- the Esri read returned nothing, or was filtered with a ``where`` clause → no deletes (``kept``);
- a stale feature that also belongs to other ER groups → ``remove_from_group``, not ``delete``.
"""

import json
import math
from typing import Annotated, Any, cast

import pandas as pd
from ecoscope.platform.annotations import AnyDataFrame, AnyGeoDataFrame
from pydantic import Field
from wt_registry import register

from esri_er_sync_tasks.tasks._columns import (
    ACTION,
    ACTION_ORDER,
    ATTRIBUTES_JSON,
    CREATE,
    DRY_RUN,
    DELETE,
    ER_ID,
    ERROR,
    ESRI_EDIT_DATE,
    ESRI_FILTERED,
    ESRI_GLOBALID,
    ESRI_SOURCE,
    FAILED,
    KEPT,
    NAME,
    NOT_APPLIED,
    OTHER_GROUP_COUNT,
    REASON,
    REMOVE_FROM_GROUP,
    SKIPPED_MANUAL,
    SKIPPED_OTHER_SOURCE,
    STATUS,
    SYNC_KEY,
    UNCHANGED,
    UPDATE,
)

PLAN_COLUMNS = [
    ACTION, REASON, NAME, ESRI_SOURCE, ESRI_GLOBALID, ESRI_EDIT_DATE, ER_ID, OTHER_GROUP_COUNT,
    ATTRIBUTES_JSON, SYNC_KEY,
]
_INTERNAL_SOURCE_COLUMNS = {ESRI_SOURCE, ESRI_GLOBALID, ESRI_EDIT_DATE, ESRI_FILTERED}
# ~1 cm at the equator; ER round-trips coordinates through PostGIS.
_GEOMETRY_TOLERANCE_DEG = 1e-7


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return isinstance(value, str) and not value.strip()


def _jsonable(value: Any) -> Any:
    if _is_missing(value):
        return None
    if hasattr(value, "item"):  # numpy scalars
        return value.item()
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    return value


def _source_attributes(row: pd.Series, attribute_columns: list[str]) -> dict[str, Any]:
    attrs = {col: _jsonable(row[col]) for col in attribute_columns}
    attrs[ESRI_SOURCE] = row[ESRI_SOURCE]
    attrs[ESRI_GLOBALID] = row[ESRI_GLOBALID]
    attrs[ESRI_EDIT_DATE] = _jsonable(row[ESRI_EDIT_DATE])
    # Round-trip so the comparison with ER's stored JSON sees the same types.
    return cast(dict[str, Any], json.loads(json.dumps(attrs, default=str)))


def _attributes_json(attrs: dict[str, Any]) -> str:
    return json.dumps(attrs, sort_keys=True, default=str)


def _same_geometry(a: Any, b: Any) -> bool:
    import shapely
    from shapely.geometry import MultiLineString, MultiPoint, MultiPolygon

    if a is None or b is None:
        return a is None and b is None

    def multi(g: Any) -> Any:
        # ER stores every Polygon as a MultiPolygon (write test, 2026-10-22).
        kinds = {"Polygon": MultiPolygon, "LineString": MultiLineString, "Point": MultiPoint}
        return kinds[g.geom_type]([g]) if g.geom_type in kinds else g

    return bool(shapely.equals_exact(shapely.normalize(multi(a)), shapely.normalize(multi(b)), _GEOMETRY_TOLERANCE_DEG))


def _sync_key(action: str, er_id: Any, globalid: Any) -> str:
    return f"{action}:{er_id if not _is_missing(er_id) else globalid}"


def _row(action: str, reason: str, *, name: Any, source: Any, globalid: Any, edit_date: Any, er_id: Any,
         other_groups: Any, attributes_json: Any, geometry: Any) -> dict[str, Any]:
    return {
        ACTION: action,
        REASON: reason,
        NAME: name,
        ESRI_SOURCE: source,
        ESRI_GLOBALID: globalid,
        ESRI_EDIT_DATE: edit_date,
        ER_ID: er_id,
        OTHER_GROUP_COUNT: int(other_groups) if not _is_missing(other_groups) else 0,
        ATTRIBUTES_JSON: attributes_json,
        SYNC_KEY: _sync_key(action, er_id, globalid),
        "geometry": geometry,
    }


def _existing_row(action: str, reason: str, row: pd.Series) -> dict[str, Any]:
    return _row(
        action, reason, name=row[NAME], source=row[ESRI_SOURCE], globalid=row[ESRI_GLOBALID],
        edit_date=row[ESRI_EDIT_DATE], er_id=row[ER_ID], other_groups=row[OTHER_GROUP_COUNT],
        attributes_json=row[ATTRIBUTES_JSON], geometry=row.geometry,
    )


@register()
def plan_feature_sync(
    source: Annotated[AnyGeoDataFrame, Field(description="Features read from ArcGIS.", exclude=True)],
    existing: Annotated[AnyGeoDataFrame, Field(description="Features already in the ER group.", exclude=True)],
    name_field: Annotated[
        str,
        Field(title="Name field", description="The Esri field to use as each EarthRanger feature's name."),
    ],
    delete_missing: Annotated[
        bool,
        Field(description="Delete this layer's ER features whose Esri feature no longer exists."),
    ] = True,
) -> AnyGeoDataFrame:
    """Decide, per feature, what the sync does. Pure; writes nothing.

    Returns one row per Esri feature and per ER feature in the group, with ``action`` one of
    create, update, unchanged, delete, remove_from_group, kept, skipped_manual,
    skipped_other_source; a human-readable ``reason``; the ER ``name`` and full
    ``attributes_json`` to write; ``er_id`` where the feature exists in ER; and the geometry
    (Esri's for matched and new features, ER's for the rest).
    """
    import geopandas as gpd

    source = source.copy()
    existing = existing.copy()
    if len(source) and name_field not in source.columns:
        available = sorted(c for c in source.columns if c not in _INTERNAL_SOURCE_COLUMNS | {"geometry"})
        raise ValueError(f"Name field {name_field!r} is not a field of the Esri layer. Fields: {available}")

    attribute_columns = [c for c in source.columns if c not in _INTERNAL_SOURCE_COLUMNS and c != "geometry"]
    current_source = source[ESRI_SOURCE].iloc[0] if len(source) else None
    filtered = bool(len(source) and source[ESRI_FILTERED].fillna(False).astype(bool).any())

    rows: list[dict[str, Any]] = []
    has_globalid = ~existing[ESRI_GLOBALID].map(_is_missing) if len(existing) else pd.Series(dtype=bool)
    for _, row in existing[~has_globalid].iterrows():
        rows.append(_existing_row(SKIPPED_MANUAL, "no Esri GlobalID — made in EarthRanger", row))
    tracked = existing[has_globalid] if len(existing) else existing

    if current_source is not None:
        other = tracked[ESRI_SOURCE] != current_source
        for _, row in tracked[other].iterrows():
            rows.append(_existing_row(SKIPPED_OTHER_SOURCE, f"synced from {row[ESRI_SOURCE]}", row))
        own = tracked[~other]
    else:
        own = tracked

    # One ER feature per GlobalID; extras (e.g. from an interrupted run) are this sync's duplicates.
    own = own.sort_values(ER_ID)
    duplicate = own[ESRI_GLOBALID].duplicated(keep="first")
    by_globalid = {r[ESRI_GLOBALID]: r for _, r in own[~duplicate].iterrows()}

    def stale(row: pd.Series, why: str) -> None:
        if not delete_missing:
            rows.append(_existing_row(KEPT, f"{why}; deletes are switched off", row))
        elif not len(source):
            rows.append(_existing_row(KEPT, f"{why}; ArcGIS returned no features, so nothing is deleted", row))
        elif filtered:
            rows.append(_existing_row(KEPT, f"{why}; the ArcGIS read was filtered, so nothing is deleted", row))
        elif row[OTHER_GROUP_COUNT] and int(row[OTHER_GROUP_COUNT]) > 0:
            rows.append(_existing_row(REMOVE_FROM_GROUP, f"{why}; also in {int(row[OTHER_GROUP_COUNT])} other group(s)", row))
        else:
            rows.append(_existing_row(DELETE, why, row))

    for _, row in own[duplicate].iterrows():
        stale(row, "duplicate of another ER feature with the same GlobalID")

    seen: set[str] = set()
    for _, row in source.iterrows():
        globalid = row[ESRI_GLOBALID]
        seen.add(globalid)
        name = row[name_field] if not _is_missing(row[name_field]) else globalid
        name = str(_jsonable(name))
        attrs = _source_attributes(row, attribute_columns)
        common = dict(name=name, source=row[ESRI_SOURCE], globalid=globalid, edit_date=row[ESRI_EDIT_DATE],
                      attributes_json=_attributes_json(attrs), geometry=row.geometry)
        match = by_globalid.get(globalid)
        if match is None:
            rows.append(_row(CREATE, "new in ArcGIS", er_id=None, other_groups=0, **common))
            continue
        changed = []
        if match[NAME] != name:
            changed.append("name")
        if json.loads(match[ATTRIBUTES_JSON] or "{}") != attrs:
            changed.append("attributes")
        if not _same_geometry(row.geometry, match.geometry):
            changed.append("geometry")
        action, reason = (UPDATE, "changed: " + ", ".join(changed)) if changed else (UNCHANGED, "no change")
        rows.append(_row(action, reason, er_id=match[ER_ID], other_groups=match[OTHER_GROUP_COUNT], **common))

    for globalid, row in by_globalid.items():
        if globalid not in seen:
            stale(row, "no longer in ArcGIS")

    plan = gpd.GeoDataFrame(rows, columns=PLAN_COLUMNS + ["geometry"], geometry="geometry", crs="EPSG:4326")
    order = {a: i for i, a in enumerate(ACTION_ORDER)}
    plan = plan.sort_values([ACTION, NAME], key=lambda s: s.map(order) if s.name == ACTION else s.astype(str))
    return cast(AnyGeoDataFrame, plan.reset_index(drop=True))


_ACTION_LABELS = {
    CREATE: "Created",
    UPDATE: "Updated",
    UNCHANGED: "Unchanged",
    DELETE: "Deleted",
    REMOVE_FROM_GROUP: "Removed from group",
    KEPT: "Kept (not deleted)",
    SKIPPED_MANUAL: "Skipped — made in EarthRanger",
    SKIPPED_OTHER_SOURCE: "Skipped — from another layer",
}


ACTION_LABEL = "action_label"
RESULT_COLUMNS = [NAME, ACTION_LABEL, ACTION, STATUS, REASON, ERROR, ESRI_GLOBALID, ER_ID, ESRI_SOURCE]


@register()
def merge_feature_sync_results(
    plan: Annotated[AnyGeoDataFrame, Field(description="Output of plan_feature_sync.", exclude=True)],
    applied: Annotated[AnyDataFrame, Field(description="Output of apply_feature_sync.", exclude=True)],
) -> AnyGeoDataFrame:
    """Join the plan with what apply_feature_sync did, one row per planned feature.

    Adds ``action_label`` (e.g. "Created", "Skipped — from another layer") for legends and
    tables. Rows the apply step has no record of get ``status = not_applied``. ``er_id`` is
    the new feature's id for created rows.
    """
    import geopandas as gpd

    outcome = applied.drop_duplicates(SYNC_KEY).set_index(SYNC_KEY)
    merged = plan.copy()
    merged[ACTION_LABEL] = merged[ACTION].map(_ACTION_LABELS)
    merged[STATUS] = merged[SYNC_KEY].map(outcome[STATUS]).fillna(NOT_APPLIED)
    merged[ERROR] = merged[SYNC_KEY].map(outcome[ERROR]).where(lambda s: s.notna(), None)
    new_ids = merged[SYNC_KEY].map(outcome[ER_ID])
    merged[ER_ID] = merged[ER_ID].where(merged[ER_ID].notna(), new_ids)
    return cast(
        AnyGeoDataFrame,
        gpd.GeoDataFrame(merged[RESULT_COLUMNS + ["geometry"]], geometry="geometry", crs=plan.crs or "EPSG:4326"),
    )


@register()
def summarize_feature_sync(
    results: Annotated[AnyGeoDataFrame, Field(description="Output of merge_feature_sync_results.", exclude=True)],
    feature_group_name: Annotated[str, Field(description="The ER feature group synced into.", exclude=True)],
) -> str:
    """Markdown summary for the text widget: counts per action, failures, and a banner when
    apply_feature_sync ran as a dry run (any ``status == dry_run``)."""
    dry_run = bool((results[STATUS] == DRY_RUN).any())
    lines = [f"**Feature group:** {feature_group_name}", ""]
    if dry_run:
        lines += ["**Dry run — nothing was written to EarthRanger.** The counts show what a real run would do.", ""]
    counts = results[ACTION].value_counts()
    failed = results[results[STATUS] == FAILED]
    lines += ["| | Features |", "|---|---:|"]
    for action in ACTION_ORDER:
        lines.append(f"| {_ACTION_LABELS[action]} | {int(counts.get(action, 0))} |")
    lines.append(f"| **Failed** | **{len(failed)}** |")
    lines.append(f"| Total | {len(results)} |")
    if len(failed):
        lines += ["", "**Failures** (first 10):", ""]
        for _, row in failed.head(10).iterrows():
            lines.append(f"- {row[NAME]} ({row[ACTION]}): {row[ERROR]}")
    not_applied = int(((results[STATUS] == NOT_APPLIED) & results[ACTION].isin([CREATE, UPDATE, DELETE, REMOVE_FROM_GROUP])).sum())
    if not_applied:
        lines += ["", f"{not_applied} planned change(s) have no result recorded."]
    return "\n".join(lines)
