"""The packaged mock-io fixtures load the way the mock runner loads them, shaped like the real returns."""

import pytest
from wt_task.testing import create_func_magicmock

from esri_er_sync_tasks.tasks._columns import ESRI_EDIT_DATE, ESRI_FILTERED, ESRI_GLOBALID, ESRI_SOURCE
from esri_er_sync_tasks.tasks._earthranger import APPLY_COLUMNS, EXISTING_COLUMNS

ANCHOR = "esri_er_sync_tasks.tasks"


@pytest.mark.parametrize(
    "func_name, columns, geo",
    [
        ("fetch_arcgis_features", ["GridID", ESRI_SOURCE, ESRI_GLOBALID, ESRI_EDIT_DATE, ESRI_FILTERED, "geometry"], True),
        ("get_er_feature_group_features", EXISTING_COLUMNS + ["geometry"], True),
        ("apply_feature_sync", APPLY_COLUMNS, False),
    ],
)
def test_fixture_shape(func_name: str, columns: list[str], geo: bool) -> None:
    frame = create_func_magicmock(ANCHOR, func_name)()

    assert set(columns) <= set(frame.columns)
    assert len(frame) > 0
    assert hasattr(frame, "geometry") == geo
    if geo:
        assert frame.crs.to_epsg() == 4326
