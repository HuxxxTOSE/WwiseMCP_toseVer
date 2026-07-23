"""
WAAPI Session — robust single-session connection layer.

Ported and adapted from Wwise-MCP-1.0 (bilkentaudiodev), combined into the
WwiseMCP_SourceCode tool surface. Provides a thread-safe, self-healing WAAPI
connection with a timed priority queue so that calls can be scheduled in the
future (``due_in``) or fired without waiting for a reply (``wait=False``).

Design goals for this merged (dev) build:
- Keep a *stable* low-level entry point (``waapi_call``) that the thin
  ``waapi_client.call()`` facade wraps, so all ~116 existing MCP tools keep
  working unchanged.
- Lazily auto-connect on first use (SourceCode never required an explicit
  connect step), while still supporting explicit reconnect.
- Configurable URL / timeout via environment variables.

Not suitable for multi-tenant use or connecting to multiple Wwise instances.
"""

from __future__ import annotations

import os
import heapq
import queue
import threading
import time
import logging
from typing import Optional, TypedDict

from waapi import WaapiClient

from waapi_errors import (
    WaapiNotConnectedError,
    WaapiReconnectingError,
    WaapiDispatcherError,
    WaapiQueueFullError,
    WaapiTimeoutError,
)

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------- #
# Configuration (overridable via environment)
# --------------------------------------------------------------------------- #
# If unset, WaapiClient() uses the waapi-client library default (ws://127.0.0.1:8080/waapi).
_URL: Optional[str] = os.environ.get("WWISE_WAAPI_URL") or None
# Generous default so slow ops (soundbank generation, profiler capture) don't
# spuriously time out — Wwise-MCP-1.0's original 1.0s was far too aggressive.
_DEFAULT_TIMEOUT = float(os.environ.get("WWISE_WAAPI_TIMEOUT", "60.0"))
_DISPATCHER_SHUTDOWN_TIMEOUT = 2.0
_QUEUE_CHECK_INTERVAL = 0.1
_MAX_QUEUE_SIZE = 100_000

# --------------------------------------------------------------------------- #
# Module-level state
# --------------------------------------------------------------------------- #
_client: Optional[WaapiClient] = None
_dispatcher: "Optional[WaapiDispatcher]" = None
_lock = threading.Lock()
_reconnecting = False


def _new_client() -> WaapiClient:
    if _URL:
        return WaapiClient(_URL, allow_exception=True)
    return WaapiClient(allow_exception=True)


def waapi_call(
    uri: str,
    args: dict | None = None,
    options: dict | None = None,
    *,
    due_in: float | None = None,   # seconds from now (None = ASAP)
    wait: bool = True,             # wait for result vs fire-and-forget
    timeout: float | None = None,
):
    """Thread-safe WAAPI call routed through the dispatcher thread.

    - Lazily connects on first use.
    - ``due_in`` schedules the call that many seconds in the future.
    - ``wait=False`` returns immediately (fire-and-forget) — useful for
      scheduled runtime playback where we don't need the reply.
    """
    if due_in is not None and due_in < 0.0:
        raise ValueError("due_in cannot be negative; pass a value >= 0.0.")

    timeout = _DEFAULT_TIMEOUT if timeout is None else timeout

    global _client, _dispatcher, _reconnecting

    with _lock:
        if _reconnecting:
            raise WaapiReconnectingError("WAAPI is reconnecting. Please retry in a moment.")
        need_connect = _client is None or _dispatcher is None or not _dispatcher.is_alive()

    # Lazy auto-connect (outside the lock, connect() takes its own lock)
    if need_connect:
        connect()

    with _lock:
        if _client is None or _dispatcher is None:
            raise WaapiNotConnectedError("WAAPI not connected. Call connect() first.")
        dispatcher = _dispatcher
        if not dispatcher.is_alive():
            raise WaapiDispatcherError("WAAPI dispatcher not running. Call connect() to restart.")
        is_dispatcher_thread = dispatcher.is_dispatcher_thread()

    if is_dispatcher_thread:
        raise RuntimeError(
            "waapi_call() must not be invoked from the dispatcher thread. "
            "WAAPI calls should only originate from MCP request handlers."
        )

    due_at = (time.monotonic() + due_in) if due_in else None
    req = dispatcher.enqueue(uri, args or {}, options, due_at=due_at, want_reply=wait)

    if not wait:
        return None

    try:
        status, data = req["reply_q"].get(timeout=timeout)
    except queue.Empty:
        raise WaapiTimeoutError(
            f"WAAPI call to '{uri}' timed out after {timeout}s", uri=uri, timeout=timeout
        )

    if status == "ok":
        return data
    raise data


def connect() -> None:
    """(Re)establish the WAAPI connection and dispatcher. Thread-safe."""
    global _client, _dispatcher, _reconnecting

    with _lock:
        if _reconnecting:
            raise WaapiReconnectingError("WAAPI reconnection already in progress")
        _reconnecting = True
        old_dispatcher = _dispatcher
        old_client = _client
        _client = None
        _dispatcher = None

    try:
        if old_dispatcher:
            try:
                old_dispatcher.stop()
            except Exception as e:
                logger.warning("Error stopping old dispatcher: %s", e, exc_info=True)
        if old_client:
            try:
                old_client.disconnect()
            except Exception as e:
                logger.warning("Error disconnecting old client: %s", e, exc_info=True)

        logger.debug("Creating new WaapiClient (url=%s)", _URL or "<default>")
        new_client = _new_client()

        try:
            new_dispatcher = WaapiDispatcher(client=new_client)
            new_dispatcher.start()
            with _lock:
                _client = new_client
                _dispatcher = new_dispatcher
                _reconnecting = False
            logger.info("WAAPI connection established")
        except Exception:
            logger.error("Failed to start WaapiDispatcher", exc_info=True)
            try:
                new_client.disconnect()
            except Exception:
                pass
            raise
    except Exception:
        with _lock:
            _client = None
            _dispatcher = None
            _reconnecting = False
        logger.error("WAAPI connection failed", exc_info=True)
        raise


def is_connected() -> bool:
    with _lock:
        return _client is not None and _dispatcher is not None and _dispatcher.is_alive()


def disconnect() -> None:
    global _client, _dispatcher
    with _lock:
        dispatcher = _dispatcher
        client = _client
        _dispatcher = None
        _client = None
    if dispatcher:
        dispatcher.stop()
    elif client:
        client.disconnect()


# --------------------------------------------------------------------------- #
# Timed priority queue (many producers -> single consumer)
# --------------------------------------------------------------------------- #
class _Req(TypedDict):
    due_at: float
    uri: str
    args: dict
    options: dict | None
    reply_q: Optional[queue.Queue]


class _TimedPQ:
    def __init__(self, max_size: int = _MAX_QUEUE_SIZE):
        self._pq: list = []
        self._cv = threading.Condition()
        self._seq = 0
        self._max_size = max_size

    def put(self, due_at: float, req: _Req):
        with self._cv:
            current_size = len(self._pq)
            if current_size >= self._max_size:
                raise WaapiQueueFullError(
                    f"WAAPI queue full ({self._max_size} requests)",
                    queue_size=current_size,
                    max_size=self._max_size,
                )
            heapq.heappush(self._pq, (due_at, self._seq, req))
            self._seq += 1
            self._cv.notify()

    def get_next_due(self, stop_flag: threading.Event) -> Optional[_Req]:
        with self._cv:
            while not stop_flag.is_set():
                if not self._pq:
                    self._cv.wait(timeout=_QUEUE_CHECK_INTERVAL)
                    continue
                due_at, _, req = self._pq[0]
                wait = max(0.0, due_at - time.monotonic())
                if wait > 0:
                    self._cv.wait(timeout=min(wait, _QUEUE_CHECK_INTERVAL))
                    continue
                heapq.heappop(self._pq)
                return req
            return None


# --------------------------------------------------------------------------- #
# Dispatcher
# --------------------------------------------------------------------------- #
class WaapiDispatcher:
    def __init__(self, *, client: WaapiClient, max_queue_size: int = _MAX_QUEUE_SIZE):
        self._pq = _TimedPQ(max_size=max_queue_size)
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._client: Optional[WaapiClient] = client
        self._thread_id: Optional[int] = None

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="WaapiDispatcher")
        self._thread.start()

    def stop(self, timeout=_DISPATCHER_SHUTDOWN_TIMEOUT):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=timeout)
        try:
            if self._client:
                self._client.disconnect()
        except Exception as e:
            logger.warning("Error disconnecting WAAPI client: %s", e, exc_info=True)
        self._client = None

    def is_dispatcher_thread(self) -> bool:
        return threading.get_ident() == self._thread_id

    def is_alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def enqueue(self, uri: str, args: dict | None = None, options: dict | None = None,
                *, due_at: float | None = None, want_reply: bool = False) -> _Req:
        req: _Req = {
            "due_at": due_at if due_at is not None else time.monotonic(),
            "uri": uri,
            "args": args or {},
            "options": options,
            "reply_q": (queue.Queue(maxsize=1) if want_reply else None),
        }
        self._pq.put(req["due_at"], req)
        return req

    def _run(self):
        self._thread_id = threading.get_ident()
        call_count = 0
        error_count = 0
        while not self._stop.is_set():
            req = self._pq.get_next_due(self._stop)
            if req is None:
                break
            call_count += 1
            try:
                # NOTE: never pass ``options=None`` to WaapiClient.call(). The
                # underlying autobahn/WAMP layer mis-serializes a null options
                # argument, which corrupts the websocket framing ("invalid
                # serialization" -> transport lost) and makes every subsequent
                # call silently return None. Only forward ``options`` when a
                # real value is present.
                if req["options"] is not None:
                    result = self._client.call(req["uri"], req["args"], options=req["options"])
                else:
                    result = self._client.call(req["uri"], req["args"])
                if req["reply_q"] is not None:
                    try:
                        req["reply_q"].put(("ok", result), block=False)
                    except queue.Full:
                        logger.debug("Result discarded — caller timed out. URI: %s", req["uri"])
            except Exception as e:
                error_count += 1
                logger.error("WAAPI call failed. URI: %s, Error: %s", req["uri"], e, exc_info=True)
                if req["reply_q"] is not None:
                    try:
                        req["reply_q"].put(("err", e), block=False)
                    except queue.Full:
                        logger.debug("Error discarded — caller timed out. URI: %s", req["uri"])
