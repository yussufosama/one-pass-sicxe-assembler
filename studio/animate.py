"""
animate.py - tiny animation helpers (150-300 ms tweens)         [Member 1]

Tkinter has no animation system, so we run a function many times with
after(16 ms) and a value t going from 0 to 1. Every animation can be
switched off; then the final frame is drawn immediately.
"""

import time


def ease_out(t):
    return 1 - (1 - t) ** 3


def blend(c1, c2, t):
    """Mix two '#rrggbb' colors: t = 0 -> c1, t = 1 -> c2."""
    a = [int(c1[k:k + 2], 16) for k in (1, 3, 5)]
    b = [int(c2[k:k + 2], 16) for k in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


class Animator:
    def __init__(self, root):
        self.root = root
        self.enabled = True
        self.scale = 1.0          # 0..1, shorter animations when running fast
        self._generation = 0      # bump to cancel everything in flight

    def cancel_all(self):
        self._generation += 1

    def duration(self, ms):
        return 0 if not self.enabled else int(ms * self.scale)

    def tween(self, ms, frame, done=None, ease=ease_out):
        """Call frame(t) for t in 0..1 over ms milliseconds, then done()."""
        ms = self.duration(ms)
        gen = self._generation
        if ms <= 10:
            frame(1.0)
            if done:
                done()
            return
        start = time.perf_counter()

        def tick():
            if gen != self._generation:          # cancelled: jump to the end
                frame(1.0)
                return
            t = min(1.0, (time.perf_counter() - start) * 1000 / ms)
            frame(ease(t))
            if t < 1.0:
                self.root.after(16, tick)
            elif done:
                done()
        tick()

    def flash(self, set_color, color, back, ms=320):
        """Flash: jump to color, fade back to back."""
        self.tween(ms, lambda t: set_color(blend(color, back, t)))

    def count(self, ms, old, new, show):
        """Smooth counter, e.g. LOCCTR 000012 -> 000015."""
        self.tween(ms, lambda t: show(round(old + (new - old) * t)))
