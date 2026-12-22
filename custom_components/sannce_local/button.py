"""User-initiated snapshots and ONVIF movements for the selected camera."""
from homeassistant.components.button import ButtonEntity

from . import Base


async def async_setup_entry(hass, entry, async_add_entities):
    buttons = [
        Photo(entry, "photo", "take photo"),
        Photo(entry, "preview", "preview zone"),
        Move(entry, "stop"),
    ]
    for direction in ("left", "up", "down", "right"):
        buttons.extend([Move(entry, direction), Move(entry, direction, fast=True)])
    async_add_entities(buttons)


class Photo(Base, ButtonEntity):
    def __init__(self, entry, key, title):
        super().__init__(entry, key, title)
        self.preview = key == "preview"
        self._attr_icon = "mdi:crop" if self.preview else "mdi:camera"

    async def async_press(self):
        await self.monitor.save(self.preview)


class Move(Base, ButtonEntity):
    def __init__(self, entry, direction, fast=False):
        name = ("fast " if fast else "") + direction
        super().__init__(entry, name.replace(" ", "_"), name)
        self.direction = direction
        self.fast = fast
        if direction == "stop":
            self._attr_icon = "mdi:stop-circle-outline"
        else:
            prefix = "mdi:chevron-double-" if fast else "mdi:chevron-"
            self._attr_icon = prefix + direction

    async def async_press(self):
        await self.monitor.move(self.direction, self.fast)
