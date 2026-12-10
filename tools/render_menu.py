"""Draw README pictures of the menu with example accounts, using the app's own
views. No logins, Keychain or network are touched, and no real account appears.

    uv run python tools/render_menu.py docs/images
"""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from AppKit import (
    NSAppearance,
    NSAppearanceNameAqua,
    NSAppearanceNameDarkAqua,
    NSApplication,
    NSBezierPath,
    NSBitmapImageFileTypePNG,
    NSColor,
    NSMakeRect,
    NSView,
)

from smartswap import menu_model, menu_views
from smartswap.forecast import Forecast
from smartswap.overview import AccountUsage
from smartswap.sessions import Session
from smartswap.store import Account
from smartswap.usage import Usage, Window

NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
SCALE = 2


def work_trend():
    """Readings over the last 4 hours: a slow start, then a faster climb."""
    start = NOW.timestamp() - 4 * 3600
    values = [6, 9, 13, 18, 22, 27, 31, 36, 41, 47, 54, 60, 66, 71, 76]
    return [(start + i * 4 * 3600 / (len(values) - 1), {"5-hour": (v, None)}) for i, v in enumerate(values)]


def example_items():
    soon, week, short = NOW + timedelta(hours=2, minutes=16), NOW + timedelta(days=6, hours=9), NOW + timedelta(minutes=41)

    def usage(five, weekly, model, five_reset=soon, week_reset=week):
        return Usage([Window("5-hour", five, five_reset), Window("Weekly", weekly, week_reset), Window("Fable", model, week_reset)])

    return [
        AccountUsage(Account(1, "a", "you@work.example", "Work", plan="Team"), True, usage(76, 38, 12),
                     forecast=Forecast("5-hour", 76, 0.75, soon), trend=work_trend()),
        AccountUsage(Account(2, "b", "you@home.example", "you@home.example's Organization", plan="Max 5x"), False,
                     usage(41, 9, 3, five_reset=NOW + timedelta(minutes=24), week_reset=NOW + timedelta(days=6, hours=16))),
        AccountUsage(Account(3, "c", "you@client.example", "Client", plan="Team"), False,
                     usage(92, 74, 28, five_reset=short, week_reset=NOW + timedelta(days=3, hours=2))),
    ]


class Stack(NSView):
    """The menu's panel: a rounded background with the views stacked on it."""

    def isFlipped(self):
        return True

    def drawRect_(self, rect):
        NSColor.windowBackgroundColor().setFill()
        NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(self.bounds(), 12, 12).fill()


class TextRow(NSView):
    def isFlipped(self):
        return True

    def drawRect_(self, rect):
        width = self.bounds().size.width
        menu_views.draw_text(self.left, menu_views.PAD, 5, 200, menu_views._font(13), NSColor.labelColor())
        menu_views.draw_text(self.right, width - menu_views.PAD - 60, 5, 60, menu_views._font(13),
                             NSColor.secondaryLabelColor(), 2)


class Line(NSView):
    def drawRect_(self, rect):
        NSColor.separatorColor().setFill()
        NSBezierPath.fillRect_(NSMakeRect(menu_views.PAD, 4, self.bounds().size.width - 2 * menu_views.PAD, 1))


def text_row(left, right=""):
    view = TextRow.alloc().initWithFrame_(NSMakeRect(0, 0, menu_views.WIDTH, 24))
    view.left, view.right = left, right
    return view


def line():
    return Line.alloc().initWithFrame_(NSMakeRect(0, 0, menu_views.WIDTH, 9))


def example_sessions():
    """Four sessions on Work (one waiting for approval) and one terminal on Personal."""
    def one(pid, state, project, uuid=None, note=""):
        return Session(pid, "ttys001", f"/Users/you/{project}", uuid, "Terminal", 1, state, note)
    return [one(1, "working", "website"), one(2, "working", "api"), one(3, "idle", "notes"),
            one(4, "waiting", "mobile-app", note="Needs your approval to run npm test"),
            one(5, "working", "blog", "b")]


def waiting_views():
    rows, more = menu_model.waiting_rows(example_sessions())
    return [menu_views.waiting_row(r) for r in rows]


def views_for(style):
    blocks = menu_model.blocks(example_items(), NOW, 90, example_sessions())
    out = [menu_views.header("Updated just now", None)]
    runway = menu_model.runway(example_items(), NOW)
    if runway is not None:
        out.append(menu_views.runway_view(runway))
    if style == "rings":
        out.append(menu_views.rings_active(blocks[0]))
        out += waiting_views()
        out.append(menu_views.section_label("Other accounts"))
        out += [menu_views.rings_row(b) for b in blocks[1:]]
    elif style == "compact":
        out += [menu_views.compact_row(b) for b in blocks]
        out += waiting_views()
    else:
        out.append(menu_views.hero_card(blocks[0]))
        out += waiting_views()
        out.append(menu_views.section_label("Other accounts"))
        out += [menu_views.other_row(b) for b in blocks[1:]]
    out.append(line())
    capacity = menu_model.capacity(example_items(), 90, NOW)
    if capacity is not None:
        out += [menu_views.capacity_view(capacity), line()]
    if style == "compact":
        out += [text_row("Go to the best account"), text_row("Go to the next account"), text_row("Update usage now")]
    else:
        idle, hints = menu_model.button_hints(example_items(), NOW)
        out.append(menu_views.button_row(None, [(b, "") for b in menu_model.BUTTONS], hints, idle))
    out.append(line())
    out.append(menu_views.toggle_row("Auto-switch at 90%", True, None, None, "Kept you working 3 times this week"))
    out += [text_row("Accounts", "›"), text_row("Settings", "›"), text_row("Quit Smart-Swap", "⌘Q")]
    return out


def render(style, dark, path):
    rows = views_for(style)
    height = sum(v.frame().size.height for v in rows) + 12
    stack = Stack.alloc().initWithFrame_(NSMakeRect(0, 0, menu_views.WIDTH, height))
    stack.setAppearance_(NSAppearance.appearanceNamed_(NSAppearanceNameDarkAqua if dark else NSAppearanceNameAqua))
    y = 6.0
    for view in rows:
        frame = view.frame()
        view.setFrameOrigin_((0, y))
        stack.addSubview_(view)
        y += frame.size.height
    rep = stack.bitmapImageRepForCachingDisplayInRect_(stack.bounds())
    rep.setSize_(stack.bounds().size)
    stack.cacheDisplayInRect_toBitmapImageRep_(stack.bounds(), rep)
    data = rep.representationUsingType_properties_(NSBitmapImageFileTypePNG, {})
    data.writeToFile_atomically_(str(path), True)


def main(folder):
    NSApplication.sharedApplication()
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    for style in ("cards", "compact", "rings"):
        for dark in (True, False):
            render(style, dark, out / f"menu-{style}-{'dark' if dark else 'light'}.png")
    print("wrote", sorted(p.name for p in out.glob("menu-*.png")))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "docs/images")
