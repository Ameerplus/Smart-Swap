"""Native views for the Cards menu style (the user's design, design/menu-design.html).

Each view is drawn with system colours, so it follows light and dark mode and
the person's accent colour. Account rows draw their own highlight, as AppKit asks of views in menu
items, and keep the menu open with a spinner while they switch.
"""

import math

import objc
from AppKit import (
    NSApp,
    NSAppearance,
    NSAppearanceNameAqua,
    NSAppearanceNameDarkAqua,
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
    NSImage,
    NSImageSymbolConfiguration,
    NSCompositingOperationSourceIn,
    NSCompositingOperationSourceOver,
    NSRectFillUsingOperation,
    NSZeroRect,
    NSLineBreakByTruncatingTail,
    NSLineBreakByWordWrapping,
    NSMakeRect,
    NSMutableParagraphStyle,
    NSParagraphStyleAttributeName,
    NSStringDrawingUsesLineFragmentOrigin,
    NSSwitch,
    NSTrackingActiveAlways,
    NSTrackingArea,
    NSTrackingInVisibleRect,
    NSTrackingMouseEnteredAndExited,
    NSTrackingMouseMoved,
    NSTextAlignmentCenter,
    NSTextAlignmentRight,
    NSTextField,
    NSView,
)

from . import menu_model

WIDTH = 330.0


class Motion:
    """Shared animation state, moved by the menu bar app while the menu is
    open. `progress` (0 to 1) fills bars, rings and numbers in; it rests at 1,
    so pictures and a menu built while closed are always full. `phase` is
    seconds since the menu opened, for the glow and the spinner."""

    progress = 1.0
    phase = 0.0


def eased() -> float:
    return 1 - (1 - Motion.progress) ** 3


# Text colours per level, readable on light and on dark menus.
TEXT_TONES = {
    menu_model.OK: ("#1e7b34", "#4cd964"),
    menu_model.LOW: ("#a35200", "#ffb340"),
    menu_model.OUT: ("#c4291c", "#ff6961"),
}


def text_tone(level: str) -> NSColor:
    """A level's text colour for the light or dark look being drawn; grey for ""."""
    if level not in TEXT_TONES:
        return NSColor.secondaryLabelColor()
    light, dark = TEXT_TONES[level]
    names = [NSAppearanceNameAqua, NSAppearanceNameDarkAqua]
    name = NSAppearance.currentDrawingAppearance().bestMatchFromAppearancesWithNames_(names)
    return _hex(dark if name == NSAppearanceNameDarkAqua else light)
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
FORECAST_ROW = 17.0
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


def tone(level: str, alpha: float = 1.0) -> NSColor:
    r, g, b = TONES[level]
    return NSColor.colorWithSRGBRed_green_blue_alpha_(r, g, b, alpha)


def draw_symbol(name: str, x, y, size, colour) -> None:
    """An SF Symbol, tinted, in a size × size box."""
    image = NSImage.imageWithSystemSymbolName_accessibilityDescription_(name, None)
    if image is None:
        return
    image = image.imageWithSymbolConfiguration_(
        NSImageSymbolConfiguration.configurationWithPointSize_weight_(size - 2, NSFontWeightSemibold)
    )
    tinted = NSImage.alloc().initWithSize_(image.size())
    tinted.lockFocus()
    image.drawAtPoint_fromRect_operation_fraction_((0, 0), NSZeroRect, NSCompositingOperationSourceOver, 1.0)
    colour.set()
    NSRectFillUsingOperation(NSMakeRect(0, 0, image.size().width, image.size().height), NSCompositingOperationSourceIn)
    tinted.unlockFocus()
    w, h = image.size().width, image.size().height
    tinted.drawInRect_fromRect_operation_fraction_respectFlipped_hints_(
        NSMakeRect(x + (size - w) / 2, y + (size - h) / 2, w, h), NSZeroRect,
        NSCompositingOperationSourceOver, 1.0, True, None,
    )


def draw_note(symbol, text, colour, x, y, width) -> None:
    """A small symbol and a short line of text, in one colour."""
    draw_symbol(symbol, x - 1, y + 1, 13, colour)
    draw_text(text, x + 16, y, width - 16, _font(11, NSFontWeightMedium), colour)


def forecast_colour(block, dim=False) -> NSColor:
    """Orange, or red when the account runs out within half an hour."""
    return tone(menu_model.OUT if block.urgent else menu_model.LOW, 0.6 if dim else 1.0)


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
    """Pill buttons, the first in the accent colour, and a grey line under
    them that says what will happen: `idle` when the pointer is elsewhere,
    the button's own hint while the pointer is on it. A press shows, and a
    release on the same button acts."""

    @objc.python_method
    def setup(self, target, buttons: list[tuple[str, str]], hints: list[str] | None = None, idle: str = ""):
        self.target, self.buttons, self.pressed, self.hovered = target, buttons, None, None
        self.hints, self.idle = hints or [], idle
        return self

    @staticmethod
    def height_for(hints) -> float:
        return 50.0 if hints else 32.0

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

    def updateTrackingAreas(self):
        for area in list(self.trackingAreas()):
            self.removeTrackingArea_(area)
        options = (NSTrackingMouseMoved | NSTrackingMouseEnteredAndExited | NSTrackingActiveAlways
                   | NSTrackingInVisibleRect)
        self.addTrackingArea_(NSTrackingArea.alloc().initWithRect_options_owner_userInfo_(
            self.bounds(), options, self, None))
        objc.super(ButtonRow, self).updateTrackingAreas()

    def drawRect_(self, rect):
        font = _font(11.5, NSFontWeightMedium)
        for index, (box, (title, _)) in enumerate(zip(self.rects(), self.buttons)):
            path = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(box, 7, 7)
            pressed, hovered = self.pressed == index, self.hovered == index
            if index == 0:
                colour = NSColor.controlAccentColor()
                (colour.shadowWithLevel_(0.2) if pressed else colour.highlightWithLevel_(0.12) if hovered
                 else colour).setFill()
                ink = NSColor.whiteColor()
            else:
                NSColor.labelColor().colorWithAlphaComponent_(0.18 if pressed else 0.13 if hovered else 0.08).setFill()
                ink = NSColor.labelColor()
            path.fill()
            y = box.origin.y + (box.size.height - _line(font)) / 2
            draw_text(title, box.origin.x, y, box.size.width, font, ink, NSTextAlignmentCenter)
        if self.hints:
            hint = self.hints[self.hovered] if self.hovered is not None else self.idle
            draw_text(hint, PAD, 32, self.bounds().size.width - 2 * PAD, _font(11), NSColor.secondaryLabelColor())

    @objc.python_method
    def hit(self, event):
        point = self.convertPoint_fromView_(event.locationInWindow(), None)
        for index, box in enumerate(self.rects()):
            if box.origin.x <= point.x <= box.origin.x + box.size.width and box.origin.y <= point.y <= box.origin.y + box.size.height:
                return index
        return None

    @objc.python_method
    def hover(self, index):
        if index != self.hovered:
            self.hovered = index
            self.setToolTip_(self.hints[index] if index is not None and self.hints else None)
            self.setNeedsDisplay_(True)

    def mouseMoved_(self, event):
        self.hover(self.hit(event))

    def mouseEntered_(self, event):
        self.hover(self.hit(event))

    def mouseExited_(self, event):
        self.hover(None)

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
    """A label and a real on/off switch, with an optional grey line under the
    label. Using the switch keeps the menu open."""

    @objc.python_method
    def setup(self, title: str, on: bool, target, action: str, note: str = ""):
        height = self.bounds().size.height
        label = NSTextField.labelWithString_(title)
        label.setFont_(_font(12.5))
        label.setTextColor_(NSColor.labelColor())
        label.sizeToFit()
        label_h = label.frame().size.height
        if note:
            small = NSTextField.labelWithString_(note)
            small.setFont_(_font(11))
            small.setTextColor_(NSColor.secondaryLabelColor())
            small.sizeToFit()
            top = (height - label_h - small.frame().size.height + 1) / 2
            label.setFrameOrigin_((PAD, top))
            small.setFrameOrigin_((PAD, top + label_h - 1))
            self.addSubview_(small)
        else:
            label.setFrameOrigin_((PAD, (height - label_h) / 2))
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


def _avatar(block, x, y, size, ring_white=False, dim=False) -> None:
    rect = NSMakeRect(x, y, size, size)
    (NSColor.whiteColor() if ring_white else _hex(block.colour).colorWithAlphaComponent_(0.55 if dim else 1.0)).setFill()
    NSBezierPath.bezierPathWithOvalInRect_(rect).fill()
    font = _font(size * 0.48, NSFontWeightSemibold)
    ink = _hex(block.colour) if ring_white else NSColor.whiteColor()
    draw_text(block.initial, x, y + (size - _line(font)) / 2, size, font, ink, NSTextAlignmentCenter)


def _ring(cx, cy, radius, width, percent, level, dim=False) -> None:
    """A track circle and a coloured arc from the top, clockwise on screen."""
    track = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - radius, cy - radius, 2 * radius, 2 * radius))
    track.setLineWidth_(width)
    NSColor.labelColor().colorWithAlphaComponent_(0.12).setStroke()
    track.stroke()
    share = max(0.0, min(percent, 100.0)) / 100
    if share <= 0:
        return
    arc = NSBezierPath.bezierPath()
    # The view is flipped, so angles run clockwise on screen.
    arc.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_clockwise_(
        (cx, cy), radius, -90, -90 + 360 * share, False
    )
    arc.setLineWidth_(width)
    arc.setLineCapStyle_(1)  # round
    r, g, b = TONES[level]
    NSColor.colorWithSRGBRed_green_blue_alpha_(r, g, b, 0.6 if dim else 1.0).setStroke()
    arc.stroke()


class CompactRow(NSView):
    """Compact style: one slim row per account, like the Wi-Fi menu. The
    active account is filled with the accent colour. Bars and figures fill in
    as the menu opens; a click shows a spinner until the switch is done."""

    HEIGHT = 40.0

    @objc.python_method
    def setup(self, block: menu_model.Block):
        self.block, self.switching = block, False
        return self

    def isFlipped(self):
        return True

    def acceptsFirstMouse_(self, event):
        return True

    def drawRect_(self, rect):
        block = self.block
        width = self.bounds().size.width
        item = self.enclosingMenuItem()
        hovered = (item is not None and item.isHighlighted() and not block.active) or self.switching
        row = NSMakeRect(INSET, 1, width - 2 * INSET, self.HEIGHT - 2)
        if block.active:
            NSColor.controlAccentColor().setFill()
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(row, 7, 7).fill()
        elif hovered:
            NSColor.labelColor().colorWithAlphaComponent_(0.08).setFill()
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(row, 7, 7).fill()
        dim = block.disabled or block.in_run
        on_accent = block.active
        ink = NSColor.whiteColor() if on_accent else (NSColor.secondaryLabelColor() if dim else NSColor.labelColor())
        mute = NSColor.whiteColor().colorWithAlphaComponent_(0.85) if on_accent else NSColor.secondaryLabelColor()

        size = 24.0
        _avatar(block, PAD, (self.HEIGHT - size) / 2, size, ring_white=on_accent, dim=dim)
        bars_w, right = 46.0, width - PAD
        text_x, text_w = PAD + size + 9, right - bars_w - 10 - (PAD + size + 9)
        title_font = _font(12.5, NSFontWeightSemibold)
        suffix = "Active" if block.active else (block.badge if block.badge != "Switch" else block.subtitle.split(" · ")[-1])
        title_w = min(text_width(block.title, title_font), text_w)
        draw_text(block.title, text_x, 4, title_w, title_font, ink)
        short = block.forecast_short or block.use_it_short
        counts = " · ".join(text for _, text in menu_model.session_parts(block.sessions))
        if counts and not short:
            draw_text(f"  ·  {counts}", text_x + title_w, 5, text_w - title_w, _font(11), mute)
        elif short:
            colour = forecast_colour(block) if block.forecast_short else tone(menu_model.OK)
            draw_text(f"  ·  {short}", text_x + title_w, 5, text_w - title_w, _font(11, NSFontWeightSemibold),
                      NSColor.whiteColor() if on_accent else colour)
        elif suffix and suffix != block.title:
            draw_text(f"  ·  {suffix}", text_x + title_w, 5, text_w - title_w, _font(11), mute)
        grow = eased()
        figures = (" · ".join(f"{menu_model.SHORT_LABELS.get(m.label, m.label)} {round(m.percent * grow)}%"
                              for m in block.meters) if block.meters else block.message or "")
        draw_text(figures, text_x, 21, text_w, _font(11, digits=True), mute)
        if self.switching:
            _spinner(right - bars_w - 12, self.HEIGHT / 2)

        y = (self.HEIGHT - (3 * 4 + 2 * 3)) / 2
        for meter in block.meters[:3]:
            track = NSMakeRect(right - bars_w, y, bars_w, 4)
            (NSColor.whiteColor().colorWithAlphaComponent_(0.35) if on_accent
             else NSColor.labelColor().colorWithAlphaComponent_(0.12)).setFill()
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(track, 2, 2).fill()
            share = max(0.0, min(meter.percent, 100.0)) / 100 * grow
            if share > 0:
                if on_accent:
                    NSColor.whiteColor().setFill()
                else:
                    r, g, b = TONES[meter.level]
                    NSColor.colorWithSRGBRed_green_blue_alpha_(r, g, b, 0.6 if dim else 1.0).setFill()
                fill = NSMakeRect(right - bars_w, y, max(bars_w * share, 4), 4)
                NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(fill, 2, 2).fill()
            y += 7

    def mouseUp_(self, event):
        _switch_in_place(self)


class RingsActive(NSView):
    """Rings style: the active account large, a ring per window. Rings and
    figures fill in as the menu opens; it glows from GLOW_FROM%."""

    HEIGHT = 116.0

    @staticmethod
    def height_for(block: menu_model.Block) -> float:
        return RingsActive.HEIGHT + (FORECAST_ROW + 2 if block.forecast else 0) + (CHIP_ROW if block.sessions else 0)

    @objc.python_method
    def setup(self, block: menu_model.Block):
        self.block = block
        return self

    def glows(self) -> bool:
        return (self.block.top_percent or 0) >= GLOW_FROM

    def isFlipped(self):
        return True

    def drawRect_(self, rect):
        block = self.block
        width = self.bounds().size.width
        NSColor.controlAccentColor().colorWithAlphaComponent_(0.10).setFill()
        height = self.bounds().size.height
        shape = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            NSMakeRect(INSET, 1, width - 2 * INSET, height - 2), 9, 9)
        shape.fill()
        _glow(shape, block.top_percent)
        right = width - PAD
        _avatar(block, PAD, TOP + 1, AVATAR)
        badge_w = text_width(block.badge, _font(10.5, NSFontWeightSemibold)) + 16
        text_w = right - badge_w - 8 - TEXT_X
        draw_text(block.title, TEXT_X, TOP - 1, text_w, _font(12.5, NSFontWeightSemibold), NSColor.labelColor())
        draw_text(block.subtitle, TEXT_X, TOP + 13, text_w, _font(11), NSColor.secondaryLabelColor())
        _pill(block.badge, right, TOP + 1 + AVATAR / 2, filled=True)
        if not block.meters:
            if block.message:
                draw_wrapped(block.message, TEXT_X, TOP + 36, right - TEXT_X, _font(11), NSColor.secondaryLabelColor())
            return
        meters = block.meters[:3]
        column = (width - 2 * PAD) / len(meters)
        radius, top = 18.0, TOP + AVATAR + 10
        if block.sessions:
            _chips(block.sessions, TEXT_X, top - 3, right)
            top += CHIP_ROW
        grow = eased()
        for index, meter in enumerate(meters):
            cx = PAD + column * index + column / 2
            _ring(cx, top + radius, radius, 5, meter.percent * grow, meter.level)
            figure_font = _font(11, NSFontWeightSemibold, True)
            draw_text(f"{round(meter.percent * grow)}%", cx - radius, top + radius - _line(figure_font) / 2, 2 * radius, figure_font,
                      NSColor.labelColor(), NSTextAlignmentCenter)
            draw_text(meter.label, cx - column / 2, top + 2 * radius + 4, column, _font(11, NSFontWeightMedium),
                      NSColor.labelColor(), NSTextAlignmentCenter)
            reset = meter.reset_short or " "
            draw_text(reset, cx - column / 2, top + 2 * radius + 18, column, _font(10.5, digits=True),
                      NSColor.secondaryLabelColor(), NSTextAlignmentCenter)
        if block.forecast:
            text_w = text_width(block.forecast, _font(11, NSFontWeightMedium)) + 16
            draw_note("gauge.with.needle", block.forecast, forecast_colour(block), (width - text_w) / 2,
                      height - FORECAST_ROW - 3, text_w)


class RingsRow(NSView):
    """Rings style: another account as one row with small rings, which fill in
    as the menu opens. A click shows a spinner until the switch is done."""

    HEIGHT = 38.0

    @objc.python_method
    def setup(self, block: menu_model.Block):
        self.block, self.switching = block, False
        return self

    def isFlipped(self):
        return True

    def acceptsFirstMouse_(self, event):
        return True

    def drawRect_(self, rect):
        block = self.block
        width = self.bounds().size.width
        item = self.enclosingMenuItem()
        if self.switching or (item is not None and item.isHighlighted()):
            NSColor.controlAccentColor().colorWithAlphaComponent_(0.16).setFill()
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                NSMakeRect(INSET, 1, width - 2 * INSET, self.HEIGHT - 2), 7, 7).fill()
        dim = block.disabled or block.in_run
        ink = NSColor.secondaryLabelColor() if dim else NSColor.labelColor()
        right = width - PAD
        size = 22.0
        _avatar(block, PAD, (self.HEIGHT - size) / 2, size, dim=dim)
        label = "Switching" if self.switching else block.badge
        badge_w = text_width(label, _font(10.5, NSFontWeightMedium)) + 16
        _pill(label, right, self.HEIGHT / 2, filled=False)
        if self.switching:
            _spinner(right - badge_w - 10, self.HEIGHT / 2)
            badge_w += 16
        ring_r, gap = 7.5, 5.0
        rings_w = 3 * (2 * ring_r + 3) + 2 * gap
        rings_right = right - badge_w - 10
        text_x = PAD + size + 9
        text_w = rings_right - rings_w - 8 - text_x
        draw_text(block.title, text_x, 4, text_w, _font(12.5, NSFontWeightSemibold), ink)
        email = block.subtitle.split(" · ")[0]
        if block.use_it:
            draw_note("hourglass", block.use_it_short.capitalize(), tone(menu_model.OK, 0.6 if dim else 1.0),
                      text_x, 20, text_w)
        else:
            draw_text(email if block.meters else (block.message or email), text_x, 20, text_w, _font(11),
                      NSColor.secondaryLabelColor())
        x = rings_right - rings_w + ring_r + 1.5
        for meter in block.meters[:3]:
            _ring(x, self.HEIGHT / 2, ring_r, 3, meter.percent * eased(), meter.level, dim=dim)
            x += 2 * ring_r + 3 + gap

    def mouseUp_(self, event):
        _switch_in_place(self)


class CapacityView(NSView):
    """The capacity timeline: which accounts at their limit free up when, then
    the next five hours as a track with each account's initial where it frees up."""

    HEIGHT = 62.0

    @objc.python_method
    def setup(self, capacity: menu_model.Capacity):
        self.capacity = capacity
        return self

    def isFlipped(self):
        return True

    def drawRect_(self, rect):
        width = self.bounds().size.width
        mute = NSColor.secondaryLabelColor()
        draw_symbol("clock.arrow.circlepath", PAD - 1, 5, 13, mute)
        draw_text(self.capacity.text, PAD + 16, 4, width - 2 * PAD - 16, _font(11, NSFontWeightMedium), mute)
        left, right, mid = PAD + 8, width - PAD - 8, 33.0
        span = right - left
        NSColor.labelColor().colorWithAlphaComponent_(0.12).setFill()
        NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(left, mid - 1.5, span, 3), 1.5, 1.5).fill()
        hours = menu_model.HORIZON_MINUTES // 60
        tick_font = _font(9.5, digits=True)
        for hour in range(hours + 1):
            x = left + span * hour / hours
            NSColor.labelColor().colorWithAlphaComponent_(0.25).setFill()
            NSBezierPath.fillRect_(NSMakeRect(x - 0.5, mid - 4, 1, 8))
            draw_text("now" if hour == 0 else f"{hour}h", x - 15, mid + 9, 30, tick_font, mute, NSTextAlignmentCenter)
        size = 17.0
        for free in reversed(self.capacity.frees):  # soonest drawn last, on top
            if free.minutes > menu_model.HORIZON_MINUTES:
                continue
            x = left + span * free.minutes / menu_model.HORIZON_MINUTES
            ring = NSMakeRect(x - size / 2 - 1.5, mid - size / 2 - 1.5, size + 3, size + 3)
            NSColor.windowBackgroundColor().setFill()
            NSBezierPath.bezierPathWithOvalInRect_(ring).fill()
            _hex(free.colour).setFill()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(x - size / 2, mid - size / 2, size, size)).fill()
            font = _font(9, NSFontWeightSemibold)
            draw_text(free.initial, x - size / 2, mid - _line(font) / 2, size, font, NSColor.whiteColor(),
                      NSTextAlignmentCenter)


def capacity_view(capacity: menu_model.Capacity) -> CapacityView:
    return CapacityView.alloc().initWithFrame_(NSMakeRect(0, 0, WIDTH, CapacityView.HEIGHT)).setup(capacity)


def _spinner(cx, cy, radius=5.0) -> None:
    """A turning arc, for a row that is switching."""
    start = -90 + 360 * (Motion.phase % 0.8) / 0.8
    arc = NSBezierPath.bezierPath()
    arc.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_clockwise_((cx, cy), radius, start, start + 260, False)
    arc.setLineWidth_(1.6)
    arc.setLineCapStyle_(1)
    NSColor.controlAccentColor().setStroke()
    arc.stroke()


def _glow(shape, percent) -> bool:
    """Breathe an outline around `shape` from GLOW_FROM%, in the same colour
    as the ring: orange, then red from 90%. Returns whether it glows."""
    if (percent or 0) < GLOW_FROM:
        return False
    strength = 0.5 - 0.5 * math.cos(2 * math.pi * Motion.phase / 1.6)
    tone(menu_model.level(percent), 0.25 + 0.5 * strength).setStroke()
    shape.setLineWidth_(1.5 + strength)
    shape.stroke()
    return True


def _switch_in_place(view) -> None:
    """Send a row's switch without closing the menu: the row shows a spinner
    and the menu closes when the switch is done."""
    item = view.enclosingMenuItem()
    if view.block.active or item is None or not item.isEnabled() or not item.action():
        return
    NSApp.sendAction_to_from_(item.action(), item.target(), item)


CHIP_ROW = 24.0  # height added by a line of session chips
CHIP_LEVELS = {"working": menu_model.OK, "waiting": menu_model.LOW, "idle": ""}


def _chips(counts: dict, x: float, y: float, right: float) -> None:
    """Small pills such as "4 working", "1 waiting", "2 idle", each with a dot
    in its colour: green, orange, grey."""
    font = _font(11, NSFontWeightMedium)
    for state, text in menu_model.session_parts(counts):
        width = text_width(text, font) + 24
        if x + width > right:
            break
        level = CHIP_LEVELS[state]
        pill = NSMakeRect(x, y, width, 18)
        (tone(level, 0.14) if level else NSColor.labelColor().colorWithAlphaComponent_(0.07)).setFill()
        NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(pill, 9, 9).fill()
        (tone(level) if level else NSColor.tertiaryLabelColor()).setFill()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(x + 8, y + 6, 6, 6)).fill()
        draw_text(text, x + 18, y + 9 - _line(font) / 2, width - 20, font, text_tone(level))
        x += width + 6


RING = 72.0  # the top card's ring
GLOW_FROM = 85  # the top card glows from this figure: orange, red from 90%


def _meters(block, y, left, right, dim=False) -> float:
    """One line per usage window: label, bar, percentage, reset. Bars and
    figures fill in with the menu's opening motion. Returns the new y."""
    label_font, pct_font, reset_font = _font(11), _font(11, NSFontWeightSemibold, True), _font(10.5, digits=True)
    ink = NSColor.secondaryLabelColor() if dim else NSColor.labelColor()
    mute = NSColor.secondaryLabelColor()
    reset_x = right - RESET_W
    pct_x = reset_x - 6 - PCT_W
    track_x = left + LABEL_W + 4
    track_w = pct_x - 6 - track_x
    grow = eased()
    for meter in block.meters:
        draw_text(meter.label, left, y, LABEL_W, label_font, mute)
        track = NSMakeRect(track_x, y + (METER_ROW - TRACK_H) / 2 - 0.5, track_w, TRACK_H)
        NSColor.labelColor().colorWithAlphaComponent_(0.12).setFill()
        NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(track, 2.5, 2.5).fill()
        filled = track_w * max(0.0, min(meter.percent, 100.0)) / 100 * grow
        if filled > 0:
            tone(meter.level, 0.6 if dim else 1.0).setFill()
            fill = NSMakeRect(track_x, track.origin.y, max(filled, TRACK_H), TRACK_H)
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(fill, 2.5, 2.5).fill()
        draw_text(f"{round(meter.percent * grow)}%", pct_x, y, PCT_W, pct_font, ink, NSTextAlignmentRight)
        if meter.reset_short:
            draw_text(meter.reset_short, reset_x, y + 0.5, RESET_W, reset_font, mute, NSTextAlignmentRight)
        y += METER_ROW
    return y


def _trend(points, x, y, width, height, level) -> None:
    """A thin line of the last 5 hours, drawn in as the menu opens."""
    if not points:
        return
    path = NSBezierPath.bezierPath()
    path.setLineWidth_(1.6)
    path.setLineCapStyle_(1)
    path.setLineJoinStyle_(1)
    limit = eased()
    for index, (share, percent) in enumerate(points):
        if index and share > limit:
            break
        point = (x + width * share, y + height - height * max(0.0, min(percent, 100.0)) / 100)
        path.lineToPoint_(point) if index else path.moveToPoint_(point)
    tone(level).setStroke()
    path.stroke()


class HeroCard(NSView):
    """Cards style: the active account. A large ring with the highest
    figure, one plain sentence, a second line, the last 5 hours as a thin
    line, then every window as a bar. Glows when close to the limit."""

    @objc.python_method
    def setup(self, block: menu_model.Block):
        self.block = block
        return self

    @staticmethod
    def height_for(block: menu_model.Block) -> float:
        height = TOP + AVATAR + 10 + (CHIP_ROW if block.sessions else 0)
        if block.top_percent is not None:
            height += RING + 10
        else:
            height += wrapped_height(block.status, WIDTH - PAD - TEXT_X, _font(12.5, NSFontWeightSemibold)) + 6
        height += METER_ROW * len(block.meters)
        if block.message:
            height += wrapped_height(block.message, WIDTH - PAD - TEXT_X, _font(11)) + 3
        return height + 8

    def isFlipped(self):
        return True

    def glows(self) -> bool:
        return (self.block.top_percent or 0) >= GLOW_FROM

    def drawRect_(self, rect):
        block = self.block
        bounds = self.bounds()
        card = NSMakeRect(INSET, 1, bounds.size.width - 2 * INSET, bounds.size.height - 2)
        shape = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(card, 9, 9)
        NSColor.controlAccentColor().colorWithAlphaComponent_(0.10).setFill()
        shape.fill()
        _glow(shape, block.top_percent)
        right = bounds.size.width - PAD
        _avatar(block, PAD, TOP, AVATAR)
        badge_w = text_width(block.badge, _font(10.5, NSFontWeightSemibold)) + 16
        text_w = right - badge_w - 8 - TEXT_X
        draw_text(block.title, TEXT_X, TOP - 2, text_w, _font(12.5, NSFontWeightSemibold), NSColor.labelColor())
        draw_text(block.subtitle, TEXT_X, TOP + 12, text_w, _font(11), NSColor.secondaryLabelColor())
        _pill(block.badge, right, TOP + AVATAR / 2, filled=True)

        y = TOP + AVATAR + 10
        if block.sessions:
            _chips(block.sessions, TEXT_X, y - 4, right)
            y += CHIP_ROW
        if block.top_percent is None:
            y += draw_wrapped(block.status, TEXT_X, y, right - TEXT_X, _font(12.5, NSFontWeightSemibold),
                              NSColor.labelColor()) + 6
        else:
            grow = eased()
            centre = (PAD + RING / 2, y + RING / 2)
            _ring(centre[0], centre[1], RING / 2 - 4, 7, block.top_percent * grow, block.top_level)
            big = _font(17, NSFontWeightSemibold, True)
            draw_text(f"{round(block.top_percent * grow)}%", PAD, centre[1] - _line(big) / 2 - 5, RING, big,
                      NSColor.labelColor(), NSTextAlignmentCenter)
            draw_text(block.top_label, PAD, centre[1] + 7, RING, _font(9.5), NSColor.secondaryLabelColor(),
                      NSTextAlignmentCenter)
            x = PAD + RING + 12
            width = right - x
            status_font = _font(12.5, NSFontWeightSemibold)
            line_y = y + 6
            dot = NSMakeRect(x, line_y + _line(status_font) / 2 - 3.5, 7, 7)
            tone(block.status_level or block.top_level).setFill()
            NSBezierPath.bezierPathWithOvalInRect_(dot).fill()
            draw_text(block.status, x + 12, line_y, width - 12, status_font, text_tone(block.status_level))
            line_y += _line(status_font) + 2
            if block.detail:
                draw_text(block.detail, x, line_y, width, _font(11), NSColor.secondaryLabelColor())
                line_y += _line(_font(11)) + 6
            if block.trend:
                _trend(block.trend, x, line_y, 96, 22, block.top_level)
                draw_text("last 5 hours", x + 102, line_y + 6, width - 102, _font(10), NSColor.secondaryLabelColor())
            y += RING + 10
        y = _meters(block, y, TEXT_X, right)
        if block.message:
            draw_wrapped(block.message, TEXT_X, y + 1, right - TEXT_X, _font(11), NSColor.secondaryLabelColor())


class OtherRow(NSView):
    """Cards style: another account as one row: initial, name, one plain
    sentence, a small ring and its figure, and Switch. While a switch to it
    runs, the menu stays open and the row shows a spinner."""

    HEIGHT = 42.0  # the main line; a line of session chips adds CHIP_ROW

    @staticmethod
    def height_for(block: menu_model.Block) -> float:
        return OtherRow.HEIGHT + (CHIP_ROW - 2 if block.sessions else 0)

    @objc.python_method
    def setup(self, block: menu_model.Block):
        self.block, self.switching = block, False
        return self

    def isFlipped(self):
        return True

    def acceptsFirstMouse_(self, event):
        return True

    def drawRect_(self, rect):
        block = self.block
        width = self.bounds().size.width
        item = self.enclosingMenuItem()
        if self.switching or (item is not None and item.isHighlighted() and not block.active):
            NSColor.controlAccentColor().colorWithAlphaComponent_(0.16).setFill()
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                NSMakeRect(INSET, 1, width - 2 * INSET, self.bounds().size.height - 2), 8, 8).fill()
        dim = block.disabled or block.in_run
        right = width - PAD
        size = 24.0
        if block.sessions:
            _chips(block.sessions, PAD + size + 9, self.HEIGHT - 4, right)
        _avatar(block, PAD, (self.HEIGHT - size) / 2, size, dim=dim)
        # The whole row switches, so it needs no Switch button; a pill only
        # says why it can't (Disabled, In a terminal) or that it is switching.
        label = "Switching" if self.switching else ("" if block.badge == "Switch" else block.badge)
        pill_w = 0.0
        if label:
            pill_w = text_width(label, _font(10.5, NSFontWeightMedium)) + 16
            _pill(label, right, self.HEIGHT / 2, filled=False)
        spin_w = 0.0
        if self.switching:
            spin_w = 16.0
            _spinner(right - pill_w - 10, self.HEIGHT / 2)
        figure_w = 32.0
        figure_x = right - pill_w - spin_w - (8 if label else 0) - figure_w
        ring_r = 8.0
        ring_x = figure_x - 6 - ring_r
        text_x = PAD + size + 9
        text_w = ring_x - ring_r - 8 - text_x
        ink = NSColor.secondaryLabelColor() if dim else NSColor.labelColor()
        draw_text(block.title, text_x, 5, text_w, _font(12.5, NSFontWeightSemibold), ink)
        draw_text(block.sentence, text_x, 22, text_w, _font(11), text_tone(block.sentence_level))
        if block.top_percent is not None:
            grow = eased()
            _ring(ring_x, self.HEIGHT / 2, ring_r, 3, block.top_percent * grow, block.top_level, dim=dim)
            draw_text(f"{round(block.top_percent * grow)}%", figure_x, self.HEIGHT / 2 - 7, figure_w,
                      _font(11, NSFontWeightSemibold, True), ink, NSTextAlignmentRight)

    def mouseUp_(self, event):
        _switch_in_place(self)


class WaitingRow(NSView):
    """A Claude Code session waiting for you: project, why, its app, and
    Your turn. A click closes the menu and brings that app to the front."""

    HEIGHT = 40.0

    @objc.python_method
    def setup(self, waiting: menu_model.Waiting):
        self.waiting = waiting
        return self

    def isFlipped(self):
        return True

    def acceptsFirstMouse_(self, event):
        return True

    def drawRect_(self, rect):
        waiting = self.waiting
        width = self.bounds().size.width
        item = self.enclosingMenuItem()
        hovered = item is not None and item.isHighlighted()
        tone(menu_model.LOW, 0.20 if hovered else 0.11).setFill()
        NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
            NSMakeRect(INSET, 1, width - 2 * INSET, self.HEIGHT - 2), 8, 8).fill()
        right = width - PAD
        tone(menu_model.LOW).setFill()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(PAD + 2, self.HEIGHT / 2 - 4, 8, 8)).fill()
        pill_font = _font(10.5, NSFontWeightSemibold)
        pill_w = text_width("Your turn", pill_font) + 16
        pill = NSMakeRect(right - pill_w, self.HEIGHT / 2 - 8, pill_w, 16)
        tone(menu_model.LOW).setFill()
        NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(pill, 8, 8).fill()
        draw_text("Your turn", pill.origin.x, self.HEIGHT / 2 - _line(pill_font) / 2, pill_w, pill_font,
                  _hex("#1d1d1f"), NSTextAlignmentCenter)
        app_font = _font(10.5)
        app_w = min(text_width(waiting.app, app_font) + 4, 90) if waiting.app else 0
        if app_w:
            draw_text(waiting.app, right - pill_w - 8 - app_w, self.HEIGHT / 2 - _line(app_font) / 2, app_w,
                      app_font, NSColor.secondaryLabelColor(), NSTextAlignmentRight)
        text_x = PAD + 18
        text_w = right - pill_w - 16 - app_w - text_x
        draw_text(waiting.project, text_x, 4, text_w, _font(12.5, NSFontWeightSemibold), NSColor.labelColor())
        draw_text(waiting.note, text_x, 21, text_w, _font(11), text_tone(menu_model.LOW))

    def mouseUp_(self, event):
        item = self.enclosingMenuItem()
        if item is None or not item.action():
            return
        menu = item.menu()
        while menu is not None and menu.supermenu() is not None:
            menu = menu.supermenu()
        if menu is not None:
            menu.cancelTracking()
        NSApp.sendAction_to_from_(item.action(), item.target(), item)


def waiting_row(waiting: menu_model.Waiting) -> WaitingRow:
    return WaitingRow.alloc().initWithFrame_(NSMakeRect(0, 0, WIDTH, WaitingRow.HEIGHT)).setup(waiting)


def hero_card(block: menu_model.Block) -> HeroCard:
    return HeroCard.alloc().initWithFrame_(NSMakeRect(0, 0, WIDTH, HeroCard.height_for(block))).setup(block)


def other_row(block: menu_model.Block) -> OtherRow:
    return OtherRow.alloc().initWithFrame_(NSMakeRect(0, 0, WIDTH, OtherRow.height_for(block))).setup(block)


class RunwayView(NSView):
    """The combined runway: will all accounts together last until the weekly
    reset at this week's pace? A sentence, a line of figures, and a bar of
    each account's room in its colour, with a mark at what the rest of the
    week needs."""

    @objc.python_method
    def setup(self, runway: menu_model.Runway):
        self.runway = runway
        return self

    @staticmethod
    def height_for(runway: menu_model.Runway) -> float:
        width = WIDTH - 2 * PAD - 16
        return (8 + 14 + wrapped_height(runway.headline, width, _font(12.5, NSFontWeightSemibold))
                + 2 + wrapped_height(runway.detail, width, _font(11)) + 8 + 8 + 10)

    def isFlipped(self):
        return True

    def drawRect_(self, rect):
        runway = self.runway
        width = self.bounds().size.width
        box = NSMakeRect(INSET + 5, 2, width - 2 * INSET - 10, self.bounds().size.height - 4)
        shape = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(box, 9, 9)
        NSColor.labelColor().colorWithAlphaComponent_(0.05).setFill()
        shape.fill()
        left, inner = PAD + 8, width - 2 * PAD - 16
        draw_text("THIS WEEK, ALL ACCOUNTS", left, 8, inner, _font(10, NSFontWeightSemibold), NSColor.secondaryLabelColor())
        y = 22 + draw_wrapped(runway.headline, left, 22, inner, _font(12.5, NSFontWeightSemibold), text_tone(runway.level))
        y += 2 + draw_wrapped(runway.detail, left, y + 2, inner, _font(11), NSColor.secondaryLabelColor()) + 8
        track = NSMakeRect(left, y, inner, 7)
        NSColor.labelColor().colorWithAlphaComponent_(0.12).setFill()
        NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(track, 3.5, 3.5).fill()
        x, grow = left, eased()
        for colour, share in runway.segments:
            part = inner * share * grow
            if part > 0.5:
                _hex(colour).setFill()
                NSBezierPath.fillRect_(NSMakeRect(x, y, max(part - 1.5, 0.5), 7))
            x += part
        if runway.mark is not None:
            NSColor.labelColor().setFill()
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(
                NSMakeRect(left + inner * runway.mark * grow - 1, y - 4, 2, 15), 1, 1).fill()


def runway_view(runway: menu_model.Runway) -> RunwayView:
    return RunwayView.alloc().initWithFrame_(NSMakeRect(0, 0, WIDTH, RunwayView.height_for(runway))).setup(runway)


def compact_row(block: menu_model.Block) -> CompactRow:
    return CompactRow.alloc().initWithFrame_(NSMakeRect(0, 0, WIDTH, CompactRow.HEIGHT)).setup(block)


def rings_active(block: menu_model.Block) -> RingsActive:
    return RingsActive.alloc().initWithFrame_(NSMakeRect(0, 0, WIDTH, RingsActive.height_for(block))).setup(block)


def rings_row(block: menu_model.Block) -> RingsRow:
    return RingsRow.alloc().initWithFrame_(NSMakeRect(0, 0, WIDTH, RingsRow.HEIGHT)).setup(block)


def section_label(text: str) -> "SectionLabel":
    """A small grey section title, for example "Other accounts"."""
    view = SectionLabel.alloc().initWithFrame_(NSMakeRect(0, 0, WIDTH, 20))
    view.text = text
    return view


class SectionLabel(NSView):
    def isFlipped(self):
        return True

    def drawRect_(self, rect):
        draw_text(self.text, PAD, 4, WIDTH - 2 * PAD, _font(11, NSFontWeightSemibold), NSColor.secondaryLabelColor())


def header(updated: str, message: str | None) -> HeaderView:
    return HeaderView.alloc().initWithFrame_(NSMakeRect(0, 0, WIDTH, HeaderView.height_for(message))).setup(updated, message)


def button_row(target, buttons, hints=None, idle="") -> ButtonRow:
    frame = NSMakeRect(0, 0, WIDTH, ButtonRow.height_for(hints))
    return ButtonRow.alloc().initWithFrame_(frame).setup(target, buttons, hints, idle)


def toggle_row(title: str, on: bool, target, action: str, note: str = "") -> ToggleRow:
    height = 40 if note else 26
    return ToggleRow.alloc().initWithFrame_(NSMakeRect(0, 0, WIDTH, height)).setup(title, on, target, action, note)
