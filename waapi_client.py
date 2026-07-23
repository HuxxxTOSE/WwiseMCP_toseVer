"""Persistent WAAPI connection facade.

Public surface is kept identical to the original WwiseMCP_SourceCode module so
all existing MCP tools (~116) keep working unchanged:

    waapi_client.call(procedure, args=None, options=None)

Internally, calls are now routed through ``wwise_session`` — a robust,
thread-safe dispatcher (ported from Wwise-MCP-1.0) that adds reconnection,
backpressure, configurable timeouts, and *scheduling* (``due_in`` /
fire-and-forget) used by the new runtime-performance tools.
"""

from typing import Optional
import atexit

import wwise_session
from waapi_errors import WaapiError


def getClient():
    """Backwards-compat shim. Ensures the session is connected."""
    if not wwise_session.is_connected():
        wwise_session.connect()
    return wwise_session


def closeClient():
    if wwise_session.is_connected():
        wwise_session.disconnect()


def call(
    procedure: str,
    args: Optional[dict] = None,
    options: Optional[dict] = None,
    *,
    due_in: Optional[float] = None,
    wait: bool = True,
    timeout: Optional[float] = None,
) -> dict:
    """Call a WAAPI procedure.

    Preserves the original argument-normalization behaviour (drops ``None``
    values; when both ``args`` and ``options`` are present, ``options`` is
    nested under ``args["options"]``), then routes through the dispatcher.

    Extra keyword-only params (ignored by legacy tools, used by runtime tools):
        - due_in: schedule the call this many seconds in the future.
        - wait: if False, fire-and-forget (returns None immediately).
        - timeout: override the default reply timeout (seconds).
    """
    try:
        if args:
            args = {k: v for k, v in args.items() if v is not None}
        if options:
            options = {k: v for k, v in options.items() if v is not None}

        # Reproduce the original call shapes.
        final_args: Optional[dict]
        final_options: Optional[dict]
        if args and options:
            final_args = dict(args)
            final_args["options"] = options
            final_options = None
        elif args:
            final_args = args
            final_options = None
        elif options:
            final_args = None
            final_options = options
        else:
            final_args = None
            final_options = None

        result = wwise_session.waapi_call(
            procedure,
            final_args,
            final_options,
            due_in=due_in,
            wait=wait,
            timeout=timeout,
        )
        if not wait:
            return {}
        return result if result is not None else {}
    except WaapiError:
        # Already a structured WAAPI-layer error; let it propagate as-is.
        raise
    except Exception as e:
        raise ConnectionError(
            f"Cannot connect to Wwise. Ensure Wwise is running with WAAPI enabled "
            f"(Project > User Preferences > Enable Wwise Authoring API): {e}"
        )


atexit.register(closeClient)
