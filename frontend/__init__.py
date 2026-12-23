"""EmsalAI frontend paketi."""
import os
import sys

_FRONTEND_DIR = os.path.dirname(os.path.abspath(__file__))
_BACKEND_DIR = os.path.join(os.path.dirname(_FRONTEND_DIR), "backend")
for _d in (_BACKEND_DIR, _FRONTEND_DIR):
    if _d not in sys.path:
        sys.path.insert(0, _d)
