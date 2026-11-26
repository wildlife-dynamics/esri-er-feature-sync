# ArcGIS to EarthRanger Feature Sync

## Introduction

This workflow helps you to keep an **EarthRanger** feature group in step with an **ArcGIS** feature layer. Each run copies the layer's features into the group, and running it again later only brings across what has changed since.

**What this workflow does:**
- Downloads every feature from an **ArcGIS** feature layer — it only reads from ArcGIS and never changes anything there
- Reads the features already in your **EarthRanger** feature group
- Matches the two by each feature's ArcGIS GlobalID, and works out which features are new, which have changed, and which have been removed from ArcGIS
- Adds, updates and removes features in EarthRanger to match — or, with **Dry run** on (the default), only reports what it would do
- Creates a dashboard with four number tiles, a map and a table of every feature

## Prerequisites

Before using this workflow, you need:

1. **Ecoscope Desktop** installed on your computer
   - If you haven't installed it yet, please follow the installation instructions for Ecoscope Desktop

2. **EarthRanger Data Source** configured in Ecoscope
   - You must have already set up a connection to your EarthRanger server
   - Your data source should be configured with proper authentication credentials, and the account must be allowed to add, edit and delete features
   - You'll need to know the name of your configured data source (e.g., "er_test")

3. **An ArcGIS feature layer and an account that can view it**
   - The layer's REST URL — open the layer in ArcGIS and copy the service URL, ending in `/FeatureServer/0` (or another layer number)
   - The layer must have GlobalIDs turned on — this is how features are recognised from one run to the next
   - An ArcGIS username and password that can view the layer. A Viewer account is enough; the workflow never edits ArcGIS
   - The feature group and feature type in EarthRanger are created for you if they don't exist yet. Existing ones are under **Mapping → Spatial Feature Group Profiles** in the EarthRanger admin site

## Installation

These steps are for Ecoscope Desktop.

1. Select "Workflow Templates" tab
2. Click "+ Add Template"
3. Copy and paste this URL https://github.com/wildlife-dynamics/esri-er-feature-sync and wait for the workflow template to be downloaded and initialized
4. The template will now appear in your available template list

## Configuration Guide

The form has five sections. Only a few things need filling in: a workflow name, the EarthRanger data source, the layer URL, the ArcGIS username and password, the feature group, the feature type and the name field.

### Basic Configuration

#### 1. Workflow Details
Names this run so you can tell it apart from others in your workflow list. The name is also the dashboard's title.

- **Workflow Name** (required): A name for this run
  - Example: `ArcGIS to EarthRanger Feature Sync`
- **Workflow Description** (optional): A note about what this run is for
  - Default: empty

#### 2. Data Source
Chooses the EarthRanger server to sync into.

- **Data Source** (required): One of the EarthRanger data sources you have set up in Ecoscope
  - Example: `er_test`

#### 3. ArcGIS Source
Chooses the ArcGIS layer to copy. The layer is only ever read — nothing in ArcGIS is changed.

- **Feature layer URL** (required): The layer's REST URL
  - Example: `https://services.example.com/ORG/arcgis/rest/services/Synthetic_Grid/FeatureServer/0`
  - Note: It must end in `/FeatureServer/` followed by the layer number
- **ArcGIS username** (required): The ArcGIS account used to read the layer
  - Example: `synthetic-viewer`
- **ArcGIS password** (required): That account's password. A Viewer account is enough

#### 4. Feature Group
Chooses where the features go in EarthRanger and what they are called.

- **Feature group** (required): The EarthRanger feature group to sync into
  - Example: `Synthetic Reforestation Grid`
  - Note: Created if it doesn't exist. It must match the group's name exactly, including capitalization
- **Feature type** (required): The EarthRanger feature type given to new features
  - Example: `Reforestation Grid`
  - Note: Created if it doesn't exist. Features that already exist keep their type
- **Name field** (required): The ArcGIS field whose value becomes each feature's name in EarthRanger
  - Example: `GridID`
  - Note: Must be a field of the layer, spelled exactly as in ArcGIS. Choose a field with a different value for every feature
  - **Taking over an existing group?** Use the same name field the group was synced with before, otherwise every feature shows as **Updated** (changed: name) on the first run. A dry run shows this before anything is written

#### 5. Sync Options
Decides whether this run writes to EarthRanger.

- **Dry run** (optional): Reports what would change without writing anything to EarthRanger
  - Default: on
  - Note: Check the dashboard of a dry run, then turn **Dry run** off and run again to write the changes

### Advanced Configuration

These optional settings provide additional control over your workflow. In the app they sit under the "Advanced Configurations" accordion of their card.

#### Portal URL (ArcGIS Source)
Where your ArcGIS account signs in.

- **Portal URL**: ArcGIS Online, or the address of your ArcGIS Enterprise portal
  - Default: `https://www.arcgis.com`

#### Filter (SQL where) (ArcGIS Source)
Limits which ArcGIS features are synced.

- **Filter (SQL where)**: An ArcGIS query, for example `PlantingStatus = 'Planted'`
  - Default: `1=1` (every feature)
  - Note: Any other filter switches deletes off for that run, because a feature left out by the filter has not been removed from ArcGIS

#### Parallel requests (Sync Options)
How fast the workflow writes to EarthRanger.

- **Parallel requests**: How many EarthRanger requests to run at once, from 1 to 16
  - Default: `4`

## Running the Workflow

Once you've configured all the settings:

1. **Review your configuration**
   - Double-check your data source, the **Feature layer URL**, the **Feature group** and the **Name field**
   - **Dry run** is on by default. Run once like that, read the dashboard, then turn it off to write the changes

2. **Save and run**
   - Click the "Submit" and the workflow will show up in "My Workflows" table button in Ecoscope Desktop
   - Click on "Run" and the workflow will begin processing

3. **Monitor progress and wait for completion**
   - You'll see status updates as the workflow runs
   - Processing time depends on:
     - The number of features in the ArcGIS layer
     - How many of them are new or changed — unchanged features are not written again
     - The **Parallel requests** setting
   - The workflow completes with status "Success" or "Failed"

## Understanding Your Results

After the workflow completes successfully, open the run to view its dashboard.

### Visual Outputs (Dashboard)

The dashboard's title is your **Workflow Name**. The run adds a prefix in front when it applies:

| Run | Title |
|---|---|
| Real, no issues | `<Workflow Name>` |
| Real, with issues | `⚠ <Workflow Name>` |
| Dry run | `[Dry run] <Workflow Name>` |
| Dry run, with issues | `[Dry run] ⚠ <Workflow Name>` |

Your **Workflow Description** is shown unchanged. A run with issues still finishes with "Success" — look for the ⚠ in the title. Genuine failures (a wrong ArcGIS login, EarthRanger unreachable) fail the run.

The dashboard has three parts:

#### Number tiles
- **Format**: Four tiles — **Created**, **Updated**, **Removed**, **Issues**
- **Features**:
  - The tiles carry the same names on a dry run; the counts then show what would be written
  - Removed counts features taken out of this group, whether deleted or just removed from the group (the table's **Reason** says which)
  - On a real run the first three count only writes that succeeded. A write that failed counts under **Issues**

#### Synced Features
- **Format**: Interactive map on a satellite basemap, zoomed to fit every feature, with a legend titled **Action**
- **Features**:
  - Legend: **Created** (green), **Updated** (blue), **Removed** (orange), **Issues** (yellow with a 2 px near-black outline) and **Unchanged / Skipped** (faint white)
  - Hover over a feature to see its **Feature**, **Action**, **Status**, **Reason** and any **Error**

#### Results
- **Format**: Interactive table, one row per feature, with sorting, filtering and download
- **Features**:
  - Columns: **Feature**, **Action**, **Status**, **Reason**, **Error**, **EarthRanger ID**, **ArcGIS GlobalID**
  - Issues come first, then Created, Updated, Removed, then the rest, A to Z within each
  - **Action** is one of `Created`, `Updated`, `Unchanged`, `Deleted`, `Removed from group`, `Kept (not deleted)`, `Skipped — made in EarthRanger` or `Skipped — from another layer`
  - **Status** is `Done` (written), `Failed`, `Skipped` (nothing to write), `Dry run` (would have been written) or `Not applied` (not attempted)
  - **Reason** says why:

| Case | Reason |
|---|---|
| Created | `In ArcGIS, but not yet in EarthRanger.` |
| Updated | `Name, details and shape don't match ArcGIS.` (lists only what differs) |
| Unchanged | `Already matches ArcGIS.` |
| Deleted | `No longer in ArcGIS.` |
| Removed from group | `No longer in ArcGIS. Removed from this group only; N other groups still use it.` (or `…; other groups couldn't be checked.`) |
| Kept, ArcGIS returned nothing | `ArcGIS sent back no features, so nothing was deleted. Check the layer link, login and filter.` |
| Kept, filter set | `Not in the filtered features. Nothing is deleted while a filter is set.` |
| Kept, deleting off | `No longer in ArcGIS. Not deleted, because deleting is turned off.` |
| Duplicate | `A second copy of another feature in this group.` (when it's only removed or kept, the second sentence says why, as above) |
| Skipped | `Not created by this sync, so it's left untouched.` or `Comes from a different ArcGIS layer, so it's left untouched.` |

#### What counts as an Issue
- A write that failed (**Status** `Failed`)
- A feature that was **Kept (not deleted)** because ArcGIS returned no features at all — likely a fault at the source
- A planned write that has no recorded result (**Status** `Not applied`)

Not an issue: a feature kept because you set a **Filter (SQL where)**. That is your choice, and it would put ⚠ on every run of a filtered setup.

### How the Results Are Calculated

#### Matching features
Every feature the workflow creates in EarthRanger stores the ArcGIS layer it came from and its GlobalID in its attributes. On the next run, each ArcGIS feature is matched to the EarthRanger feature with the same layer and GlobalID. Features are never matched by name, so renaming one in ArcGIS updates the existing EarthRanger feature rather than creating a second one.

#### Created, Updated and Unchanged
An ArcGIS feature with no match is **Created**. A matched feature is **Updated** when its name (from **Name field**), its details (attributes) or its shape doesn't match ArcGIS, and **Unchanged** otherwise. That includes a feature edited by hand in EarthRanger: the next run puts the ArcGIS version back. All of the layer's fields are copied into the EarthRanger feature's attributes.

#### Removed and Kept (not deleted)
A feature in the group that came from this layer but is no longer in ArcGIS is **Removed**: **Deleted** from EarthRanger, or — if it also belongs to another feature group — only taken out of this group (**Removed from group**), so the other group keeps it. If the other groups can't be read, the feature is only taken out of this group, never deleted. Nothing is removed — those features are **Kept (not deleted)** — when a **Filter (SQL where)** was used, or when ArcGIS returned no features at all (the latter is an Issue).

#### Features the workflow never touches
Features this sync didn't create (no ArcGIS GlobalID, e.g. drawn by hand in EarthRanger) and features synced from a different ArcGIS layer are shown as **Skipped** and left exactly as they are, even if they are in the same feature group.

## Common Use Cases & Examples

Here are some typical scenarios and how to configure the workflow for each:

### Example 1: Sync a reforestation grid
**Goal**: Bring a grid of planting cells from ArcGIS into EarthRanger and keep it up to date — the workflow's default setup, submitted as-is.

**Configuration**:
- **Workflow Details**: Workflow Name: `ArcGIS to EarthRanger Feature Sync`
- **Data Source**: Data Source: `er_test`
- **ArcGIS Source**:
  - Feature layer URL: `https://services.example.com/ORG/arcgis/rest/services/Synthetic_Grid/FeatureServer/0`
  - ArcGIS username: `synthetic-viewer`
  - ArcGIS password: your password
  - Portal URL: `https://www.arcgis.com`; Filter (SQL where): `1=1`
- **Feature Group**: Feature group: `Synthetic Reforestation Grid`; Feature type: `Reforestation Grid`; Name field: `GridID`
- **Sync Options**: Dry run: on for the first run, then off; Parallel requests: `4`

**Result**:
- The first run's title reads `[Dry run] ArcGIS to EarthRanger Feature Sync`; the tiles show how many features would be created, updated and removed, and nothing is written
- After turning **Dry run** off, the title reads `ArcGIS to EarthRanger Feature Sync` and the map shows the cells in green
- A later run with changes in ArcGIS shows them under **Updated** and **Removed**; filter **Status** to `Failed` in the table to see what to retry

## Troubleshooting

### Common Issues and Solutions

#### ArcGIS sign-in fails
**Problem**: The run fails with "ArcGIS did not return a token" or "ArcGIS rejected the request".

**Solutions**:
- Check the **ArcGIS username** and **ArcGIS password** by signing in to ArcGIS in a browser
- If your organisation uses ArcGIS Enterprise, set **Portal URL** to your portal's address
- Accounts that only sign in through single sign-on (a "Sign in with…" button) can't be used. Ask your ArcGIS administrator for an ArcGIS account with a username and password

#### The layer URL is rejected
**Problem**: The run fails with "Expected a feature layer URL ending in /FeatureServer/<layer number>".

**Solutions**:
- Use the URL of the layer itself, not of the web map or the item page — it ends in `/FeatureServer/0` or another number
- Remove anything after the layer number, such as `/query`

#### The layer has no GlobalIDs
**Problem**: The run fails with "This layer has no GlobalID field".

**Solutions**:
- Ask the layer's owner to turn on GlobalIDs for the layer in ArcGIS. The workflow needs them to recognise features between runs

#### The download stops part-way
**Problem**: The run fails with "ArcGIS reported N features but returned M; refusing to sync a partial layer".

**Solutions**:
- Run the workflow again. ArcGIS sent back fewer features than the layer holds, and the workflow stops rather than delete features that only seemed to be missing

#### Two groups or types share a name
**Problem**: The run fails with "2 EarthRanger feature groups are named …" (or feature types).

**Solutions**:
- Rename one of them in the EarthRanger admin site so each name is unique, then run again

#### Nothing was deleted
**Problem**: Features removed from ArcGIS show as **Kept** instead of **Removed**.

**Solutions**:
- Set **Filter (SQL where)** back to `1=1`. Deletes only happen when the whole layer is read
- If ArcGIS returned no features at all, check the layer still has data. The workflow never empties a feature group because of an empty read

#### Some features failed
**Problem**: The **Issues** tile is above 0 and the title starts with ⚠.

**Solutions**:
- Read the **Error** column of the table; filter **Status** to `Failed`
- Run the workflow again. Everything that succeeded is already done, and the features that failed are tried again

#### Two features have the same name
**Problem**: Two features in EarthRanger share a name.

**Solutions**:
- The **Name field** has the same value on more than one ArcGIS feature. Matching uses GlobalIDs, so the sync is not affected
- Correct the value in ArcGIS, or pick a **Name field** whose values are all different; the next run renames the features

## Testing locally

The workflow installs the released `ecoscope-platform` and `ecoscope-workflows-ext-custom` packages, so it builds on any machine. After changing `spec.yaml`, recompile with `pixi run wt-compiler compile --spec spec.yaml --clobber --pkg-name-prefix ecoscope-workflows --results-env-var ECOSCOPE_WORKFLOWS_RESULTS --install`.

- **In Ecoscope Desktop:** import the repo folder (the parent of `ecoscope-workflows-esri-er-feature-sync-workflow/`) with the local-folder import.
- **Live checks** against a dev EarthRanger site (a named connection, `mep` below), using the compiled environment's Python.
  - `ecoscope-workflows-esri-er-feature-sync-workflow/.pixi/envs/default/bin/python .scripts/check_er_endpoints.py mep` syncs synthetic features through three runs into a throwaway group and type, then deletes them.
  - `ecoscope-workflows-esri-er-feature-sync-workflow/.pixi/envs/default/bin/python .scripts/check_arcgis_fetch.py <layer URL> [--where "<filter>"] [--er mep --round-trip]` reads a real layer, and with `--round-trip` writes it into a throwaway group, re-syncs expecting no changes, and deletes it. ArcGIS credentials come from `ARCGIS_USERNAME`, `ARCGIS_PASSWORD` and optionally `ARCGIS_PORTAL_URL`, never from arguments.
