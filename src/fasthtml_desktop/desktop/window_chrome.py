# [vendored from kuailexiaozixin/wesktop (MIT)] WindowChrome verbatim (fields + as_window_kwargs).
# Source: https://github.com/kuailexiaozixin/wesktop
from __future__ import annotations

from dataclasses import dataclass, fields

@dataclass(frozen=True)
class WindowChrome:
    """How the native window is drawn: its frame, shape, stacking and geometry.

    Every field is forwarded verbatim to ``webview.create_window`` and every
    default is pywebview's own, so a bare ``WindowChrome()`` opens exactly the
    window wesktop opened before this existed.

    The two fields an app reaches for when it wants its own shape rather than a
    rectangle in an OS frame:

    - ``frameless`` removes the title bar and border. The page then draws its
      own chrome, and ``easy_drag`` (on by default) lets a press anywhere that
      is not an interactive element move the window.
    - ``transparent`` makes the window's own background see-through, so the
      page's rounded corners, shadows and cut-outs are the window's silhouette
      instead of sitting on an opaque rectangle. The page must ask for it too:
      ``html, body { background: transparent }``, since an opaque page paints
      over a transparent window.

    Platform truth for ``transparent``: honoured by the GTK/WebKit backend on
    Linux (a compositor supplying an RGBA visual) and by Cocoa on macOS; the
    Windows Edge WebView2 backend ignores it and paints ``background_color``.

    ``zoomable`` is enforced by wesktop rather than merely forwarded. pywebview
    stores the flag and its GTK backend never reads it, so a touchpad pinch or
    a ctrl+scroll rescales the page of every GTK window whatever the flag says.
    With ``zoomable=False`` (the default) wesktop refuses those events and pins
    the page's zoom level at 1.0.
    """

    resizable: bool = True
    frameless: bool = False
    easy_drag: bool = True
    shadow: bool = True
    transparent: bool = False
    background_color: str = "#FFFFFF"
    on_top: bool = False
    fullscreen: bool = False
    hidden: bool = False
    minimized: bool = False
    maximized: bool = False
    confirm_close: bool = False
    text_select: bool = False
    zoomable: bool = False
    draggable: bool = False
    focus: bool = True
    min_size: tuple[int, int] = (200, 100)
    x: int | None = None
    y: int | None = None


    def validate(self) -> None:
        """Reject nonsensical geometry (DeskForge addition, TDD-covered)."""
        if self.min_size[0] <= 0 or self.min_size[1] <= 0:
            raise ValueError("min_size components must be positive")

    def as_window_kwargs(self) -> dict[str, object]:
        """The chrome as ``webview.create_window`` keyword arguments."""
        return {f.name: getattr(self, f.name) for f in fields(self)}

