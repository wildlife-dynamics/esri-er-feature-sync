# Development

- `spec.yaml`, `layout.json`, `test-cases.yaml`: the workflow, its dashboard layout and its test cases
- `ecoscope-workflows-esri-er-feature-sync-workflow/`: the compiled workflow (don't edit by hand)
- Tasks come from the released `ecoscope-platform` and [`ecoscope-workflows-ext-custom`](https://github.com/wildlife-dynamics/ecoscope-workflow-task-library) packages, so the workflow builds on any machine

## Recompile

After changing `spec.yaml`:

```bash
pixi run wt-compiler compile --spec spec.yaml --clobber --pkg-name-prefix ecoscope-workflows --results-env-var ECOSCOPE_WORKFLOWS_RESULTS --install
```

## Try it

- **In Ecoscope Desktop:** import this repo's folder (the parent of `ecoscope-workflows-esri-er-feature-sync-workflow/`) with the local-folder import.
- **Live checks** against a dev EarthRanger site (a named connection, `mep` below), with the compiled environment's Python:
  - `ecoscope-workflows-esri-er-feature-sync-workflow/.pixi/envs/default/bin/python .scripts/check_er_endpoints.py mep` syncs synthetic features through three runs into a throwaway group and type, then deletes them.
  - `ecoscope-workflows-esri-er-feature-sync-workflow/.pixi/envs/default/bin/python .scripts/check_arcgis_fetch.py <layer URL> [--where "<filter>"] [--er mep --round-trip]` reads a real layer. With `--round-trip` it writes the layer into a throwaway group, re-syncs expecting no changes, and deletes it. ArcGIS credentials come from `ARCGIS_USERNAME`, `ARCGIS_PASSWORD` and optionally `ARCGIS_PORTAL_URL`, never from arguments.

## README diagrams

`docs/images/*.svg` are exported from the matching `*.excalidraw` files. To change one, open the `.excalidraw` file at [excalidraw.com](https://excalidraw.com), edit it, and export it as SVG with "Embed scene" off.
