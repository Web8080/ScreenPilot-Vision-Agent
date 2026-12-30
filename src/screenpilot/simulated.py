# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Deterministic simulated desktop with fictional UK screens.
# Connections: Renders screenshots for providers, holds ground-truth state
#              so task success is checked by state, not by model claims.
"""Simulated desktop. Fictional screens, real ground truth.

The build and test environment has no real desktop, so proof comes from
this simulation, labelled as such. Screens render to PNG images, elements
carry bounds in normalized 0 to 1000 coordinates, and clicks and typing
mutate state that evaluation can assert on.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field

WIDTH, HEIGHT = 1280, 800


@dataclass
class Element:
    label: str
    x: int  # normalized 0 to 1000, top-left
    y: int
    w: int
    h: int
    kind: str = "button"  # button, field, text, icon
    value: str = ""
    opens: str = ""  # screen id this element navigates to

    def contains(self, x: int, y: int) -> bool:
        return self.x <= x <= self.x + self.w and self.y <= y <= self.y + self.h

    @property
    def centre(self) -> tuple[int, int]:
        return self.x + self.w // 2, self.y + self.h // 2


@dataclass
class Screen:
    screen_id: str
    title: str
    app: str
    elements: list[Element] = field(default_factory=list)


def _screens() -> dict[str, Screen]:
    desktop = Screen("desktop", "Desktop", "Desktop", [
        Element("Mail", 60, 120, 110, 90, "icon", opens="inbox"),
        Element("Invoices", 220, 120, 110, 90, "icon", opens="invoice"),
        Element("Settings", 380, 120, 110, 90, "icon", opens="settings"),
        Element("Notes", 540, 120, 110, 90, "icon", opens="notes"),
    ])
    inbox = Screen("inbox", "Mail - Inbox", "Mail", [
        Element("Invoice INV-1042 from Northgate Supplies", 80, 200, 700, 50, "text"),
        Element("Meeting moved to Thursday 10:00", 80, 270, 700, 50, "text"),
        Element("Compose", 80, 360, 180, 55, "button", opens="compose"),
        Element("Back to Desktop", 80, 450, 220, 55, "button", opens="desktop"),
    ])
    compose = Screen("compose", "Mail - New message", "Mail", [
        Element("To", 80, 180, 700, 55, "field"),
        Element("Subject", 80, 260, 700, 55, "field"),
        Element("Send", 80, 360, 160, 55, "button", opens="sent"),
        Element("Discard", 280, 360, 160, 55, "button", opens="inbox"),
    ])
    sent = Screen("sent", "Mail - Sent", "Mail", [
        Element("Message sent", 80, 200, 500, 50, "text"),
        Element("Back to Desktop", 80, 300, 220, 55, "button", opens="desktop"),
    ])
    invoice = Screen("invoice", "Invoices - INV-1042", "Invoices", [
        Element("Northgate Supplies Ltd", 80, 180, 600, 50, "text"),
        Element("Total due: GBP 1,240.00", 80, 250, 600, 50, "text"),
        Element("Due date: 14 January 2027", 80, 320, 600, 50, "text"),
        Element("Pay now", 80, 420, 180, 55, "button"),
        Element("Back to Desktop", 300, 420, 220, 55, "button", opens="desktop"),
    ])
    settings = Screen("settings", "Settings", "Settings", [
        Element("Display name", 80, 180, 500, 55, "field", value="A. Example"),
        Element("Save settings", 80, 280, 220, 55, "button"),
        Element("Back to Desktop", 340, 280, 220, 55, "button", opens="desktop"),
    ])
    notes = Screen("notes", "Notes", "Notes", [
        Element("Note title", 80, 180, 700, 55, "field"),
        Element("Save note", 80, 280, 200, 55, "button"),
        Element("Back to Desktop", 320, 280, 220, 55, "button", opens="desktop"),
    ])
    return {s.screen_id: s for s in
            (desktop, inbox, compose, sent, invoice, settings, notes)}


class SimulatedDesktop:
    """Fictional desktop. State changes only through click and type."""

    def __init__(self) -> None:
        self.screens = _screens()
        self.current = "desktop"
        self.focused: Element | None = None
        self.clicks: list[str] = []
        self.typed: dict[str, str] = {}

    @property
    def screen(self) -> Screen:
        return self.screens[self.current]

    def element_at(self, x: int, y: int) -> Element | None:
        for element in reversed(self.screen.elements):
            if element.contains(x, y):
                return element
        return None

    def find(self, label: str) -> Element | None:
        for element in self.screen.elements:
            if element.label.lower() == label.lower():
                return element
        return None

    def click(self, x: int, y: int) -> Element | None:
        element = self.element_at(x, y)
        if element is None:
            return None
        self.clicks.append(element.label)
        if element.kind == "field":
            self.focused = element
        if element.opens:
            self.current = element.opens
            self.focused = None
        return element

    def type_text(self, text: str) -> bool:
        if self.focused is None:
            return False
        self.focused.value += text
        self.typed[self.focused.label] = self.focused.value
        return True

    def render_png(self) -> bytes:
        """Render the current screen to a PNG screenshot."""
        from PIL import Image, ImageDraw, ImageFont

        image = Image.new("RGB", (WIDTH, HEIGHT), (238, 241, 245))
        draw = ImageDraw.Draw(image)
        try:
            title_font = ImageFont.load_default(size=34)
            body_font = ImageFont.load_default(size=24)
        except TypeError:  # older Pillow without sized default font
            title_font = body_font = ImageFont.load_default()
        draw.rectangle([0, 0, WIDTH, 90], fill=(24, 38, 56))
        draw.text((36, 26), self.screen.title, fill=(255, 255, 255), font=title_font)
        colours = {"button": (31, 94, 168), "field": (255, 255, 255),
                   "icon": (198, 214, 232), "text": (238, 241, 245)}
        for element in self.screen.elements:
            x0 = element.x * WIDTH // 1000
            y0 = element.y * HEIGHT // 1000
            x1 = (element.x + element.w) * WIDTH // 1000
            y1 = (element.y + element.h) * HEIGHT // 1000
            draw.rounded_rectangle([x0, y0, x1, y1], radius=10,
                                   fill=colours.get(element.kind, (255, 255, 255)),
                                   outline=(120, 135, 155), width=2)
            text_colour = (255, 255, 255) if element.kind == "button" else (24, 38, 56)
            label = element.label
            if element.kind == "field" and element.value:
                label = f"{element.label}: {element.value}"
            draw.text((x0 + 14, y0 + 12), label, fill=text_colour, font=body_font)
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue()
