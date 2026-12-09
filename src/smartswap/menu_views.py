"""Native views for the Cards menu style (the user's design, design/menu-design.html).

Each view is drawn with system colours, so it follows light and dark mode and
the person's accent colour. Account cards draw their own highlight, as AppKit
asks of views in menu items, and close the menu before they act.
"""

import objc
from AppKit import (
    NSApp,
    NSAttributedString,
    NSBezierPath,
    NSColor,
    NSControlStateValueOff,
    NSControlStateValueOn,
    NSFont,
    NSFontAttributeName,
    NSFontWeightMedium,
    NSFontWeightRegular,
    NSFontWeightSemibold,
    NSForegroundColorAttributeName,
    NSLineBreakByTruncatingTail,
    NSLineBreakByWordWrapping,
    NSMakeRect,
    NSMutableParagraphStyle,
    NSParagraphStyleAttributeName,
    NSStringDrawingUsesLineFragmentOrigin,
    NSSwitch,
    NSTextAlignmentCenter,
    NSTextAlignmentRight,
    NSTextField,
    NSView,
)

from . import menu_model

WIDTH = 330.0
INSET = 5.0  # card edge from the menu edge
PAD = 14.0  # content edge from the menu edge
AVATAR = 24.0
TEXT_X = PAD + AVATAR + 8
LABEL_W = 44.0
TRACK_X = TEXT_X + LABEL_W + 4
PCT_W = 32.0
RESET_W = 50.0
TRACK_H = 5.0
METER_ROW = 15.0
TOP = 7.0

TONES = {
    menu_model.OK: (0x2F / 255, 0xB3 / 255, 0x5A / 255),
    menu_model.LOW: (0xF0 / 255, 0x8A / 255, 0x1C / 255),
    menu_model.OUT: (0xE5 / 255, 0x37 / 255, 0x2C / 255),
}


def _hex(colour: str) -> NSColor:
    value = colour.lstrip("#")
    r, g, b = (int(value[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return NSColor.colorWithSRGBRed_green_blue_alpha_(r, g, b, 1.0)


def _font(size: float, weight=NSFontWeightRegular, digits: bool = False) -> NSFont:
    if digits:
        return NSFont.monospacedDigitSystemFontOfSize_weight_(size, weight)
    return NSFont.systemFontOfSize_weight_(size, weight)


def _attrs(font, colour, align=None, wrap=False) -> dict:
    style = NSMutableParagraphStyle.alloc().init()
    style.setLineBreakMode_(NSLineBreakByWordWrapping if wrap else NSLineBreakByTruncatingTail)
    if align is not None:
        style.setAlignment_(align)
    return {NSFontAttributeName: font, NSForegroundColorAttributeName: colour, NSParagraphStyleAttributeName: style}


def _line(font) -> float:
    return round(font.ascender() - font.descender() + font.leading() + 1)


def draw_text(text, x, y, width, font, colour, align=None) -> None:
    NSAttributedString.alloc().initWithString_attributes_(text, _attrs(font, colour, align)).drawInRect_(
        NSMakeRect(x, y, width, _line(font))
    )


def text_width(text, font) -> float:
    return NSAttributedString.alloc().initWithString_attributes_(text, _attrs(font, NSColor.labelColor())).size().width


def wrapped_height(text, width, font) -> float:
    string = NSAttributedString.alloc().initWithString_attributes_(text, _attrs(font, NSColor.labelColor(), wrap=True))
    return float(string.boundingRectWithSize_options_((width, 1000), NSStringDrawingUsesLineFragmentOrigin).size.height)


def draw_wrapped(text, x, y, width, font, colour) -> float:
    string = NSAttributedString.alloc().initWithString_attributes_(text, _attrs(font, colour, wrap=True))
    height = wrapped_height(text, width, font)
    string.drawWithRect_options_(NSMakeRect(x, y, width, height), NSStringDrawingUsesLineFragmentOrigin)
    return height


def _pill(text, right, mid_y, filled: bool) -> None:
    font = _font(10.5, NSFontWeightSemibold if filled else NSFontWeightMedium)
    width = text_width(text, font) + 16
    rect = NSMakeRect(right - width, mid_y - 8, width, 16)
    path = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(rect, 8, 8)
    if filled:
        NSColor.controlAccentColor().setFill()
        path.fill()
        colour = NSColor.whiteColor()
    else:
        NSColor.separatorColor().setStroke()
        path.setLineWidth_(1)
        path.stroke()
        colour = NSColor.secondaryLabelColor()
    draw_text(text, rect.origin.x, mid_y - _line(font) / 2, width, font, colour, NSTextAlignmentCenter)


def _close_and_send(view) -> None:
    """Close the menu, then send the item's action, as a normal item would."""
    item = view.enclosingMenuItem()
    if item is None or not item.isEnabled():
        return
    menu = item.menu()
    while menu is not None and menu.supermenu() is not None:
        menu = menu.supermenu()
    if menu is not None:
        menu.cancelTracking()
    if item.action():
        NSApp.sendAction_to_from_(item.action(), item.target(), item)


class AccountCard(NSView):
    """One account: initial, title, email and plan, badge, then one compact
    line per window: label, bar, percentage, and its reset time."""

    @objc.python_method
    def setup(self, block: menu_model.Block):
        self.block = block
        return self

    @staticmethod
    def height_for(block: menu_model.Block) -> float:
        height = TOP + AVATAR + 5 + METER_ROW * len(block.meters)
        if block.message:
            height += wrapped_height(block.message, WIDTH - PAD - TEXT_X, _font(11)) + 3
        return height + 7

    def isFlipped(self):
        return True

    def acceptsFirstMouse_(self, event):
        return True

    def drawRect_(self, rect):
        block = self.block
        bounds = self.bounds()
        item = self.enclosingMenuItem()
        hovered = item is not None and item.isHighlighted() and not block.active
        card = NSMakeRect(INSET, 1, bounds.size.width - 2 * INSET, bounds.size.height - 2)
        if block.active or hovered:
            alpha = 0.16 if hovered else 0.10
            NSColor.controlAccentColor().colorWithAlphaComponent_(alpha).setFill()
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(card, 8, 8).fill()

        dim = block.disabled or block.in_run
        ink = NSColor.secondaryLabelColor() if dim else NSColor.labelColor()
        mute = NSColor.secondaryLabelColor()
        right = bounds.size.width - PAD

        avatar = NSMakeRect(PAD, TOP, AVATAR, AVATAR)
        _hex(block.colour).colorWithAlphaComponent_(0.55 if dim else 1.0).setFill()
        NSBezierPath.bezierPathWithOvalInRect_(avatar).fill()
        initial_font = _font(11.5, NSFontWeightSemibold)
        draw_text(block.initial, PAD, TOP + (AVATAR - _line(initial_font)) / 2, AVATAR, initial_font,
                  NSColor.whiteColor(), NSTextAlignmentCenter)

        badge_font = _font(10.5, NSFontWeightSemibold)
        badge_w = text_width(block.badge, badge_font) + 16
        text_w = right - badge_w - 8 - TEXT_X
        draw_text(block.title, TEXT_X, TOP - 2, text_w, _font(12.5, NSFontWeightSemibold), ink)
        draw_text(block.subtitle, TEXT_X, TOP + 12, text_w, _font(11), mute)
        _pill(block.badge, right, TOP + AVATAR / 2, filled=block.active)

        y = TOP + AVATAR + 5
        label_font, pct_font, reset_font = _font(11), _font(11, NSFontWeightSemibold, True), _font(10.5, digits=True)
        reset_x = right - RESET_W
        pct_x = reset_x - 6 - PCT_W
        track_w = pct_x - 6 - TRACK_X
        for meter in block.meters:
            draw_text(meter.label, TEXT_X, y, LABEL_W, label_font, mute)
            track = NSMakeRect(TRACK_X, y + (METER_ROW - TRACK_H) / 2 - 0.5, track_w, TRACK_H)
            NSColor.labelColor().colorWithAlphaComponent_(0.12).setFill()
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(track, 2.5, 2.5).fill()
            filled = track_w * max(0.0, min(meter.percent, 100.0)) / 100
            if filled > 0:
                r, g, b = TONES[meter.level]
                NSColor.colorWithSRGBRed_green_blue_alpha_(r, g, b, 0.6 if dim else 1.0).setFill()
                fill = NSMakeRect(TRACK_X, track.origin.y, max(filled, TRACK_H), TRACK_H)
                NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(fill, 2.5, 2.5).fill()
            draw_text(meter.figure, pct_x, y, PCT_W, pct_font, ink, NSTextAlignmentRight)
            if meter.reset_short:
                draw_text(meter.reset_short, reset_x, y + 0.5, RESET_W, reset_font, mute, NSTextAlignmentRight)
            y += METER_ROW
        if block.message:
            draw_wrapped(block.message, TEXT_X, y + 1, right - TEXT_X, _font(11), mute)

    def mouseUp_(self, event):
        if not self.block.active:
            _close_and_send(self)


class HeaderView(NSView):
    """"Claude accounts" and when usage was read, then any status message."""

    @objc.python_method
    def setup(self, updated: str, message: str | None):
        self.updated, self.message = updated, message
        return self

    @staticmethod
    def height_for(message: str | None) -> float:
        height = 26.0
        if message:
            height += wrapped_height(message, WIDTH - 2 * PAD, _font(11)) + 4
        return height

    def isFlipped(self):
        return True

    def drawRect_(self, rect):
        width = self.bounds().size.width
        draw_text("Claude accounts", PAD, 6, 180, _font(12.5, NSFontWeightSemibold), NSColor.labelColor())
        draw_text(self.updated, width - PAD - 150, 7, 150, _font(11), NSColor.secondaryLabelColor(), NSTextAlignmentRight)
        if self.message:
            draw_wrapped(self.message, PAD, 25, width - 2 * PAD, _font(11), NSColor.secondaryLabelColor())


class ButtonRow(NSView):
    """Switch to best, Rotate and Refresh as pill buttons; the first in the
    accent colour. A press shows, and a release on the same button acts."""

    @objc.python_method
    def setup(self, target, buttons: list[tuple[str, str]]):
        self.target, self.buttons, self.pressed = target, buttons, None
        return self

    @objc.python_method
    def rects(self):
        gap, height = 6.0, 24.0
        count = len(self.buttons)
        width = (self.bounds().size.width - 2 * PAD - gap * (count - 1)) / count
        return [NSMakeRect(PAD + i * (width + gap), 4, width, height) for i in range(count)]

    def isFlipped(self):
        return True

    def acceptsFirstMouse_(self, event):
        return True

    def drawRect_(self, rect):
        font = _font(11.5, NSFontWeightMedium)
        for index, (box, (title, _)) in enumerate(zip(self.rects(), self.buttons)):
            path = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(box, 7, 7)
            pressed = self.pressed == index
            if index == 0:
                colour = NSColor.controlAccentColor()
                (colour.shadowWithLevel_(0.2) if pressed else colour).setFill()
                ink = NSColor.whiteColor()
            else:
                NSColor.labelColor().colorWithAlphaComponent_(0.16 if pressed else 0.08).setFill()
                ink = NSColor.labelColor()
            path.fill()
            y = box.origin.y + (box.size.height - _line(font)) / 2
            draw_text(title, box.origin.x, y, box.size.width, font, ink, NSTextAlignmentCenter)

    @objc.python_method
    def hit(self, event):
        point = self.convertPoint_fromView_(event.locationInWindow(), None)
        for index, box in enumerate(self.rects()):
            if box.origin.x <= point.x <= box.origin.x + box.size.width and box.origin.y <= point.y <= box.origin.y + box.size.height:
                return index
        return None

    def mouseDown_(self, event):
        self.pressed = self.hit(event)
        self.setNeedsDisplay_(True)

    def mouseUp_(self, event):
        index = self.hit(event)
        acted = index is not None and index == self.pressed
        self.pressed = None
        self.setNeedsDisplay_(True)
        if acted:
            NSApp.sendAction_to_from_(self.buttons[index][1], self.target, self)


class ToggleRow(NSView):
    """A label and a real on/off switch. Using the switch keeps the menu open."""

    @objc.python_method
    def setup(self, title: str, on: bool, target, action: str):
        height = self.bounds().size.height
        label = NSTextField.labelWithString_(title)
        label.setFont_(_font(12.5))
        label.setTextColor_(NSColor.labelColor())
        label.sizeToFit()
        label.setFrameOrigin_((PAD, (height - label.frame().size.height) / 2))
        self.addSubview_(label)
        switch = NSSwitch.alloc().initWithFrame_(NSMakeRect(0, 0, 38, 22))
        switch.setControlSize_(1)  # small
        switch.sizeToFit()
        size = switch.frame().size
        switch.setFrameOrigin_((self.bounds().size.width - PAD - size.width, (height - size.height) / 2))
        switch.setState_(NSControlStateValueOn if on else NSControlStateValueOff)
        switch.setTarget_(target)
        switch.setAction_(action)
        self.addSubview_(switch)
        return self

    def isFlipped(self):
        return True


def card(block: menu_model.Block) -> AccountCard:
    return AccountCard.alloc().initWithFrame_(NSMakeRect(0, 0, WIDTH, AccountCard.height_for(block))).setup(block)


def header(updated: str, message: str | None) -> HeaderView:
    return HeaderView.alloc().initWithFrame_(NSMakeRect(0, 0, WIDTH, HeaderView.height_for(message))).setup(updated, message)


def button_row(target, buttons) -> ButtonRow:
    return ButtonRow.alloc().initWithFrame_(NSMakeRect(0, 0, WIDTH, 32)).setup(target, buttons)


def toggle_row(title: str, on: bool, target, action: str) -> ToggleRow:
    return ToggleRow.alloc().initWithFrame_(NSMakeRect(0, 0, WIDTH, 26)).setup(title, on, target, action)
