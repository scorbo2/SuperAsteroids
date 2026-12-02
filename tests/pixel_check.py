"""Pixel-level assertions for the draw tests.

``pygame.Surface.get_at`` per pixel is slow enough that these helpers exist
to keep the callers honest about surface SIZE: pass a 120x120 surface centred
on the object under test, not an 800x600 window, and a draw test stays in the
single-digit milliseconds. (``pygame.surfarray`` would be vectorised, but it
needs numpy, which is not a dependency of this project or of the test suite.)
"""


def colors_on(surface) -> set:
    """Every RGB triple actually painted on ``surface`` (black ignored).

    The game fills the screen with BLACK before drawing, so "not black" is
    the cheap definition of "the draw call put something here". A test that
    needs to assert black itself (a gravity well's core) should use
    :func:`has_color` instead.
    """
    return {
        surface.get_at((x, y))[:3]
        for y in range(surface.get_height())
        for x in range(surface.get_width())
        if surface.get_at((x, y))[:3] != (0, 0, 0)
    }


def has_color(surface, color) -> bool:
    """Is ``color`` present anywhere on ``surface``? (Short-circuits.)"""
    target = tuple(color[:3])
    for y in range(surface.get_height()):
        for x in range(surface.get_width()):
            if surface.get_at((x, y))[:3] == target:
                return True
    return False


def painted_span(surface) -> tuple:
    """(width, height) of the bounding box of everything painted, or
    ``(0, 0)`` for a blank surface. Inclusive, so a 20 px-wide object
    measures 20-21 depending on where its centre rounded to."""
    xs, ys = [], []
    for y in range(surface.get_height()):
        for x in range(surface.get_width()):
            if surface.get_at((x, y))[:3] != (0, 0, 0):
                xs.append(x)
                ys.append(y)
    if not xs:
        return (0, 0)
    return (max(xs) - min(xs) + 1, max(ys) - min(ys) + 1)
