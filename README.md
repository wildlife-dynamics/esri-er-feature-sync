# Esri to EarthRanger Feature Sync Workflow

## Introduction

This workflow helps you to keep an **EarthRanger** feature group in step with an **ArcGIS** feature layer. Each run copies the layer's features into the group, and running it again later only brings across what has changed since.

**What this workflow does:**
- Downloads every feature from an **ArcGIS** feature layer — it only reads from ArcGIS and never changes anything there
- Reads the features already in your **EarthRanger** feature group
- Matches the two by each feature's ArcGIS GlobalID, and works out which features are new, which have changed, and which have been removed from ArcGIS
- Creates, updates and deletes features in EarthRanger to match — or, with **Dry run** on, only reports what it would do
- Creates a dashboard with a summary, a map and a table of every change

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

### Basic Configuration

#### 1. Workflow Details
Names this run so you can tell it apart from others in your workflow list.

- **Workflow Name** (required): A name for this run
  - Example: `Esri to EarthRanger Feature Sync`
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
- **ArcGIS password** (required): That account's password
  - Note: It is saved with this run's settings on this computer. A Viewer account is enough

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

#### 5. Sync Options
Decides whether this run writes to EarthRanger.

- **Dry run** (optional): Reports what would change without writing anything to EarthRanger
  - Default: off
  - Note: Run once with **Dry run** on to check every change before anything is written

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
   - Double-check your data source, the **Feature layer URL** and the **Feature group** name
   - For a first run, or a new layer, turn **Dry run** on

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

The workflow creates an interactive dashboard with 3 main visualizations:

#### Sync Summary
- **Format**: Text
- **Features**:
  - The feature group's name, then a count of features for each outcome: Created, Updated, Deleted, Removed from group, Unchanged, Kept (not deleted), Skipped — made in EarthRanger, Skipped — from another layer
  - The number of writes that **Failed**, and the first 10 failures with their error
  - A "Dry run — nothing was written" note when **Dry run** was on

#### Synced Features
- **Format**: Interactive map
- **Features**:
  - Every feature the run looked at, coloured by its outcome, with a legend
  - Hover over a feature to see its name, outcome, status, reason and any error

#### Changes
- **Format**: Interactive table, one row per feature, with sorting, filtering and download
- **Features**:
  - Columns: `name`, `action_label` (the outcome), `status`, `reason`, `error`, `er_id` (the EarthRanger feature ID), `esri_globalid` (the ArcGIS GlobalID)
  - `status` is `ok` (written), `failed`, `skipped` (nothing to write), `dry_run` (would have been written) or `not_applied` (not attempted)
  - `reason` says why, for example `new in ArcGIS` or `changed: attributes`

### How the Results Are Calculated

#### Matching features
Every feature the workflow creates in EarthRanger stores the ArcGIS layer it came from and its GlobalID in its attributes. On the next run, each ArcGIS feature is matched to the EarthRanger feature with the same layer and GlobalID. Features are never matched by name, so renaming one in ArcGIS updates the existing EarthRanger feature rather than creating a second one.

#### Created, Updated and Unchanged
An ArcGIS feature with no match is **Created**. A matched feature is **Updated** when its name (from **Name field**), its attributes or its shape has changed in ArcGIS, and **Unchanged** otherwise. All of the layer's fields are copied into the EarthRanger feature's attributes.

#### Deleted, Removed from group and Kept
A feature in the group that came from this layer but is no longer in ArcGIS is **Deleted** from EarthRanger. If it also belongs to another feature group it is only **Removed from group**, so the other group keeps it. Nothing is deleted — those features are **Kept (not deleted)** — when a **Filter (SQL where)** was used, or when ArcGIS returned no features at all.

#### Features the workflow never touches
Features drawn by hand in EarthRanger (**Skipped — made in EarthRanger**) and features synced from a different ArcGIS layer (**Skipped — from another layer**) are left exactly as they are, even if they are in the same feature group.

## Common Use Cases & Examples

Here are some typical scenarios and how to configure the workflow for each:

### Example 1: Sync a reforestation grid
**Goal**: Bring a grid of planting cells from ArcGIS into EarthRanger and keep it up to date — the workflow's default setup, submitted as-is.

**Configuration**:
- **Workflow Details**: Workflow Name: `Esri to EarthRanger Feature Sync`
- **Data Source**: Data Source: `er_test`
- **ArcGIS Source**:
  - Feature layer URL: `https://services.example.com/ORG/arcgis/rest/services/Synthetic_Grid/FeatureServer/0`
  - ArcGIS username: `synthetic-viewer`
  - ArcGIS password: your password
  - Portal URL: `https://www.arcgis.com`; Filter (SQL where): `1=1`
- **Feature Group**: Feature group: `Synthetic Reforestation Grid`; Feature type: `Reforestation Grid`; Name field: `GridID`
- **Sync Options**: Dry run: off; Parallel requests: `4`

**Result**:
- **Sync Summary** lists, for the sample data: 1 Created, 1 Updated, 1 Removed from group, 4 Unchanged, 1 Skipped — made in EarthRanger, 1 Skipped — from another layer, and 1 Failed, with its error
- **Synced Features** shows the 9 grid cells coloured by outcome
- **Changes** has one row per cell; filter `status` to `failed` to see what to retry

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
**Problem**: Features removed from ArcGIS show as **Kept (not deleted)** instead of **Deleted**.

**Solutions**:
- Set **Filter (SQL where)** back to `1=1`. Deletes only happen when the whole layer is read
- If ArcGIS returned no features at all, check the layer still has data. The workflow never empties a feature group because of an empty read

#### Some features failed
**Problem**: **Sync Summary** shows a **Failed** count.

**Solutions**:
- Read the error in **Sync Summary** or the `error` column of **Changes**
- Run the workflow again. Everything that succeeded is already done, and the features that failed are tried again

#### Two features have the same name
**Problem**: Two features in EarthRanger share a name.

**Solutions**:
- The **Name field** has the same value on more than one ArcGIS feature. Matching uses GlobalIDs, so the sync is not affected
- Correct the value in ArcGIS, or pick a **Name field** whose values are all different; the next run renames the features
