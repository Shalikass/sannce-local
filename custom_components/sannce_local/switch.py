from homeassistant.components.switch import SwitchEntity
from . import Base

async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Arm(entry, "arm", "zone alarm")])

class Arm(Base, SwitchEntity):
    _attr_icon = "mdi:motion-sensor"

    @property
    def is_on(self):
        return self.monitor.armed

    async def async_turn_on(self, **kwargs):
        self.monitor.arm(True)

    async def async_turn_off(self, **kwargs):
        self.monitor.arm(False)
