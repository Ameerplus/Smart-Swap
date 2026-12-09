"""The menu bar app, drawn with AppKit through PyObjC.

Layout follows the menu the user uses every day (SPEC.md, "The menu the user
uses today"): a grey header, one menu item per account, then Switch to best,
Rotate to next, Refresh now, More, Settings and Quit.

The main thread only draws. One worker thread does every Keychain read,
network request and switch, one job at a time, and hands the result back to
the main thread. The menu is not rebuilt while it is open; a new result waits
until it closes. What to show comes from `menu_model`, which has the tests.
"""

import fcntl
import json
import os
import queue
import shlex
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from datetime import datetime, timezone

import objc
from AppKit import (
    NSAlert,
    NSAlertFirstButtonReturn,
    NSApplication,
    NSApplicationActivationPolicyAccessory,
    NSAttributedString,
    NSBezierPath,
    NSColor,
    NSControlStateValueOff,
    NSControlStateValueOn,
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

from . import choose, history, keychain, login_item, menu_model, overview, paths, signin, switch
from .cli import EXPECTED_ERRORS
from .settings import LIMIT_CHOICES, REFRESH_CHOICES, TITLE_BOTH, TITLE_NONE, TITLE_SESSION, TITLE_WEEKLY, Settings
from .store import AccountStore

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

BAR_WIDTH = 84.0
BAR_HEIGHT = 6.0
# Tab stops for a usage line: bar, figure (right-aligned), reset time.
BAR_AT, FIGURE_AT, RESET_AT = 58.0, 180.0, 192.0

TITLE_CHOICES = (
    (TITLE_NONE, "None"),
    (TITLE_SESSION, "Session (5h)"),
    (TITLE_WEEKLY, "Weekly (7d)"),
    (TITLE_BOTH, "Both (5h · 7d)"),
)
REFRESH_NAMES = {30: "30 seconds", 60: "60 seconds", 300: "5 minutes"}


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
        NSColor.labelColor().colorWithAlphaComponent_(0.15).setFill()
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


def _line_style(tabs: bool):
    style = NSMutableParagraphStyle.alloc().init()
    style.setLineSpacing_(1.0)
    if tabs:
        style.setTabStops_(
            [
                NSTextTab.alloc().initWithTextAlignment_location_options_(NSTextAlignmentLeft, BAR_AT, {}),
                NSTextTab.alloc().initWithTextAlignment_location_options_(NSTextAlignmentRight, FIGURE_AT, {}),
                NSTextTab.alloc().initWithTextAlignment_location_options_(NSTextAlignmentLeft, RESET_AT, {}),
            ]
        )
    return style


def account_title(block: menu_model.Block) -> NSAttributedString:
    """One account as one menu item: the heading, then a line per window."""
    out = NSMutableAttributedString.alloc().init()
    plain = _line_style(False)
    dim = block.disabled
    head_colour = NSColor.secondaryLabelColor() if dim else NSColor.labelColor()
    out.appendAttributedString_(_text(block.heading, _font(13, NSFontWeightSemibold), head_colour, plain))
    if block.active:
        out.appendAttributedString_(_text("  Active", _font(12, NSFontWeightSemibold), NSColor.systemBlueColor(), plain))
    if block.disabled:
        out.appendAttributedString_(_text("  Disabled", _font(12), NSColor.secondaryLabelColor(), plain))
    if block.in_run:
        out.appendAttributedString_(_text("  In a terminal", _font(12), NSColor.secondaryLabelColor(), plain))
    style = _line_style(True)
    small = _font(12)
    for meter in block.meters:
        out.appendAttributedString_(_text(f"\n{meter.label}\t", small, NSColor.secondaryLabelColor(), style))
        attachment = NSTextAttachment.alloc().init()
        attachment.setImage_(bar_image(meter.percent, meter.level))
        attachment.setBounds_(((0, 1.0), (BAR_WIDTH, BAR_HEIGHT)))
        bar = NSMutableAttributedString.alloc().initWithAttributedString_(
            NSAttributedString.attributedStringWithAttachment_(attachment)
        )
        bar.addAttribute_value_range_(NSParagraphStyleAttributeName, style, (0, bar.length()))
        out.appendAttributedString_(bar)
        figure_colour = NSColor.secondaryLabelColor() if dim else NSColor.labelColor()
        out.appendAttributedString_(_text(f"\t{meter.figure}", _font(12, NSFontWeightSemibold, True), figure_colour, style))
        out.appendAttributedString_(_text(f"\t{meter.reset}", _font(12, digits=True), NSColor.secondaryLabelColor(), style))
    if block.message:
        out.appendAttributedString_(_text(f"\n{block.message}", small, NSColor.secondaryLabelColor(), plain))
    return out


def grey_title(text: str) -> NSAttributedString:
    return _text(text, _font(13), NSColor.secondaryLabelColor())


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
                result = {"message": f"Something went wrong ({type(error).__name__}). Try Refresh now."}
            AppHelper.callAfter(self._deliver, result)


# Jobs. Each runs on the worker thread and returns what the menu should show.

def _gather(force: bool = False) -> dict:
    kc = keychain.default_keychain()
    added = switch.auto_save_active(kc)
    items = overview.collect(kc, AccountStore.load().accounts, force=force)
    result = {"items": items, "at": time.time()}
    if added is not None:
        result["message"] = f"Added account {added.account.label}, the one Claude Code uses."
    return result


def _refresh_job(force: bool = False) -> dict:
    """Read usage, then let auto-switch act on it when it is on. `force` is
    Refresh now: read every account, not only those due."""
    result = _gather(force)
    settings = Settings.load()
    if not settings.auto_switch:
        return result
    candidates = overview.candidates(result["items"])
    target = choose.auto_switch_target(
        candidates, overview.active_uuid(), settings.limit, datetime.now(timezone.utc)
    )
    if target is None:
        return result
    switched = switch.switch_to(keychain.default_keychain(), target.uuid)
    return {"message": f"Auto-switched to account {switched.target.label}.", **_gather()}


def _switch_job(pick: Callable[[list], str | None], none_message: str) -> Callable[[], dict]:
    def job() -> dict:
        gathered = _gather()
        uuid = pick(gathered["items"])
        if uuid is None:
            return {"message": none_message, **gathered}
        result = switch.switch_to(keychain.default_keychain(), uuid)
        if result.already_active:
            message = f"Already using account {result.target.label}."
        else:
            message = f"Switched to account {result.target.label}."
        return {"message": message, **_gather()}

    return job


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _candidates(items) -> list:
    return overview.candidates(items)


def _pick_best(items) -> str | None:
    target = choose.best_account(_candidates(items), _now())
    return target.uuid if target else None


def _pick_rotate(items) -> str | None:
    target = choose.next_account([i.account for i in items if not i.in_run], overview.active_uuid())
    return target.uuid if target else None


def _pick_available(items) -> str | None:
    target = choose.next_available(_candidates(items), overview.active_uuid(), Settings.load().limit, _now())
    return target.uuid if target else None


def _action_job(action: Callable[[], str]) -> Callable[[], dict]:
    def job() -> dict:
        return {"message": action(), **_gather()}

    return job


def _save_current() -> str:
    result = switch.save_current(keychain.default_keychain())
    return f"{'Added' if result.created else 'Updated'} account {result.account.label}."


class Controller(NSObject):
    def init(self):
        self = objc.super(Controller, self).init()
        if self is None:
            return None
        self.items = []
        self.updated_at = None
        self.message = None
        self.menu_open = False
        self.rebuild_waiting = False
        self.pending = 0
        self.signing_in = False
        self.settings = Settings.load()
        self.refresh_timer = None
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
        self.schedule_refresh()
        self.tick_timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            TICK_SECONDS, self, "tick:", None, True
        )

    @objc.python_method
    def schedule_refresh(self):
        if self.refresh_timer is not None:
            self.refresh_timer.invalidate()
        self.refresh_timer = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            self.settings.refresh_seconds, self, "refresh:", None, True
        )

    # Results from the worker, on the main thread.

    @objc.python_method
    def deliver(self, result: dict):
        self.pending -= 1
        if "items" in result:
            self.items = menu_model.keep_last_known(result["items"], self.items)
            self.updated_at = result["at"]
        self.message = result.get("message")
        self.update_status()
        self.rebuild_when_closed()

    @objc.python_method
    def update_status(self):
        now = _now()
        usage = menu_model.active_usage(self.items)
        active = next((item.account for item in self.items if item.active), None)
        name = menu_model.title_name(active) if self.settings.show_name else ""
        button = self.status_item.button()
        button.setImage_(icon_image(menu_model.icon_level(usage, now)))
        if self.updated_at is None:
            button.setTitle_("")
            return
        text = menu_model.title_text(usage, now, self.settings.title_mode, self.settings.show_models, name)
        button.setTitle_(f" {text}" if text else "")

    @objc.python_method
    def rebuild_when_closed(self):
        if self.menu_open:
            self.rebuild_waiting = True
        else:
            self.rebuild()

    # The menu.

    @objc.python_method
    def item(self, menu, title, action=None, represented=None, key="", state=None, enabled=None):
        entry = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("", action, key)
        if isinstance(title, str):
            entry.setTitle_(title)
        else:
            entry.setAttributedTitle_(title)
        if action:
            entry.setTarget_(self)
        entry.setEnabled_(action is not None if enabled is None else enabled)
        if represented is not None:
            entry.setRepresentedObject_(represented)
        if state is not None:
            entry.setState_(NSControlStateValueOn if state else NSControlStateValueOff)
        menu.addItem_(entry)
        return entry

    @objc.python_method
    def submenu(self, menu, title) -> NSMenu:
        child = NSMenu.alloc().init()
        child.setAutoenablesItems_(False)
        parent = self.item(menu, title, enabled=True)
        parent.setSubmenu_(child)
        return child

    @objc.python_method
    def rebuild(self):
        menu = self.menu
        menu.removeAllItems()
        now = _now()
        seconds_ago = None if self.updated_at is None else time.time() - self.updated_at
        self.item(menu, grey_title(menu_model.header_text(self.settings.auto_switch, seconds_ago)))
        if self.message:
            self.item(menu, grey_title(self.message))
        menu.addItem_(NSMenuItem.separatorItem())
        for block in menu_model.blocks(self.items, now):
            self.item(menu, account_title(block), "chooseAccount:", block.uuid, state=block.active)
        if not self.items and self.updated_at is not None:
            self.item(menu, grey_title("No saved accounts yet. Use More › Add account."))
        menu.addItem_(NSMenuItem.separatorItem())
        self.item(menu, "Switch to best", "switchBest:")
        self.item(menu, "Rotate to next", "switchRotate:")
        self.item(menu, "Refresh now", "refresh:")
        menu.addItem_(NSMenuItem.separatorItem())
        self.build_more(self.submenu(menu, "More"))
        self.build_settings(self.submenu(menu, "Settings"))
        self.item(menu, "Quit", "quit:")

    @objc.python_method
    def build_more(self, more):
        accounts = [item.account for item in self.items] or AccountStore.load().accounts
        self.item(more, "Next available", "switchAvailable:")
        more.addItem_(NSMenuItem.separatorItem())
        add = self.submenu(more, "Add account")
        self.item(add, "Sign in to another account…", "signIn:")
        self.item(add, "From current login", "addCurrent:")
        self.item(add, "From setup-token…", "addToken:")
        toggle = self.submenu(more, "Disable / enable account")
        remove = self.submenu(more, "Remove account")
        for account in accounts:
            label = f"{account.number}  {account.email or account.name}"
            self.item(toggle, label + ("  (disabled)" if account.disabled else ""), "toggleAccount:", account.uuid)
            self.item(remove, label, "removeAccount:", account.uuid)
        if not accounts:
            self.item(toggle, "No saved accounts")
            self.item(remove, "No saved accounts")
        self.item(more, "Refresh current credentials", "addCurrent:")
        past = self.submenu(more, "Switch history")
        entries = history.load()
        for entry in entries[:20]:
            self.item(past, entry.text())
        if not entries:
            self.item(past, "No switches yet")

    @objc.python_method
    def build_settings(self, menu):
        s = self.settings
        self.item(menu, "Show account name in menu bar", "toggleShowName:", state=s.show_name)
        title = self.submenu(menu, "Title percentage")
        for mode, label in TITLE_CHOICES:
            self.item(title, label, "setTitleMode:", mode, state=s.title_mode == mode)
        self.item(menu, "Show model limits in title", "toggleShowModels:", state=s.show_models)
        interval = self.submenu(menu, "Refresh interval")
        for seconds in REFRESH_CHOICES:
            self.item(interval, REFRESH_NAMES[seconds], "setRefresh:", seconds, state=s.refresh_seconds == seconds)
        self.item(menu, "Auto-switch accounts", "toggleAuto:", state=s.auto_switch)
        threshold = self.submenu(menu, "Auto-switch threshold")
        for percent in sorted(set(LIMIT_CHOICES) | {s.limit}):
            self.item(threshold, f"{percent}%", "setLimit:", percent, state=s.limit == percent)
        menu.addItem_(NSMenuItem.separatorItem())
        self.item(menu, "Start at login", "toggleLogin:", state=login_item.is_on())

    def menuWillOpen_(self, menu):
        if menu is self.menu:
            self.menu_open = True

    def menuDidClose_(self, menu):
        if menu is not self.menu:
            return
        self.menu_open = False
        if self.rebuild_waiting:
            self.rebuild_waiting = False
            self.rebuild()

    # Actions.

    @objc.python_method
    def run_job(self, job, message):
        """Queue a job. Jobs run one at a time, in order, so a click made while
        a refresh is running still happens right after it."""
        self.pending += 1
        self.message = message
        self.rebuild_when_closed()
        self.worker.submit(job)

    @objc.python_method
    def change_settings(self, **changes):
        for key, value in changes.items():
            setattr(self.settings, key, value)
        self.settings.save()
        self.update_status()
        self.rebuild_when_closed()

    def refresh_(self, sender):
        if sender is not None and not isinstance(sender, NSMenuItem):
            if self.pending:  # the timer skips a beat while other work is queued
                return
            self.run_job(_refresh_job, self.message)
            return
        forced = isinstance(sender, NSMenuItem)  # Refresh now, clicked
        self.run_job(lambda: _refresh_job(forced), "Reading usage…")

    def tick_(self, timer):
        if self.updated_at is not None:
            self.update_status()
            self.rebuild_when_closed()

    def chooseAccount_(self, sender):
        uuid = sender.representedObject()
        if any(item.active and item.account.uuid == uuid for item in self.items):
            return
        self.run_job(_switch_job(lambda items: uuid, ""), "Switching…")

    def switchBest_(self, sender):
        self.run_job(_switch_job(_pick_best, "Could not read usage for any saved account."), "Switching…")

    def switchRotate_(self, sender):
        self.run_job(_switch_job(_pick_rotate, "There is no other enabled account."), "Switching…")

    def switchAvailable_(self, sender):
        message = f"No other enabled account is under {self.settings.limit}%."
        self.run_job(_switch_job(_pick_available, message), "Switching…")

    def addCurrent_(self, sender):
        self.run_job(_action_job(_save_current), "Saving the current login…")

    @objc.python_method
    def in_terminal(self, subcommand: str, message: str):
        """Run a smartswap command in a new Terminal window; the result shows
        up in the menu at the next refresh."""
        command = f"{shlex.quote(sys.executable)} -m smartswap.cli {subcommand}"
        script = f'tell application "Terminal"\nactivate\ndo script {json.dumps(command)}\nend tell'
        subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
        self.message = message
        self.rebuild_when_closed()

    def signIn_(self, sender):
        """Run Claude Code's sign-in out of sight; the browser opens for it."""
        if self.signing_in:
            return
        self.signing_in = True
        self.message = "Sign in in the browser window that opened…"
        self.rebuild_when_closed()

        def job():
            try:
                result = signin.sign_in(keychain.default_keychain(), run=signin.quiet_runner)
                if result.created:
                    message = f"Added account {result.account.label}. Click it to switch."
                else:
                    message = f"Updated account {result.account.label}."
            except EXPECTED_ERRORS as error:
                message = f"{error} Try again, or run `smartswap login` in Terminal."
            except Exception as error:  # never show details that may hold a secret
                message = f"The sign-in did not work ({type(error).__name__}). Run `smartswap login` in Terminal."
            AppHelper.callAfter(self.signed_in, message)

        threading.Thread(target=job, name="smartswap-sign-in", daemon=True).start()

    @objc.python_method
    def signed_in(self, message: str):
        self.signing_in = False

        def refresh_and_report() -> dict:
            result = _refresh_job()
            result.setdefault("message", message)
            return result

        self.run_job(refresh_and_report, message)

    def addToken_(self, sender):
        self.in_terminal("add-token", "Paste the setup token in Terminal. The account appears here after it.")

    def toggleAccount_(self, sender):
        uuid = sender.representedObject()
        account = next((item.account for item in self.items if item.account.uuid == uuid), None)
        disable = not (account.disabled if account else False)

        def action() -> str:
            changed = switch.set_disabled(uuid, disable)
            return f"Account {changed.label} is now {'disabled' if disable else 'enabled'}."

        self.run_job(_action_job(action), "Saving…")

    def removeAccount_(self, sender):
        uuid = sender.representedObject()
        account = next((item.account for item in self.items if item.account.uuid == uuid), None)
        label = account.label if account else "this account"
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        alert = NSAlert.alloc().init()
        alert.setMessageText_(f"Remove account {label} from Smart-Swap?")
        alert.setInformativeText_("Its saved login is deleted from Smart-Swap. Claude Code's own login is not changed.")
        alert.addButtonWithTitle_("Remove")
        alert.addButtonWithTitle_("Cancel")
        if alert.runModal() != NSAlertFirstButtonReturn:
            return

        def action() -> str:
            removed = switch.forget(keychain.default_keychain(), uuid)
            return f"Removed account {removed.label}."

        self.run_job(_action_job(action), "Removing…")

    def toggleShowName_(self, sender):
        self.change_settings(show_name=not self.settings.show_name)

    def setTitleMode_(self, sender):
        self.change_settings(title_mode=sender.representedObject())

    def toggleShowModels_(self, sender):
        self.change_settings(show_models=not self.settings.show_models)

    def setRefresh_(self, sender):
        self.change_settings(refresh_seconds=int(sender.representedObject()))
        self.schedule_refresh()

    def toggleAuto_(self, sender):
        self.change_settings(auto_switch=not self.settings.auto_switch)
        if self.settings.auto_switch:
            self.refresh_(None)

    def setLimit_(self, sender):
        self.change_settings(limit=int(sender.representedObject()))

    def toggleLogin_(self, sender):
        if login_item.is_on():
            login_item.turn_off()
        else:
            login_item.turn_on()
        self.rebuild_when_closed()

    def quit_(self, sender):
        NSApplication.sharedApplication().terminate_(None)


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
