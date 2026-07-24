from __future__ import annotations

import site
import sys
from pathlib import Path


def ensure_user_site() -> None:
    project_deps = Path(__file__).resolve().parent.parent / ".deps"
    if project_deps.exists():
        deps_path = str(project_deps)
        if deps_path not in sys.path:
            sys.path.insert(0, deps_path)

    user_site = site.getusersitepackages()
    if user_site and user_site not in sys.path:
        sys.path.append(user_site)
