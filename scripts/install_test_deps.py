"""Install what the Home Assistant components used by the tests need.

pytest-homeassistant-custom-component brings Home Assistant itself, but not
the requirements of the built-in components this integration depends on
(Bluetooth, the frontend, ...). This reads them from the component manifests
and installs them with Home Assistant's own version constraints.
"""

import json
from pathlib import Path
import subprocess
import sys

import homeassistant

ROOT = Path(homeassistant.__file__).parent
START = ["bluetooth", "bluetooth_adapters", "frontend", "panel_custom", "automation"]


def main() -> None:
    seen: set[str] = set()
    todo = list(START)
    requirements: set[str] = set()
    while todo:
        domain = todo.pop()
        if domain in seen:
            continue
        seen.add(domain)
        manifest_path = ROOT / "components" / domain / "manifest.json"
        if not manifest_path.exists():
            continue
        manifest = json.loads(manifest_path.read_text())
        requirements.update(manifest.get("requirements", []))
        todo.extend(manifest.get("dependencies", []))
        todo.extend(manifest.get("after_dependencies", []))
    command = [
        "uv" if "--uv" in sys.argv else sys.executable,
        *(["pip", "install", "--python", sys.executable] if "--uv" in sys.argv else ["-m", "pip", "install"]),
        "-c",
        str(ROOT / "package_constraints.txt"),
        *sorted(requirements),
    ]
    print(" ".join(command))
    subprocess.check_call(command)


if __name__ == "__main__":
    main()
