"""Draw the README's banner and animated demos with example accounts, using the
app's own views. No logins, Keychain or network are touched, and no real
account appears. Needs ffmpeg for the animations.

    uv run python tools/render_readme.py docs/images

Writes banner-light.png, banner-dark.png, demo-auto.gif (auto-switch: usage
reaches 90% and Smart-Swap switches by itself) and demo.gif (one click).
"""

import math
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from AppKit import (
    NSAppearance,
    NSAppearanceNameDarkAqua,
    NSApplication,
    NSBezierPath,
    NSBitmapImageFileTypePNG,
    NSColor,
    NSCompositingOperationSourceOver,
    NSCursor,
    NSFontWeightBold,
    NSFontWeightMedium,
    NSFontWeightSemibold,
    NSGradient,
    NSGraphicsContext,
    NSImage,
    NSMakeRect,
    NSShadow,
    NSTextAlignmentCenter,
    NSTextAlignmentRight,
    NSView,
)

from smartswap import menubar, menu_model, menu_views
from smartswap.forecast import Forecast
from smartswap.overview import AccountUsage
from smartswap.sessions import Session
from smartswap.store import Account
from smartswap.usage import Usage, Window

ROOT = Path(__file__).resolve().parents[1]
ICON = ROOT / "design" / "AppIcon.icns"
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
F = menu_views._font
FPS = 25


def _png(view, path: Path) -> None:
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
        ink = _rgb("#f0f3f8") if self.dark else _rgb("#14171f")
        mute = _rgb("#9aa4b5") if self.dark else _rgb("#5a6272")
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


# ---------------------------------------------------------------- example accounts


def _usage(five, weekly, model, five_reset, week_reset):
    return Usage([Window("5-hour", five, five_reset), Window("Weekly", weekly, week_reset),
                  Window("Fable", model, week_reset)])


def demo_items(active: str, work_five: float = 92, work_week: float = 74, work_rate: float = 0.0):
    """`work_rate`: Work's use in percent a minute, for its run-out forecast."""
    soon, week = NOW + timedelta(minutes=41), NOW + timedelta(days=3, hours=2)
    home_soon, home_week = NOW + timedelta(hours=4, minutes=12), NOW + timedelta(days=6, hours=16)
    client_soon, client_week = NOW + timedelta(hours=2, minutes=5), NOW + timedelta(days=5, hours=1)
    accounts = [
        (Account(1, "a", "you@work.example", "Work", plan="Team"), _usage(work_five, work_week, 28, soon, week)),
        (Account(2, "b", "you@home.example", "you@home.example's Organization", plan="Max 5x"),
         _usage(12, 9, 3, home_soon, home_week)),
        (Account(3, "c", "you@client.example", "Client", plan="Team"), _usage(48, 31, 10, client_soon, client_week)),
    ]
    ahead = Forecast("5-hour", work_five, work_rate, soon) if work_rate and active == "a" else None
    return [AccountUsage(a, a.uuid == active, u, forecast=ahead if a.uuid == "a" else None) for a, u in accounts]


# Three sessions on the active login: two working, one idle.
DEMO_SESSIONS = [Session(1, "ttys001", "/Users/you/website", None, "Terminal", 1, "working"),
                 Session(2, "ttys002", "/Users/you/api", None, "Terminal", 1, "working"),
                 Session(3, "ttys003", "/Users/you/notes", None, "Terminal", 1, "idle")]


def title_for(items) -> tuple[str, str]:
    active = next(i for i in items if i.active)
    return menu_model.title_text(active.usage, NOW), menu_model.icon_level(active.usage, NOW)


# ---------------------------------------------------------------- one frame


@dataclass
class Frame:
    active: str = "a"
    work_five: float = 92
    work_week: float = 74
    work_rate: float = 0.0
    menu_open: bool = False
    menu_message: str | None = None
    auto_on: bool = False
    hover: str | None = None
    pointer: tuple[float, float] | None = None
    pressed: bool = False
    caption: str = ""
    toast: str | None = None
    toast_alpha: float = 0.0
    flash: float = 0.0
    tags: dict = field(default_factory=dict)


W, H = 720.0, 600.0
BAR_H = 26.0
CLOCK_W = 74.0
MENU_X = W - menu_views.WIDTH - 12
MENU_Y = BAR_H + 6


def _wifi(x, y, colour):
    colour.setStroke()
    for r in (9.0, 6.0, 3.0):
        arc = NSBezierPath.bezierPath()
        arc.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_clockwise_((x, y), r, 225, 315, False)
        arc.setLineWidth_(1.6)
        arc.setLineCapStyle_(1)
        arc.stroke()
    colour.setFill()
    NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(x - 1.3, y - 1.3, 2.6, 2.6)).fill()


def _battery(x, y, colour):
    colour.setStroke()
    body = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(x, y, 22, 11), 3, 3)
    body.setLineWidth_(1.1)
    body.stroke()
    colour.setFill()
    NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(x + 2, y + 2, 14, 7), 1.5, 1.5).fill()
    NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(x + 23, y + 3.5, 1.6, 4), 0.8, 0.8).fill()


class Scene(NSView):
    """A Mac desktop: wallpaper, menu bar, our item, and the caption."""

    def isFlipped(self):
        return True

    def drawRect_(self, rect):
        f: Frame = self.frame_state
        bounds = self.bounds()
        wallpaper = NSGradient.alloc().initWithColors_([_rgb("#1d2b64"), _rgb("#3b2a6b"), _rgb("#8a3f6e"), _rgb("#d07a4f")])
        wallpaper.drawInRect_angle_(bounds, 65)
        _rgb("#0b0e18", 0.28).setFill()
        NSBezierPath.fillRect_(bounds)

        _rgb("#1a1c24", 0.72).setFill()
        NSBezierPath.fillRect_(NSMakeRect(0, 0, W, BAR_H))
        ink = _rgb("#f4f6fa")
        menu_views.draw_text("Terminal", 14, 5, 80, F(13, NSFontWeightBold), ink)
        x = 86
        for word in ("Shell", "Edit", "View", "Window"):
            menu_views.draw_text(word, x, 5, 60, F(13, NSFontWeightMedium), ink)
            x += menu_views.text_width(word, F(13, NSFontWeightMedium)) + 16

        menu_views.draw_text("Wed 9:41", W - 12 - CLOCK_W, 5, CLOCK_W, F(13, NSFontWeightMedium), ink, NSTextAlignmentRight)
        _battery(W - 12 - CLOCK_W - 34, 7.5, ink)
        _wifi(W - 12 - CLOCK_W - 52, 18, ink)

        items = demo_items(f.active, f.work_five, f.work_week, f.work_rate)
        title, level = title_for(items)
        font = F(13, NSFontWeightMedium, True)
        text_w = menu_views.text_width(title, font)
        item_w = text_w + 42
        item_x = W - 12 - CLOCK_W - 66 - item_w
        self.item_centre = (item_x + item_w / 2, BAR_H / 2)
        if f.menu_open or f.flash:
            _rgb("#ffffff", (0.2 if f.menu_open else 0) + f.flash).setFill()
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(item_x, 3, item_w, BAR_H - 6), 5, 5).fill()
        active = next(i for i in items if i.active)
        menubar.icon_image(level, active.usage.highest(NOW), True).drawInRect_(NSMakeRect(item_x + 7, 4, 18, 18))
        menu_views.draw_text(title, item_x + 30, 5, text_w + 4, font, ink)

        if f.toast and f.toast_alpha > 0:
            self.draw_toast(f.toast, f.toast_alpha)
        if f.caption:
            box_font = F(15, NSFontWeightSemibold)
            box_w = menu_views.text_width(f.caption, box_font) + 32
            # Centred in the space left of the menu, so the menu never covers it.
            box = NSMakeRect(max(12.0, (W - 352 - box_w) / 2), H - 50, box_w, 32)
            _rgb("#0b0e18", 0.55).setFill()
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(box, 16, 16).fill()
            menu_views.draw_text(f.caption, box.origin.x, H - 50 + 7, box_w, box_font, _rgb("#ffffff"), NSTextAlignmentCenter)

    def draw_toast(self, text, alpha):
        """A Mac-style notification in the top right: the sound alert."""
        width, height = 300.0, 58.0
        x, y = 16, BAR_H + 12
        context = NSGraphicsContext.currentContext()
        context.saveGraphicsState()
        shadow = NSShadow.alloc().init()
        shadow.setShadowBlurRadius_(18)
        shadow.setShadowOffset_((0, -6))
        shadow.setShadowColor_(_rgb("#000000", 0.45 * alpha))
        shadow.set()
        _rgb("#2c2f38", 0.96 * alpha).setFill()
        NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(x, y, width, height), 14, 14).fill()
        context.restoreGraphicsState()
        icon = NSImage.alloc().initWithContentsOfFile_(str(ICON))
        icon.drawInRect_fromRect_operation_fraction_respectFlipped_hints_(
            NSMakeRect(x + 12, y + 12, 34, 34), NSMakeRect(0, 0, 0, 0), NSCompositingOperationSourceOver, alpha, True, None)
        ink = _rgb("#ffffff", alpha)
        menu_views.draw_text("Smart-Swap  ·  ♪ chime", x + 56, y + 11, width - 66, F(12.5, NSFontWeightSemibold), ink)
        menu_views.draw_text(text, x + 56, y + 29, width - 66, F(12.5), _rgb("#dfe3ea", alpha))


class Panel(NSView):
    """The open menu, floating with a shadow, a hover highlight behind a card."""

    def isFlipped(self):
        return True

    def drawRect_(self, rect):
        bounds = self.bounds()
        NSColor.windowBackgroundColor().colorWithAlphaComponent_(0.97).setFill()
        NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(bounds, 12, 12).fill()
        _rgb("#ffffff", 0.10).setStroke()
        NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            NSMakeRect(0.5, 0.5, bounds.size.width - 1, bounds.size.height - 1), 12, 12).stroke()
        if self.hover is not None:
            x, y, w, h = self.hover
            NSColor.controlAccentColor().colorWithAlphaComponent_(0.18).setFill()
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(x, y, w, h), 8, 8).fill()


class Shadow(NSView):
    """The panel's soft shadow, drawn underneath it."""

    def isFlipped(self):
        return True

    def drawRect_(self, rect):
        context = NSGraphicsContext.currentContext()
        context.saveGraphicsState()
        shadow = NSShadow.alloc().init()
        shadow.setShadowBlurRadius_(26)
        shadow.setShadowOffset_((0, -10))
        shadow.setShadowColor_(_rgb("#000000", 0.55))
        shadow.set()
        _rgb("#000000", 0.9).setFill()
        NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(self.panel_rect, 12, 12).fill()
        context.restoreGraphicsState()


class Line(NSView):
    def isFlipped(self):
        return True

    def drawRect_(self, rect):
        NSColor.separatorColor().setFill()
        NSBezierPath.fillRect_(NSMakeRect(menu_views.PAD, 4, self.bounds().size.width - 2 * menu_views.PAD, 1))


def build_menu(f: Frame):
    items = demo_items(f.active, f.work_five, f.work_week, f.work_rate)
    blocks = menu_model.blocks(items, NOW, 90, DEMO_SESSIONS)
    rows = [menu_views.header("Updated just now", f.menu_message)]
    runway = menu_model.runway(items, NOW)
    if runway is not None:
        rows.append(menu_views.runway_view(runway))
    owners = [None]
    for block in [b for b in blocks if b.active]:
        rows.append(menu_views.hero_card(block))
        owners.append(block)
    rows.append(menu_views.section_label("Other accounts"))
    owners.append(None)
    for block in [b for b in blocks if not b.active]:
        rows.append(menu_views.other_row(block))
        owners.append(block)
    rows.append(Line.alloc().initWithFrame_(NSMakeRect(0, 0, menu_views.WIDTH, 9)))
    idle, hints = menu_model.button_hints(demo_items(f.active, f.work_five, f.work_week, f.work_rate), NOW)
    rows.append(menu_views.button_row(None, [(b, "") for b in menu_model.BUTTONS], hints, idle))
    rows.append(Line.alloc().initWithFrame_(NSMakeRect(0, 0, menu_views.WIDTH, 9)))
    rows.append(menu_views.toggle_row("Auto-switch at 90%", f.auto_on, None, None))
    height = sum(v.frame().size.height for v in rows) + 12
    panel = Panel.alloc().initWithFrame_(NSMakeRect(0, 0, menu_views.WIDTH, height))
    panel.hover = None
    y, cards = 6.0, {}
    for view, block in zip(rows, owners + [None] * (len(rows) - len(owners))):
        frame = view.frame()
        view.setFrameOrigin_((0, y))
        panel.addSubview_(view)
        if block is not None:
            cards[block.uuid] = (menu_views.INSET, y + 1, menu_views.WIDTH - 2 * menu_views.INSET, frame.size.height - 2)
        y += frame.size.height
    if f.hover in cards and f.hover != f.active:
        panel.hover = cards[f.hover]
    return panel, cards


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


def draw_frame(f: Frame, path: Path, cursor) -> None:
    scene = Scene.alloc().initWithFrame_(NSMakeRect(0, 0, W, H))
    scene.setAppearance_(NSAppearance.appearanceNamed_(NSAppearanceNameDarkAqua))
    scene.frame_state = f
    if f.menu_open:
        panel, _ = build_menu(f)
        shadow = Shadow.alloc().initWithFrame_(NSMakeRect(0, 0, W, H))
        shadow.panel_rect = NSMakeRect(MENU_X, MENU_Y, menu_views.WIDTH, panel.frame().size.height)
        scene.addSubview_(shadow)
        panel.setFrameOrigin_((MENU_X, MENU_Y))
        scene.addSubview_(panel)
    if f.pointer is not None:
        view = Pointer.alloc().initWithFrame_(NSMakeRect(f.pointer[0] - 4, f.pointer[1] - 4, 32, 36))
        view.image, view.pressed = cursor, f.pressed
        scene.addSubview_(view)
    _png(scene, path)


def encode_gif(frames_dir: str, out: Path) -> None:
    # One colour set for the whole animation, from every frame (the menu is on
    # screen in most of them), and only the changed part of each frame stored.
    graph = (f"scale={int(W)}:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=256:stats_mode=full[p];"
             "[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", str(FPS), "-i", f"{frames_dir}/f%04d.png",
                    "-lavfi", graph, "-loop", "0", str(out)], check=True)


def render(frames: list[Frame], out: Path) -> None:
    cursor = NSCursor.arrowCursor().image()
    with tempfile.TemporaryDirectory() as tmp:
        for index, f in enumerate(frames):
            draw_frame(f, Path(tmp) / f"f{index:04d}.png", cursor)
        encode_gif(tmp, out)


# ---------------------------------------------------------------- the stories


def _ease(t: float) -> float:
    return 0.5 - 0.5 * math.cos(math.pi * max(0.0, min(1.0, t)))


def hold(base: Frame, seconds: float, **changes) -> list[Frame]:
    f = replace(base, **changes)
    return [f] * int(seconds * FPS)


def move(base: Frame, seconds: float, start, end, **changes) -> list[Frame]:
    count = int(seconds * FPS)
    return [replace(base, pointer=tuple(s + (e - s) * _ease(i / max(1, count - 1)) for s, e in zip(start, end)), **changes)
            for i in range(count)]


def item_centre(f: Frame) -> tuple[float, float]:
    title, _ = title_for(demo_items(f.active, f.work_five, f.work_week, f.work_rate))
    width = menu_views.text_width(title, F(13, NSFontWeightMedium, True)) + 42
    return (W - 12 - CLOCK_W - 66 - width / 2, BAR_H / 2 + 2)


def card_point(f: Frame, uuid: str) -> tuple[float, float]:
    _, cards = build_menu(f)
    x, y, w, h = cards[uuid]
    return (MENU_X + x + 150, MENU_Y + y + h / 2)


def one_click_story() -> list[Frame]:
    """Work is at 92%; one click on Personal and Claude Code switches."""
    base = Frame(active="a", menu_open=True, caption="Work is almost out: 92%.")
    rest = (MENU_X - 60, MENU_Y + 150)
    target = card_point(base, "b")
    frames = hold(base, 1.4, pointer=rest)
    frames += move(base, 0.9, rest, target, caption="Pick an account with room left…")
    frames += hold(base, 0.5, pointer=target, hover="b", caption="Pick an account with room left…")
    frames += hold(base, 0.25, pointer=target, hover="b", pressed=True, caption="…one click, and Claude Code switches.")
    after = Frame(active="b", caption="…one click, and Claude Code switches.")
    for i in range(int(0.9 * FPS)):
        frames.append(replace(after, pointer=target, flash=0.25 * (1 - i / (0.9 * FPS))))
    item = item_centre(after)
    frames += move(after, 0.6, target, item)
    frames += hold(after, 0.25, pointer=item, pressed=True)
    frames += hold(after, 2.2, pointer=item, menu_open=True, menu_message="Switched to Personal.",
                   caption="Personal is active. Keep working.")
    return frames


def auto_switch_story() -> list[Frame]:
    """The menu is open. Work fills up fast; its forecast turns red, and
    Smart-Swap moves the Active badge to Personal before Work reaches 90%."""
    frames = []
    base = Frame(active="a", work_five=82, work_week=52, work_rate=0.5, auto_on=True, menu_open=True)
    frames += hold(base, 1.4, caption="Auto-switch is on. You keep working…")
    for value in (83, 84, 85):
        frames += hold(base, 0.45, work_five=value, caption="Work is filling up fast…")
    hot = replace(base, work_five=86, caption="Smart-Swap sees the limit coming…")
    frames += hold(hot, 0.8)
    toast = "Work would reach 90% in ~8 min."
    for i in range(int(0.3 * FPS)):
        frames.append(replace(hot, toast=toast, toast_alpha=i / (0.3 * FPS)))
    frames += hold(hot, 0.9, toast=toast, toast_alpha=1.0)
    switched = replace(hot, active="b", work_rate=0.0,
                       menu_message="Switched to Personal: Work's 5-hour would reach 90% in ~8 min.",
                       caption="…and switches before you hit it. No click.")
    for i in range(int(0.6 * FPS)):
        frames.append(replace(switched, toast="Switched to Personal.", toast_alpha=1.0, flash=0.3 * (1 - i / (0.6 * FPS))))
    frames += hold(switched, 1.6, toast="Switched to Personal.", toast_alpha=1.0)
    for i in range(int(0.3 * FPS)):
        frames.append(replace(switched, toast="Switched to Personal.", toast_alpha=1 - i / (0.3 * FPS)))
    frames += hold(switched, 2.0, caption="Personal is active. Keep working.")
    return frames


def main(folder: str) -> None:
    NSApplication.sharedApplication()
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    render_banner(out)
    render(auto_switch_story(), out / "demo-auto.gif")
    render(one_click_story(), out / "demo.gif")
    sizes = {p.name: f"{p.stat().st_size // 1024} KB" for p in sorted(out.glob("demo*.gif"))}
    print("wrote banner-light.png, banner-dark.png and", sizes)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "docs/images")
