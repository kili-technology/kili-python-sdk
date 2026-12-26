"""Warnings reported at the line of the caller's code."""

import inspect
import warnings

_SDK = "kili."


def warn_caller(message: str, category: type[Warning] = UserWarning) -> None:
    """Warn at the line that called the SDK: the first frame that is not the SDK's.

    Python shows a `DeprecationWarning` by default only where it is reported in the code that
    runs as a script: one reported in a module of the SDK is never seen.
    """
    level = 1
    frame = inspect.currentframe()
    while frame is not None and str(frame.f_globals.get("__name__", "")).startswith(_SDK):
        frame = frame.f_back
        level += 1
    warnings.warn(message, category, stacklevel=level)
