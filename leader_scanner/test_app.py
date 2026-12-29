import os

import pytest

st_testing = pytest.importorskip("streamlit.testing.v1")


def test_app_demo_flow_has_no_exception():
    path = os.path.join(os.path.dirname(__file__), "app.py")
    at = st_testing.AppTest.from_file(path, default_timeout=60).run()
    assert not at.exception
    at.sidebar.toggle[0].set_value(True).run()
    at.sidebar.button[0].click().run()
    assert not at.exception
    assert [t.label for t in at.tabs][0].startswith("①")
    assert len(at.dataframe) >= 2
