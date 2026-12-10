"""Draw the README's banner and animated demo with example accounts, using the
app's own views. No logins, Keychain or network are touched, and no real
account appears. Needs ffmpeg for the animation.

    uv run python tools/render_readme.py docs/images
"""

import math
import subprocess
import sys
import tempfile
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
    NSCompositingOperationSourceOver,
    NSCursor,
    NSFontWeightBold,
    NSFontWeightMedium,
    NSFontWeightRegular,
    NSFontWeightSemibold,
    NSImage,
    NSMakeRect,
    NSTextAlignmentCenter,
    NSTextAlignmentRight,
    NSView,
)

from smartswap import menu_model, menu_views
from smartswap.overview import AccountUsage
from smartswap.store import Account
from smartswap.usage import Usage, Window

ROOT = Path(__file__).resolve().parents[1]
ICON = ROOT / "design" / "AppIcon.icns"
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
F = menu_views._font


def _png(view, path: Path, scale: float = 2.0) -> None:
    bounds = view.bounds()
    rep = view.bitmapImageRepForCachingDisplayInRect_(bounds)
    rep.setSize_(bounds.size)
    view.cacheDisplayInRect_toBitmapImageRep_(bounds, rep)
    rep.representationUsingType_properties_(NSBitmapImageFileTypePNG, {}).writeToFile_atomically_(str(path), True)


def _rgb(hex_colour: str, alpha: float = 1.0) -> NSColor:
    h = hex_colour.lstrip("#")
    return NSColor.colorWithSRGBRed_green_blue_alpha_(int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255, alpha)


# ---------------------------------------------------------------- banner


class Banner(NSView):
    def isFlipped(self):
        return True

    def drawRect_(self, rect):
        dark = self.dark
        ink = _rgb("#f0f3f8") if dark else _rgb("#14171f")
        mute = _rgb("#9aa4b5") if dark else _rgb("#5a6272")
        width = self.bounds().size.width
        icon = NSImage.alloc().initWithContentsOfFile_(str(ICON))
        size = 132.0
        icon.drawInRect_fromRect_operation_fraction_respectFlipped_hints_(
            NSMakeRect((width - size) / 2, 8, size, size), NSMakeRect(0, 0, 0, 0),
            NSCompositingOperationSourceOver, 1.0, True, None)
        centre = NSTextAlignmentCenter
        menu_views.draw_text("Smart-Swap", 0, 152, width, F(54, NSFontWeightBold), ink, centre)
        menu_views.draw_text("Every Claude account. One menu bar.", 0, 222, width, F(26, NSFontWeightMedium), ink, centre)
        menu_views.draw_text("See what's left on each account, switch in one click, and never hit a limit mid-task.",
                             0, 262, width, F(17), mute, centre)


def render_banner(out: Path) -> None:
    for dark in (False, True):
        view = Banner.alloc().initWithFrame_(NSMakeRect(0, 0, 900, 300))
        view.dark = dark
        _png(view, out / f"banner-{'dark' if dark else 'light'}.png")


# ---------------------------------------------------------------- demo


def _usage(five, weekly, model, five_reset, week_reset):
    return Usage([Window("5-hour", five, five_reset), Window("Weekly", weekly, week_reset),
                  Window("Fable", model, week_reset)])


def demo_items(active: str):
    soon, week = NOW + timedelta(minutes=41), NOW + timedelta(days=3, hours=2)
    home_soon, home_week = NOW + timedelta(hours=4, minutes=12), NOW + timedelta(days=6, hours=16)
    client_soon, client_week = NOW + timedelta(hours=2, minutes=5), NOW + timedelta(days=5, hours=1)
    accounts = [
        (Account(1, "a", "you@work.example", "Work", plan="Team"), _usage(92, 74, 28, soon, week)),
        (Account(2, "b", "you@home.example", "you@home.example's Organization", plan="Max 5x"),
         _usage(12, 9, 3, home_soon, home_week)),
        (Account(3, "c", "you@client.example", "Client", plan="Team"), _usage(48, 31, 10, client_soon, client_week)),
    ]
    return [AccountUsage(a, a.uuid == active, u) for a, u in accounts]


TITLES = {"a": ("92% · 74% · Fable 28%", menu_model.OUT), "b": ("12% · 9% · Fable 3%", menu_model.OK)}
W, H = 540.0, 500.0
BAR_H = 30.0
CLOCK_W = 70.0
MENU_X = W - menu_views.WIDTH - 12


def _arrows(x, y, size, colour):
    scale = size / 24
    colour.setStroke()
    for stroke in (((4, 8.5), (19, 8.5)), ((15.5, 5), (19, 8.5), (15.5, 12)), ((20, 15.5), (5, 15.5)),
                   ((8.5, 12), (5, 15.5), (8.5, 19))):
        path = NSBezierPath.bezierPath()
        path.setLineWidth_(1.8 * scale)
        path.setLineCapStyle_(1)
        path.setLineJoinStyle_(1)
        (a, b), *rest = stroke
        path.moveToPoint_((x + a * scale, y + b * scale))
        for a, b in rest:
            path.lineToPoint_((x + a * scale, y + b * scale))
        path.stroke()


class Scene(NSView):
    """A dark desktop with a menu bar; the menu, a pointer, and the title."""

    def isFlipped(self):
        return True

    def drawRect_(self, rect):
        _rgb("#1c2130").setFill()
        NSBezierPath.fillRect_(self.bounds())
        _rgb("#2a2f3c", 0.92).setFill()
        NSBezierPath.fillRect_(NSMakeRect(0, 0, W, BAR_H))
        ink = _rgb("#f2f4f8")
        title, level = TITLES[self.active]
        font = F(13, NSFontWeightMedium, True)
        text_w = menu_views.text_width(title, font)
        item_w = text_w + 18 + 10 + 14
        item_x = W - 16 - CLOCK_W - 14 - item_w
        if self.menu_open:
            _rgb("#ffffff", 0.18).setFill()
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(item_x, 4, item_w, BAR_H - 8), 5, 5).fill()
        colours = {menu_model.OUT: _rgb("#ff4d40"), menu_model.LOW: _rgb("#f5962e")}
        _arrows(item_x + 7, 6, 18, colours.get(level, ink))
        menu_views.draw_text(title, item_x + 30, 7, text_w + 4, font, ink)
        menu_views.draw_text("Wed 9:41", W - 16 - CLOCK_W, 7, CLOCK_W, F(13, NSFontWeightMedium), ink, NSTextAlignmentRight)
        if self.flash:
            _rgb("#ffffff", self.flash).setFill()
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(item_x, 4, item_w, BAR_H - 8), 5, 5).fill()
        self.item_centre = (item_x + item_w / 2, BAR_H / 2)
        if self.caption:
            caption_font = F(16, NSFontWeightSemibold)
            menu_views.draw_text(self.caption, 0, H - 38, W, caption_font, _rgb("#eef1f7", 0.94), NSTextAlignmentCenter)


class Panel(NSView):
    """The open menu's panel, with a hover highlight drawn behind a card."""

    def isFlipped(self):
        return True

    def drawRect_(self, rect):
        bounds = self.bounds()
        NSColor.windowBackgroundColor().setFill()
        NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(bounds, 12, 12).fill()
        _rgb("#ffffff", 0.08).setStroke()
        NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(0.5, 0.5, bounds.size.width - 1, bounds.size.height - 1), 12, 12).stroke()
        if self.hover is not None:
            x, y, w, h = self.hover
            NSColor.controlAccentColor().colorWithAlphaComponent_(0.18).setFill()
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(x, y, w, h), 8, 8).fill()


class Line(NSView):
    def isFlipped(self):
        return True

    def drawRect_(self, rect):
        NSColor.separatorColor().setFill()
        NSBezierPath.fillRect_(NSMakeRect(menu_views.PAD, 4, self.bounds().size.width - 2 * menu_views.PAD, 1))


def build_menu(active: str, hover_uuid: str | None):
    blocks = menu_model.blocks(demo_items(active), NOW)
    rows = [menu_views.header("Updated just now", "Switched to account 2." if active == "b" else None)]
    rows += [menu_views.card(b) for b in blocks]
    rows.append(Line.alloc().initWithFrame_(NSMakeRect(0, 0, menu_views.WIDTH, 9)))
    rows.append(menu_views.button_row(None, [("Switch to best", ""), ("Rotate", ""), ("Refresh", "")]))
    rows.append(Line.alloc().initWithFrame_(NSMakeRect(0, 0, menu_views.WIDTH, 9)))
    rows.append(menu_views.toggle_row("Auto-switch at 90%", False, None, None))
    height = sum(v.frame().size.height for v in rows) + 12
    panel = Panel.alloc().initWithFrame_(NSMakeRect(0, 0, menu_views.WIDTH, height))
    panel.hover = None
    y, cards = 6.0, {}
    for view, block in zip(rows, [None, *blocks, None, None, None, None]):
        frame = view.frame()
        view.setFrameOrigin_((0, y))
        panel.addSubview_(view)
        if block is not None:
            cards[block.uuid] = (menu_views.INSET, y + 1, menu_views.WIDTH - 2 * menu_views.INSET, frame.size.height - 2)
        y += frame.size.height
    if hover_uuid in cards and hover_uuid != active:
        panel.hover = cards[hover_uuid]
    return panel, cards


CAPTIONS = {
    "idle": "Work is almost out: 92%.",
    "to_item": "Work is almost out: 92%.",
    "click_item": "Work is almost out: 92%.",
    "open": "Work is almost out: 92%.",
    "to_card": "Pick an account with room left…",
    "hover": "Pick an account with room left…",
    "click_card": "…one click, and Claude Code switches.",
    "switched": "…one click, and Claude Code switches.",
    "to_item_again": "…one click, and Claude Code switches.",
    "open_again": "Personal is active. Keep working.",
}


def _ease(t: float) -> float:
    return 0.5 - 0.5 * math.cos(math.pi * max(0.0, min(1.0, t)))


def frames():
    """(seconds, state) pairs: the story of one switch."""
    fps = 25
    start, item = (W * 0.45, H * 0.62), (MENU_X + menu_views.WIDTH - 90, BAR_H / 2)
    personal = (MENU_X + 170, 0)  # y filled in once the menu is laid out
    timeline = []

    def add(seconds, **state):
        for i in range(int(seconds * fps)):
            timeline.append((i / max(1, int(seconds * fps) - 1), state))

    add(1.4, phase="open", active="a")  # starts with the menu open: the first frame shows the app
    add(0.9, phase="to_card", active="a")
    add(0.6, phase="hover", active="a")
    add(0.25, phase="click_card", active="a")
    add(0.9, phase="switched", active="b")
    add(0.6, phase="to_item_again", active="b")
    add(0.25, phase="click_item", active="b")
    add(2.2, phase="open_again", active="b")
    return timeline, start, item, personal


def render_demo(out: Path) -> None:
    timeline, start, _, personal = frames()
    probe = Scene.alloc().initWithFrame_(NSMakeRect(0, 0, W, H))
    font = F(13, NSFontWeightMedium, True)
    item_w = menu_views.text_width(TITLES["a"][0], font) + 42
    item = (W - 16 - CLOCK_W - 14 - item_w / 2, BAR_H / 2 + 2)
    _, cards_a = build_menu("a", None)
    card_b = cards_a["b"]
    target = (MENU_X + card_b[0] + 150, BAR_H + 8 + card_b[1] + card_b[3] / 2)
    rest = (MENU_X - 70, BAR_H + 150)  # beside the open menu, before it moves to a card
    cursor = NSCursor.arrowCursor().image()
    with tempfile.TemporaryDirectory() as tmp:
        for index, (t, state) in enumerate(timeline):
            phase, active = state["phase"], state["active"]
            menu_open = phase in ("open", "to_card", "hover", "click_card", "open_again")
            pointer = {
                "idle": start,
                "to_item": tuple(s + (i - s) * _ease(t) for s, i in zip(start, item)),
                "click_item": item,
                "open": rest,
                "to_card": tuple(r + (c - r) * _ease(t) for r, c in zip(rest, target)),
                "hover": target,
                "click_card": target,
                "switched": target,
                "to_item_again": tuple(c + (i - c) * _ease(t) for c, i in zip(target, item)),
                "open_again": item,
            }[phase]
            scene = Scene.alloc().initWithFrame_(NSMakeRect(0, 0, W, H))
            scene.setAppearance_(NSAppearance.appearanceNamed_(NSAppearanceNameDarkAqua))
            scene.active, scene.menu_open = active, menu_open
            scene.flash = 0.25 * (1 - t) if phase == "switched" else 0
            scene.caption = CAPTIONS[phase]
            if menu_open:
                hover = "b" if phase in ("hover", "click_card") else None
                panel, _ = build_menu(active, hover)
                panel.setFrameOrigin_((MENU_X, BAR_H + 8))
                scene.addSubview_(panel)
            pointer_view = Pointer.alloc().initWithFrame_(NSMakeRect(pointer[0] - 4, pointer[1] - 4, 32, 36))
            pointer_view.image = cursor
            pointer_view.pressed = phase in ("click_item", "click_card") and t < 0.6
            scene.addSubview_(pointer_view)
            _png(scene, Path(tmp) / f"f{index:04d}.png")
        palette = Path(tmp) / "palette.png"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", "25", "-i", f"{tmp}/f%04d.png",
                        "-vf", "scale=540:-1:flags=lanczos,palettegen=max_colors=192:stats_mode=diff", str(palette)],
                       check=True)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", "25", "-i", f"{tmp}/f%04d.png",
                        "-i", str(palette), "-lavfi",
                        "scale=540:-1:flags=lanczos[x];[x][1:v]paletteuse=dither=sierra2_4a:diff_mode=rectangle",
                        "-loop", "0", str(out / "demo.gif")], check=True)


class Pointer(NSView):
    def isFlipped(self):
        return True

    def drawRect_(self, rect):
        if self.pressed:
            NSColor.whiteColor().colorWithAlphaComponent_(0.35).setFill()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(-2, -2, 16, 16)).fill()
        size = self.image.size()
        self.image.drawInRect_fromRect_operation_fraction_respectFlipped_hints_(
            NSMakeRect(4, 4, size.width, size.height), NSMakeRect(0, 0, 0, 0),
            NSCompositingOperationSourceOver, 1.0, True, None)


def main(folder: str) -> None:
    NSApplication.sharedApplication()
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    render_banner(out)
    render_demo(out)
    print("wrote", sorted(p.name for p in out.glob("banner-*.png")), "and demo.gif",
          f"({(out / 'demo.gif').stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "docs/images")
