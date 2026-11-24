# ArcGIS → EarthRanger Feature Sync on ecoscope.platform — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Move the sync's code into ecoscope and the task library, and rebuild the workflow's form and dashboard as designed, so it installs and runs on ecoscope.platform.

**Architecture:** Three repos, released in order. **Part A (ecoscope)** adds general EarthRanger spatial-feature methods on the current endpoints, moves ecoscope's existing feature-group readers off the deprecated ones, and adds the read-only ArcGIS fetch task and a group-features read task. **Part B (task library, `ecoscope-workflows-ext-custom`)** holds everything specific to this sync: plan, delete-candidate counting, apply, merge, and the dashboard pieces (tiles, display table/map frame, automatic title). **Part C (this repo)** rewires `spec.yaml` to those published tasks, deletes the local `esri-er-sync-tasks` package, and updates fixtures, test cases and docs. Each part is its own branch and PR; B depends on A's release, C on both.

**Tech Stack:** Python 3.12, geopandas/shapely, pydantic, wt-registry `@register`, erclient-based `EarthRangerIO`, requests; pytest; pixi (task library, workflow), pip/uv (ecoscope); wt-compiler 0.10.x.

**Spec:** `docs/superpowers/specs/2026-11-24-arcgis-er-sync-platform-design.md` (approved 2026-11-24). Read it alongside this plan.

## Global Constraints

- **DAS (`~/Documents/w-dynamics/das`) is read-only reference. Never edit, branch or commit there.**
- Pull latest (`git pull --ff-only`) in each repo before starting its part.
- EarthRanger endpoints only: `featuregroups`, `featuregroup/<id>/`, `featuretypes`, `/api/v2.0/features/`, `/api/v2.0/feature/<id>/`. No `spatialfeature*` or `featureclass` anywhere (sunset 2027-05-23).
- `EarthRangerIO` writes to v2 paths as `"../v2.0/..."` relative to `service_root` (`…/api/v1.0`); never via `_use_v2_api()` (it mutates the shared client and `apply` writes from a thread pool).
- ArcGIS stays read-only: only `POST <portal>/sharing/rest/generateToken`, `GET <layer>`, `GET <layer>/query`.
- Stored match keys stay `esri_source`, `esri_globalid`, `esri_edit_date`; workflow `id: esri_er_feature_sync` stays. User-facing text says "ArcGIS", never "Esri".
- Never print or log the ArcGIS password or username; live checks read them from `ARCGIS_USERNAME` / `ARCGIS_PASSWORD` / `ARCGIS_PORTAL_URL`.
- Exact copy (from the spec):
  - Titles: `ArcGIS → <group>`, `⚠ ArcGIS → <group>`, `[Dry run] ArcGIS → <group>`, `[Dry run] ⚠ ArcGIS → <group>`; no description.
  - Tiles: `Added`, `Updated`, `Removed`, `Problems`; dry run: `To add`, `To update`, `To remove`, `Problems`.
  - Table/hover columns: `Feature`, `Action`, `Status`, `Reason`, `Error`, `EarthRanger ID`, `ArcGIS GlobalID`.
  - Action values: `Added`/`To add`, `Updated`/`To update`, `Removed`/`To remove`, `No change`, `Not touched`, `Needs review`, `Kept`.
  - Reasons: `new in ArcGIS`, `changed: <name|attributes|shape, …>`, `gone from ArcGIS; deleted`, `gone from ArcGIS; also in N other group(s)`, `drawn in EarthRanger`, `from another ArcGIS layer`, `matches ArcGIS`, plus the existing kept/duplicate reasons.
  - Map legend title `Action`; entries `Added` `#199e70`, `Updated` `#3987e5`, `Removed` `#d95926`, `Problem` `#fab219`, `No change / Not touched` `#e6e6e6`.
  - Password help: `Stored with this setup on the platform. A Viewer account is enough.`
- Map styling (RGBA): Added `[25,158,112,230]`, Updated `[57,135,229,230]`, Removed `[217,89,38,230]`, Problem `[250,178,25,255]`, No change/Not touched `[255,255,255,40]`; outline `[255,255,255,255]` 2px, Problem `[26,26,25,255]` 4px, faded `[255,255,255,110]` 1px; Problems drawn last.

## Review Focus

1. **Layer with no `displayField` and a blank Name field** → every feature named by its GlobalID, no error. *(Test: B1 `test_blank_name_field_without_display_field_uses_globalid`.)*
2. **Dry run where nothing changes** → title `[Dry run] ArcGIS → G`, all tiles 0, no ⚠. *(Test: B3 `test_dry_run_no_changes_title_and_tiles`.)*
3. **Filtered read (`where` ≠ `1=1`) with features gone from ArcGIS** → rows `Kept`, not counted as Problems, no ⚠ — a filtered setup must not alarm on every run. *(Test: B3 `test_kept_by_filter_is_not_a_problem`.)*
4. **An other group can't be read (403/500) while counting delete candidates** → never delete on incomplete information: the candidate becomes `remove_from_group` with reason `gone from ArcGIS; couldn't check other groups`. *(Test: B2 `test_unreadable_other_group_never_deletes`.)*
5. **Group named with surrounding whitespace** (`" Rubeho Grid "` vs `"Rubeho Grid"`) → the existing group is reused, not duplicated; two groups with the same name still raise. *(Test: B2 `test_group_name_whitespace_reuses_existing_group`.)*

---

# Part A — ecoscope (`~/Documents/w-dynamics/ecoscope`, branch `feat/er-features-v2-and-arcgis`)

Run tests with: `uv run --extra platform --group test pytest <path> -m "not io" -q` (CI installs `.[platform]` + group `test`).

### Task A1: `EarthRangerIO` spatial-feature methods on the current endpoints

**Files:**
- Modify: `ecoscope/io/earthranger.py` — add methods near `get_spatial_features_group` (~line 1332); migrate `get_spatial_features_group`, `get_spatial_features_groups`, `get_spatial_feature` paths.
- Create: `tests/test_earthranger_io_spatial_features_v2.py`
- Modify: `tests/test_earthranger_io_spatial_features_groups.py` (path assertions `"spatialfeaturegroup"` → `"featuregroups"`).

**Interfaces — Produces** (all on `EarthRangerIO`; return raw API JSON unless stated):
- `get_feature_groups(self) -> list[dict]` — `GET featuregroups`
- `get_feature_group(self, group_id: str) -> dict` — `GET featuregroup/{id}/` (its `features` is a list of GeoJSON FeatureCollections)
- `get_feature_group_member_ids(self, group_id: str) -> list[str]` — ids flattened from `get_feature_group`
- `create_feature_group(self, name: str, description: str = "") -> dict` — `POST featuregroups/`
- `set_feature_group_members(self, group_id: str, feature_ids: list[str]) -> dict` — `PATCH featuregroup/{id}/` body `{"features": feature_ids}` (replaces the list)
- `get_feature_types(self) -> list[dict]` — `GET featuretypes`
- `create_feature_type(self, name: str) -> dict` — `POST featuretypes/` body `{"name": name}`
- `create_spatial_feature(self, name: str, feature_type_id: str, geometry: dict, attributes: dict, description: str = "") -> dict` — `POST ../v2.0/features/` body `{name, feature_type, feature_geometry, description, attributes}`
- `update_spatial_feature(self, feature_id: str, **fields) -> dict` — `PATCH ../v2.0/feature/{id}/` body `fields`
- `delete_spatial_feature(self, feature_id: str) -> None` — `DELETE ../v2.0/feature/{id}/`
- Module constant `_V2 = "../v2.0/"` with a one-line comment on why.

- [ ] **Step 1: Write the failing tests** in `tests/test_earthranger_io_spatial_features_v2.py`, using the existing `_io()` pattern (`EarthRangerIO.__new__`) and `patch.object` on `_get`/`_post`/`_patch`/`_delete`:
  - `test_v2_paths_resolve_to_api_v2`: with `er.service_root = "https://x.pamdas.org/api/v1.0"`, `requests.Request("POST", er._er_url("../v2.0/features/")).prepare().url == "https://x.pamdas.org/api/v2.0/features/"` and the same for `"../v2.0/feature/abc/"` with `PATCH` and `DELETE`.
  - `test_create_spatial_feature_posts_v2_body`: `_post` called once with `("../v2.0/features/", {"name": "AV61", "feature_type": "t1", "feature_geometry": {...}, "description": "", "attributes": {"a": 1}})`.
  - `test_update_and_delete_use_v2_feature_path`: `_patch` with `("../v2.0/feature/f1/", {"name": "N"})`; `_delete` with `("../v2.0/feature/f1/",)`.
  - `test_group_and_type_paths`: `get_feature_groups` → `_get("featuregroups")`; `get_feature_group("g1")` → `_get("featuregroup/g1/")`; `create_feature_group("G")` → `_post("featuregroups/", {"name": "G", "description": ""})`; `set_feature_group_members("g1", ["a","b"])` → `_patch("featuregroup/g1/", {"features": ["a","b"]})`; `get_feature_types` → `_get("featuretypes")`; `create_feature_type("T")` → `_post("featuretypes/", {"name": "T"})`.
  - `test_member_ids_flatten_feature_collections`: `get_feature_group` returning `{"features": [{"type": "FeatureCollection", "features": [{"id": "a"}, {"id": "b"}]}]}` → `["a", "b"]`; `{"features": []}` → `[]`.
  - `test_no_deprecated_paths_left`: `inspect.getsource(ecoscope.io.earthranger)` contains neither `"spatialfeature"` nor `"featureclass"`.
- [ ] **Step 2: Update** `tests/test_earthranger_io_spatial_features_groups.py`: `get.assert_called_once_with("featuregroups")`, and any `spatialfeaturegroup/<id>/` expectation → `featuregroup/<id>/`.
- [ ] **Step 3: Run** `uv run --extra platform --group test pytest tests/test_earthranger_io_spatial_features_v2.py tests/test_earthranger_io_spatial_features_groups.py -q` — expect failures (methods missing, old paths).
- [ ] **Step 4: Implement** the methods above; switch `get_spatial_features_group(s)` to `featuregroups` / `featuregroup/{id}/` and `get_spatial_feature` to `f"{_V2}feature/{id}/"` (response shapes are identical — same DAS serializers).
- [ ] **Step 5: Run** the same command plus `pytest tests/platform/tasks/test_spatial_features.py -q` — expect PASS.
- [ ] **Step 6: Commit** — `git commit -m "feat(io): EarthRanger spatial-feature methods on current endpoints; drop deprecated spatialfeature paths"`

### Task A2: Read-only ArcGIS fetch task

**Files:**
- Create: `ecoscope/platform/tasks/io/_arcgis.py` — moved from `<workflow repo>/src/esri_er_sync_tasks/tasks/_arcgis.py` plus the four `ESRI_*` constants from `_columns.py`.
- Create: `ecoscope/platform/tasks/io/fetch-arcgis-features.example-return.parquet` (regenerated, includes the new column).
- Modify: `ecoscope/platform/tasks/io/__init__.py` — export `fetch_arcgis_features`, `ESRI_SOURCE`, `ESRI_GLOBALID`, `ESRI_EDIT_DATE`, `ESRI_FILTERED`, `ESRI_DISPLAY_FIELD`.
- Create: `tests/platform/tasks/test_arcgis.py` — moved from `<workflow repo>/tests/tasks/test_arcgis.py`, imports updated.

**Interfaces — Produces:**
- `fetch_arcgis_features(layer_url: str, username: str, password: SecretStr, portal_url: str = "https://www.arcgis.com", where: str = "1=1") -> AnyGeoDataFrame` — unchanged behaviour plus a new column `esri_display_field` (the layer's `displayField`, `None` if absent) on every row.
- Constants: `ESRI_SOURCE="esri_source"`, `ESRI_GLOBALID="esri_globalid"`, `ESRI_EDIT_DATE="esri_edit_date"`, `ESRI_FILTERED="esri_filtered"`, `ESRI_DISPLAY_FIELD="esri_display_field"`.

- [ ] **Step 1: Move the tests** and add:
  - `test_frame_carries_display_field`: `features_to_frame(features, {**LAYER_INFO, "displayField": "PageName"}, ...)[ESRI_DISPLAY_FIELD].unique().tolist() == ["PageName"]`; without `displayField` → `[None]`.
  - `test_display_field_reserved_name_clash`: a layer field named `esri_display_field` raises `ValueError` (reserved names now include it).
  - `test_password_help_text`: `fetch_arcgis_features`'s `password` field description == `"Stored with this setup on the platform. A Viewer account is enough."`
  - `test_messages_say_arcgis`: the module source contains no `"Esri "` in user-facing strings (error messages, `Field` titles/descriptions) — scan the `raise` and `Field(` lines.
- [ ] **Step 2: Run** `uv run --extra platform --group test pytest tests/platform/tasks/test_arcgis.py -q` — expect FAIL (module missing).
- [ ] **Step 3: Move the module**, add `ESRI_DISPLAY_FIELD` to the reserved set and the empty-frame columns, set it in `features_to_frame`, update the password description and replace "Esri" with "ArcGIS" in messages. Regenerate the example-return parquet from the moved test fixtures (5 features, `displayField` set).
- [ ] **Step 4: Run** the test file — expect PASS (including the existing allowlist and "no Esri edit operation names" scans).
- [ ] **Step 5: Commit** — `git commit -m "feat(io): read-only ArcGIS fetch task (moved from esri-er-feature-sync)"`

### Task A3: `get_er_feature_group_features` read task

**Files:**
- Modify: `ecoscope/platform/tasks/io/_earthranger.py` — add next to `get_spatial_features_group` (the existing group readers live here; the spec's `_spatial_features.py` placement is overridden for that reason).
- Modify: `ecoscope/platform/tasks/io/__init__.py` — export it.
- Create: `ecoscope/platform/tasks/io/get-er-feature-group-features.example-return.parquet`
- Create: `tests/platform/tasks/test_er_feature_group_features.py` — ported from `<workflow repo>/tests/tasks/test_earthranger.py` (the read tests).

**Interfaces:**
- Consumes: A1 `get_feature_groups`, `get_feature_group`; A2 `ESRI_*` constants.
- Produces: `get_er_feature_group_features(client: EarthRangerSource, feature_group_name: str) -> AnyGeoDataFrame` with columns `er_id, name, feature_type, esri_source, esri_globalid, esri_edit_date, attributes_json` + geometry (EPSG:4326). **No `other_group_count`** (counting moves to B2). Empty frame with those columns when the group doesn't exist. Group name match strips surrounding whitespace; two matches raise `ValueError`. Uses `as_backends(client).api`.

- [ ] **Step 1: Write tests** (fake `api` object exposing A1 methods, passed via `EarthRangerBackends(api=fake, warehouse=None)`):
  - `test_missing_group_returns_empty_with_columns`
  - `test_reads_members_and_sync_stamps` — `esri_globalid` from attributes, `attributes_json` is `json.dumps(attrs, sort_keys=True)`, a Polygon member comes back with geometry.
  - `test_reads_only_target_group` — fake records calls; only `get_feature_groups` and `get_feature_group(<target>)` are called (no other groups read).
  - `test_duplicate_group_names_raise`
- [ ] **Step 2: Run** — expect FAIL. **Step 3: Implement.** **Step 4: Run** — PASS, then the whole `tests/platform -m "not io" -q` suite.
- [ ] **Step 5: Commit** — `git commit -m "feat(io): get_er_feature_group_features task"`
- [ ] **Step 6: Open the PR** for Part A. Release is done by ecoscope maintainers; record the released `ecoscope-platform` version (expected the next after 2.39.1) — Parts B and C pin it as `>=<that version>`.

---

# Part B — task library (`~/Documents/w-dynamics/ecoscope-workflow-task-library`, branch `feat/feature-sync-tasks`)

Work in `src/ecoscope-workflows-ext-custom/`. Run tests with `pixi run pytest tests/tasks/<file> -q`. Port the source from `<workflow repo>/src/esri_er_sync_tasks/tasks/_sync.py` and `_earthranger.py`; port tests from `<workflow repo>/tests/tasks/`. Tests use fakes, so they don't need Part A released; set the `ecoscope-platform` floor in `pyproject.toml` to Part A's version in B4.

### Task B1: `plan_feature_sync` and `merge_feature_sync_results` (pure)

**Files:**
- Create: `ecoscope_workflows_ext_custom/tasks/transformation/_feature_sync.py` (plan, merge, column/action constants from `_columns.py`)
- Modify: `ecoscope_workflows_ext_custom/tasks/transformation/__init__.py`
- Create: `tests/tasks/test_feature_sync_plan.py` (port of `test_plan.py` + `_frames.py` helpers into `tests/tasks/_feature_sync_frames.py`)

**Interfaces — Produces:**
- `plan_feature_sync(source: AnyGeoDataFrame | EmptyDataFrame, existing: AnyGeoDataFrame | EmptyDataFrame, name_field: str = "", delete_missing: bool = True) -> AnyGeoDataFrame` — columns as today (`PLAN_COLUMNS`, minus `other_group_count`) **plus `needs_review: bool`**. Every stale feature is planned `delete` (B2 reclassifies). `name_field` blank → `source[ESRI_DISPLAY_FIELD]` of the first row; if that is null → the GlobalID.
- `merge_feature_sync_results(plan: AnyGeoDataFrame | EmptyDataFrame, applied: AnyDataFrame | EmptyDataFrame) -> AnyGeoDataFrame` — `RESULT_COLUMNS` as today plus `needs_review`.
- Constants exported from this module: `ACTION, REASON, NAME, STATUS, ERROR, ER_ID, SYNC_KEY, NEEDS_REVIEW`, actions `CREATE, UPDATE, DELETE, REMOVE_FROM_GROUP, UNCHANGED, KEPT, SKIPPED_MANUAL, SKIPPED_OTHER_SOURCE`, statuses `OK, FAILED, DRY_RUN, SKIPPED, NOT_APPLIED`, and `sync_key(action, er_id, globalid) -> str`.

- [ ] **Step 1: Port the tests** and add:
  - `test_blank_name_field_uses_layer_display_field` (`esri_display_field="GridID"` → names `Grid-A`…)
  - `test_blank_name_field_without_display_field_uses_globalid` *(Review Focus 1)*
  - `test_empty_dataframes_plan_nothing` — `plan_feature_sync(pd.DataFrame(), pd.DataFrame())` returns an empty GeoDataFrame with all plan columns (the platform "nodata" test).
  - `test_needs_review_only_for_empty_source` — stale + empty source → `kept`, `needs_review=True`; stale + filtered → `kept`, `needs_review=False`; deletes off → `kept`, `False`.
  - `test_plain_reasons` — exact strings: `new in ArcGIS`, `changed: shape`, `gone from ArcGIS; deleted`, `drawn in EarthRanger`, `from another ArcGIS layer`, `matches ArcGIS`.
  - `test_merge_with_empty_applied_marks_not_applied`.
- [ ] **Step 2: Run** `pixi run pytest tests/tasks/test_feature_sync_plan.py -q` — expect FAIL.
- [ ] **Step 3: Implement** by porting `_sync.py`; `stale()` emits `delete` with reason `gone from ArcGIS; deleted` (no group-count branch); accept `EmptyDataFrame` by normalising to empty frames with the expected columns.
- [ ] **Step 4: Run** — PASS. **Step 5: Commit** `feat: plan and merge tasks for the ArcGIS feature sync`

### Task B2: `count_other_group_memberships` and `apply_feature_sync` (io)

**Files:**
- Create: `ecoscope_workflows_ext_custom/tasks/io/_feature_sync.py`
- Create: `ecoscope_workflows_ext_custom/tasks/io/count-other-group-memberships.example-return.parquet`, `apply-feature-sync.example-return.parquet`
- Modify: `ecoscope_workflows_ext_custom/tasks/io/__init__.py`
- Create: `tests/tasks/test_feature_sync_io.py` (port of the apply tests with a fake client exposing the A1 method names)

**Interfaces:**
- Consumes: A1 methods on `client` (`EarthRangerClient`, the bare API client — the task-library convention); B1 constants and `sync_key`.
- Produces:
  - `count_other_group_memberships(client: EarthRangerClient, plan: AnyGeoDataFrame | EmptyDataFrame, feature_group_name: str) -> AnyGeoDataFrame` — for `delete` rows only: read every other group with `feature_count > 0` (skip the target group by name); a candidate found in N > 0 other groups becomes `remove_from_group`, reason `gone from ArcGIS; also in N other group(s)`, `sync_key` recomputed. If any other group can't be read, every candidate becomes `remove_from_group`, reason `gone from ArcGIS; couldn't check other groups`. No `delete` rows → plan returned unchanged with **zero** client calls.
  - `apply_feature_sync(client: EarthRangerClient, plan: AnyGeoDataFrame | EmptyDataFrame, feature_group_name: str, feature_type_name: str = "", dry_run: bool = True, max_workers: int = 4) -> AnyDataFrame` — behaviour as today, via A1 methods; `feature_type_name` blank → `feature_group_name`; `dry_run` defaults to `True`; empty plan → empty frame with `APPLY_COLUMNS`.
  - Field help: Feature type `Given to new features. Created if it doesn't exist. Leave blank to use the group's name.`; Dry run `Show what would change and write nothing. Turn off once the preview looks right.`

- [ ] **Step 1: Write tests:**
  - `test_no_delete_candidates_makes_no_calls`
  - `test_candidate_in_other_group_becomes_remove_from_group` (reason text and new `sync_key` `remove_from_group:<er_id>`)
  - `test_candidate_in_no_other_group_stays_delete`
  - `test_unreadable_other_group_never_deletes` *(Review Focus 4 — fake raises on one group's read)*
  - `test_group_name_whitespace_reuses_existing_group` *(Review Focus 5 — `apply` with `" G "` when `"G"` exists → no `create_feature_group` call)*
  - `test_blank_feature_type_uses_group_name` — `create_feature_type` called with the group name.
  - `test_dry_run_is_default_and_makes_no_calls`
  - ported: creates/updates/deletes/membership written once at the end; one failure doesn't stop others; membership failure marks creates/removes failed.
- [ ] **Step 2: Run** `pixi run pytest tests/tasks/test_feature_sync_io.py -q` — FAIL. **Step 3: Implement.** **Step 4: Run** — PASS.
- [ ] **Step 5: Commit** `feat: delete-candidate counting and apply tasks for the ArcGIS feature sync`

### Task B3: Dashboard pieces — display frame, tiles, automatic title

**Files:**
- Create: `ecoscope_workflows_ext_custom/tasks/results/_feature_sync_results.py`
- Modify: `ecoscope_workflows_ext_custom/tasks/results/__init__.py`
- Create: `tests/tasks/test_feature_sync_results.py`

**Interfaces:**
- Consumes: B1 `merge_feature_sync_results` output and constants.
- Produces:
  - `prepare_feature_sync_display(results: AnyGeoDataFrame | EmptyDataFrame) -> AnyGeoDataFrame` — columns exactly `Feature, Action, Status, Reason, Error, EarthRanger ID, ArcGIS GlobalID, fill_color, line_color, line_width` + geometry; vocabulary, colours and widths from Global Constraints; blanks are `""` (never `None`/`NaN`); **table order**: problems, then Added, Updated, Removed, then No change, Not touched, Kept; A→Z by Feature within each.
  - `prepare_feature_sync_map(results: AnyGeoDataFrame | EmptyDataFrame) -> AnyGeoDataFrame` — the same frame in **draw order**: faded rows first, problems last (deck.gl draws rows in order, so problem outlines sit on top — confirmed in the 2026-11-24 preview).
  - `create_feature_sync_tile(results: AnyGeoDataFrame | EmptyDataFrame, outcome: Literal["added", "updated", "removed", "problems"]) -> WidgetSingleView` — wraps `create_single_value_widget_single_view(title=…, data=<int>, decimal_places=0)`.
  - `feature_sync_workflow_details(results: AnyGeoDataFrame | EmptyDataFrame, feature_group_name: str) -> WorkflowDetails` — `name` per the title rules, `description=""`.
  - Shared private helpers: `_problem_mask(results) -> pd.Series` (status `failed`, or `needs_review`, or status `not_applied` on a write action), `_is_dry_run(results) -> bool` (any status `dry_run`).
- Counting rules: real run — Added/Updated/Removed count rows with status `ok` (Removed = `delete` + `remove_from_group`); dry run — rows with status `dry_run`; Problems = `_problem_mask`.

- [ ] **Step 1: Write tests** (build `results` with `merge_feature_sync_results` from B1 fixtures):
  - `test_display_columns_and_vocabulary` — exact column list; `create/ok` → `Added`; `remove_from_group` → `Removed`; `skipped_manual` → `Not touched`; `kept+needs_review` → `Needs review`; `kept` → `Kept`; no `None`/`nan` strings anywhere.
  - `test_display_order_problems_first`
  - `test_map_order_problems_last` — `prepare_feature_sync_map(...)["Action"].iloc[-1]` is a problem row; faded rows come first.
  - `test_dry_run_labels` — Action `To add`; tile titles `To add`/`To update`/`To remove`/`Problems`.
  - `test_tile_counts_exclude_failed_writes` — 2 creates ok + 1 create failed → Added 2, Problems 1.
  - `test_titles` — the four title forms exactly, e.g. `"[Dry run] ⚠ ArcGIS → Rubeho Reforestation Planning Grid"`.
  - `test_dry_run_no_changes_title_and_tiles` *(Review Focus 2)*
  - `test_kept_by_filter_is_not_a_problem` *(Review Focus 3)*
  - `test_empty_results` — empty frame in → empty display frame with the columns; tiles 0; title `ArcGIS → G`.
- [ ] **Step 2: Run** `pixi run pytest tests/tasks/test_feature_sync_results.py -q` — FAIL. **Step 3: Implement.** **Step 4: Run** — PASS.
- [ ] **Step 5: Commit** `feat: dashboard tasks for the ArcGIS feature sync`

### Task B4: Package wiring and release prep

**Files:** `pyproject.toml` (`ecoscope-platform` floor → Part A's version), example-return files from B2, README entry for the new tasks.

- [ ] **Step 1:** Bump the floor; `pixi run lock-ext-custom` (from repo root) if the floor changes the lock.
- [ ] **Step 2: Run** the full suite `pixi run pytest tests -q` and `pixi run mypy` — PASS.
- [ ] **Step 3: Commit** `chore: require ecoscope-platform >=<A version> for feature-sync tasks`; open the PR. Release is done by the task-library maintainers; record the released `ecoscope-workflows-ext-custom` version (expected after 0.1.6).

---

# Part C — this workflow repo (worktree branch `claude/workflow-ecoscope-migration-f4ea6f`)

Run tests with: `./dev/run-test-cases.sh --all` (needs `yq` on PATH: `PATH="$PWD/.pixi/envs/default/bin:$PATH"`) and `pixi run --manifest-path ecoscope-workflows-esri-er-feature-sync-workflow/pixi.toml -e test test-app-sequential-mock-io --case <case>`.

### Task C1: Rewire `spec.yaml` to the published tasks and the new form/dashboard

**Files:**
- Modify: `spec.yaml`, `layout.json`
- Delete: `src/esri_er_sync_tasks/`, `tests/tasks/`, `tests/__init__.py`, `pyproject.toml`, root `pixi.toml` `[feature.tasks]` section and `tasks` environment
- Regenerate: `ecoscope-workflows-esri-er-feature-sync-workflow/` via `pixi run wt-compiler compile --spec spec.yaml --clobber --pkg-name-prefix ecoscope-workflows --results-env-var ECOSCOPE_WORKFLOWS_RESULTS --install` (run `pixi run dot -c` once if graphviz reports "No formats found")

**Interfaces — Consumes:** A2 `fetch_arcgis_features`; A3 `get_er_feature_group_features`; B1 `plan_feature_sync`, `merge_feature_sync_results`; B2 `count_other_group_memberships`, `apply_feature_sync`; B3 `prepare_feature_sync_display`, `prepare_feature_sync_map`, `create_feature_sync_tile`, `feature_sync_workflow_details`; ext-custom `compute_fitted_view_state`; platform `set_er_connection`, `set_string_var`, `create_geojson_layer`, `draw_map`, `draw_table`, `persist_text`, the widget tasks, `merge_widget_views`, `gather_dashboard`.

- [ ] **Step 1: requirements** — `ecoscope-platform >=<A version>,<3.0.0` (channel `https://repo.prefix.dev/ecoscope-workflows/`), `ecoscope-workflows-ext-custom >=<B version>` (channel `https://repo.prefix.dev/ecoscope-workflows-custom/`), keep the `pydeck 0.9.2` workaround; remove `esri-er-sync-tasks`.
- [ ] **Step 2: form** — no `set_workflow_details`; task-group titles `EarthRanger`, `ArcGIS layer`, `EarthRanger group`, `Sync options`; `feature_type_name` and `plan.name_field` optional (empty default); group description per the spec ("…ones removed from ArcGIS are removed…"); rjsf override keeps the password widget.
- [ ] **Step 3: graph** — `fetch` → `existing` → `plan` (`delete_missing: true`) → `counted` (`count_other_group_memberships`) → `apply` → `results` (merge with `plan: counted`) → `details` (`feature_sync_workflow_details`) → 4 × `create_feature_sync_tile` → `display` (table frame) and `map_frame` (`prepare_feature_sync_map`) → `results_layer` (`create_geojson_layer` on `map_frame`: `get_fill_color: fill_color`, `get_line_color: line_color`, `get_line_width: line_width`, `line_width_units: pixels`, `legend: {title: Action, values: […spec colours…]}`, `tooltip_columns: [Feature, Action, Status, Reason, Error]`, skipif `any_is_empty_df`) → `view` (`compute_fitted_view_state`) → `draw_map(view_state: view)` → table (`draw_table` columns `Feature, Action, Status, Reason, Error, EarthRanger ID, ArcGIS GlobalID`, sort/filter/download on) → `gather_dashboard(details: details)`. Keep `task-instance-defaults: skipif: never` (the plan must run on an empty read).
- [ ] **Step 4: layout.json** (10-column grid, as other WD workflows) — tiles `{x: 1|3|5|7, y: 0, w: 2, h: 3}`, map `{x: 0, y: 3, w: 10, h: 12}`, table `{x: 0, y: 15, w: 10, h: 12}`; widget ids in that order (tiles 0–3, map 4, table 5).
- [ ] **Step 5: Compile** and confirm `params.json` has no `workflow_details` and the password `description` matches the Global Constraints text.
- [ ] **Step 6: Commit** `feat: run the sync from ecoscope and ext-custom tasks; new form and dashboard`

### Task C2: Fixtures, test cases and the platform test suite

**Files:**
- Modify: `dev/fixtures/build_fixtures.py` (import tasks from ecoscope/ext-custom; write fixtures for `fetch_arcgis_features`, `get_er_feature_group_features`, `count_other_group_memberships`, `apply_feature_sync`)
- Regenerate: `dev/fixtures/*.parquet`
- Modify: `test-cases.yaml` — remove `workflow_details`; `mock_io_overrides` keys become `ecoscope.platform.tasks.io.fetch_arcgis_features`, `ecoscope.platform.tasks.io.get_er_feature_group_features`, `ecoscope_workflows_ext_custom.tasks.io.count_other_group_memberships`, `ecoscope_workflows_ext_custom.tasks.io.apply_feature_sync`; `base` leaves `name_field` blank (fixture carries `esri_display_field: GridID`); `dry_run` set explicitly in every case.
- Create: `ecoscope-workflows-esri-er-feature-sync-workflow/tests/__snapshots__/` via `--snapshot-update`.

- [ ] **Step 1: Run** `./dev/run-test-cases.sh --all` — expect FAIL before fixtures are rebuilt.
- [ ] **Step 2: Rebuild fixtures** (`pixi run python dev/fixtures/build_fixtures.py`) and update `test-cases.yaml`.
- [ ] **Step 3: Run** `./dev/run-test-cases.sh --all` — all cases PASS; check each case's `result.json` title: `base` → `⚠ ArcGIS → Synthetic Reforestation Grid` (it has a planted failure), `dry_run` → `[Dry run] ⚠ ArcGIS → Synthetic Reforestation Grid`, `new_group` → `ArcGIS → Synthetic Reforestation Grid`.
- [ ] **Step 4: Run** the app tests for every case, both `data` and `nodata` variants, with `--snapshot-update` once, then without — all PASS. If `test_otel_traces_success` still fails with `StopIteration` on the `.cli` span in app mode, confirm it fails identically on another WD workflow before treating it as a harness issue, and note it in the PR.
- [ ] **Step 5: Commit** `test: fixtures and cases for the platform tasks; app-mode snapshots`

### Task C3: Docs, live checks, and final verification

**Files:** `README.md` (title `ArcGIS to EarthRanger Feature Sync`, form and dashboard sections rewritten per the spec, note: set Name field explicitly when taking over a group synced with a different field), `.scripts/check_er_endpoints.py` and `.scripts/check_arcgis_fetch.py` (imports from ecoscope/ext-custom; use `count_other_group_memberships` before apply).

- [ ] **Step 1:** Update README and scripts.
- [ ] **Step 2: Live checks against mep-dev** (dev site only):
  - `pixi run -e default --manifest-path ecoscope-workflows-esri-er-feature-sync-workflow/pixi.toml python .scripts/check_er_endpoints.py mep` → `OK: all three runs passed`, nothing left behind.
  - `zsh -ilc '… python .scripts/check_arcgis_fetch.py "<reforestation_planning_grid layer 0 URL>" --where "OID IN (3163, 3164)" --er mep --name-field PageName --round-trip'` → `OK: everything written came back unchanged`.
  - A real-data dry run of the compiled workflow on the Rubeho grid (credentials from env, params file 0600 and deleted after, output scrubbed) → title `[Dry run] ArcGIS → <group>`, tiles `To add 77`, map fills the widget.
- [ ] **Step 3:** `grep -rn "Esri" README.md spec.yaml` returns only the `esri_*` key names; no `jwall` or `/Users/` paths in `spec.yaml` or the compiled `pixi.toml`.
- [ ] **Step 4: Commit** `docs: user guide for the ArcGIS sync on ecoscope.platform`; open the PR.
