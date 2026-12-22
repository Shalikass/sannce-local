"""One local camera. All settings are editable under Configure."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

DOMAIN = "sannce_local"
DEFAULTS = dict(left=15, top=15,
                right=85, bottom=90, percent=4, seconds=2)

def form(flow, step, values, errors):
    camera_key = vol.Required("camera", default=values["camera"]) if "camera" in values else vol.Required("camera")
    fields = {camera_key:
              selector.EntitySelector(selector.EntitySelectorConfig(domain="camera"))}
    for key in ("left", "top", "right", "bottom", "percent", "seconds"):
        bounds = {"percent": (1, 100), "seconds": (1, 30)}.get(key, (0, 100))
        fields[vol.Required(key, default=values[key])] = vol.All(
            vol.Coerce(int), vol.Range(min=bounds[0], max=bounds[1]))
    return flow.async_show_form(step_id=step, data_schema=vol.Schema(fields), errors=errors)

def valid(v):
    return v["left"] < v["right"] and v["top"] < v["bottom"]

class Flow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        if user_input and valid(user_input):
            return self.async_create_entry(title="Sannce Local", data=user_input)
        return form(self, "user", user_input or DEFAULTS, {"base":"zone"} if user_input else {})

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return Options()

class Options(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        if user_input and valid(user_input):
            return self.async_create_entry(title="", data=user_input)
        return form(self, "init", user_input or self.config_entry.options or self.config_entry.data,
                    {"base":"zone"} if user_input else {})
