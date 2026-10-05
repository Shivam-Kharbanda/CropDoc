"""Smart Crop Disease Detection backend package."""

# Runs first so the sibling `ml` package (`cropdoc`) is importable everywhere,
# whether or not `pip install -e ./ml` took effect.
from .core import bootstrap as _bootstrap  # noqa: F401

__version__ = "1.0.0"
