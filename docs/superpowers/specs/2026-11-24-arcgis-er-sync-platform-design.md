# ArcGIS → EarthRanger Feature Sync on ecoscope.platform — design

Date: 2026-11-24 · Status: approved 2026-11-24

## Intent

Run the existing Esri → EarthRanger feature sync (branch `develop/initial-sync`) on
ecoscope.platform instead of locally, and rework its settings form and dashboard so they make
sense to the people who use it.

It is used two ways, and both must work with one design:

- **By hand**, when someone knows the ArcGIS layer changed: they preview (dry run), check what
  would change, then run it for real.
- **On a schedule**, with nobody watching: whoever looks later needs "did it work, and does
  anything need a look?" in about two seconds — ideally from the platform's run list, without
  opening the dashboard.

The sync logic itself is sound and was verified live on 2026-11-24 (77 real polygons fetched
read-only; a 2-feature write/re-sync round trip into mep-dev came back with no false changes).
This design changes how results are **presented and configured**, not how features are matched
or written.

## Goals

- A settings form where a new user fills in only five things.
- A dashboard that answers "did it work / what changed / what needs a look" at a glance.
- Problems on a scheduled run visible from the run list.
- The workflow installs and passes CI on ecoscope.platform.

## Non-goals

- Changing the matching, change-detection or delete-safety rules in `plan_feature_sync`.
- Run history or trends across runs (each dashboard reports one run).
- An ArcGIS data-connection type on the platform (the password stays a form field).
- Writing anything to ArcGIS (the read-only allowlist stays).

## Anti-goals (would be a failure even if it technically works)

- A dry run that can be mistaken for a real run.
- A scheduled run with failed writes that looks fine in the run list.
- Losing information the original dashboard had (every original table column is kept).
- Showing or storing the ArcGIS password anywhere except the form field.

## Constraints

- Built only from platform widgets: number tiles (`create_single_value_widget_single_view`),
  map, table, text. The table draws plain text — no coloured labels, no row highlighting — and
  can't rename headers itself; renaming is done beforehand with `map_columns` (used by 31 other
  WD workflows).
- The platform names results from `workflow_details` when the form has it, and otherwise from
  the dashboard's own title (`ecoscope-server`, `workflow_runs.py`). Removing Workflow Details is
  supported; this workflow would be the first of 47 WD workflows to do it.
- wt-compiler only accepts absolute paths for local packages, so the task package must be
  published to install on the platform.
- EarthRanger endpoints: already switched to the non-deprecated ones (`featuregroups`,
  `featuregroup/<id>/`, `featuretypes`, `/api/v2.0/features/`, `/api/v2.0/feature/<id>/`) in
  commit `a411c06`; the old ones sunset 2027-05-23.

## Approaches considered

**Dashboard layout** (mocked up and compared):

- A · Headline first — a coloured sentence ("⚠ 1 change didn't save") then lists. Rejected: the
  platform text widget can't draw the coloured banner, and lists duplicate the table.
- **B · Number tiles, then map, then table — chosen.** Readable in two seconds, native widgets,
  matches the other WD dashboards.
- C · Before → after (group count 75 → 77, change bar, +/− list). Rejected: needs a chart widget
  for little gain.

A "Needs attention" text box under the tiles was tried and **dropped**: everything in it was
already in the Problems tile and the table, except the dry-run notice, which moved to the title.

**Flagging problems on scheduled runs:**

- Fail the run → red in the run list, but a failed run has no dashboard. Rejected.
- **Succeed, and mark the title with ⚠ — chosen.** Keeps the dashboard; visible from the list.
  Genuine crashes (bad ArcGIS login, EarthRanger unreachable) still fail the run as today.

**Title wording:** "Esri sync → group", "Feature sync → group", "group ← ArcGIS" and markers at
the end were considered. Chosen: markers first (never truncated in lists), "ArcGIS" (the product
users log into, and the word used everywhere else), arrow from source to destination.

## Decided design

### Names

- Workflow name: **ArcGIS to EarthRanger Feature Sync** (was "Esri to EarthRanger Feature
  Sync"). "ArcGIS" replaces "Esri" in all user-facing text.

### Dashboard title (automatic — no Workflow Details section)

Built each run from the settings and the results; the dashboard has **no description**.

| Run | Title |
|---|---|
| Real, no problems | `ArcGIS → Rubeho Reforestation Planning Grid` |
| Real, with problems | `⚠ ArcGIS → Rubeho Reforestation Planning Grid` |
| Dry run | `[Dry run] ArcGIS → Rubeho Reforestation Planning Grid` |
| Dry run, with problems | `[Dry run] ⚠ ArcGIS → Rubeho Reforestation Planning Grid` |

The group name is the one from the form.

### Dashboard body (top to bottom)

1. **Four number tiles:** Added · Updated · Removed · Problems.
   On a dry run the first three read **To add · To update · To remove**.
   - Added = planned/applied `create`; Updated = `update`; Removed = `delete` +
     `remove_from_group` (both take the feature out of this group).
   - On a real run, Added/Updated/Removed count only writes that succeeded (status ok); a failed
     write counts under Problems instead. *(My call — keeps the tiles from double-counting.)*
2. **Map — legend titled "Action"**
   - Colours (validated with the dataviz palette checker against the Rubeho satellite imagery,
     surface `#6b7556`, all-pairs, colour-blind safe):

     | Outcome | Fill | Outline |
     |---|---|---|
     | Added | `#199e70` aqua-green, ~90% opaque | 2px white |
     | Updated | `#3987e5` blue, ~90% opaque | 2px white |
     | Removed | `#d95926` orange, ~90% opaque | 2px white |
     | Problem | `#fab219` yellow (status "warning"), opaque | 4px near-black `#1a1a19` (second cue, never colour alone) |
     | No change, Not touched | white at ~15% | 1px white at ~45% |

     Red was rejected for Problems: it is indistinguishable from the Removed orange even with
     normal colour vision (ΔE 6.8). The white outlines are required — every fill is below 3:1
     contrast on mid-tone imagery. Problems are drawn last so their outline sits on top.
     Rendered and checked on the real grid with ecoscope's own `create_geojson_layer` /
     `draw_map`.
   - Legend title **"Action"**, matching the table column whose values the colours show; the
     yellow entry reads **"Problem"**. A failed write keeps its Action (e.g. Updated) and shows
     `failed` in Status; hovering the feature shows both. The title must be set on the layer's legend definition
     (`LegendSegment.title` / `LegendFromDataframe.title`, default "Legend"). The original put
     `title: Sync result` on `draw_map`'s `legend_style`, which has no title field, so it was
     silently ignored.
   - Hover: Feature, Action, Status, Reason, Error (same names as the table; Error shown when set).
   - Satellite basemap as today.
   - **Zoom one level closer than the platform default.** `view_state_from_geodataframes` uses
     pydeck's `bbox_to_zoom_level`, which fits the features into ~256 px and rounds down, so
     they sit small in the middle of the widget (true of the original dashboard too). Pass
     `draw_map` an explicit view: the computed view with zoom + 1 (capped at 20), which fits
     ~512 px — still inside the map widget. Checked on the Rubeho grid: zoom 14 → 15 fills the
     map without cropping. *(Fixing the default inside ecoscope would change every workflow's
     maps, so it is left as a separate follow-up.)*
3. **Table — every feature**, the **original seven columns**, renamed:

   | Original | Header |
   |---|---|
   | `name` | Feature |
   | `action_label` | Action |
   | `status` | Status |
   | `reason` | Reason |
   | `error` | Error |
   | `er_id` | EarthRanger ID |
   | `esri_globalid` | ArcGIS GlobalID |

   - Order: problems first, then Added, Updated, Removed, then No change and Not touched; A→Z
     by feature within each.
   - Empty cells are blank (no `None` / `NaN`); IDs in full (download must be usable).
   - Sorting, filtering and download on.

### What counts as a Problem

- Status `failed` (the write didn't save).
- `kept` **because ArcGIS returned no features** (a likely upstream fault).
- A planned write with no recorded result (`not_applied` on a write action).

Not a problem: `kept` because the user set a filter or switched deletes off — that is the user's
choice, and counting it would put ⚠ on every run of a filtered setup.

### Outcome vocabulary

User-facing words used in tiles, map legend (titled "Action") and the table's Action column:

| Internal action | Shown as |
|---|---|
| `create` | Added (dry run: To add) |
| `update` | Updated (dry run: To update) |
| `delete`, `remove_from_group` | Removed (dry run: To remove) — Reason says which |
| `unchanged` | No change |
| `skipped_manual`, `skipped_other_source` | Not touched — Reason says which |
| `kept` | Needs review (when a Problem) / Kept (filtered or deletes off) |

Reason phrases are plain: "new in ArcGIS", "changed: shape, attributes" ("shape" rather than
"geometry"), "gone from ArcGIS; deleted", "also in 2 other groups", "drawn in EarthRanger",
"from another ArcGIS layer", "matches ArcGIS".

### Settings form

| Section | Field | Rule |
|---|---|---|
| Workflow Details | — | **Removed** (title is automatic) |
| EarthRanger | Data source | Required |
| ArcGIS layer | Feature layer URL | Required |
| | ArcGIS username | Required |
| | ArcGIS password | Required. Help: "Stored with this setup on the platform. A Viewer account is enough." |
| | Portal URL *(Advanced)* | Optional, default ArcGIS Online |
| | Filter (SQL where) *(Advanced)* | Optional, default `1=1`; help warns any other filter switches deletes off |
| EarthRanger group | Feature group | Required; created if missing |
| | Feature type | **Optional; blank = the group's name** |
| | Name field | **Optional; blank = the layer's declared display field** (`displayField` in the layer metadata — `PageName` on the Rubeho grid); if the layer declares none, each feature is named by its GlobalID (existing per-row fallback) |
| Sync options | Dry run | **On by default** |
| | Parallel requests *(Advanced)* | 1–16, default 4 |

Deletes stay always on (set in the workflow, not the form), with the existing safety rules.

## Platform prerequisites (engineering)

1. **Move the code out of this repo** so wt-compiler depends on published packages, not a local
   path. Split (decided 2026-11-24):

   | Goes to | What | Why there |
   |---|---|---|
   | **ecoscope** (`wildlife-dynamics/ecoscope`) — `ecoscope/io/earthranger.py` (`EarthRangerIO`) | EarthRanger spatial-feature methods: read a group's features *with attributes*, create / update / delete a feature, set a group's members, find-or-create a group and a feature type — all on the current endpoints (`featuregroups`, `featuregroup/<id>/`, `featuretypes`, `/api/v2.0/features/`, `/api/v2.0/feature/<id>/`) | General EarthRanger I/O any workflow can use |
   | **ecoscope** — same file | Move the existing `get_spatial_features_group(s)` / `get_spatial_feature` off the deprecated `spatialfeaturegroup` / `spatialfeature` endpoints (sunset 2027-05-23) | They break for every workflow that uses them otherwise |
   | **ecoscope** — new `ecoscope/platform/tasks/io/_arcgis.py` | The read-only ArcGIS client and the `fetch_arcgis_features` task (with its allowlist test) | General ArcGIS read, reusable beyond this sync |
   | **ecoscope** — `ecoscope/platform/tasks/io/_spatial_features.py` | `get_er_feature_group_features` (a group's features with their `esri_*` sync stamps) as a task | General read task next to the existing `load_spatial_features_group` |
   | **task library** (`wildlife-dynamics/ecoscope-workflow-task-library`, published as `ecoscope-workflows-ext-custom` on `repo.prefix.dev/ecoscope-workflows-custom`) | `plan_feature_sync`, `apply_feature_sync`, other-group counting for delete candidates, `merge_feature_sync_results`, summary/tile values, the automatic title | Specific to this sync |

   This workflow's `spec.yaml` then requires `ecoscope-platform` (a version with the new
   methods) and `ecoscope-workflows-ext-custom`, like the other WD workflows. The local
   `esri-er-sync-tasks` package goes away, which also settles the naming question.
   Because ecoscope changes first, the order is: ecoscope release → task-library release →
   this workflow.
2. **Fix the CI "nodata" failure:** the platform test harness makes every IO task return an empty
   `pd.DataFrame()` with no columns; `plan_feature_sync` then fails validation (no geometry
   column) because the spec sets `skipif: never`. The empty-ArcGIS safeguard must keep working
   (an empty read must still plan, so nothing is deleted).
3. **Stop downloading every other feature group on every run.** `get_er_feature_group_features`
   fetches the full detail of all other groups only to count memberships, which matters only for
   features about to be deleted. Count only for delete candidates.
4. Commit syrupy snapshots for the app-mode tests, or confirm CI doesn't need them.

## Calls made after review (check these)

- **Other-group counting (prerequisite 3):** EarthRanger has no endpoint that lists the groups
  one feature belongs to (DAS: the group list only supports ordering; feature serializers carry
  no group field). So: read the other groups **only when the plan has at least one delete
  candidate**, and only count those candidates. The count moves to a step after planning, so a
  dry run still shows "deleted" vs "also in N other groups"; the spec graph, mock fixtures and
  test cases change accordingly.
- **New name-field default and existing groups:** a group synced earlier with a different name
  field would show every feature as "Updated (name)" on its first run with a blank Name field.
  Dry run being on by default surfaces this before anything is written; the README gets a note
  to set Name field explicitly when taking over an existing group.
- **Identifiers stay as they are:** workflow `id: esri_er_feature_sync`, the compiled package
  name, and the `esri_source` / `esri_globalid` / `esri_edit_date` attribute keys stored on
  EarthRanger features (they are the match key). Only user-facing text says "ArcGIS".
- **Automatic title** is built as a `WorkflowDetails` value passed to `gather_dashboard`.

## Left to the builder

- How the title and tile values are computed (one small task vs. several), and how `map_columns`
  is wired so table and map hover share the renamed columns.
- Whether per-feature colours come from a colour column (as in the preview) or from `apply_color_map` plus a separate outline column.
- Test cases: update `test-cases.yaml` and fixtures for the new form defaults (blank name field,
  blank feature type, dry run on) and the new problem rules.
- README/user guide updates to match the new names and form.

## Verification

- Unit tests and all mock cases pass; the platform app-mode tests (data and nodata) pass.
- `.scripts/check_er_endpoints.py mep` and `.scripts/check_arcgis_fetch.py … --round-trip`
  still pass against mep-dev.
- A real-data dry run on the Rubeho grid renders the new dashboard with the expected title.

## Revisions after user review (2026-11-24)

The user reviewed the built workflow and changed the design. The binding decisions are in `.superpowers/sdd/2026-11-24-arcgis-er-sync-platform/redesign-brief.md`; where they differ from the sections above, the brief wins. In short:

- **Form is the original again:** Workflow Details, Data Source, ArcGIS Source, Feature Group, Sync Options, with the original titles and descriptions. Feature type and Name field are both required and sit in Feature Group; the password has no help text; Dry run stays on by default (the only behaviour change from the original).
- **Dashboard title** is the user's Workflow Name, with `[Dry run] ` and `⚠ ` in front when they apply. Tiles are always Added, Updated, Removed, Problems, also on dry runs. Cards are Synced Features and Changes. Action values and Status words (Saved, Failed, Dry run, Skipped, Not applied) are the same on dry runs.
- **Map zoom** fits the data into the map's real size when it opens and on resize (`fit_map_to_data` in ext-custom, run on `draw_map`'s HTML), so it suits any card size.
- Deletes stay always on, in the spec rather than the form.

Later revisions (same day, user; details in the brief):

- **Revision 2:** Action column uses the original 8 labels (Created, Updated, Unchanged, Deleted, Removed from group, Kept (not deleted), Skipped — made in EarthRanger, Skipped — from another layer); tiles Created · Updated · Removed · Problems; plain-language reasons ending in ".".
- **Revision 3:** "Problems" becomes **Issues** everywhere user-facing (tile and legend). The ⚠ prefix still means Issues > 0.
- **Revision 4:** Issues outline lightened to 2 px dark amber. Superseded by Revision 6.
- **Revision 5:** Table card is titled **Results**; the map card stays Synced Features.
- **Revision 6:** Issues outline is a thin 2 px near-black `[26,26,25,255]`; fill unchanged.

Later revisions (same day, user; details in the brief):

- **Revision 2:** Action column uses the original 8 labels (Created, Updated, Unchanged, Deleted, Removed from group, Kept (not deleted), Skipped — made in EarthRanger, Skipped — from another layer); tiles Created · Updated · Removed · Problems; plain-language reasons ending in ".".
- **Revision 3:** "Problems" becomes **Issues** everywhere user-facing (tile and legend). The ⚠ prefix still means Issues > 0.
- **Revision 4:** Issues outline lightened to 2 px dark amber. Superseded by Revision 6.
- **Revision 5:** Table card is titled **Results**; the map card stays Synced Features.
- **Revision 6:** Issues outline is a thin 2 px near-black `[26,26,25,255]`; fill unchanged.
