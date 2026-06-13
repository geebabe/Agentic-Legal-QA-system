"""Terminal tracing for the L-MARS agent pipeline."""

import sys

# ANSI colours (degrade gracefully when stdout is not a TTY)
_USE_COLOR = sys.stderr.isatty()

_COLORS = {
    "cyan":    "\033[36m",
    "yellow":  "\033[33m",
    "green":   "\033[32m",
    "magenta": "\033[35m",
    "blue":    "\033[34m",
    "reset":   "\033[0m",
    "bold":    "\033[1m",
    "dim":     "\033[2m",
}

_AGENT_COLOR = {
    "Query":   "cyan",
    "Search":  "yellow",
    "Judge":   "magenta",
    "Summary": "green",
    "Router":  "blue",
}


def _c(text: str, *codes: str) -> str:
    if not _USE_COLOR:
        return text
    prefix = "".join(_COLORS[c] for c in codes if c in _COLORS)
    return f"{prefix}{text}{_COLORS['reset']}"


def step(agent: str, msg: str) -> None:
    """Print an agent step header to stderr."""
    color = _AGENT_COLOR.get(agent, "reset")
    label = _c(f"[{agent}]", color, "bold")
    print(f"{label} {msg}", file=sys.stderr)


def detail(msg: str) -> None:
    """Print an indented detail line to stderr."""
    print(_c(f"  → {msg}", "dim"), file=sys.stderr)
