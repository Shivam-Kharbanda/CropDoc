"""Make the sibling ``ml`` package importable.

The backend depends on ``cropdoc`` (the deep-learning core in ``../ml``).  The
documented way to provide it is::

    pip install -e ./ml

but that is easy to forget when cloning the project, and some setuptools /
Python combinations write an editable-install ``.pth`` file that is not picked
up (for example when the file is written without a trailing newline).  Rather
than fail at runtime with a bare ``ModuleNotFoundError``, this module locates
the package on disk and puts it on ``sys.path``.

Import it *before* anything that touches ``cropdoc``.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Optional

logger = logging.getLogger("cropdoc.bootstrap")

#: backend/app/core/bootstrap.py -> backend/app/core -> backend/app -> backend -> <project root>
PROJECT_ROOT = Path(__file__).resolve().parents[3]

#: Directories that may contain the ``cropdoc`` package, in priority order.
CANDIDATE_ROOTS = (
    PROJECT_ROOT / "ml",
    PROJECT_ROOT.parent / "ml",   # backend deployed one level deeper
    Path("/app/ml"),              # the path used inside the Docker image
)


def ensure_cropdoc_importable() -> Optional[Path]:
    """Return the directory added to ``sys.path``, or ``None`` if nothing was needed."""
    try:
        import cropdoc  # noqa: F401

        return None  # already importable - installed properly
    except ImportError:
        pass

    for root in CANDIDATE_ROOTS:
        if (root / "cropdoc" / "__init__.py").is_file():
            resolved = str(root.resolve())
            if resolved not in sys.path:
                sys.path.insert(0, resolved)
            logger.debug("Added %s to sys.path so 'cropdoc' can be imported.", resolved)
            return root.resolve()

    logger.warning(
        "The 'cropdoc' package could not be found. Install it with:  pip install -e ./ml\n"
        "Searched: %s",
        ", ".join(str(root) for root in CANDIDATE_ROOTS),
    )
    return None


#: Executed on import so simply importing this module is enough.
CROPDOC_PATH = ensure_cropdoc_importable()
