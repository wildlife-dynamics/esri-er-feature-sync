# ArcGIS to EarthRanger Feature Sync

This Ecoscope workflow keeps an EarthRanger feature group in step with an ArcGIS feature layer. The first run copies every feature in the layer into the group. Each later run brings across only what has changed in ArcGIS since: new features are created, edited ones updated, and ones deleted in ArcGIS removed.

ArcGIS is only ever read; nothing there is changed. The workflow works for any EarthRanger site and any ArcGIS layer with GlobalIDs. **Dry run** is on by default, so the first run only shows what would change.

<p align="center">
  <img src="docs/images/how-it-works.svg" alt="How the sync works: set up the workflow in Ecoscope, it matches the ArcGIS layer's features to the EarthRanger feature group by GlobalID, and writes the differences and shows them on a dashboard" width="100%">
</p>

---

## Before you start

- **Ecoscope Desktop**, with an **EarthRanger data source** for the site. The account behind it must be allowed to add, edit and delete features.
- **The ArcGIS layer's URL**: open the layer in ArcGIS and copy its service URL. It ends in `/FeatureServer/0` or another layer number.
- **GlobalIDs** turned on for the layer. This is how a feature is recognised from one run to the next.
- **An ArcGIS username and password** that can view the layer. A Viewer account is enough. Accounts that only sign in with a "Sign in with…" button (single sign-on) can't be used.

The feature group and feature type are created in EarthRanger if they don't exist yet. Existing ones are under **Mapping → Spatial Feature Group Profiles** in the EarthRanger admin site.

### Adding the workflow to Ecoscope Desktop

1. Open the **Workflow Templates** tab and click **+ Add Template**.
2. Paste `https://github.com/wildlife-dynamics/esri-er-feature-sync` and wait for the template to download.
3. The template now appears in your list.

---

## How to run it

Open the workflow and fill in the config page from top to bottom. Everything not listed as required has a default.

1. **Workflow Details:** a name for this run (required), for example `Management zones sync`. It becomes the dashboard's title. The description is optional.
2. **Data Source:** the site's EarthRanger connection (required).
3. **ArcGIS Source:**
   - **Feature layer URL** (required): the layer's URL, ending in `/FeatureServer/<layer number>`, for example `https://services.arcgis.com/<org>/arcgis/rest/services/Management_Zones/FeatureServer/0`.
   - **ArcGIS username** and **ArcGIS password** (required): the account that reads the layer.
   - Under **Advanced Configurations**:
     - **Portal URL**: where the account signs in. The default is ArcGIS Online, `https://www.arcgis.com`; set it to your portal's address for ArcGIS Enterprise.
     - **Filter (SQL where)**: syncs only the features that match, for example `Status = 'Active'`. The default `1=1` syncs every feature. With any other filter nothing is deleted, because a feature the filter leaves out hasn't been removed from ArcGIS.
4. **Feature Group:**
   - **Feature group** (required): the EarthRanger group to sync into, spelled exactly, including capitals.
   - **Feature type** (required): the type given to new features. Features that already exist keep their type.
   - **Name field** (required): the ArcGIS field whose value becomes each feature's name in EarthRanger, for example `ZoneName`. Spell it exactly as in ArcGIS, and pick a field with a different value for every feature.
5. **Sync Options:**
   - **Dry run:** on by default. Shows every change without writing anything.
   - Under **Advanced Configurations**: **Parallel requests** sets how many EarthRanger requests run at once, from 1 to 16 (default `4`).
6. Press **Run**. Check the dry run's dashboard, then turn **Dry run** off and run again to write the changes.

**Taking over a group that was synced before?** Use the same **Name field** as before. Otherwise every feature shows as **Updated** (name) on the first run. A dry run shows this before anything is written.

How long a run takes depends on how many features the layer has, how many of them are new or changed (unchanged ones aren't written again) and **Parallel requests**.

---

## The dashboard

<p align="center">
  <img src="docs/images/dashboard.svg" alt="The dashboard: four number tiles, a map of the features coloured by what happened to them, and a results table with one row per feature" width="100%">
</p>

The dashboard's title is your **Workflow Name**, with a marker in front when it applies:

| Run | Title |
|---|---|
| Real run, no issues | `<Workflow Name>` |
| Real run, with issues | `⚠ <Workflow Name>` |
| Dry run | `[Dry run] <Workflow Name>` |
| Dry run, with issues | `[Dry run] ⚠ <Workflow Name>` |

A run with issues still finishes as **Success**, so look for the ⚠. Real failures, such as a wrong ArcGIS login or EarthRanger being unreachable, fail the run.

| On the dashboard | What it shows |
|---|---|
| Created | Features added to EarthRanger |
| Updated | Features changed to match ArcGIS |
| Removed | Features taken out of this group: deleted, or only removed from the group when another group still uses them |
| Issues | Features that need a look (see below) |
| Synced Features | A map on satellite imagery, zoomed to the features and coloured by **Action**: Created green, Updated blue, Removed orange, Issues yellow with a dark outline, Unchanged and Skipped faint white. Hover over a feature to see what happened to it and why |
| Results | One row per feature, with **Feature**, **Action**, **Status**, **Reason**, **Error**, **EarthRanger ID** and **ArcGIS GlobalID**. Issues come first, then Created, Updated and Removed, then the rest, A to Z within each. Sort, filter and download it |

On a dry run the tiles show what *would* be written. On a real run, Created, Updated and Removed count only writes that went through; a write that failed counts under Issues.

**Status** says whether the change was made:

| Status | Meaning |
|---|---|
| Done | Written to EarthRanger |
| Dry run | Would have been written |
| Skipped | Nothing to write |
| Failed | The write failed; the **Error** column says why |
| Not applied | Planned but never attempted |

### What counts as an issue

- A write that failed (**Failed**).
- A planned write with no result (**Not applied**).
- Features **kept** because ArcGIS sent back no features at all, which usually means a problem at the source.

A feature kept because you set a **Filter (SQL where)** is not an issue. That's your choice, and it would otherwise mark every run of a filtered setup.

---

## What happens to each feature

<p align="center">
  <img src="docs/images/each-feature.svg" alt="How each feature's action is decided: matched by GlobalID, then created, updated, unchanged, removed, kept or skipped" width="100%">
</p>

Every feature the workflow creates in EarthRanger remembers the ArcGIS layer it came from and its GlobalID. On the next run, each ArcGIS feature is matched to the EarthRanger feature with the same layer and GlobalID, never by name. So renaming a feature in ArcGIS updates it in EarthRanger rather than creating a second one.

- **Created:** in ArcGIS, with no match in the group.
- **Updated:** matched, but its name, details (the layer's other fields) or shape doesn't match ArcGIS. This includes a feature edited by hand in EarthRanger: the next run puts the ArcGIS version back.
- **Unchanged:** matched and already the same.
- **Removed:** from this layer, but no longer in ArcGIS. It's **Deleted**, or, when another feature group also uses it, only **Removed from group** so the other group keeps it. If the other groups can't be checked, it's only removed from this group, never deleted.
- **Kept (not deleted):** would be removed, but a filter is set or ArcGIS sent back no features.
- **Skipped:** features this sync didn't create (drawn by hand in EarthRanger) and features synced from a different ArcGIS layer. They're left exactly as they are, even in the same group.

A second EarthRanger copy of the same ArcGIS feature is removed as a duplicate, so the group keeps one.

The **Reason** column says why, in one or two sentences:

| Action | Reason |
|---|---|
| Created | `In ArcGIS, but not yet in EarthRanger.` |
| Updated | `Name, details and shape don't match ArcGIS.` (names only what differs) |
| Unchanged | `Already matches ArcGIS.` |
| Deleted | `No longer in ArcGIS.` |
| Removed from group | `No longer in ArcGIS. Removed from this group only; 1 other group still uses it.` (or `…; other groups couldn't be checked.`) |
| Kept, ArcGIS sent nothing | `ArcGIS sent back no features, so nothing was deleted. Check the layer link, login and filter.` |
| Kept, filter set | `Not in the filtered features. Nothing is deleted while a filter is set.` |
| Duplicate | `A second copy of another feature in this group.` When it's removed from the group or kept, a second sentence says why, as above |
| Skipped, made in EarthRanger | `Not created by this sync, so it's left untouched.` |
| Skipped, other layer | `Comes from a different ArcGIS layer, so it's left untouched.` |

---

## Example: a conservancy's management zones

A conservancy maps its management zones in ArcGIS (North Ridge, Acacia Plains, River Camp, Hippo Pools, South Gate) and wants the same zones on the EarthRanger map, kept up to date.

| Section | Setting |
|---|---|
| Workflow Details | Workflow Name `Management zones sync` |
| Data Source | the conservancy's EarthRanger connection |
| ArcGIS Source | Feature layer URL `https://services.arcgis.com/<org>/arcgis/rest/services/Management_Zones/FeatureServer/0`, a Viewer account; Portal URL and Filter left as they are |
| Feature Group | Feature group `Management Zones`, Feature type `Management Zone`, Name field `ZoneName` |
| Sync Options | Dry run on for the first run |

1. **First run (dry run).** The title reads `[Dry run] Management zones sync` and the Created tile shows 5. Nothing is written yet.
2. **Dry run off, run again.** The five zones are created and show green on the map. Running once more straight away shows 0 everywhere, and every zone is **Unchanged**.
3. **A month later**, the GIS team has added a new zone, Kopje Hills, redrawn the Acacia Plains boundary, renamed `Riverside Camp` to `River Camp` and retired South Gate. A ranger has also drawn a Ranger Post by hand in the same EarthRanger group. The next run shows:

| Feature | Action | Reason |
|---|---|---|
| Kopje Hills | Created | `In ArcGIS, but not yet in EarthRanger.` |
| Acacia Plains | Updated | `Shape doesn't match ArcGIS.` |
| River Camp | Updated | `Name doesn't match ArcGIS.` |
| South Gate | Deleted | `No longer in ArcGIS.` |
| North Ridge, Hippo Pools | Unchanged | `Already matches ArcGIS.` |
| Ranger Post | Skipped | `Not created by this sync, so it's left untouched.` |

If someone edits a zone by hand in EarthRanger, the next run shows it as **Updated** and puts the ArcGIS version back.

---

## Common questions

**The run fails with "ArcGIS did not return a token" or "ArcGIS rejected the request".**
The ArcGIS login didn't work. Check the username and password by signing in to ArcGIS in a browser. For ArcGIS Enterprise, set **Portal URL** to your portal's address. Accounts that only sign in through single sign-on can't be used; ask your ArcGIS administrator for one with a username and password.

**The run fails with "Expected a feature layer URL ending in /FeatureServer/<layer number>".**
Use the URL of the layer itself, not the web map or the item page, and remove anything after the layer number, such as `/query`.

**The run fails with "This layer has no GlobalID field".**
Ask the layer's owner to turn on GlobalIDs in ArcGIS. The workflow needs them to recognise features between runs.

**The run fails with "ArcGIS reported N features but returned M; refusing to sync a partial layer".**
ArcGIS sent back fewer features than the layer holds. Run it again. The workflow stops rather than delete features that only seemed to be missing.

**The run fails with "2 EarthRanger feature groups are named …" (or feature types).**
Rename one of them in the EarthRanger admin site so each name is unique, then run again.

**Features deleted in ArcGIS show as Kept, not Removed.**
Nothing is deleted while a **Filter (SQL where)** is set; set it back to `1=1`. If ArcGIS sent back no features at all, check that the layer still has data. The workflow never empties a group because of an empty read.

**The Issues tile is above 0 and the title starts with ⚠.**
Filter the Results table's **Status** to `Failed` and read the **Error** column. Then run again: everything that worked is already done, and the failed features are tried again.

**Two features in EarthRanger have the same name.**
The **Name field** has the same value on more than one ArcGIS feature. Matching uses GlobalIDs, so the sync itself is fine. Correct the value in ArcGIS, or pick a field whose values are all different; the next run renames the features.

**I edited a feature in EarthRanger and the sync changed it back.**
ArcGIS is the source. Make the change in ArcGIS and the next run brings it across.

---

<sub>For developers: compiling, testing and the diagrams are covered in [DEVELOPMENT.md](DEVELOPMENT.md).</sub>
