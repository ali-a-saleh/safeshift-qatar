"""Write the API's OpenAPI description to stdout, so the web app can generate its types.

python -m safeshift.api.openapi_export > ../web/openapi.json
"""

from __future__ import annotations

import json
import sys

from safeshift.api.main import create_app


def main() -> None:
    json.dump(create_app().openapi(), sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
