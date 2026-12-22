from homeassistant.components.binary_sensor import BinarySensorEntity, BinarySensorDeviceClass
from . import Base

async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Motion(entry, "motion", "zone motion")])

class Motion(Base, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.MOTION

    @property
    def available(self):
        return not self.monitor.failed

    @property
    def is_on(self):
        return self.monitor.motion

    @property
    def extra_state_attributes(self):
        m = self.monitor
        return {"source":m.camera, "zone_percent":list(m.zone), "armed":m.armed,
                "changed_percent_at_transition":m.changed, "last_photo":m.last_file}
