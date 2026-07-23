"""Reusable Wwise audio-scene orchestration over WAAPI.

Open a Scene, declare game objects, schedule events on a Timeline, and run.
A single WAMP session is reused for the whole scene, avoiding per-tool MCP
roundtrips so 250 ms intervals stay sharp.

    from wwise_scene import Scene

    with Scene() as s:
        s.register(100, alias="player")
        s.set_default_listeners([s.register(1, alias="cam")])
        s.event("Play_Amb_Water_Stream", "player")

        tl = s.timeline()
        tl.repeat(0.0, 28, 0.25, lambda i: (
            s.position("player", z=17.857 * (i + 1)),
            s.event("Play_Character_Move_Footstep", "player"),
        ))
        tl.at(7.0, lambda: s.event("Play_DoorOpen", "player"))
        tl.run()
        # cleanup (stop_all + unregister) happens on context exit

For one-off WAAPI calls not covered by a helper, use ``scene.call(uri, args)``.
"""

from __future__ import annotations

import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Optional, Union

from waapi import WaapiClient

Vec3 = tuple[float, float, float]
Ref = Union[int, str]
DEFAULT_FRONT: Vec3 = (0.0, 0.0, 1.0)
DEFAULT_TOP: Vec3 = (0.0, 1.0, 0.0)


def _pos_dict(x: float, y: float, z: float, front: Vec3, top: Vec3) -> dict:
    return {
        "position": {"x": x, "y": y, "z": z},
        "orientationFront": {"x": front[0], "y": front[1], "z": front[2]},
        "orientationTop": {"x": top[0], "y": top[1], "z": top[2]},
    }


@dataclass(order=True)
class _ScheduledAction:
    t: float
    seq: int  # tiebreaker — preserves insertion order for same-time actions
    action: Callable[[], Any] = field(compare=False)


class Timeline:
    """Sorted list of timed actions executed with drift-compensated sleep.

    Times are seconds relative to the moment ``run()`` starts. Each action
    is a no-arg callable; its return value is ignored.
    """

    def __init__(self) -> None:
        self._actions: list[_ScheduledAction] = []
        self._seq = 0

    def at(self, t: float, action: Callable[[], Any]) -> "Timeline":
        """Schedule one action at time ``t`` (seconds from run start)."""
        self._actions.append(_ScheduledAction(t, self._seq, action))
        self._seq += 1
        return self

    def repeat(
        self,
        start: float,
        count: int,
        interval: float,
        action: Callable[[int], Any],
    ) -> "Timeline":
        """Schedule ``count`` actions every ``interval`` seconds starting at
        ``start``. The action receives the iteration index ``0..count-1``.
        """
        for i in range(count):
            self._actions.append(
                _ScheduledAction(start + i * interval, self._seq, lambda i=i, a=action: a(i))
            )
            self._seq += 1
        return self

    def merge(self, other: "Timeline", offset: float = 0.0) -> "Timeline":
        """Splice another timeline in, shifting every action by ``offset``."""
        for a in other._actions:
            self._actions.append(_ScheduledAction(a.t + offset, self._seq, a.action))
            self._seq += 1
        return self

    def run(self) -> float:
        """Execute the timeline. Returns total elapsed seconds."""
        if not self._actions:
            return 0.0
        self._actions.sort()
        t0 = time.perf_counter()
        for a in self._actions:
            target = t0 + a.t
            now = time.perf_counter()
            if target > now:
                time.sleep(target - now)
            a.action()
        return time.perf_counter() - t0


class Scene:
    """Wwise audio scene orchestrator.

    Use as a context manager: opens a WAAPI session, tracks every game object
    registered via :meth:`register` (and meter via :meth:`register_meter`),
    and undoes them on exit — even if an exception propagates.
    """

    def __init__(self) -> None:
        self.client: Optional[WaapiClient] = None
        self._registered: list[int] = []
        self._meters: list[str] = []
        self._aliases: dict[str, int] = {}

    # ---------- lifecycle ----------

    def __enter__(self) -> "Scene":
        self.client = WaapiClient()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.cleanup()
        if self.client is not None:
            self.client.disconnect()
            self.client = None

    def cleanup(self) -> None:
        """Best-effort: unregister meters and game objects.

        Voices playing on a game object are killed when that object is
        unregistered, so no separate stop_all is needed for cleanup.
        """
        if self.client is None:
            return
        for obj in list(self._meters):
            try:
                self.client.call("ak.wwise.core.profiler.unregisterMeter", {"object": obj})
            except Exception:
                pass
        self._meters.clear()
        for gid in list(self._registered):
            try:
                self.client.call("ak.soundengine.unregisterGameObj", {"gameObject": gid})
            except Exception:
                pass
        self._registered.clear()
        self._aliases.clear()

    # ---------- low-level escape hatch ----------

    def call(self, uri: str, args: Optional[dict] = None) -> dict:
        """Direct WAAPI call. Returns ``{}`` if the procedure has no payload.

        Empty/None ``args`` are omitted from the WAMP frame entirely — some
        WAAPI procedures (e.g. ``stopAll``) treat an empty kwargs dict as a
        schema violation rather than as "no arguments".
        """
        if args:
            result = self.client.call(uri, args)
        else:
            result = self.client.call(uri)
        return result if result is not None else {}

    # ---------- internal helpers ----------

    def _gid(self, ref: Ref) -> int:
        if isinstance(ref, int):
            return ref
        if ref not in self._aliases:
            raise KeyError(f"unknown game object alias: {ref!r}")
        return self._aliases[ref]

    # ---------- imperative SoundEngine ops ----------

    def msg(self, text: str) -> None:
        """Print to the Wwise capture log (visible in Profiler)."""
        self.call("ak.soundengine.postMsgMonitor", {"message": text})

    def register(self, gid: int, name: Optional[str] = None, *, alias: Optional[str] = None) -> int:
        """Register a game object and track it for auto-cleanup. Returns ``gid``.

        If ``alias`` is given, you can pass that string in place of ``gid`` to
        any later call (``position``, ``event``, ``switch`` ...).
        """
        nm = name if name is not None else (alias or f"obj_{gid}")
        self.call("ak.soundengine.registerGameObj", {"gameObject": gid, "name": nm})
        if gid not in self._registered:
            self._registered.append(gid)
        if alias:
            self._aliases[alias] = gid
        return gid

    def unregister(self, ref: Ref) -> None:
        gid = self._gid(ref)
        self.call("ak.soundengine.unregisterGameObj", {"gameObject": gid})
        if gid in self._registered:
            self._registered.remove(gid)
        for k, v in list(self._aliases.items()):
            if v == gid:
                del self._aliases[k]

    def set_default_listeners(self, refs: Iterable[Ref]) -> None:
        self.call("ak.soundengine.setDefaultListeners", {"listeners": [self._gid(r) for r in refs]})

    def set_listeners(self, emitter: Ref, listeners: Iterable[Ref]) -> None:
        self.call(
            "ak.soundengine.setListeners",
            {"emitter": self._gid(emitter), "listeners": [self._gid(r) for r in listeners]},
        )

    def position(
        self,
        ref: Ref,
        x: float = 0.0,
        y: float = 0.0,
        z: float = 0.0,
        front: Vec3 = DEFAULT_FRONT,
        top: Vec3 = DEFAULT_TOP,
    ) -> None:
        self.call(
            "ak.soundengine.setPosition",
            {"gameObject": self._gid(ref), "position": _pos_dict(x, y, z, front, top)},
        )

    def event(self, event_name: str, ref: Ref) -> int:
        """Post an event on a game object. Returns the playing ID (0 if none)."""
        result = self.call(
            "ak.soundengine.postEvent",
            {"event": event_name, "gameObject": self._gid(ref)},
        )
        return int(result.get("return", 0))

    def stop_playing(self, playing_id: int, fade_ms: int = 0) -> None:
        self.call(
            "ak.soundengine.stopPlayingID",
            {"playingId": playing_id, "transitionDuration": fade_ms},
        )

    def stop_all(self, ref: Optional[Ref] = None) -> None:
        """Stop all voices on a game object. With no ref, stops voices on
        every game object this Scene has registered.

        WAAPI's stopAll requires ``gameObject``; the global no-arg form
        rejected by the WAMP schema in current Wwise versions, so we fan
        out per registered object instead.
        """
        if ref is None:
            for gid in list(self._registered):
                self.call("ak.soundengine.stopAll", {"gameObject": gid})
        else:
            self.call("ak.soundengine.stopAll", {"gameObject": self._gid(ref)})

    def state(self, group: str, value: str) -> None:
        self.call("ak.soundengine.setState", {"stateGroup": group, "state": value})

    def switch(self, group: str, value: str, ref: Ref) -> None:
        self.call(
            "ak.soundengine.setSwitch",
            {"switchGroup": group, "switchState": value, "gameObject": self._gid(ref)},
        )

    def rtpc(self, name: str, value: float, ref: Optional[Ref] = None) -> None:
        args: dict = {"rtpc": name, "value": value}
        if ref is not None:
            args["gameObject"] = self._gid(ref)
        self.call("ak.soundengine.setRTPCValue", args)

    def load_bank(self, bank: str) -> None:
        self.call("ak.soundengine.loadBank", {"soundBank": bank})

    def unload_bank(self, bank: str) -> None:
        self.call("ak.soundengine.unloadBank", {"soundBank": bank})

    # ---------- profiler ----------

    def register_meter(self, obj: str) -> None:
        self.call("ak.wwise.core.profiler.registerMeter", {"object": obj})
        if obj not in self._meters:
            self._meters.append(obj)

    def unregister_meter(self, obj: str) -> None:
        self.call("ak.wwise.core.profiler.unregisterMeter", {"object": obj})
        if obj in self._meters:
            self._meters.remove(obj)

    @contextmanager
    def profiler_capture(self, save_path: Optional[str] = None):
        """Wrap a block in start/stop profiler capture; optionally save .prof.

            with s.profiler_capture(save_path="run.prof"):
                tl.run()
        """
        self.call("ak.wwise.core.profiler.startCapture")
        try:
            yield
        finally:
            if save_path:
                self.call("ak.wwise.core.profiler.saveCapture", {"file": save_path})
            self.call("ak.wwise.core.profiler.stopCapture")

    # ---------- timeline ----------

    def timeline(self) -> Timeline:
        """Create a fresh Timeline. Schedule actions then call ``.run()``."""
        return Timeline()
