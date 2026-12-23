"""Export the public AcadMess landing page as a static site for Azure Static Web Apps."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from acadmess.api.ui.pages_landing import render_public_landing_html  # noqa: E402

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
    html = render_public_landing_html()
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
