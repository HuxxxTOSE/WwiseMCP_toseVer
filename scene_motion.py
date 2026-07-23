"""3D-spatialized sound scene driver.

Plays a spatial scene through Wwise via WAAPI. Each emitter is a registered
game object with a 3D position; the scene config below is the scene definition.

All events listed have been verified to resolve to a Sound (or its inherited
ActorMixer) with Attenuation set + ListenerRelativeRouting=true +
3DSpatialization=PositionOnly. Distance ranges are picked to fit each
attenuation curve's audible range.
"""
import math
import signal
import sys
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from waapi import WaapiClient


@dataclass
class FixedEmitter:
    game_object: int
    name: str
    event: str
    attenuation: str
    pos: tuple


@dataclass
class MovingEmitter:
    game_object: int
    name: str
    event: str
    attenuation: str
    trajectory: Callable[[float], tuple]
    is_loop: bool = True
    repost_interval: Optional[float] = None


LISTENER_GO = 1

FIXED_EMITTERS = [
    FixedEmitter(1002, "Fixed_Fountain_VeryNear", "Play_Amb_Gen_Fountain_Center_Med_LP",
                 "Att_Amb_VeryCls (audible ~21m)", (-3.0, 0.0, 4.0)),
    FixedEmitter(1001, "Fixed_Campfire_Near",     "Play_Amb_Gen_Campfire_Burning",
                 "Att_Amb_Cls (~55m max)",        (8.0, 0.0, 5.0)),
    FixedEmitter(1003, "Fixed_Ocean_Mid",         "Play_Amb_Gen_Ocean_Laping_LP",
                 "Att_Amb_Cls (~55m max)",        (-25.0, 0.0, 15.0)),
    FixedEmitter(1004, "Fixed_Waterfall_Far",     "Play_Amb_Waterfall_Lp_3D",
                 "Att_Amb_Med (~80m max)",        (40.0, 0.0, 30.0)),
]


def _circle(radius: float, omega: float):
    def f(t: float):
        a = omega * t
        return (radius * math.cos(a), 0.0, radius * math.sin(a),
                -math.sin(a), math.cos(a))
    return f


def _wobbling_circle(r0: float, r_amp: float, r_omega: float, omega: float, phase: float = 0.0):
    def f(t: float):
        a = omega * t + phase
        r = r0 + r_amp * math.sin(r_omega * t)
        return (r * math.cos(a), 0.0, r * math.sin(a),
                -math.sin(a), math.cos(a))
    return f


def _linear_passby(x0: float, x1: float, z: float, duration: float):
    def f(t: float):
        u = min(t / duration, 1.0)
        x = x0 + (x1 - x0) * u
        return (x, 0.0, z, math.copysign(1.0, x1 - x0), 0.0)
    return f


SCENE_DURATION = 18.0

MOVING_EMITTERS = [
    MovingEmitter(2001, "Moving_Character_Near", "Play_Character_Move_Footstep",
                  "Att_Char_Footsteps_Self",
                  trajectory=_circle(radius=4.0, omega=0.55),
                  is_loop=False, repost_interval=0.45),
    MovingEmitter(3001, "Moving_Mecha_Near",     "Play_Char_Move_Mecha_Run",
                  "Att_Char_VeryCls (~25m max)",
                  trajectory=_wobbling_circle(r0=6.0, r_amp=2.0, r_omega=0.4, omega=0.9, phase=1.5)),
    MovingEmitter(3002, "Moving_Train_Far",      "Play_Level_Trans_Train_Move_Land_LP",
                  "Att_Obj_Trans (~100m max)",
                  trajectory=_linear_passby(x0=80.0, x1=-80.0, z=-60.0, duration=SCENE_DURATION)),
]


FPS = 30.0
DT = 1.0 / FPS


def _set_position(c, go, x, y, z, fx, fz):
    c.call("ak.soundengine.setPosition", {
        "gameObject": go,
        "position": {
            "position": {"x": float(x), "y": float(y), "z": float(z)},
            "orientationFront": {"x": float(fx), "y": 0.0, "z": float(fz)},
            "orientationTop": {"x": 0.0, "y": 1.0, "z": 0.0},
        },
    })


def _all_game_objects():
    yield LISTENER_GO
    for e in FIXED_EMITTERS:
        yield e.game_object
    for m in MOVING_EMITTERS:
        yield m.game_object


def _unregister_all(c):
    for go in _all_game_objects():
        c.call("ak.soundengine.unregisterGameObj", {"gameObject": go})


def _setup(c):
    _unregister_all(c)
    c.call("ak.soundengine.registerGameObj", {"gameObject": LISTENER_GO, "name": "Scene_Listener"})
    c.call("ak.soundengine.setDefaultListeners", {"listeners": [LISTENER_GO]})
    _set_position(c, LISTENER_GO, 0, 0, 0, 0, 1)

    for e in FIXED_EMITTERS:
        c.call("ak.soundengine.registerGameObj", {"gameObject": e.game_object, "name": e.name})
        c.call("ak.soundengine.setListeners", {"emitter": e.game_object, "listeners": [LISTENER_GO]})
        x, y, z = e.pos
        _set_position(c, e.game_object, x, y, z, 0, 1)
        c.call("ak.soundengine.postEvent", {"event": e.event, "gameObject": e.game_object})

    for m in MOVING_EMITTERS:
        c.call("ak.soundengine.registerGameObj", {"gameObject": m.game_object, "name": m.name})
        c.call("ak.soundengine.setListeners", {"emitter": m.game_object, "listeners": [LISTENER_GO]})
        x, _, z, fx, fz = m.trajectory(0.0)
        _set_position(c, m.game_object, x, 0.0, z, fx, fz)
        if m.is_loop:
            c.call("ak.soundengine.postEvent", {"event": m.event, "gameObject": m.game_object})


def _shutdown(c):
    for e in FIXED_EMITTERS:
        c.call("ak.soundengine.stopAll", {"gameObject": e.game_object})
    for m in MOVING_EMITTERS:
        c.call("ak.soundengine.stopAll", {"gameObject": m.game_object})
    _unregister_all(c)


def run(duration: float = SCENE_DURATION):
    interrupted = {"v": False}

    def handler(*_):
        interrupted["v"] = True

    signal.signal(signal.SIGINT, handler)

    with WaapiClient() as c:
        _setup(c)

        next_repost = {m.game_object: 0.0 for m in MOVING_EMITTERS if m.repost_interval}
        t0 = time.perf_counter()
        next_step = t0

        try:
            while True:
                now = time.perf_counter()
                t = now - t0
                if t >= duration or interrupted["v"]:
                    break

                for m in MOVING_EMITTERS:
                    x, _, z, fx, fz = m.trajectory(t)
                    _set_position(c, m.game_object, x, 0.0, z, fx, fz)

                for m in MOVING_EMITTERS:
                    if m.repost_interval and t >= next_repost[m.game_object]:
                        c.call("ak.soundengine.postEvent",
                               {"event": m.event, "gameObject": m.game_object})
                        next_repost[m.game_object] = t + m.repost_interval

                next_step += DT
                sleep_for = next_step - time.perf_counter()
                if sleep_for > 0:
                    time.sleep(sleep_for)
        finally:
            _shutdown(c)


if __name__ == "__main__":
    dur = float(sys.argv[1]) if len(sys.argv) > 1 else SCENE_DURATION
    run(dur)
