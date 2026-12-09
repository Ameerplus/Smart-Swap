"""The menu bar app, drawn with AppKit through PyObjC.

The main thread only draws. One worker thread does every Keychain read,
network request and switch, one job at a time, and hands the result back to
the main thread. The menu is not rebuilt while it is open; a new result waits
until it closes. What to show comes from `menu_model`, which has the tests.
"""

import fcntl
import os
import queue
import threading
import time
from collections.abc import Callable
from datetime import datetime, timezone

import objc
from AppKit import (
    NSApplication,
    NSApplicationActivationPolicyAccessory,
    NSAttributedString,
    NSBezierPath,
    NSColor,
    NSFont,
    NSFontAttributeName,
    NSFontWeightRegular,
    NSFontWeightSemibold,
    NSForegroundColorAttributeName,
    NSImage,
    NSImageLeft,
    NSMenu,
    NSMenuItem,
    NSMutableAttributedString,
    NSMutableParagraphStyle,
    NSParagraphStyleAttributeName,
    NSRoundLineCapStyle,
    NSRoundLineJoinStyle,
    NSStatusBar,
    NSTextAlignmentLeft,
    NSTextAlignmentRight,
    NSTextAttachment,
    NSTextTab,
    NSVariableStatusItemLength,
)
from Foundation import NSObject, NSTimer
from PyObjCTools import AppHelper

from . import choose, keychain, menu_model, overview, paths, switch
from .cli import EXPECTED_ERRORS
from .store import AccountStore

REFRESH_SECONDS = 5 * 60
TICK_SECONDS = 60

ICON_POINTS = 18.0
# The user's "Fine arrows" symbol, on a 24-unit grid (design/menu-design.html).
ARROW_STROKES = (
    ((4, 8.5), (19, 8.5)),
    ((15.5, 5), (19, 8.5), (15.5, 12)),
    ((20, 15.5), (5, 15.5)),
    ((8.5, 12), (5, 15.5), (8.5, 19)),
)
ICON_COLOURS = {menu_model.LOW: (0xF5, 0x96, 0x2E), menu_model.OUT: (0xFF, 0x4D, 0x40)}
METER_COLOURS = {
    menu_model.OK: (0x2F, 0xB3, 0x5A),
    menu_model.LOW: (0xF0, 0x8A, 0x1C),
    menu_model.OUT: (0xE5, 0x37, 0x2C),
}

BAR_WIDTH = 110.0
BAR_HEIGHT = 6.0
# Tab stops for a usage line: label, bar, figure (right-aligned), reset time.
LABEL_AT, BAR_AT, FIGURE_AT, RESET_AT = 22.0, 78.0, 226.0, 238.0


def _rgb(rgb: tuple[int, int, int]) -> NSColor:
    r, g, b = rgb
    return NSColor.colorWithSRGBRed_green_blue_alpha_(r / 255, g / 255, b / 255, 1.0)


def icon_image(level: str) -> NSImage:
    """The ⇄ symbol. Plain level: a template image macOS colours itself."""
    colour = ICON_COLOURS.get(level)
    scale = ICON_POINTS / 24

    def draw(rect):
        (_rgb(colour) if colour else NSColor.blackColor()).setStroke()
        for stroke in ARROW_STROKES:
            path = NSBezierPath.bezierPath()
            path.setLineWidth_(1.7 * scale)
            path.setLineCapStyle_(NSRoundLineCapStyle)
            path.setLineJoinStyle_(NSRoundLineJoinStyle)
            (x, y), *rest = stroke
            path.moveToPoint_((x * scale, y * scale))
            for x, y in rest:
                path.lineToPoint_((x * scale, y * scale))
            path.stroke()
        return True

    image = NSImage.imageWithSize_flipped_drawingHandler_((ICON_POINTS, ICON_POINTS), True, draw)
    image.setTemplate_(colour is None)
    return image


def bar_image(percent: float, level: str) -> NSImage:
    """A rounded track with a coloured fill. Drawn when shown, so the track
    follows light and dark mode."""

    def draw(rect):
        radius = BAR_HEIGHT / 2
        NSColor.labelColor().colorWithAlphaComponent_(0.12).setFill()
        NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(((0, 0), (BAR_WIDTH, BAR_HEIGHT)), radius, radius).fill()
        width = BAR_WIDTH * max(0.0, min(percent, 100.0)) / 100
        if width > 0:
            _rgb(METER_COLOURS[level]).setFill()
            width = max(width, BAR_HEIGHT)
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(((0, 0), (width, BAR_HEIGHT)), radius, radius).fill()
        return True

    return NSImage.imageWithSize_flipped_drawingHandler_((BAR_WIDTH, BAR_HEIGHT), False, draw)


def _font(size: float, weight=NSFontWeightRegular, digits: bool = False) -> NSFont:
    if digits:
        return NSFont.monospacedDigitSystemFontOfSize_weight_(size, weight)
    return NSFont.systemFontOfSize_weight_(size, weight)


def _text(text: str, font: NSFont, colour: NSColor, paragraph=None) -> NSAttributedString:
    attrs = {NSFontAttributeName: font, NSForegroundColorAttributeName: colour}
    if paragraph is not None:
        attrs[NSParagraphStyleAttributeName] = paragraph
    return NSAttributedString.alloc().initWithString_attributes_(text, attrs)


def _meter_paragraph():
    style = NSMutableParagraphStyle.alloc().init()
    style.setTabStops_(
        [
            NSTextTab.alloc().initWithTextAlignment_location_options_(NSTextAlignmentLeft, LABEL_AT, {}),
            NSTextTab.alloc().initWithTextAlignment_location_options_(NSTextAlignmentLeft, BAR_AT, {}),
            NSTextTab.alloc().initWithTextAlignment_location_options_(NSTextAlignmentRight, FIGURE_AT, {}),
            NSTextTab.alloc().initWithTextAlignment_location_options_(NSTextAlignmentLeft, RESET_AT, {}),
        ]
    )
    return style


def meter_title(meter: menu_model.Meter) -> NSAttributedString:
    style = _meter_paragraph()
    small = _font(12)
    out = NSMutableAttributedString.alloc().init()
    out.appendAttributedString_(_text(f"\t{meter.label}\t", small, NSColor.secondaryLabelColor(), style))
    attachment = NSTextAttachment.alloc().init()
    attachment.setImage_(bar_image(meter.percent, meter.level))
    attachment.setBounds_(((0, 1.5), (BAR_WIDTH, BAR_HEIGHT)))
    bar = NSMutableAttributedString.alloc().initWithAttributedString_(
        NSAttributedString.attributedStringWithAttachment_(attachment)
    )
    bar.addAttribute_value_range_(NSParagraphStyleAttributeName, style, (0, bar.length()))
    out.appendAttributedString_(bar)
    out.appendAttributedString_(_text(f"\t{meter.figure}", _font(12, NSFontWeightSemibold, True), NSColor.labelColor(), style))
    out.appendAttributedString_(_text(f"\t{meter.reset}", _font(11, digits=True), NSColor.secondaryLabelColor(), style))
    return out


def heading_title(block: menu_model.Block) -> NSAttributedString:
    out = NSMutableAttributedString.alloc().init()
    out.appendAttributedString_(_text(block.heading, _font(13, NSFontWeightSemibold), NSColor.labelColor()))
    if block.active:
        out.appendAttributedString_(_text("   Active", _font(11, NSFontWeightSemibold), NSColor.controlAccentColor()))
    return out


def note_title(text: str, indent: bool = True) -> NSAttributedString:
    style = NSMutableParagraphStyle.alloc().init()
    if indent:
        style.setFirstLineHeadIndent_(LABEL_AT)
        style.setHeadIndent_(LABEL_AT)
    return _text(text, _font(12), NSColor.secondaryLabelColor(), style)


class Worker:
    """Runs jobs one at a time off the main thread and hands each result back."""

    def __init__(self, deliver: Callable[[dict], None]):
        self._jobs: queue.Queue = queue.Queue()
        self._deliver = deliver
        threading.Thread(target=self._loop, name="smartswap-worker", daemon=True).start()

    def submit(self, job: Callable[[], dict]) -> None:
        self._jobs.put(job)

    def _loop(self) -> None:
        while True:
            job = self._jobs.get()
            try:
                result = job()
            except EXPECTED_ERRORS as error:
                result = {"message": str(error)}
            except Exception as error:  # keep the app alive; never show details that may hold a secret
                result = {"message": f"Something went wrong ({type(error).__name__}). Try Refresh."}
            AppHelper.callAfter(self._deliver, result)


def _gather() -> dict:
    accounts = AccountStore.load().accounts
    items = overview.collect(keychain.default_keychain(), accounts)
    return {"items": items, "at": time.time()}


def _switch_job(pick: Callable[[], str | None], none_message: str) -> Callable[[], dict]:
    def job() -> dict:
        uuid = pick()
        if uuid is None:
            return {"message": none_message, **_gather()}
        result = switch.switch_to(keychain.default_keychain(), uuid)
        if result.already_active:
            message = f"Already using account {result.target.label}."
        else:
            message = f"Switched to account {result.target.label}."
        return {"message": message, **_gather()}

    return job


def _pick_next() -> str | None:
    target = choose.next_account(AccountStore.load().accounts, overview.active_uuid())
    return target.uuid if target else None


def _pick_best() -> str | None:
    gathered = overview.collect(keychain.default_keychain(), AccountStore.load().accounts)
    target = choose.best_account([(i.account, i.usage) for i in gathered], datetime.now(timezone.utc))
    return target.uuid if target else None


class Controller(NSObject):
    def init(self):
        self = objc.super(Controller, self).init()
        if self is None:
            return None
        self.items = []
        self.updated_at = None
        self.message = "Reading usage…"
        self.menu_open = False
        self.rebuild_waiting = False
        self.busy = False
        self.worker = Worker(self.deliver)
        return self

    @objc.python_method
    def start(self):
        self.status_item = NSStatusBar.systemStatusBar().statusItemWithLength_(NSVariableStatusItemLength)
        button = self.status_item.button()
        button.setImage_(icon_image(menu_model.OK))
        button.setImagePosition_(NSImageLeft)
        button.setTitle_("")
        self.menu = NSMenu.alloc().init()
        self.menu.setAutoenablesItems_(False)
        self.menu.setDelegate_(self)
        self.status_item.setMenu_(self.menu)
        self.rebuild()
        self.refresh_(None)
        self.timers = [
            NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(REFRESH_SECONDS, self, "refresh:", None, True),
            NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(TICK_SECONDS, self, "tick:", None, True),
        ]

    # Results from the worker, on the main thread.

    @objc.python_method
    def deliver(self, result: dict):
        self.busy = False
        if "items" in result:
            self.items = result["items"]
            self.updated_at = result["at"]
        self.message = result.get("message")
        self.update_status()
        self.rebuild_when_closed()

    @objc.python_method
    def update_status(self):
        now = datetime.now(timezone.utc)
        usage = menu_model.active_usage(self.items)
        button = self.status_item.button()
        button.setImage_(icon_image(menu_model.icon_level(usage, now)))
        button.setTitle_(" " + menu_model.title_text(usage, now) if self.updated_at else "")

    @objc.python_method
    def rebuild_when_closed(self):
        if self.menu_open:
            self.rebuild_waiting = True
        else:
            self.rebuild()

    # The menu.

    @objc.python_method
    def add(self, title, action=None, represented=None, key=""):
        item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("", action, key)
        if isinstance(title, str):
            item.setTitle_(title)
        else:
            item.setAttributedTitle_(title)
        if action:
            item.setTarget_(self)
        item.setEnabled_(action is not None)
        if represented is not None:
            item.setRepresentedObject_(represented)
        self.menu.addItem_(item)
        return item

    @objc.python_method
    def rebuild(self):
        self.menu.removeAllItems()
        now = datetime.now(timezone.utc)
        header = "Claude accounts"
        if self.updated_at:
            header += "  ·  " + menu_model.updated_text(time.time() - self.updated_at)
        self.add(note_title(header, indent=False))
        if self.message:
            self.add(note_title(self.message, indent=False))
        for block in menu_model.blocks(self.items, now):
            self.menu.addItem_(NSMenuItem.separatorItem())
            self.add(heading_title(block), "chooseAccount:", block.uuid)
            for meter in block.meters:
                self.add(meter_title(meter), "chooseAccount:", block.uuid)
            if block.message:
                self.add(note_title(block.message), "chooseAccount:", block.uuid)
        if not self.items and self.updated_at:
            self.add(note_title("No saved accounts yet. Run `smartswap save` in a terminal."))
        self.menu.addItem_(NSMenuItem.separatorItem())
        self.add("Switch to best", "switchBest:")
        self.add("Next account", "switchNext:")
        self.add("Refresh", "refresh:", key="r")
        self.menu.addItem_(NSMenuItem.separatorItem())
        self.add("Quit Smart-Swap", "quit:", key="q")

    def menuWillOpen_(self, menu):
        self.menu_open = True

    def menuDidClose_(self, menu):
        self.menu_open = False
        if self.rebuild_waiting:
            self.rebuild_waiting = False
            self.rebuild()

    # Actions.

    @objc.python_method
    def run_job(self, job, message):
        if self.busy:
            return
        self.busy = True
        self.message = message
        self.rebuild_when_closed()
        self.worker.submit(job)

    def refresh_(self, sender):
        self.run_job(_gather, "Reading usage…")

    def tick_(self, timer):
        if self.updated_at:
            self.update_status()
            self.rebuild_when_closed()

    def chooseAccount_(self, sender):
        uuid = sender.representedObject()
        if uuid == overview_active(self.items):
            return
        self.run_job(_switch_job(lambda: uuid, ""), "Switching…")

    def switchNext_(self, sender):
        self.run_job(_switch_job(_pick_next, "There is no other saved account."), "Switching…")

    def switchBest_(self, sender):
        self.run_job(_switch_job(_pick_best, "Could not read usage for any saved account."), "Switching…")

    def quit_(self, sender):
        NSApplication.sharedApplication().terminate_(None)


def overview_active(items) -> str | None:
    for item in items:
        if item.active:
            return item.account.uuid
    return None


def _single_instance():
    """Hold a lock for as long as the app runs, so a second copy exits."""
    paths.ensure_data_dir()
    handle = os.open(paths.data_dir() / "menubar.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(handle)
        return None
    return handle


def run() -> int:
    lock = _single_instance()
    if lock is None:
        print("The Smart-Swap menu bar app is already running.")
        return 1
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    controller = Controller.alloc().init()
    controller.start()
    AppHelper.runEventLoop(installInterrupt=True)
    return 0
