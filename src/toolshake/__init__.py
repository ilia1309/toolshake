"""Tree-shaking for LLM tool outputs."""

from .lock import Lock, ToolRule
from .shaker import Shaker

__version__ = "0.1.0"
__all__ = ["Lock", "Shaker", "ToolRule", "__version__"]
