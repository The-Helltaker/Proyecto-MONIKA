"""Shared plotting helpers for Módulo A figures.

Figure *banner* titles (e.g. "Figura N — ...") are convenient during
development but redundant in the paper, where the LaTeX ``\\caption``
already labels each figure and uses its own numbering. They are toggled
with the ``MONIKA_FIG_TITLES`` environment variable::

    MONIKA_FIG_TITLES=0      # paper-ready: no banner titles
    (unset, or =1)           # development: banner titles shown (default)

Only the top-level banner routed through :func:`fig_title` is governed
by the flag. Per-panel labels set directly with ``ax.set_title(...)``
(e.g. "Por idioma") are kept, since the LaTeX caption cannot label
individual subplots.
"""
import os

from matplotlib.axes import Axes
from matplotlib.figure import Figure

_FALSEY = {"0", "false", "no", "off", ""}


def titles_on() -> bool:
    """Return ``True`` unless ``MONIKA_FIG_TITLES`` is set to a falsey value.

    Read at call time so notebooks can set ``os.environ`` before plotting.
    """
    return os.environ.get("MONIKA_FIG_TITLES", "1").strip().lower() not in _FALSEY


def fig_title(target, text, **kwargs):
    """Apply a banner title to a ``Figure`` (suptitle) or ``Axes`` (set_title).

    No-op when titles are disabled, so paper figures regenerate without the
    redundant "Figura N" banner. ``kwargs`` are forwarded to the underlying
    matplotlib call (e.g. ``fontsize``).
    """
    if not titles_on():
        return
    if isinstance(target, Figure):
        target.suptitle(text, **kwargs)
    elif isinstance(target, Axes):
        target.set_title(text, **kwargs)
    else:
        raise TypeError(
            f"fig_title expects a Figure or Axes, got {type(target)!r}")
