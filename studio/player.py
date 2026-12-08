"""
player.py - replays the engine's event trace                     [Member 4]

The player only moves an index through the list of events:
    step     index + 1   (with animation)
    back     index - 1   (no animation: just show the saved state)
    run      step again and again with a delay from the speed slider
    reset    index = -1  (before the first event)
The app draws whatever event the index points to. Nothing is assembled here.
"""

SPEED_DELAYS = [1400, 1000, 760, 540, 380, 260, 170, 100, 50, 15]   # ms per step


class Player:
    def __init__(self, app):
        self.app = app
        self.events = []
        self.index = -1
        self.playing = False
        self._job = None

    def load(self, events):
        self.pause()
        self.events = events
        self.index = -1

    @property
    def at_end(self):
        return self.index >= len(self.events) - 1

    def delay(self):
        return SPEED_DELAYS[max(1, min(10, int(self.app.speed.get()))) - 1]

    def step(self, animate=True):
        if self.at_end:
            self.pause()
            return False
        self.index += 1
        self.app.show_event(self.index, animate)
        return True

    def step_line(self):
        """Step until the next source line starts (or the end)."""
        self.pause()
        while self.step(animate=False):
            nxt = self.index + 1
            if nxt >= len(self.events) or self.events[nxt].kind == "LINE_READ":
                break
        self.app.show_event(self.index, animate=True)

    def back(self):
        self.pause()
        if self.index > -1:
            self.index -= 1
            self.app.show_event(self.index, animate=False)

    def reset(self):
        self.pause()
        self.index = -1
        self.app.show_event(-1, animate=False)

    def to_end(self):
        self.pause()
        self.index = len(self.events) - 1
        self.app.show_event(self.index, animate=False)
        self.app.finished()

    def run(self):
        if self.at_end:
            self.index = -1
        self.playing = True
        self.app.playing_changed(True)
        self._tick()

    def _tick(self):
        if not self.playing:
            return
        if self.step(animate=True):
            self._job = self.app.after(self.delay(), self._tick)
        else:
            self.pause()
            self.app.finished()

    def pause(self):
        if self._job:
            self.app.after_cancel(self._job)
            self._job = None
        if self.playing:
            self.playing = False
            self.app.playing_changed(False)
