"""Live check of the EarthRanger endpoints the sync uses, through the real tasks.

Creates a throwaway feature type and group, syncs synthetic features through three runs
(create → update/create/delete → unchanged), then deletes everything it made.

Run with (the argument is a named EarthRanger connection; point it at a dev site only):
  pixi run -e default --manifest-path ecoscope-workflows-esri-er-feature-sync-workflow/pixi.toml python .scripts/check_er_endpoints.py mep
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ecoscope.platform.connections import EarthRangerConnection  # noqa: E402

from esri_er_sync_tasks.tasks import apply_feature_sync, get_er_feature_group_features, plan_feature_sync  # noqa: E402
from esri_er_sync_tasks.tasks._earthranger import FEATURE, FEATURE_TYPES, GROUP, GROUPS, _find_by_name  # noqa: E402
from tests.tasks._frames import source_frame  # noqa: E402

client = EarthRangerConnection.from_named_connection(sys.argv[1]).get_client()
print(f"Connected to {client.server}\n")

stamp = time.strftime("%Y%m%d-%H%M%S")
group_name, type_name = f"zz esri-er-sync endpoint test {stamp}", f"zz esri-er-sync test {stamp}"


def sync(rows: list[dict], expect: dict[str, int]) -> None:
    existing = get_er_feature_group_features(client=client, feature_group_name=group_name)
    plan = plan_feature_sync(source=source_frame(rows), existing=existing, name_field="GridID")
    applied = apply_feature_sync(client=client, plan=plan, feature_group_name=group_name, feature_type_name=type_name)
    got = plan["action"].value_counts().to_dict()
    print(f"plan {got}; statuses {applied['status'].value_counts().to_dict()}")
    assert got == expect, f"expected {expect}"
    failed = applied[applied["status"] == "failed"]
    assert failed.empty, failed[["action", "error"]].to_string()


try:
    sync([{"letter": "A", "i": 0}, {"letter": "B", "i": 1}], {"create": 2})
    sync([{"letter": "A", "i": 0, "status": "Planted"}, {"letter": "C", "i": 2}], {"update": 1, "create": 1, "delete": 1})
    sync([{"letter": "A", "i": 0, "status": "Planted"}, {"letter": "C", "i": 2}], {"unchanged": 2})
    print("OK: all three runs passed")
finally:
    group = _find_by_name(client._get(GROUPS) or [], group_name, "feature group")
    if group:
        for f in get_er_feature_group_features(client=client, feature_group_name=group_name)["er_id"]:
            client._delete(FEATURE.format(f))
        client._delete(GROUP.format(group["id"]))
    ftype = _find_by_name(client._get(FEATURE_TYPES) or [], type_name, "feature type")
    if ftype:
        client._delete(f"featuretype/{ftype['id']}/")
    print("cleaned up", group_name, type_name)
