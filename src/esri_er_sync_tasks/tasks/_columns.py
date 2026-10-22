"""Column and attribute names shared by the sync tasks.

The three ``esri_*`` names are both DataFrame columns and keys in the ER feature's
``attributes`` dict: ER's own ``external_id`` / ``external_source`` fields are read-only
through the API, so the match key lives in ``attributes``.
"""

ESRI_SOURCE = "esri_source"
ESRI_GLOBALID = "esri_globalid"
ESRI_EDIT_DATE = "esri_edit_date"
ESRI_FILTERED = "esri_filtered"

ER_ID = "er_id"
NAME = "name"
FEATURE_TYPE = "feature_type"
ATTRIBUTES_JSON = "attributes_json"
OTHER_GROUP_COUNT = "other_group_count"

ACTION = "action"
REASON = "reason"
SYNC_KEY = "sync_key"
STATUS = "status"
ERROR = "error"

# Plan actions. Only the first four ever reach ER.
CREATE = "create"
UPDATE = "update"
DELETE = "delete"
REMOVE_FROM_GROUP = "remove_from_group"
UNCHANGED = "unchanged"
KEPT = "kept"
SKIPPED_MANUAL = "skipped_manual"
SKIPPED_OTHER_SOURCE = "skipped_other_source"
WRITE_ACTIONS = (CREATE, UPDATE, DELETE, REMOVE_FROM_GROUP)
ACTION_ORDER = (CREATE, UPDATE, DELETE, REMOVE_FROM_GROUP, UNCHANGED, KEPT, SKIPPED_MANUAL, SKIPPED_OTHER_SOURCE)

# Apply statuses.
OK = "ok"
FAILED = "failed"
DRY_RUN = "dry_run"
SKIPPED = "skipped"
NOT_APPLIED = "not_applied"
