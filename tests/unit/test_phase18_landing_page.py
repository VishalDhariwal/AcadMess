"""Public landing page and portal route separation tests."""

import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from acadmess.api.app import create_app
from acadmess.api.ui.landing_styles import LANDING_STYLES
from acadmess.api.ui.pages_landing import _render_landing_page
from acadmess.auth.admin_sessions import ADMIN_COOKIE_NAME, create_admin_session_token
from tests.unit.test_phase15_unified_portal import _build_portal_env


def _portal_app(tmp_path: Path):
    app, state = _build_portal_env(tmp_path)
    container = app.state.container
    container.settings = container.settings.model_copy(
        update={"api_bearer_token": "landing-test-token", "protect_ui": True}
    )
    return create_app(container=container, mount_mcp=False), container, state


def test_public_landing_is_database_free_and_ignores_bearer_ui_protection(
    tmp_path: Path,
) -> None:
    app, container, _state = _portal_app(tmp_path)

    def _database_access_forbidden():
        raise AssertionError("The public landing page must not query the database.")

    container.session_provider = _database_access_forbidden
    client = TestClient(app)

    public = client.get("/")
    assert public.status_code == 200
    assert 'href="/login">Login</a>' in public.text
    assert "Get Started Free" in public.text
    assert "https://github.com/VishalDhariwal/AcadMess" in public.text
    assert "https://github.com/VishalDhariwal/AcadMess/issues/new" in public.text
    assert "Private Workspace Secret" not in public.text
    assert "private-subject-secret" not in public.text
    assert "private-document-secret.pdf" not in public.text

    token = create_admin_session_token(
        user_id=uuid.uuid4(), role="personal", secret=container.settings.session_secret
    )
    client.cookies.set(ADMIN_COOKIE_NAME, token)
    authenticated = client.get("/")
    assert authenticated.status_code == 200
    assert 'href="/app">Open Dashboard' in authenticated.text
    nav = authenticated.text.split("</header>", maxsplit=1)[0]
    assert 'href="/signup">Get Started' not in nav

    client.cookies.delete(ADMIN_COOKIE_NAME)
    dashboard = client.get("/app", follow_redirects=False)
    assert dashboard.status_code == 303
    assert dashboard.headers["location"] == "/login?next=%2Fapp"


def test_auth_success_defaults_and_explicit_next_redirects(tmp_path: Path) -> None:
    app, _container, _state = _portal_app(tmp_path)
    client = TestClient(app)

    assert 'class="brand" href="/"' in client.get("/login").text
    assert 'name="next" value="/app"' in client.get("/login").text
    assert 'class="brand" href="/"' in client.get("/signup").text
    assert 'name="next" value="/app"' in client.get("/signup").text

    default_signup = client.post(
        "/signup",
        data={
            "full_name": "Landing Test User",
            "email": "landing-default@example.com",
            "password": "password123",
        },
        follow_redirects=False,
    )
    assert default_signup.status_code == 303
    assert default_signup.headers["location"] == "/app"

    client.get("/logout", follow_redirects=False)
    default_login = client.post(
        "/login",
        data={"email": "landing-default@example.com", "password": "password123"},
        follow_redirects=False,
    )
    assert default_login.status_code == 303
    assert default_login.headers["location"] == "/app"

    client.get("/logout", follow_redirects=False)
    explicit_login = client.post(
        "/login",
        data={
            "email": "landing-default@example.com",
            "password": "password123",
            "next": "/ui/materials",
        },
        follow_redirects=False,
    )
    assert explicit_login.status_code == 303
    assert explicit_login.headers["location"] == "/ui/materials"

    explicit_signup = client.post(
        "/signup",
        data={
            "full_name": "Landing Next User",
            "email": "landing-next@example.com",
            "password": "password123",
            "next": "/ui/subjects",
        },
        follow_redirects=False,
    )
    assert explicit_signup.status_code == 303
    assert explicit_signup.headers["location"] == "/ui/subjects"


def test_legacy_dashboard_redirects_preserve_ui_subroutes(tmp_path: Path) -> None:
    app, _container, _state = _portal_app(tmp_path)
    client = TestClient(app)

    for path in ("/ui", "/dashboard"):
        response = client.get(path, follow_redirects=False)
        assert response.status_code == 302
        assert response.headers["location"] == "/app"

    assert client.get("/ui/subjects").status_code == 401


def test_motion_markup_is_progressive_and_has_responsive_reduced_motion_rules() -> None:
    page = _render_landing_page(False)

    assert 'id="lp-page-progress"' in page
    assert 'data-reveal="from-right"' in page
    assert 'data-reveal="from-left"' in page
    assert all(f'data-panel="{index}"' in page for index in range(3))
    assert "hidden>" not in page
    assert "lp-step-tab" in page
    assert "prefers-reduced-motion: reduce" in LANDING_STYLES
    assert "max-width: 860px" in LANDING_STYLES
    assert "max-width: 600px" in LANDING_STYLES
    assert ".lp-hero::before" in LANDING_STYLES
    assert '.lp-section[aria-labelledby="problem-title"]::before' in LANDING_STYLES
    assert ".lp-timeline::before" in LANDING_STYLES
    assert ".lp-cap-layout::before" in LANDING_STYLES
    assert ".lp-about-illustration::before" in LANDING_STYLES
    assert ".lp-final-cta::before" in LANDING_STYLES
    assert "pointer-events: none" in LANDING_STYLES
