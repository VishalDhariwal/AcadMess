"""Public landing page tests for the simplified single-CTA open-source UI."""

from pathlib import Path

from fastapi.testclient import TestClient

from acadmess.api.app import create_app
from acadmess.api.deps import ApiContainer
from acadmess.api.ui.landing_styles import LANDING_STYLES
from acadmess.config import Settings


def test_landing_page_works_in_local_mode_with_single_get_started_cta(tmp_path: Path) -> None:
    cfg = Settings(
        deployment_mode="local",
        env_mode="dev",
        session_secret="a1b2c3d4e5f60718293a4b5c6d7e8f90",
        database_url="postgresql+psycopg://acadmess:a1b2c3d4e5f60718293a4b5c6d7e8f90@localhost:5433/acadmess",
        storage_root=tmp_path / "storage",
        render_tmp_dir=tmp_path / "render_tmp",
    )
    container = ApiContainer(settings=cfg)

    def _db_forbidden():
        raise AssertionError("Landing page must not query the database.")

    container.session_provider = _db_forbidden
    app = create_app(container=container, mount_mcp=False)
    client = TestClient(app)

    res = client.get("/")
    assert res.status_code == 200
    assert 'href="/app">Get Started' in res.text
    assert 'href="/login"' not in res.text
    assert 'href="/signup"' not in res.text
    assert 'href="/logout"' not in res.text
    assert 'href="/local"' not in res.text
    assert "For Universities" not in res.text
    assert "https://github.com/VishalDhariwal/AcadMess" in res.text
    assert LANDING_STYLES[:40] in res.text
