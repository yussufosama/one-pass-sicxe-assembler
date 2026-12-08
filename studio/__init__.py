"""One-Pass SIC/XE Studio: an interactive GUI that replays the assembler's
event trace (see sicxe/events.py). Start it with:  python main.py --gui"""


def launch(path=None):
    from .app import launch as _launch
    _launch(path)
