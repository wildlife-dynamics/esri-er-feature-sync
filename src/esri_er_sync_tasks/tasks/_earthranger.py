"""Read and write EarthRanger spatial features and feature groups.

erclient has no feature methods, so these use its generic ``_get`` / ``_post`` / ``_patch`` /
``_delete`` (paths relative to ``/api/v1.0/``) with the connection's own auth. They use the
current endpoints; the old ``spatialfeature*`` / ``featureclass`` ones sunset on 2027-05-23.
Payload shapes (verified against a live site):

- create: ``POST /api/v2.0/features/`` with a flat body ``{name, feature_type, feature_geometry,
  description, attributes}``; a Polygon comes back as a MultiPolygon;
- update: ``PATCH /api/v2.0/feature/<id>/``; ``attributes`` is replaced wholesale;
- ``external_id`` / ``external_source`` are not writable, hence the ``esri_*`` attributes;
- membership: ``PATCH featuregroup/<id>/ {"features": [ids]}`` replaces the list.
"""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Annotated, Any, Callable, cast

import pandas as pd
from ecoscope.platform.annotations import AdvancedField, AnyDataFrame, AnyGeoDataFrame
from ecoscope.platform.connections import EarthRangerClient
from pydantic import Field
from wt_registry import register

from esri_er_sync_tasks.tasks._columns import (
    ACTION,
    ATTRIBUTES_JSON,
    CREATE,
    DELETE,
    DRY_RUN,
    ER_ID,
    ERROR,
    ESRI_EDIT_DATE,
    ESRI_GLOBALID,
    ESRI_SOURCE,
    FAILED,
    FEATURE_TYPE,
    NAME,
    OK,
    OTHER_GROUP_COUNT,
    REMOVE_FROM_GROUP,
    SKIPPED,
    STATUS,
    SYNC_KEY,
    UPDATE,
    WRITE_ACTIONS,
)

EXISTING_COLUMNS = [ER_ID, NAME, FEATURE_TYPE, ESRI_SOURCE, ESRI_GLOBALID, ESRI_EDIT_DATE, ATTRIBUTES_JSON, OTHER_GROUP_COUNT]
APPLY_COLUMNS = [SYNC_KEY, ESRI_GLOBALID, ACTION, STATUS, ER_ID, ERROR]
GROUP_DESCRIPTION = "Synced from ArcGIS by the esri_er_feature_sync workflow."
GROUPS = "featuregroups"
GROUP = "featuregroup/{}/"
FEATURE_TYPES = "featuretypes"
# erclient prefixes every write with service_root (…/api/v1.0); requests resolves the "..".
# ecoscope's _use_v2_api() swaps service_root on the shared client, unsafe under the thread pool.
FEATURES = "../v2.0/features/"
FEATURE = "../v2.0/feature/{}/"
_RETRYABLE = ("ERClientServiceUnavailable", "ConnectionError", "Timeout", "ReadTimeout", "ConnectTimeout")


def _api(client: Any) -> Any:
    """The connection's erclient-based client, typed loosely: its ``_get``/``_post`` are not in the protocol."""
    return client


def _find_by_name(items: list[dict[str, Any]], name: str, kind: str) -> dict[str, Any] | None:
    matches = [item for item in items if (item.get("name") or "").strip() == name.strip()]
    if len(matches) > 1:
        raise ValueError(f"{len(matches)} EarthRanger {kind}s are named {name!r}; rename one so the sync can tell them apart.")
    return matches[0] if matches else None


def _group_members(detail: dict[str, Any]) -> list[dict[str, Any]]:
    """The GeoJSON features of a ``featuregroup/<id>/`` response."""
    members: list[dict[str, Any]] = []
    for collection in detail.get("features") or []:
        if isinstance(collection, dict):
            members.extend(collection.get("features") or [])
    return members


def _member_ids(detail: dict[str, Any]) -> list[str]:
    """Member ids from a group response: a list of ids (PATCH) or of FeatureCollections (GET)."""
    members = detail.get("features") or []
    if all(isinstance(m, str) for m in members):
        return list(members)
    return [str(f["id"]) for f in _group_members(detail)]


def _empty_existing() -> AnyGeoDataFrame:
    import geopandas as gpd

    return cast(AnyGeoDataFrame, gpd.GeoDataFrame(columns=EXISTING_COLUMNS, geometry=[], crs="EPSG:4326"))


@register(tags=["io"])
def get_er_feature_group_features(
    client: EarthRangerClient,
    feature_group_name: Annotated[
        str,
        Field(title="Feature group", description="The EarthRanger feature group to sync into. Created if it doesn't exist."),
    ],
) -> AnyGeoDataFrame:
    """Read the features currently in an ER feature group (empty if the group doesn't exist).

    Returns ``er_id``, ``name``, ``feature_type``, ``esri_source`` / ``esri_globalid`` /
    ``esri_edit_date`` (from the feature's attributes; null for features made in ER),
    ``attributes_json``, ``other_group_count`` (how many *other* groups the feature is in)
    and the geometry in EPSG:4326.
    """
    import geopandas as gpd
    from shapely.geometry import shape

    api = _api(client)
    groups = api._get(GROUPS) or []
    group = _find_by_name(groups, feature_group_name, "feature group")
    if group is None:
        return _empty_existing()

    members = _group_members(api._get(GROUP.format(group['id'])))
    rows, geometries = [], []
    for member in members:
        props = member.get("properties") or {}
        attrs = props.get("attributes") or {}
        rows.append(
            {
                ER_ID: str(member.get("id") or props.get("pk")),
                NAME: props.get("name"),
                FEATURE_TYPE: props.get("feature_type"),
                ESRI_SOURCE: attrs.get(ESRI_SOURCE),
                ESRI_GLOBALID: attrs.get(ESRI_GLOBALID),
                ESRI_EDIT_DATE: attrs.get(ESRI_EDIT_DATE),
                ATTRIBUTES_JSON: json.dumps(attrs, sort_keys=True, default=str),
                OTHER_GROUP_COUNT: 0,
            }
        )
        geometries.append(shape(member["geometry"]) if member.get("geometry") else None)
    if not rows:
        return _empty_existing()
    existing = gpd.GeoDataFrame(rows, columns=EXISTING_COLUMNS, geometry=geometries, crs="EPSG:4326")

    # Only synced features can be deleted, so only they need their other memberships counted.
    synced_ids = set(existing.loc[existing[ESRI_GLOBALID].notna(), ER_ID])
    if synced_ids:
        counts: dict[str, int] = {}
        for other in groups:
            if other["id"] == group["id"] or not other.get("feature_count", 1):
                continue
            for member_id in _member_ids(api._get(GROUP.format(other['id']))):
                if member_id in synced_ids:
                    counts[member_id] = counts.get(member_id, 0) + 1
        existing[OTHER_GROUP_COUNT] = existing[ER_ID].map(counts).fillna(0).astype(int)
    return cast(AnyGeoDataFrame, existing)


def _with_retries(call: Callable[[], Any], attempts: int = 3) -> Any:
    """Retry idempotent calls (PATCH, DELETE, GET) on gateway and connection errors only."""
    for attempt in range(1, attempts + 1):
        try:
            return call()
        except Exception as exc:  # erclient raises its own hierarchy; match by name
            if attempt == attempts or type(exc).__name__ not in _RETRYABLE:
                raise
            time.sleep(2 * attempt)


def _geometry_json(geometry: Any) -> dict[str, Any]:
    from shapely.geometry import mapping

    return cast(dict[str, Any], json.loads(json.dumps(mapping(geometry))))


def _find_or_create(api: Any, list_path: str, name: str, kind: str, payload: dict[str, Any]) -> str:
    found = _find_by_name(_with_retries(lambda: api._get(list_path)) or [], name, kind)
    if found is not None:
        return str(found["id"])
    created = api._post(f"{list_path}/", payload)
    return str(created["id"])


@register(tags=["io"])
def apply_feature_sync(
    client: EarthRangerClient,
    plan: Annotated[AnyGeoDataFrame, Field(description="Output of plan_feature_sync.", exclude=True)],
    feature_group_name: Annotated[str, Field(description="The ER feature group to sync into.", exclude=True)],
    feature_type_name: Annotated[
        str,
        Field(title="Feature type", description="The EarthRanger feature type for new features. Created if it doesn't exist."),
    ],
    dry_run: Annotated[
        bool,
        Field(title="Dry run", description="Report what would change without writing anything to EarthRanger."),
    ] = False,
    max_workers: Annotated[
        int,
        AdvancedField(default=4, title="Parallel requests", description="How many EarthRanger requests to run at once.", ge=1, le=16),
    ] = 4,
) -> AnyDataFrame:
    """Write the plan to EarthRanger: create, update and delete features, then set the group's members.

    Returns one row per planned feature: ``sync_key``, ``esri_globalid``, ``action``,
    ``status`` (ok, failed, dry_run, skipped), ``er_id`` (the new id for created features) and
    ``error``. One failed feature doesn't stop the others. A dry run makes no requests at all.
    The group's member list is written once, at the end: current members − deleted − removed
    + created; features made by hand or from other layers stay in it.
    """
    api = _api(client)
    out = pd.DataFrame(
        {
            SYNC_KEY: plan[SYNC_KEY].to_numpy(),
            ESRI_GLOBALID: plan[ESRI_GLOBALID].to_numpy(),
            ACTION: plan[ACTION].to_numpy(),
            STATUS: SKIPPED,
            ER_ID: plan[ER_ID].to_numpy(),
            ERROR: None,
        },
        columns=APPLY_COLUMNS,
    ).astype({ER_ID: object, ERROR: object})
    writes = out[ACTION].isin(WRITE_ACTIONS)
    if dry_run:
        out.loc[writes, STATUS] = DRY_RUN
        return cast(AnyDataFrame, out)
    if not writes.any():
        return cast(AnyDataFrame, out)

    feature_type_id = None
    if (out[ACTION] == CREATE).any():
        feature_type_id = _find_or_create(api, FEATURE_TYPES, feature_type_name, "feature type", {"name": feature_type_name})
    group_id = _find_or_create(
        api, GROUPS, feature_group_name, "feature group",
        {"name": feature_group_name, "description": GROUP_DESCRIPTION},
    )

    def write(i: int) -> tuple[int, str, Any, Any]:
        row = plan.iloc[i]
        action = row[ACTION]
        try:
            if action == CREATE:
                created = api._post(
                    FEATURES,
                    {
                        "name": row[NAME],
                        "feature_type": feature_type_id,
                        "feature_geometry": _geometry_json(row.geometry),
                        "description": "",
                        "attributes": json.loads(row[ATTRIBUTES_JSON]),
                    },
                )
                return i, OK, str(created["id"]), None
            if action == UPDATE:
                payload = {
                    "name": row[NAME],
                    "feature_geometry": _geometry_json(row.geometry),
                    "attributes": json.loads(row[ATTRIBUTES_JSON]),
                }
                _with_retries(lambda: api._patch(FEATURE.format(row[ER_ID]), payload))
                return i, OK, row[ER_ID], None
            if action == DELETE:
                _with_retries(lambda: api._delete(FEATURE.format(row[ER_ID])))
            return i, OK, row[ER_ID], None
        except Exception as exc:
            return i, FAILED, row[ER_ID], f"{type(exc).__name__}: {exc}"[:500]

    feature_writes = [i for i in range(len(plan)) if out.at[i, ACTION] in (CREATE, UPDATE, DELETE)]
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        for i, status, er_id, error in pool.map(write, feature_writes):
            out.at[i, STATUS], out.at[i, ER_ID], out.at[i, ERROR] = status, er_id, error

    ok = out[STATUS] == OK
    created = out.loc[ok & (out[ACTION] == CREATE), ER_ID].tolist()
    deleted = set(out.loc[ok & (out[ACTION] == DELETE), ER_ID])
    removing = out[ACTION] == REMOVE_FROM_GROUP
    removed = set(out.loc[removing, ER_ID])
    try:
        current = _member_ids(_with_retries(lambda: api._get(GROUP.format(group_id))))
        members = [m for m in current if m not in deleted and m not in removed]
        members += [m for m in created if m not in members]
        if members != current:
            _with_retries(lambda: api._patch(GROUP.format(group_id), {"features": members}))
        out.loc[removing, STATUS] = OK
    except Exception as exc:
        error = f"group membership not updated — {type(exc).__name__}: {exc}"[:500]
        affected = removing | (ok & (out[ACTION] == CREATE))
        out.loc[affected, STATUS] = FAILED
        out.loc[affected, ERROR] = error
    return cast(AnyDataFrame, out)
