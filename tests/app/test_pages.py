"""Every page of the Streamlit app runs without an exception, opened through the router."""

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = Path(__file__).resolve().parents[2] / "app"
PAGES = sorted((APP / "pages").glob("*.py"))


def test_router_opens_overview():
    at = AppTest.from_file(str(APP / "Home.py"), default_timeout=180).run()
    assert not at.exception, [e.value for e in at.exception]


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.stem)
def test_page_runs(page):
    at = AppTest.from_file(str(APP / "Home.py"), default_timeout=180).run()
    at.switch_page(f"pages/{page.name}").run()
    assert not at.exception, [e.value for e in at.exception]
