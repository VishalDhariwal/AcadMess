"""Export the public AcadMess landing page as a static site for Azure Static Web Apps."""

from __future__ import annotations

import argparse
import importlib
import json
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"

# Register lightweight package entries so importing acadmess.api.ui.pages_landing
# does not execute acadmess.api.__init__ (which pulls in the full FastAPI/MCP/DB app).
for pkg_name, pkg_dir in (
    ("acadmess", SRC / "acadmess"),
    ("acadmess.api", SRC / "acadmess" / "api"),
    ("acadmess.api.ui", SRC / "acadmess" / "api" / "ui"),
):
    if pkg_name not in sys.modules:
        mod = types.ModuleType(pkg_name)
        mod.__path__ = [str(pkg_dir)]
        sys.modules[pkg_name] = mod

pages_landing = importlib.import_module("acadmess.api.ui.pages_landing")

STATIC_WEB_APP_CONFIG = {
    "navigationFallback": {
        "rewrite": "/index.html",
    },
    "globalHeaders": {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "strict-origin-when-cross-origin",
    },
}


def export_site(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    html = pages_landing.render_public_landing_html()
    (out_dir / "index.html").write_text(html, encoding="utf-8")
    (out_dir / "staticwebapp.config.json").write_text(
        json.dumps(STATIC_WEB_APP_CONFIG, indent=2) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Export AcadMess landing page to static HTML.")
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "dist-site",
        help="Output directory for the static site (default: dist-site)",
    )
    args = parser.parse_args()
    export_site(args.out)
    print(f"Exported static landing site to {args.out}")


if __name__ == "__main__":
    main()
