"""Install what the Home Assistant components used by the tests need.

pytest-homeassistant (see requirements_test.txt) brings Home Assistant itself
and, with its "bluetooth" extra, the Bluetooth libraries, but not the
requirements of the other built-in components this integration depends on
(the frontend, ...). This reads them from the component manifests and
installs them in the versions Home Assistant pins for itself.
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
