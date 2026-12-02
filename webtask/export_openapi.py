"""Export FastAPI's OpenAPI schema and a standalone Swagger UI page to doc/.

Run from the project root:

    python -m webtask.export_openapi
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from webtask.app.main import app  # noqa: E402

DOC_DIR = ROOT / "doc"
SWAGGER_VERSION = "5.17.14"

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} - API 文档</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@{version}/swagger-ui.css">
<style>body {{ margin: 0; }}</style>
</head>
<body>
<div id="swagger-ui"></div>
<script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@{version}/swagger-ui-bundle.js"></script>
<script>
const spec = {spec};
window.onload = () => {{
  SwaggerUIBundle({{
    spec,
    dom_id: "#swagger-ui",
    deepLinking: true,
    presets: [SwaggerUIBundle.presets.apis],
    layout: "BaseLayout"
  }});
}};
</script>
</body>
</html>
"""


def main() -> int:
    DOC_DIR.mkdir(parents=True, exist_ok=True)

    spec = app.openapi()
    spec_json = json.dumps(spec, ensure_ascii=False, indent=2) + "\n"
    spec_path = DOC_DIR / "openapi.json"
    spec_path.write_text(spec_json, encoding="utf-8")

    # Embed the spec so api.html also works when opened directly via file://.
    embedded = json.dumps(spec, ensure_ascii=False).replace("</", "<\\/")
    html = HTML_TEMPLATE.format(
        title=spec.get("info", {}).get("title", "API"),
        version=SWAGGER_VERSION,
        spec=embedded,
    )
    html_path = DOC_DIR / "api.html"
    html_path.write_text(html, encoding="utf-8")

    print(f"已生成: {spec_path}")
    print(f"已生成: {html_path}")
    print(f"接口路径数: {len(spec.get('paths', {}))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
