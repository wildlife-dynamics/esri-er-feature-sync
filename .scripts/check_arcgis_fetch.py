"""Live check of the ArcGIS side: fetch a real layer read-only through fetch_arcgis_features.

Reports the layer id, feature count, fields, geometry types and GlobalIDs. With --er, also
plans a sync into that EarthRanger connection's group and runs apply as a dry run, so
nothing is written anywhere.

Credentials come from ARCGIS_USERNAME / ARCGIS_PASSWORD (and optional ARCGIS_PORTAL_URL or ARCGIS_PORTAL)
in the environment, never from arguments.

Run with:
  ecoscope-workflows-esri-er-feature-sync-workflow/.pixi/envs/default/bin/python .scripts/check_arcgis_fetch.py <layer_url>
  ... check_arcgis_fetch.py <layer_url> --er mep --group "My Group" [--name-field GridID]

Use the compiled env's python directly: `pixi run` against the compiled manifest re-syncs it and drops the editable installs.
"""

import argparse
import os
import sys
import time

from pydantic import SecretStr  # noqa: E402

from ecoscope.platform.tasks.io import fetch_arcgis_features, get_er_feature_group_features  # noqa: E402
from ecoscope.platform.tasks.io._arcgis import ALL_FEATURES, DEFAULT_PORTAL_URL  # noqa: E402
from ecoscope_workflows_ext_custom.tasks.io import apply_feature_sync, count_other_group_memberships  # noqa: E402
from ecoscope_workflows_ext_custom.tasks.transformation import plan_feature_sync  # noqa: E402

parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
parser.add_argument("layer_url", help="…/FeatureServer/<n>")
parser.add_argument("--where", default=ALL_FEATURES, help="SQL filter (anything but 1=1 switches deletes off)")
parser.add_argument("--er", help="named EarthRanger connection for a dry-run plan (dev site)")
parser.add_argument("--group", help="ER feature group to plan against (with --er)")
parser.add_argument("--name-field", default="", help="ArcGIS field used as the ER feature name (with --er); blank = the layer's display field")
parser.add_argument("--round-trip", action="store_true",
                    help="with --er: really write into a throwaway group, re-sync expecting no changes, then delete it")
args = parser.parse_args()
if args.round_trip and args.group:
    parser.error("--round-trip always uses its own throwaway group; drop --group")
if args.round_trip and args.er:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    args.group, type_name = f"zz esri-er-sync round trip {stamp}", f"zz esri-er-sync round trip type {stamp}"
if args.er and not args.group:
    parser.error("--er needs --group")

source = fetch_arcgis_features(
    layer_url=args.layer_url,
    username=os.environ["ARCGIS_USERNAME"],
    password=SecretStr(os.environ["ARCGIS_PASSWORD"]),
    portal_url=os.environ.get("ARCGIS_PORTAL_URL") or os.environ.get("ARCGIS_PORTAL") or DEFAULT_PORTAL_URL,
    where=args.where,
)

internal = ["esri_source", "esri_globalid", "esri_edit_date", "esri_filtered", "esri_display_field"]
fields = [c for c in source.columns if c not in internal + ["geometry"]]
print(f"layer:        {source['esri_source'].iloc[0] if len(source) else '(no features)'}")
print(f"features:     {len(source)}  (filtered: {args.where != ALL_FEATURES})")
print(f"fields ({len(fields)}): {fields}")
if len(source):
    print(f"geometry:     {source.geom_type.value_counts(dropna=False).to_dict()}  null: {int(source.geometry.isna().sum())}")
    print(f"invalid geom: {int((~source.geometry.dropna().is_valid).sum())}")
    print(f"globalids:    {source['esri_globalid'].nunique()} unique, e.g. {source['esri_globalid'].iloc[0]}")
    print(f"edit dates:   {source['esri_edit_date'].notna().sum()} set, latest {source['esri_edit_date'].max()}")
    print("\nfirst rows:")
    print(source[fields[:6] + ["esri_globalid"]].head(5).to_string())

if args.er:
    from ecoscope.platform.connections import EarthRangerConnection

    client = EarthRangerConnection.from_named_connection(args.er).get_client()
    existing = get_er_feature_group_features(client=client, feature_group_name=args.group)
    plan = plan_feature_sync(source=source, existing=existing, name_field=args.name_field)
    plan = count_other_group_memberships(client=client, plan=plan, feature_group_name=args.group)
    applied = apply_feature_sync(client=client, plan=plan, feature_group_name=args.group,
                                 feature_type_name="", dry_run=True)
    assert set(applied["status"]) <= {"dry_run", "skipped"}, "dry run must not write"
    print(f"\ndry run into {client.server} / {args.group!r} (nothing written):")
    print(plan["action"].value_counts().to_string())
    print("\n" + plan[["action", "reason", "name"]].head(20).to_string())

if args.er and args.round_trip:
    assert not any(g["name"] == args.group for g in client.get_feature_groups() or []), f"{args.group!r} already exists"
    assert not any(t["name"] == type_name for t in client.get_feature_types() or []), f"{type_name!r} already exists"
    try:
        applied = apply_feature_sync(client=client, plan=plan, feature_group_name=args.group, feature_type_name=type_name, dry_run=False)
        print(f"\nwrite: {applied['status'].value_counts().to_dict()}")
        assert set(applied["status"]) == {"ok"}, applied[["action", "error"]].to_string()
        again = plan_feature_sync(source=source,
                                  existing=get_er_feature_group_features(client=client, feature_group_name=args.group),
                                  name_field=args.name_field)
        again = count_other_group_memberships(client=client, plan=again, feature_group_name=args.group)
        print(f"re-sync plan: {again['action'].value_counts().to_dict()}")
        changed = again[again["action"] != "unchanged"]
        assert changed.empty, "not a clean round trip:\n" + changed[["action", "reason", "name"]].to_string()
        print("OK: everything written came back unchanged")
    finally:
        group = next((g for g in client.get_feature_groups() or [] if g["name"] == args.group), None)
        if group:
            for er_id in get_er_feature_group_features(client=client, feature_group_name=args.group)["er_id"]:
                client.delete_spatial_feature(er_id)
            client._delete(f"featuregroup/{group['id']}/")  # no public group/type delete on EarthRangerIO
        ftype = next((t for t in client.get_feature_types() or [] if t["name"] == type_name), None)
        if ftype:
            client._delete(f"featuretype/{ftype['id']}/")
        print("cleaned up", args.group)
