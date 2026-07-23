"""Drive movement only — assumes scene already set up via MCP (objects registered, fixed events playing).

Updates Mecha (3001) and Train (3002) positions at 30fps.
Reposts Mecha event every 2s (it's a one-shot Random Container).
"""
import math
import sys
import time
from waapi import WaapiClient


def set_pos(c, go, x, z, fx, fz):
    c.call("ak.soundengine.setPosition", {
        "gameObject": go,
        "position": {
            "position": {"x": float(x), "y": 0.0, "z": float(z)},
            "orientationFront": {"x": float(fx), "y": 0.0, "z": float(fz)},
            "orientationTop": {"x": 0.0, "y": 1.0, "z": 0.0},
        },
    })


GO_MECHA = 3001
GO_TRAIN = 3002

DURATION = float(sys.argv[1]) if len(sys.argv) > 1 else 60.0
FPS = 30.0
DT = 1.0 / FPS
MECHA_REPOST = 1.5

with WaapiClient() as c:
    t0 = time.perf_counter()
    next_step = t0
    next_repost = t0

    while True:
        now = time.perf_counter()
        t = now - t0
        if t >= DURATION:
            break

        ang = 0.9 * t
        r = 6.0
        mx = r * math.cos(ang)
        mz = r * math.sin(ang)
        set_pos(c, GO_MECHA, mx, mz, -math.sin(ang), math.cos(ang))

        train_period = 8.0
        u = (t % train_period) / train_period
        tx = 40.0 - 80.0 * u
        set_pos(c, GO_TRAIN, tx, 15.0, -1.0, 0.0)

        if now >= next_repost:
            c.call("ak.soundengine.postEvent",
                   {"event": "Play_Char_Move_Mecha_Run", "gameObject": GO_MECHA})
            next_repost = now + MECHA_REPOST

        next_step += DT
        sleep_for = next_step - time.perf_counter()
        if sleep_for > 0:
            time.sleep(sleep_for)
