"""The menu bar app, drawn with AppKit through PyObjC.

Layout follows the menu the user uses every day (SPEC.md, "The menu the user
layout"): a header, one item per account, then Best account, Next and
Update, the auto-switch switch, Accounts, Settings and Quit.

The main thread only draws. One worker thread does every Keychain read,
network request and switch, one job at a time, and hands the result back to
the main thread. The menu is not rebuilt while it is open; a new result waits
until it closes. What to show comes from `menu_model`, which has the tests.
"""

import fcntl
import math
from pathlib import Path
import json
import os
import queue
import shlex
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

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
    NSForegroundColorAttributeName,
    NSImage,
    NSImageLeft,
    NSMakeRect,
    NSMenu,
    NSMenuItem,
    NSModalResponseOK,
    NSOpenPanel,
    NSParagraphStyleAttributeName,
    NSRoundLineCapStyle,
    NSRoundLineJoinStyle,
    NSRunningApplication,
    NSApplicationActivateAllWindows,
    NSStatusBar,
    NSWorkspace,
    NSVariableStatusItemLength,
)
from Foundation import NSObject, NSRunLoop, NSRunLoopCommonModes, NSTimer
from PyObjCTools import AppHelper

from . import alerts, choose, claude_hooks, history, keychain, limit_catcher, sessions, login_item, menu_model, menu_views, overview, paths, signin, sounds, switch
from .cli import EXPECTED_ERRORS
from .settings import (
    ALERT_EVENTS,
    ALERT_LEVEL_CHOICES,
    ALERT_VOLUME_CHOICES,
    LIMIT_CHOICES,
    QUIET_CHOICES,
    SPEAK,
    REFRESH_CHOICES,
    STYLE_CARDS,
    STYLE_COMPACT,
    STYLE_RINGS,
    TITLE_BOTH,
    TITLE_NONE,
    TITLE_SESSION,
    TITLE_WEEKLY,
    Settings,
)
from .store import AccountStore, display_title

TICK_SECONDS = 60
# Selecting one tab by its terminal device, where the app allows it.
TAB_SCRIPTS = {
    "Terminal": (
        'tell application "Terminal"\n repeat with w in windows\n repeat with t in tabs of w\n'
        ' if tty of t is "TTY" then\n set selected of t to true\n set index of w to 1\n end if\n'
        ' end repeat\n end repeat\nend tell'),
    "iTerm": (
        'tell application "iTerm2"\n repeat with w in windows\n repeat with t in tabs of w\n'
        ' repeat with s in sessions of t\n if tty of s is "TTY" then\n select w\n select t\n end if\n'
        ' end repeat\n end repeat\n end repeat\nend tell'),
}
FRAME_SECONDS = 1 / 60
FILL_SECONDS = 0.8  # bars and rings fill in this long after the menu opens
TURN_SECONDS = 0.9  # one full turn of the icon's arrows while switching
SOUND_TIP = "Choose this sound; it plays once so you can hear it."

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


TITLE_CHOICES = (
    (TITLE_NONE, "No figures"),
    (TITLE_SESSION, "5-hour only"),
    (TITLE_WEEKLY, "Weekly only"),
    (TITLE_BOTH, "5-hour and weekly"),
)
REFRESH_NAMES = {30: "30 seconds", 60: "1 minute", 300: "5 minutes"}
STYLE_CHOICES = ((STYLE_CARDS, "Cards"), (STYLE_COMPACT, "Compact"), (STYLE_RINGS, "Rings"))
ALERT_EVENT_NAMES = (
    ("level", "Usage reaches a level"),
    ("switched", "Auto-switch moves to another account"),
    ("available", "An account can be used again"),
    ("login", "A login has ended"),
    ("all_full", "Every account is at its limit"),
    ("waiting", "A session is waiting for you"),
)


def _rgb(rgb: tuple[int, int, int]) -> NSColor:
    r, g, b = rgb
    return NSColor.colorWithSRGBRed_green_blue_alpha_(r / 255, g / 255, b / 255, 1.0)


def _arrows(scale: float, centre: float, angle: float = 0.0) -> list:
    """The ⇄ strokes as paths, scaled from the 24-unit grid around `centre`
    and turned by `angle` degrees."""
    turn = math.radians(angle)
    cos, sin = math.cos(turn), math.sin(turn)

    def point(x, y):
        dx, dy = (x - 12) * scale, (y - 12) * scale
        return (centre + dx * cos - dy * sin, centre + dx * sin + dy * cos)

    paths = []
    for stroke in ARROW_STROKES:
        path = NSBezierPath.bezierPath()
        path.setLineCapStyle_(NSRoundLineCapStyle)
        path.setLineJoinStyle_(NSRoundLineJoinStyle)
        first, *rest = stroke
        path.moveToPoint_(point(*first))
        for x, y in rest:
            path.lineToPoint_(point(x, y))
        paths.append(path)
    return paths


def icon_image(level: str, percent: float | None = None, ring: bool = False, angle: float = 0.0,
               waiting: bool = False) -> NSImage:
    """The ⇄ symbol. Without the ring: a template image macOS colours itself
    under 70%, orange or red above. With the ring (Menu bar shows › Usage
    ring): a thin ring around smaller arrows fills with `percent` in green,
    orange or red; the arrows turn by `angle` while switching."""
    colour = ICON_COLOURS.get(level)
    centre = ICON_POINTS / 2

    def draw(rect):
        if not ring:
            (_rgb(colour) if colour else NSColor.blackColor()).setStroke()
            for path in _arrows(ICON_POINTS / 24, centre, angle):
                path.setLineWidth_(1.7 * ICON_POINTS / 24)
                path.stroke()
            return True
        radius, width = centre - 1.2, 1.7
        track = NSBezierPath.bezierPathWithOvalInRect_(
            NSMakeRect(centre - radius, centre - radius, 2 * radius, 2 * radius))
        track.setLineWidth_(width)
        NSColor.labelColor().colorWithAlphaComponent_(0.25).setStroke()
        track.stroke()
        share = max(0.0, min(percent or 0.0, 100.0)) / 100
        if share > 0:
            arc = NSBezierPath.bezierPath()
            arc.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_clockwise_(
                (centre, centre), radius, -90, -90 + 360 * share, False)
            arc.setLineWidth_(width)
            arc.setLineCapStyle_(NSRoundLineCapStyle)
            _rgb(METER_COLOURS[level]).setStroke()
            arc.stroke()
        NSColor.labelColor().setStroke()
        for path in _arrows(0.4, centre, angle):
            path.setLineWidth_(1.35)
            path.stroke()
        if waiting:  # a session is waiting for you
            _rgb(METER_COLOURS[menu_model.LOW]).setFill()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(ICON_POINTS - 6.5, 0, 6.5, 6.5)).fill()
        return True

    image = NSImage.imageWithSize_flipped_drawingHandler_((ICON_POINTS, ICON_POINTS), True, draw)
    if waiting and not ring:  # the plain icon gets the dot too
        def dotted(rect, plain=draw):
            plain(rect)
            _rgb(METER_COLOURS[menu_model.LOW]).setFill()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(ICON_POINTS - 6.5, 0, 6.5, 6.5)).fill()
            return True
        image = NSImage.imageWithSize_flipped_drawingHandler_((ICON_POINTS, ICON_POINTS), True, dotted)
        return image
    image.setTemplate_(not ring and colour is None)
    return image


def _font(size: float, weight=NSFontWeightRegular, digits: bool = False) -> NSFont:
    if digits:
        return NSFont.monospacedDigitSystemFontOfSize_weight_(size, weight)
    return NSFont.systemFontOfSize_weight_(size, weight)


def _text(text: str, font: NSFont, colour: NSColor, paragraph=None) -> NSAttributedString:
    attrs = {NSFontAttributeName: font, NSForegroundColorAttributeName: colour}
    if paragraph is not None:
        attrs[NSParagraphStyleAttributeName] = paragraph
    return NSAttributedString.alloc().initWithString_attributes_(text, attrs)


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
                result = {"message": f"Something went wrong ({type(error).__name__}). Click Refresh to try again."}
            AppHelper.callAfter(self._deliver, result)


# Jobs. Each runs on the worker thread and returns what the menu should show.

def _gather(force: bool = False) -> dict:
    kc = keychain.default_keychain()
    added = switch.auto_save_active(kc)
    switch.fill_missing_plans(kc)
    accounts = AccountStore.load().accounts
    items = overview.collect(kc, accounts, force=force)
    result = {"items": items, "at": time.time(), "sessions": sessions.scan([a.uuid for a in accounts])}
    if added is not None:
        result["message"] = f"Added account {added.account.label}, the one Claude Code uses."
    return result


def _refresh_job(force: bool = False) -> dict:
    """Read usage, let auto-switch act on it when it is on, then decide which
    sound alerts are new. `force` is Refresh: read every account, not only
    those due."""
    result = _gather(force)
    settings = Settings.load()
    switched = None
    if settings.auto_switch:
        items = result["items"]
        decision = choose.auto_switch_decision(
            overview.candidates(items), overview.active_uuid(), settings.limit, _now(), overview.forecasts(items)
        )
        if decision is not None:
            done = switch.switch_to(keychain.default_keychain(), decision.target.uuid, decision.reason, history.AUTO)
            message = switched_text(done, decision.reason)
            result = {"message": message, "switched": True, **_gather()}
            switched = alerts.Alert("switched", message)
    result["alerts"] = _new_alerts(result["items"], settings, switched)
    return result


def switched_text(done, reason: str) -> str:
    """For example `Switched to Personal: Work's 5-hour reached 91%.`"""
    to = display_title(done.target)
    if done.outgoing is None:
        return f"Switched to {to}: {reason}."
    return f"Switched to {to}: {display_title(done.outgoing.account)}'s {reason}."


def _new_alerts(items, settings: Settings, switched) -> list[str]:
    """Alerts are worked out on every read, sound on or off, so turning
    sounds on later does not replay old ones."""
    state = alerts.load_state()
    found = alerts.evaluate(items, settings, state, datetime.now(timezone.utc))
    alerts.save_state(state)
    if switched is not None and "switched" in settings.alert_events:
        found.insert(0, switched)
    return [a.message for a in found]


# A limit line written this soon after a switch may still come from a session
# that had not picked up the new login yet, so it does not count.
LIMIT_GRACE_SECONDS = 60
LIMIT_POLL_SECONDS = 3


def _limit_job(hit: limit_catcher.Hit) -> dict:
    """Claude Code said the active account hit a limit: move to the best other
    account at once and say what happened. With auto-switch off, only say
    which account has room."""
    last = next(iter(history.load()), None)
    if last is not None and hit.at < last.at + timedelta(seconds=LIMIT_GRACE_SECONDS):
        return {}
    gathered = _gather()
    items = gathered["items"]
    active = next((item.account for item in items if item.active), None)
    who = display_title(active) if active else "The active account"
    settings = Settings.load()
    target = choose.best_other(overview.candidates(items), overview.active_uuid(), settings.limit, _now())
    if target is None:
        message = f"{who} {hit.reason()}. Every other account is at its limit too."
        said = [message] if "all_full" in settings.alert_events else []
        return {"message": message, "alerts": said, **gathered}
    if not settings.auto_switch:  # the person switches by hand: say so, do not move
        message = f"{who} {hit.reason()}. {display_title(target)} has room: click it to switch."
        said = [message] if "switched" in settings.alert_events else []
        return {"message": message, "alerts": said, **gathered}
    done = switch.switch_to(keychain.default_keychain(), target.uuid, hit.reason(), history.LIMIT)
    message = f"{who} {hit.reason()}. Switched to {display_title(done.target)}. Type “continue” in Claude Code."
    said = [message] if "switched" in settings.alert_events else []
    return {"message": message, "alerts": said, "switched": True, **_gather()}


def _sessions_job() -> dict:
    """Only the sessions: fast, after a hook event. Leaves the message alone."""
    return {"sessions": sessions.scan([a.uuid for a in AccountStore.load().accounts]), "quiet": True}


def _switch_job(pick: Callable[[list], tuple[str, str] | None], none_message: str) -> Callable[[], dict]:
    """`pick` returns the account to move to and why, or None."""
    def job() -> dict:
        gathered = _gather()
        picked = pick(gathered["items"])
        if picked is None:
            return {"message": none_message, "switch_job": True, **gathered}
        uuid, reason = picked
        result = switch.switch_to(keychain.default_keychain(), uuid, reason)
        if result.already_active:
            message = f"Already using {display_title(result.target)}."
        else:
            message = f"Switched to {display_title(result.target)}: {reason}."
        return {"message": message, "switch_job": True, **_gather()}

    return job


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _candidates(items) -> list:
    return overview.candidates(items)


def _pick_best(items) -> tuple[str, str] | None:
    choice = choose.best_choice(_candidates(items), _now())
    return (choice.target.uuid, choice.reason) if choice else None


def _pick_rotate(items) -> tuple[str, str] | None:
    target = choose.next_account([i.account for i in items if not i.in_run], overview.active_uuid())
    return (target.uuid, "next account") if target else None


def _pick_available(items) -> tuple[str, str] | None:
    target = choose.next_available(_candidates(items), overview.active_uuid(), Settings.load().limit, _now())
    return (target.uuid, "next with room") if target else None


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
        self.catching = False
        self.settings = Settings.load()
        self.icon_state = (menu_model.OK, None)
        self.icon_angle = 0.0
        self.sessions = []
        self.icon_turning = False  # a switch is running: keep turning
        self.icon_target = None  # finish the turn here, then stop
        self.anim_views = []
        self.anim_timer = None
        self.close_after_switch = False
        self.refresh_timer = None
        self.worker = Worker(self.deliver)
        return self

    @objc.python_method
    def start(self):
        self.status_item = NSStatusBar.systemStatusBar().statusItemWithLength_(NSVariableStatusItemLength)
        button = self.status_item.button()
        button.setImage_(icon_image(menu_model.OK, None, self.settings.show_ring))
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
        threading.Thread(target=self.watch_limits, name="smartswap-limits", daemon=True).start()

    @objc.python_method
    def watch_limits(self):
        """Off the main thread: look for limit lines in Claude Code's sessions,
        and for new events from Smart-Swap's Claude Code hook."""
        watcher = limit_catcher.Watcher()
        events_seen = 0.0
        while True:
            if self.settings.catch_limits:
                hits = watcher.poll(time.time())
                if hits:
                    AppHelper.callAfter(self.limit_hit, hits[-1])
            try:
                changed = sessions.events_file().stat().st_mtime
            except OSError:
                changed = 0.0
            if changed > events_seen:  # Claude Code's hook said something: look again now
                events_seen = changed
                AppHelper.callAfter(self.run_job, _sessions_job, None)
            time.sleep(LIMIT_POLL_SECONDS)

    @objc.python_method
    def limit_hit(self, hit):
        if self.catching:
            return
        self.catching = True

        def job() -> dict:
            try:
                return _limit_job(hit)
            finally:
                AppHelper.callAfter(self.caught)

        self.run_job(job, "Claude Code hit a limit. Checking the other accounts…")

    @objc.python_method
    def caught(self):
        self.catching = False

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
        # A switch someone asked for has finished, or nothing is left to run
        # (a switch that failed with an error says neither).
        if result.get("switch_job") or (self.pending == 0 and (self.icon_turning or self.close_after_switch)):
            self.turn_icon(False)
            if self.close_after_switch:
                self.close_after_switch = False
                self.close_menu()
        elif result.get("switched") and not self.icon_turning:  # auto-switch or the limit catcher
            self.turn_icon(False)
        if "items" in result:
            self.items = menu_model.keep_last_known(result["items"], self.items)
            self.updated_at = result["at"]
        if not result.get("quiet"):
            self.message = result.get("message")
        said = list(result.get("alerts") or [])
        if "sessions" in result:
            before = {s.pid for s in self.sessions if s.state == sessions.WAITING}
            fresh = [s for s in result["sessions"] if s.state == sessions.WAITING and s.pid not in before]
            if fresh and "waiting" in self.settings.alert_events:
                said += [menu_model.waiting_alert(s) for s in fresh]
            self.sessions = result["sessions"]
        if said:
            if alerts.should_sound(self.settings, datetime.now()):
                sounds.play(self.settings.alert_sound, self.settings.alert_volume, " ".join(said))
            if not self.message:
                self.message = said[0] + (f" (+{len(said) - 1} more)" if len(said) > 1 else "")
        self.update_status()
        self.rebuild_when_closed()

    @objc.python_method
    def draw_icon(self):
        level, percent = self.icon_state
        waiting = any(s.state == sessions.WAITING for s in self.sessions)
        image = icon_image(level, percent, self.settings.show_ring, self.icon_angle, waiting)
        self.status_item.button().setImage_(image)

    @objc.python_method
    def update_status(self):
        now = _now()
        usage = menu_model.active_usage(self.items)
        active = next((item.account for item in self.items if item.active), None)
        name = menu_model.title_name(active) if self.settings.show_name else ""
        self.icon_state = (menu_model.icon_level(usage, now), None if usage is None else usage.highest(now))
        self.draw_icon()
        button = self.status_item.button()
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
    def item(self, menu, title, action=None, represented=None, key="", state=None, enabled=None, tip=None):
        """A menu item. Its tooltip is `tip`, else the one menu_model.TIPS has
        for its title."""
        entry = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("", action, key)
        tip = tip or (menu_model.TIPS.get(title) if isinstance(title, str) else None)
        if tip:
            entry.setToolTip_(tip)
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
    def submenu(self, menu, title) -> NSMenu:  # its tooltip comes from menu_model.TIPS
        child = NSMenu.alloc().init()
        child.setAutoenablesItems_(False)
        parent = self.item(menu, title, enabled=True)
        parent.setSubmenu_(child)
        return child

    @objc.python_method
    def view_item(self, menu, view, action=None, represented=None, tip=None):
        self.anim_views.append(view)
        entry = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_("", action, "")
        if tip:
            view.setToolTip_(tip)
        entry.setView_(view)
        if action:
            entry.setTarget_(self)
        entry.setEnabled_(True)
        if represented is not None:
            entry.setRepresentedObject_(represented)
        menu.addItem_(entry)
        return entry

    @objc.python_method
    def rebuild(self):
        """Build the menu in the chosen style (Settings › Menu style): Cards
        (the user's design), Compact (one row per account) or Rings."""
        menu = self.menu
        menu.removeAllItems()
        self.anim_views = []
        now = _now()
        seconds_ago = None if self.updated_at is None else time.time() - self.updated_at
        style = self.settings.menu_style
        blocks = menu_model.blocks(self.items, now, self.settings.limit, self.sessions)
        self.view_item(menu, menu_views.header(menu_model.updated_text(seconds_ago), self.message))
        runway = menu_model.runway(self.items, now)
        if runway is not None:
            self.view_item(menu, menu_views.runway_view(runway), tip=menu_model.RUNWAY_TIP)
        if style == STYLE_RINGS:
            active = [b for b in blocks if b.active]
            others = [b for b in blocks if not b.active]
            for block in active:
                self.view_item(menu, menu_views.rings_active(block), tip=menu_model.ACTIVE_CARD_TIP)
            self.add_waiting(menu)
            if others:
                self.view_item(menu, menu_views.section_label("Other accounts" if active else "Accounts"))
            for block in others:
                self.view_item(menu, menu_views.rings_row(block), "chooseAccount:", block.uuid,
                               tip=menu_model.ACTIVE_CARD_TIP if block.active else menu_model.CARD_TIP)
        elif style == STYLE_COMPACT:
            for block in blocks:
                self.view_item(menu, menu_views.compact_row(block), "chooseAccount:", block.uuid,
                               tip=menu_model.ACTIVE_CARD_TIP if block.active else menu_model.CARD_TIP)
            self.add_waiting(menu)
        else:
            active = [b for b in blocks if b.active]
            others = [b for b in blocks if not b.active]
            for block in active:
                self.view_item(menu, menu_views.hero_card(block), tip=menu_model.ACTIVE_CARD_TIP)
            self.add_waiting(menu)
            if others:
                self.view_item(menu, menu_views.section_label("Other accounts" if active else "Accounts"))
            for block in others:
                self.view_item(menu, menu_views.other_row(block), "chooseAccount:", block.uuid,
                               tip=menu_model.CARD_TIP)
        if not self.items and self.updated_at is not None:
            self.item(menu, grey_title("No saved accounts yet. Use Accounts › Sign in with another account…"))
        menu.addItem_(NSMenuItem.separatorItem())
        capacity = menu_model.capacity(self.items, self.settings.limit, now)
        if capacity is not None:
            self.view_item(menu, menu_views.capacity_view(capacity), tip=menu_model.TIMELINE_TIP)
            menu.addItem_(NSMenuItem.separatorItem())
        if style == STYLE_COMPACT:
            _, hints = menu_model.button_hints(self.items, now)
            for (title, action, symbol), hint in zip((
                ("Go to the best account", "switchBest:", "star"),
                ("Go to the next account", "switchRotate:", "arrow.left.arrow.right"),
                ("Update usage now", "refresh:", "arrow.clockwise"),
            ), hints):
                entry = self.item(menu, title, action)
                entry.setToolTip_(hint)
                image = NSImage.imageWithSystemSymbolName_accessibilityDescription_(symbol, None)
                if image is not None:
                    entry.setImage_(image)
        else:
            idle, hints = menu_model.button_hints(self.items, now)
            buttons = list(zip(menu_model.BUTTONS, ("switchBest:", "switchRotate:", "refresh:")))
            self.view_item(menu, menu_views.button_row(self, buttons, hints, idle))
        menu.addItem_(NSMenuItem.separatorItem())
        title = f"Auto-switch at {self.settings.limit}%"
        kept = history.kept_text(history.kept_you_working(history.load(), now))
        note = menu_model.auto_note(self.settings.auto_switch, kept)
        self.view_item(menu, menu_views.toggle_row(title, self.settings.auto_switch, self, "toggleAuto:", note),
                       tip=menu_model.auto_tip(self.settings.limit))
        self.build_more(self.submenu(menu, "Accounts"))
        self.build_settings(self.submenu(menu, "Settings"))
        self.item(menu, "Quit Smart-Swap", "quit:", key="q")

    @objc.python_method
    def add_waiting(self, menu):
        """A row per session waiting for you (at most 3), then how many more."""
        rows, more = menu_model.waiting_rows(self.sessions)
        for row in rows:
            self.view_item(menu, menu_views.waiting_row(row), "focusSession:", row.pid,
                           tip=f"Click to bring {row.app or 'its app'} to the front.")
        if more:
            self.item(menu, grey_title(f"+{more} more waiting for you"))

    @objc.python_method
    def build_more(self, more):
        """Accounts ›: move, add, skip, forget, and recent switches."""
        accounts = [item.account for item in self.items] or AccountStore.load().accounts
        self.item(more, "Next account with room", "switchAvailable:")
        more.addItem_(NSMenuItem.separatorItem())
        self.item(more, "Sign in with another account…", "signIn:")
        self.item(more, "Use Claude Code's current account", "addCurrent:")
        self.item(more, "Paste a setup token…", "addToken:")
        more.addItem_(NSMenuItem.separatorItem())
        skip = self.submenu(more, "Skip when switching")
        forget = self.submenu(more, "Forget an account")
        for account in accounts:
            label = f"{account.number}  {account.email or account.name}"
            self.item(skip, label, "toggleAccount:", account.uuid, state=account.disabled,
                      tip="Ticked: never switched to. Click to change.")
            self.item(forget, label + "…", "removeAccount:", account.uuid,
                      tip="Delete everything Smart-Swap kept for this account. Asks first.")
        if not accounts:
            self.item(skip, "No saved accounts")
            self.item(forget, "No saved accounts")
        more.addItem_(NSMenuItem.separatorItem())
        self.item(more, "Save the current login again", "addCurrent:")
        past = self.submenu(more, "Recent switches")
        entries = history.load()
        kept = history.kept_text(history.kept_you_working(entries, _now()))
        if kept:
            self.item(past, grey_title(kept + "."))
            past.addItem_(NSMenuItem.separatorItem())
        names = menu_model.short_names(accounts)
        for entry in entries[:20]:
            self.item(past, entry.text(names))
        if not entries:
            self.item(past, "No switches yet")

    @objc.python_method
    def build_settings(self, menu):
        s = self.settings
        style = self.submenu(menu, "Menu style")
        for value, label in STYLE_CHOICES:
            self.item(style, label, "setMenuStyle:", value, state=s.menu_style == value)
        bar = self.submenu(menu, "Menu bar shows")
        self.item(bar, "Usage ring", "toggleShowRing:", state=s.show_ring)
        self.item(bar, "Account name", "toggleShowName:", state=s.show_name)
        bar.addItem_(NSMenuItem.separatorItem())
        for mode, label in TITLE_CHOICES:
            self.item(bar, label, "setTitleMode:", mode, state=s.title_mode == mode)
        bar.addItem_(NSMenuItem.separatorItem())
        self.item(bar, "Model figures", "toggleShowModels:", state=s.show_models)
        every = self.submenu(menu, "Read usage every")
        for seconds in REFRESH_CHOICES:
            self.item(every, REFRESH_NAMES[seconds], "setRefresh:", seconds, state=s.refresh_seconds == seconds,
                      tip=f"Read the active account's usage every {REFRESH_NAMES[seconds]}.")
        menu.addItem_(NSMenuItem.separatorItem())
        auto = self.submenu(menu, "Auto-switch")
        self.item(auto, "On", "toggleAuto:", state=s.auto_switch)
        auto.addItem_(NSMenuItem.separatorItem())
        for percent in sorted(set(LIMIT_CHOICES) | {s.limit}):
            self.item(auto, f"At {percent}%", "setLimit:", percent, state=s.limit == percent, tip=menu_model.limit_tip(percent))
        auto.addItem_(NSMenuItem.separatorItem())
        self.item(auto, "Also when Claude Code hits a limit", "toggleCatchLimits:", state=s.catch_limits)
        self.build_alerts(self.submenu(menu, "Sound alerts"))
        menu.addItem_(NSMenuItem.separatorItem())
        self.item(menu, "Your turn alerts", "toggleTurnAlerts:", state=claude_hooks.is_installed())
        self.item(menu, "Open at login", "toggleLogin:", state=login_item.is_on())

    @objc.python_method
    def build_alerts(self, menu):
        s = self.settings
        self.item(menu, "Sound alerts on", "toggleAlerts:", state=s.alerts_on)
        menu.addItem_(NSMenuItem.separatorItem())
        when = self.submenu(menu, "When")
        for event, label in ALERT_EVENT_NAMES:
            self.item(when, label, "toggleAlertEvent:", event, state=event in s.alert_events,
                      tip="Ticked: this makes a sound. Click to change.")
        levels = self.submenu(menu, "Levels")
        for level in ALERT_LEVEL_CHOICES:
            self.item(levels, f"{level}%", "toggleAlertLevel:", level, state=level in s.alert_levels,
                      tip=f"Make a sound when usage reaches {level}%.")
        sound = self.submenu(menu, "Sound")
        for name in sounds.CHIMES:
            self.item(sound, name, "setAlertSound:", name, state=s.alert_sound == name, tip=SOUND_TIP)
        sound.addItem_(NSMenuItem.separatorItem())
        for name in sounds.system_sounds():
            self.item(sound, name, "setAlertSound:", name, state=s.alert_sound == name, tip=SOUND_TIP)
        sound.addItem_(NSMenuItem.separatorItem())
        self.item(sound, "Speak the message", "setAlertSound:", SPEAK, state=s.alert_sound == SPEAK)
        custom = s.alert_sound not in (*sounds.CHIMES, *sounds.system_sounds(), SPEAK)
        title = f"Your file: {Path(s.alert_sound).name}" if custom else "Choose a file…"
        self.item(sound, title, "chooseAlertFile:", state=custom)
        volume = self.submenu(menu, "Volume")
        for value in ALERT_VOLUME_CHOICES:
            self.item(volume, f"{value}%", "setAlertVolume:", value, state=s.alert_volume == value,
                      tip="Choose this volume; a sample plays once.")
        scope = self.submenu(menu, "Which accounts")
        for value, label in (("active", "Active account only"), ("all", "All accounts")):
            self.item(scope, label, "setAlertScope:", value, state=s.alert_scope == value)
        quiet = self.submenu(menu, "Quiet hours")
        for value in QUIET_CHOICES:
            label = value.replace("-", " – ") if value else "Off"
            tip = f"No sounds from {value.replace('-', ' to ')}." if value else "Sounds at any hour."
            self.item(quiet, label, "setQuietHours:", value, state=s.quiet_hours == value, tip=tip)
        menu.addItem_(NSMenuItem.separatorItem())
        self.item(menu, "Play a test alert", "testAlert:")

    def menuWillOpen_(self, menu):
        if menu is self.menu:
            self.menu_open = True
            menu_views.Motion.phase = 0.0
            if not reduce_motion():
                menu_views.Motion.progress = 0.0
                self.start_animation()

    def menuDidClose_(self, menu):
        if menu is not self.menu:
            return
        self.menu_open = False
        menu_views.Motion.progress = 1.0
        for view in self.anim_views:
            if hasattr(view, "switching"):
                view.switching = False
        if self.rebuild_waiting:
            self.rebuild_waiting = False
            self.rebuild()

    # Motion.

    @objc.python_method
    def start_animation(self):
        if self.anim_timer is None:
            self.anim_timer = NSTimer.timerWithTimeInterval_target_selector_userInfo_repeats_(
                FRAME_SECONDS, self, "animate:", None, True)
            # Common modes: the timer also runs while the menu is open.
            NSRunLoop.currentRunLoop().addTimer_forMode_(self.anim_timer, NSRunLoopCommonModes)

    def animate_(self, timer):
        """One frame: fill the menu in, keep the glow and spinner moving, and
        turn the icon's arrows. Stops when nothing moves."""
        motion = menu_views.Motion
        busy = False
        if self.menu_open:
            motion.phase += FRAME_SECONDS
            filling = motion.progress < 1.0
            if filling:
                motion.progress = min(1.0, motion.phase / FILL_SECONDS)
            for view in self.anim_views:
                live = (hasattr(view, "glows") and view.glows() and not reduce_motion()) or getattr(
                    view, "switching", False)
                if filling or live:
                    view.setNeedsDisplay_(True)
                busy = busy or live
            busy = busy or filling
        if self.icon_turning or self.icon_target is not None:
            self.icon_angle += 360 * FRAME_SECONDS / TURN_SECONDS
            if not self.icon_turning and self.icon_angle >= self.icon_target:
                self.icon_angle, self.icon_target = 0.0, None
            self.draw_icon()
            busy = True
        if not busy:
            timer.invalidate()
            self.anim_timer = None

    @objc.python_method
    def turn_icon(self, on: bool):
        """Keep the arrows turning while a switch runs; when it ends, finish
        the half turn they are in (⇄ looks the same every half turn). Called
        with False and no switch running: one half turn, for an auto-switch."""
        if reduce_motion():
            return
        if on:
            self.icon_turning, self.icon_target = True, None
        elif self.icon_turning:
            self.icon_turning = False
            self.icon_target = (math.floor(self.icon_angle / 180) + 1) * 180
        else:
            self.icon_target = self.icon_angle + 180
        self.start_animation()

    # Actions.

    @objc.python_method
    def run_job(self, job, message):
        """Queue a job. Jobs run one at a time, in order, so a click made while
        a refresh is running still happens right after it."""
        self.pending += 1
        if message is not None:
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
        if isinstance(sender, NSTimer):
            if self.pending:  # the timer skips a beat while other work is queued
                return
            self.run_job(_refresh_job, self.message)
            return
        self.close_menu()
        forced = sender is not None  # Refresh, clicked
        self.run_job(lambda: _refresh_job(forced), "Reading usage…")

    def tick_(self, timer):
        if self.updated_at is not None:
            self.update_status()
            self.rebuild_when_closed()

    def chooseAccount_(self, sender):
        uuid = sender.representedObject()
        if any(item.active and item.account.uuid == uuid for item in self.items):
            return
        view = sender.view() if hasattr(sender, "view") else None
        if hasattr(view, "switching") and self.menu_open:
            view.switching = True  # the menu stays open with a spinner until the switch is done
            self.close_after_switch = True
            self.start_animation()
        self.turn_icon(True)
        self.run_job(_switch_job(lambda items: (uuid, "you picked it"), ""), "Switching…")

    def switchBest_(self, sender):
        self.close_menu()
        self.turn_icon(True)
        self.run_job(_switch_job(_pick_best, "Could not read usage for any saved account."), "Switching…")

    def switchRotate_(self, sender):
        self.close_menu()
        self.turn_icon(True)
        self.run_job(_switch_job(_pick_rotate, "There is no other enabled account."), "Switching…")

    def switchAvailable_(self, sender):
        message = f"No other enabled account is under {self.settings.limit}%."
        self.turn_icon(True)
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
        alert.setMessageText_(f"Forget account {label}?")
        alert.setInformativeText_("Smart-Swap deletes everything it kept for this account. Claude Code's own login is not changed.")
        alert.addButtonWithTitle_("Forget")
        alert.addButtonWithTitle_("Cancel")
        if alert.runModal() != NSAlertFirstButtonReturn:
            return

        def action() -> str:
            removed = switch.forget(keychain.default_keychain(), uuid)
            return f"Removed account {removed.label}."

        self.run_job(_action_job(action), "Removing…")

    def toggleShowRing_(self, sender):
        self.change_settings(show_ring=not self.settings.show_ring)

    def toggleShowName_(self, sender):
        self.change_settings(show_name=not self.settings.show_name)

    def toggleAlerts_(self, sender):
        self.change_settings(alerts_on=not self.settings.alerts_on)

    def toggleAlertEvent_(self, sender):
        event = sender.representedObject()
        chosen = set(self.settings.alert_events) ^ {event}
        self.change_settings(alert_events=[e for e in ALERT_EVENTS if e in chosen])

    def toggleAlertLevel_(self, sender):
        level = int(sender.representedObject())
        self.change_settings(alert_levels=sorted(set(self.settings.alert_levels) ^ {level}))

    def setAlertSound_(self, sender):
        choice = sender.representedObject()
        self.change_settings(alert_sound=choice)
        sounds.play(choice, self.settings.alert_volume, "This is how Smart-Swap alerts sound.")

    def chooseAlertFile_(self, sender):
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        panel = NSOpenPanel.openPanel()
        panel.setTitle_("Choose an alert sound")
        panel.setAllowedFileTypes_(["aiff", "aif", "wav", "mp3", "m4a", "caf"])
        if panel.runModal() == NSModalResponseOK and panel.URL() is not None:
            path = str(panel.URL().path())
            self.change_settings(alert_sound=path)
            sounds.play(path, self.settings.alert_volume)

    def setAlertVolume_(self, sender):
        self.change_settings(alert_volume=int(sender.representedObject()))
        sounds.play(self.settings.alert_sound, self.settings.alert_volume, "This loud.")

    def setAlertScope_(self, sender):
        self.change_settings(alert_scope=sender.representedObject())

    def setQuietHours_(self, sender):
        self.change_settings(quiet_hours=sender.representedObject())

    def testAlert_(self, sender):
        sounds.play(self.settings.alert_sound, self.settings.alert_volume, "Smart-Swap test alert.")

    def setMenuStyle_(self, sender):
        self.change_settings(menu_style=sender.representedObject())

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

    def toggleCatchLimits_(self, sender):
        self.change_settings(catch_limits=not self.settings.catch_limits)

    def setLimit_(self, sender):
        self.change_settings(limit=int(sender.representedObject()))

    def toggleTurnAlerts_(self, sender):
        """Add or take out Smart-Swap's hook in Claude Code's settings, after asking."""
        on = claude_hooks.is_installed()
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        alert = NSAlert.alloc().init()
        if on:
            alert.setMessageText_("Turn off Your turn alerts?")
            alert.setInformativeText_("Smart-Swap takes its hook out of Claude Code's settings. "
                                      "Everything else there stays as it is.")
            alert.addButtonWithTitle_("Turn off")
        else:
            alert.setMessageText_("Turn on Your turn alerts?")
            alert.setInformativeText_(
                "Smart-Swap adds a small hook to Claude Code's settings (~/.claude/settings.json), so Claude Code "
                "tells it when a session finishes or needs your approval. It runs in the background and never "
                "slows Claude Code. Everything else there stays as it is. Sessions started after this use it.")
            alert.addButtonWithTitle_("Turn on")
        alert.addButtonWithTitle_("Cancel")
        if alert.runModal() != NSAlertFirstButtonReturn:
            return
        try:
            claude_hooks.remove() if on else claude_hooks.install()
            self.message = "Your turn alerts are off." if on else "Your turn alerts are on for new Claude Code sessions."
        except (OSError, ValueError) as error:
            self.message = f"Could not change Claude Code's settings: {error}"
        self.rebuild_when_closed()

    def focusSession_(self, sender):
        """Bring the app of a waiting session to the front; in Terminal and
        iTerm, its own tab too."""
        pid = sender.representedObject()
        session = next((s for s in self.sessions if s.pid == pid), None)
        if session is None or session.app_pid is None:
            return
        app = NSRunningApplication.runningApplicationWithProcessIdentifier_(session.app_pid)
        if app is not None:
            app.activateWithOptions_(NSApplicationActivateAllWindows)
        script = TAB_SCRIPTS.get(session.app)
        if script and session.tty:
            subprocess.Popen(["osascript", "-e", script.replace("TTY", "/dev/" + session.tty)],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def toggleLogin_(self, sender):
        if login_item.is_on():
            login_item.turn_off()
        else:
            login_item.turn_on()
        self.rebuild_when_closed()

    @objc.python_method
    def close_menu(self):
        """Buttons inside the menu do not close it by themselves."""
        self.menu.cancelTracking()

    def quit_(self, sender):
        NSApplication.sharedApplication().terminate_(None)


def reduce_motion() -> bool:
    """The Mac's Reduce motion setting (Accessibility > Display)."""
    return bool(NSWorkspace.sharedWorkspace().accessibilityDisplayShouldReduceMotion())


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
