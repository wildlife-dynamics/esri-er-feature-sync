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

The form has four sections. Only five things need filling in: the EarthRanger data source, the layer URL, the ArcGIS username and password, and the feature group.

### Basic Configuration

#### 1. EarthRanger
Chooses the EarthRanger server to sync into.

- **Data source** (required): One of the EarthRanger data sources you have set up in Ecoscope
  - Example: `er_test`

#### 2. ArcGIS layer
Chooses the ArcGIS layer to copy. The layer is only ever read — nothing in ArcGIS is changed.

- **Feature layer URL** (required): The layer's REST URL
  - Example: `https://services.example.com/ORG/arcgis/rest/services/Synthetic_Grid/FeatureServer/0`
  - Note: It must end in `/FeatureServer/` followed by the layer number
- **ArcGIS username** (required): The ArcGIS account used to read the layer
  - Example: `synthetic-viewer`
- **ArcGIS password** (required): That account's password
  - Note: Stored with this setup on the platform. A Viewer account is enough

#### 3. EarthRanger group
Chooses where the features go in EarthRanger and what they are called.

- **Feature group** (required): The EarthRanger feature group to sync into
  - Example: `Synthetic Reforestation Grid`
  - Note: Created if it doesn't exist. It must match the group's name exactly, including capitalization
- **Name field** (optional): The ArcGIS field whose value becomes each feature's name in EarthRanger
  - Default: blank — the layer's own display field (the field ArcGIS shows as the feature's label). If the layer has none, each feature is named by its GlobalID
  - Example: `GridID`
  - Note: Must be a field of the layer, spelled exactly as in ArcGIS. Choose a field with a different value for every feature
  - **Taking over an existing group?** If the group was synced before with a different name field, set **Name field** to that same field. Otherwise a blank Name field renames every feature to the display field, and every feature shows as **Updated** (changed: name) on the first run. A dry run shows this before anything is written

#### 4. Sync options
Decides whether this run writes to EarthRanger.

- **Dry run** (optional): Reports what would change without writing anything to EarthRanger
  - Default: on
  - Note: Check the dashboard of a dry run, then turn **Dry run** off and run again to write the changes
- **Feature type** (optional): The EarthRanger feature type given to new features
  - Default: blank — the type is named after the feature group
  - Example: `Reforestation Grid`
  - Note: Created if it doesn't exist. Features that already exist keep their type

### Advanced Configuration

These optional settings provide additional control over your workflow. In the app they sit under the "Advanced Configurations" accordion of their card.

#### Portal URL (ArcGIS layer)
Where your ArcGIS account signs in.

- **Portal URL**: ArcGIS Online, or the address of your ArcGIS Enterprise portal
  - Default: `https://www.arcgis.com`

#### Filter (SQL where) (ArcGIS layer)
Limits which ArcGIS features are synced.

- **Filter (SQL where)**: An ArcGIS query, for example `PlantingStatus = 'Planted'`
  - Default: `1=1` (every feature)
  - Note: Any other filter switches deletes off for that run, because a feature left out by the filter has not been removed from ArcGIS

#### Parallel requests (Sync options)
How fast the workflow writes to EarthRanger.

- **Parallel requests**: How many EarthRanger requests to run at once, from 1 to 16
  - Default: `4`

## Running the Workflow

Once you've configured all the settings:

1. **Review your configuration**
   - Double-check your data source, the **Feature layer URL** and the **Feature group** name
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

The dashboard's title is made automatically from the form and the results, so you can tell runs apart in the run list:

| Run | Title |
|---|---|
| Real, no problems | `ArcGIS → <feature group>` |
| Real, with problems | `⚠ ArcGIS → <feature group>` |
| Dry run | `[Dry run] ArcGIS → <feature group>` |
| Dry run, with problems | `[Dry run] ⚠ ArcGIS → <feature group>` |

A run with problems still finishes with "Success" — look for the ⚠ in the title. Genuine failures (a wrong ArcGIS login, EarthRanger unreachable) fail the run.

The dashboard has three parts:

#### Number tiles
- **Format**: Four tiles — **Added**, **Updated**, **Removed**, **Problems**
- **Features**:
  - On a dry run the first three read **To add**, **To update** and **To remove**
  - Removed counts features taken out of this group, whether deleted or just removed from the group (the table's **Reason** says which)
  - On a real run the first three count only writes that succeeded. A write that failed counts under **Problems**

#### Map
- **Format**: Interactive map on a satellite basemap, with a legend titled **Action**
- **Features**:
  - Every feature the run looked at, coloured by its Action: **Added** (green), **Updated** (blue), **Removed** (orange), **Problem** (yellow with a thick dark outline), and **No change / Not touched** (faint white)
  - Hover over a feature to see its **Feature**, **Action**, **Status**, **Reason** and any **Error**

#### Table
- **Format**: Interactive table, one row per feature, with sorting, filtering and download
- **Features**:
  - Columns: **Feature**, **Action**, **Status**, **Reason**, **Error**, **EarthRanger ID**, **ArcGIS GlobalID**
  - Problems come first, then Added, Updated, Removed, then the rest, A to Z within each
  - **Action** is `Added` / `To add`, `Updated` / `To update`, `Removed` / `To remove`, `No change`, `Not touched`, `Needs review` or `Kept`
  - **Status** is `ok` (written), `failed`, `skipped` (nothing to write), `dry_run` (would have been written) or `not_applied` (not attempted)
  - **Reason** says why, for example `new in ArcGIS`, `changed: name, attributes, shape`, `gone from ArcGIS; deleted`, `gone from ArcGIS; also in 2 other group(s)`, `drawn in EarthRanger`, `from another ArcGIS layer` or `matches ArcGIS`

#### What counts as a Problem
- A write that failed (**Status** `failed`)
- A feature that was **Kept** because ArcGIS returned no features at all — likely a fault at the source; the row reads **Needs review**
- A planned write that has no recorded result (**Status** `not_applied`)

Not a problem: a feature **Kept** because you set a **Filter (SQL where)**. That is your choice, and it would put ⚠ on every run of a filtered setup.

### How the Results Are Calculated

#### Matching features
Every feature the workflow creates in EarthRanger stores the ArcGIS layer it came from and its GlobalID in its attributes. On the next run, each ArcGIS feature is matched to the EarthRanger feature with the same layer and GlobalID. Features are never matched by name, so renaming one in ArcGIS updates the existing EarthRanger feature rather than creating a second one.

#### Added, Updated and No change
An ArcGIS feature with no match is **Added**. A matched feature is **Updated** when its name (from **Name field**), its attributes or its shape has changed in ArcGIS, and **No change** otherwise. All of the layer's fields are copied into the EarthRanger feature's attributes.

#### Removed and Kept
A feature in the group that came from this layer but is no longer in ArcGIS is **Removed**: deleted from EarthRanger, or — if it also belongs to another feature group — only taken out of this group, so the other group keeps it (`gone from ArcGIS; also in N other group(s)`). If the other groups can't be read, the feature is only taken out of this group, never deleted. Nothing is removed — those features are **Kept** — when a **Filter (SQL where)** was used, or when ArcGIS returned no features at all (the latter is a Problem).

#### Features the workflow never touches
Features drawn by hand in EarthRanger (`drawn in EarthRanger`) and features synced from a different ArcGIS layer (`from another ArcGIS layer`) are shown as **Not touched** and left exactly as they are, even if they are in the same feature group.

## Common Use Cases & Examples

Here are some typical scenarios and how to configure the workflow for each:

### Example 1: Sync a reforestation grid
**Goal**: Bring a grid of planting cells from ArcGIS into EarthRanger and keep it up to date — the workflow's default setup, submitted as-is.

**Configuration**:
- **EarthRanger**: Data source: `er_test`
- **ArcGIS layer**:
  - Feature layer URL: `https://services.example.com/ORG/arcgis/rest/services/Synthetic_Grid/FeatureServer/0`
  - ArcGIS username: `synthetic-viewer`
  - ArcGIS password: your password
  - Portal URL: `https://www.arcgis.com`; Filter (SQL where): `1=1`
- **EarthRanger group**: Feature group: `Synthetic Reforestation Grid`; Name field: `GridID`
- **Sync options**: Dry run: on for the first run, then off; Feature type: blank (named `Synthetic Reforestation Grid`); Parallel requests: `4`

**Result**:
- The first run's title reads `[Dry run] ArcGIS → Synthetic Reforestation Grid`, and the tiles show **To add** with the number of cells; nothing is written
- After turning **Dry run** off, the title reads `ArcGIS → Synthetic Reforestation Grid`, the tiles show **Added** and the map shows the cells in green
- A later run with changes in ArcGIS shows them under **Updated** and **Removed**; filter **Status** to `failed` in the table to see what to retry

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
**Problem**: The **Problems** tile is above 0 and the title starts with ⚠.

**Solutions**:
- Read the **Error** column of the table; filter **Status** to `failed`
- Run the workflow again. Everything that succeeded is already done, and the features that failed are tried again

#### Two features have the same name
**Problem**: Two features in EarthRanger share a name.

**Solutions**:
- The **Name field** (or the layer's display field, if blank) has the same value on more than one ArcGIS feature. Matching uses GlobalIDs, so the sync is not affected
- Correct the value in ArcGIS, or pick a **Name field** whose values are all different; the next run renames the features

## Testing locally

Until the ecoscope and task-library changes are released, the compiled workflow installs both from local editable branches (absolute paths in `spec.yaml`), so it only builds on the machine that has them.

- **In Ecoscope Desktop:** import the repo folder (the parent of `ecoscope-workflows-esri-er-feature-sync-workflow/`) with the local-folder import.
- **Live checks** against a dev EarthRanger site (a named connection, `mep` below), using the compiled environment's Python. Do not use `pixi run` on the compiled manifest: it re-syncs and drops the editable installs.
  - `ecoscope-workflows-esri-er-feature-sync-workflow/.pixi/envs/default/bin/python .scripts/check_er_endpoints.py mep` syncs synthetic features through three runs into a throwaway group and type, then deletes them.
  - `ecoscope-workflows-esri-er-feature-sync-workflow/.pixi/envs/default/bin/python .scripts/check_arcgis_fetch.py <layer URL> [--where "<filter>"] [--er mep --round-trip]` reads a real layer, and with `--round-trip` writes it into a throwaway group, re-syncs expecting no changes, and deletes it. ArcGIS credentials come from `ARCGIS_USERNAME`, `ARCGIS_PASSWORD` and optionally `ARCGIS_PORTAL_URL`, never from arguments.
