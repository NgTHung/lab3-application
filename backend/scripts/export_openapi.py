"""Write the API contract to contracts/openapi.json (run after editing schemas.py)."""

import json

from app.config import BACKEND_DIR, Settings
from app.main import create_app

OUT = BACKEND_DIR.parent / "contracts" / "openapi.json"


def main() -> None:
    spec = create_app(Settings(mock=True)).openapi()
    OUT.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
