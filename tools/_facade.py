"""Shared helpers for the consolidated (facade) tool layout.

The Wwise MCP server originally exposed ~120 individual ``@mcp.tool()``
functions. To keep the tool count low (better tool-selection accuracy and
lower token cost for MCP clients), related operations are grouped behind a
small number of *facade* tools that dispatch by an ``action`` argument.

Design goals:
    - **Preserve every original description verbatim.** Each underlying
      operation stays a plain ``async`` function with its full, unchanged
      docstring. A facade's own description is *built by concatenating* those
      docstrings (see ``build_facade_doc``), so nothing is lost or paraphrased.
    - **Zero behavioural change.** The facade calls the original function with
      ``fn(**params)``; argument handling, WAAPI URIs and return shapes are
      identical to before.
    - **Rollback switch.** Set the environment variable
      ``WWISE_MCP_FLAT_TOOLS`` (to ``1``/``true``/``yes``/``on``) to restore the
      original flat layout: every underlying operation is registered as its own
      tool exactly as it used to be. Unset (default) => consolidated facades.
"""

from __future__ import annotations

import os
from typing import Any, Awaitable, Callable, Dict, Optional

from server import mcp


def flat_mode() -> bool:
    """True when the legacy one-tool-per-operation layout is requested."""
    return os.environ.get("WWISE_MCP_FLAT_TOOLS", "").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )


def build_facade_doc(header: str, actions: Dict[str, Callable[..., Any]]) -> str:
    """Assemble a facade docstring from the underlying functions' docstrings.

    The result is: the ``header`` text, a quick index of valid ``action``
    values, then each action's original docstring reproduced verbatim under a
    labelled separator. This keeps the model-visible documentation complete.
    """
    names = list(actions)
    parts = [
        header.strip("\n"),
        "",
        "Call one operation per invocation: pass its name as `action`, and put "
        "that operation's arguments in the `params` dict (keys are the argument "
        "names documented for that action below). Omit `params` for actions that "
        "take no arguments.",
        "",
        f"Valid `action` values ({len(names)}): " + ", ".join(names) + ".",
        "",
        "Each action's full documentation follows.",
        "",
    ]
    for name, fn in actions.items():
        doc = (fn.__doc__ or "").strip("\n")
        parts.append(f"════════════════════ action = \"{name}\" ════════════════════")
        parts.append(doc)
        parts.append("")
    return "\n".join(parts)


def register_facade(
    facade_fn: Callable[..., Awaitable[Any]],
    actions: Dict[str, Callable[..., Any]],
    *,
    header: str,
) -> None:
    """Register either the facade (default) or the flat set of tools.

    - Default: sets ``facade_fn.__doc__`` from ``header`` + the actions'
      docstrings, then registers ``facade_fn`` as a single MCP tool.
    - ``WWISE_MCP_FLAT_TOOLS`` set: registers every underlying function as its
      own MCP tool (original names + docstrings), reproducing the legacy layout.
    """
    if flat_mode():
        for fn in actions.values():
            mcp.tool()(fn)
    else:
        facade_fn.__doc__ = build_facade_doc(header, actions)
        mcp.tool()(facade_fn)


async def dispatch(
    actions: Dict[str, Callable[..., Awaitable[Any]]],
    action: str,
    params: Optional[Dict[str, Any]],
) -> Any:
    """Route ``action`` to its underlying function, called with ``**params``."""
    fn = actions.get(action)
    if fn is None:
        raise ValueError(
            f"Unknown action {action!r}. Valid actions: {sorted(actions)}."
        )
    kwargs = params or {}
    if not isinstance(kwargs, dict):
        raise TypeError(
            f"`params` must be a dict of the arguments for action {action!r}, "
            f"got {type(kwargs).__name__}."
        )
    return await fn(**kwargs)
