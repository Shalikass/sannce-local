"""Sannce Local. No camera credentials or independent network client."""
import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
import logging
from homeassistant.components.camera import get_camera_from_entity_id
from homeassistant.const import Platform, EVENT_CALL_SERVICE
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.entity import Entity
from homeassistant.helpers import entity_registry as er
from .vision import compare, photo

DOMAIN = "sannce_local"
PLATFORMS = [Platform.BINARY_SENSOR, Platform.SWITCH, Platform.BUTTON]
_LOGGER = logging.getLogger(__name__)

async def reload_entry(hass, entry):
    await hass.config_entries.async_reload(entry.entry_id)

async def async_setup_entry(hass, entry):
    monitor = Monitor(hass, entry.options or entry.data)
    entry.runtime_data = monitor
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(reload_entry))
    entry.async_on_unload(hass.bus.async_listen(EVENT_CALL_SERVICE, monitor.on_service))
    entry.async_on_unload(async_track_time_interval(
        hass, monitor.poll, timedelta(seconds=monitor.cfg["seconds"])))
    return True

async def async_unload_entry(hass, entry):
    entry.runtime_data.arm(False)
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

def write_file(path, data, zone):
    content = photo(data, zone)
    with path.open("xb") as f:
        f.write(content)

class Monitor:
    def __init__(self, hass, cfg):
        self.hass = hass
        self.cfg = cfg
        self.camera = cfg["camera"]
        self.zone = tuple(cfg[k] for k in ("left","top","right","bottom"))
        self.listeners = set()
        self.lock = asyncio.Lock()
        self.moving = asyncio.Lock()
        self.generation = 0
        self.last_file = None
        self.arm(False)

    @callback
    def update(self):
        for fn in tuple(self.listeners):
            fn()

    @callback
    def arm(self, enabled):
        self.generation += 1
        self.armed = enabled
        self.previous = None
        self.changed = None
        self.motion = None if enabled else False
        self.until = 0
        self.failed = False
        self.retry_after = 0
        self.update()

    @callback
    def on_service(self, event):
        d = event.data
        if not self.armed or d.get("domain") != "onvif" or d.get("service") != "ptz":
            return
        args = d.get("service_data") or {}
        if args.get("move_mode") == "Stop":
            return
        # Some HA versions omit target identifiers in this event. Fail closed.
        reg = er.async_get(self.hass).async_get(self.camera)
        if args.get("entity_id") and not args.get("device_id"):
            ids = args["entity_id"]
            ids = [ids] if isinstance(ids, str) else ids
            if self.camera not in ids and "all" not in ids:
                others = [er.async_get(self.hass).async_get(x) for x in ids]
                if reg and reg.device_id and all(o and o.device_id and o.device_id != reg.device_id for o in others):
                    return
        self.arm(False)

    async def move(self, direction, fast):
        # Never queue movements. A manual stop must always bypass the move lock.
        if direction == "stop":
            await self._command(direction, False)
            return
        if self.moving.locked():
            raise HomeAssistantError("A movement is pending. Use Stop or wait.")
        async with self.moving:
            try:
                # The ONVIF integration normally stops after 350 ms. If its
                # network call stalls, issue a separate stop without replaying motion.
                async with asyncio.timeout(0.85):
                    await self._command(direction, fast)
            except (TimeoutError, HomeAssistantError, asyncio.CancelledError) as err:
                try:
                    await self._command("stop", False)
                except HomeAssistantError:
                    if isinstance(err, asyncio.CancelledError):
                        _LOGGER.warning("Unable to confirm Stop on cancellation")
                        raise err
                    raise HomeAssistantError(
                        "Movement failed and Stop was not confirmed. Check the camera now."
                    ) from None
                if isinstance(err, asyncio.CancelledError):
                    raise
                raise HomeAssistantError(
                    "Movement was not confirmed. A separate Stop was sent. Check the camera."
                ) from None

    async def _command(self, direction, fast):
        if direction == "stop":
            data = {"move_mode": "Stop"}
        else:
            self.arm(False)
            axis = "pan" if direction in ("left", "right") else "tilt"
            data = {
                "move_mode": "ContinuousMove",
                axis: direction.upper(),
                "continuous_duration": 0.35,
                "distance": 0.65 if fast else 0.3,
            }
        try:
            if direction == "stop":
                # Some older cameras ignore Stop without explicit axis flags.
                # Match HA's timed move stop, using its authenticated ONVIF client.
                camera = get_camera_from_entity_id(self.hass, self.camera)
                client = getattr(getattr(camera, "device", None), "device", None)
                factory = getattr(client, "create_ptz_service", None)
                token = getattr(getattr(camera, "profile", None), "token", None)
                if callable(factory) and token:
                    async with asyncio.timeout(8):
                        service = await factory()
                        await service.Stop({
                            "ProfileToken": token, "PanTilt": True, "Zoom": False,
                        })
                    return
            # Fall back to the public action if the ONVIF client layout changes.
            await self.hass.services.async_call(
                "onvif", "ptz", data, blocking=True, target={"entity_id": self.camera}
            )
        except TimeoutError:
            raise HomeAssistantError(
                f"ONVIF {direction} timed out. Check the camera clock and confirm "
                "that motion stopped before sending another command."
            ) from None
        except HomeAssistantError:
            raise
        except Exception as exc:
            raise HomeAssistantError(
                f"ONVIF {direction} failed ({type(exc).__name__}). Check the live view."
            ) from None

    async def image(self):
        # Reuse HA's shared decoder. No per-request FFmpeg process or stale still.
        camera = get_camera_from_entity_id(self.hass, self.camera)
        async with asyncio.timeout(12):
            stream = await camera.async_create_stream()
            if stream is None:
                raise HomeAssistantError("The camera has no live stream.")
            jpeg = await stream.async_get_image(wait_for_next_keyframe=True)
        if not jpeg:
            raise HomeAssistantError("The stream returned an empty frame.")
        return jpeg

    async def poll(self, now):
        if not self.armed or self.lock.locked():
            return
        if asyncio.get_running_loop().time() < self.retry_after:
            return
        generation = self.generation
        async with self.lock:
            try:
                raw = await self.image()
                frame, pct = await self.hass.async_add_executor_job(
                    compare, raw, self.zone, self.previous)
            except Exception as exc:
                if generation != self.generation:
                    return
                if not self.failed:
                    _LOGGER.warning("Live frame unavailable for %s (%s), retrying in 30 seconds", self.camera, type(exc).__name__)
                self.failed = True
                self.retry_after = asyncio.get_running_loop().time() + 30
                self.previous = self.changed = self.motion = None
                self.until = 0
                self.update()
                return
            if generation != self.generation:
                return
            self.failed = False
            self.previous = frame
            self.changed = round(pct, 1) if pct is not None else None
            clock = asyncio.get_running_loop().time()
            if pct is not None and pct >= self.cfg["percent"]:
                self.until = clock + 6
            moving = clock < self.until
            # Avoid writing rapidly changing diagnostic values to Recorder.
            if moving != self.motion:
                self.motion = moving
                self.update()

    async def save(self, preview):
        root = self.hass.config.media_dirs.get("local")
        if not root:
            raise HomeAssistantError("Configure a writable local media folder first.")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
        path = Path(root) / ("sannce_" + ("zone_" if preview else "") + stamp + ".jpg")
        async with self.lock:
            try:
                raw = await self.image()
            except Exception as exc:
                raise HomeAssistantError(
                    f"No fresh video frame from {self.camera} ({type(exc).__name__}). "
                    "Check ONVIF live video and RTSP transport. No file was written."
                ) from None
            try:
                await self.hass.async_add_executor_job(
                    write_file, path, raw, self.zone if preview else None
                )
            except Exception as exc:
                raise HomeAssistantError(
                    f"Frame received but JPEG save failed ({type(exc).__name__}). "
                    "Check the local media directory and its write permissions."
                ) from None
        self.last_file = path.name
        self.update()

class Base(Entity):
    _attr_should_poll = False

    def __init__(self, entry, key, title):
        self.monitor = entry.runtime_data
        self._attr_name = "Sannce " + title
        self._attr_unique_id = entry.entry_id + "_" + key
        self._attr_device_info = {"identifiers": {(DOMAIN, entry.entry_id)}, "name":"Sannce Local"}

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        fn = self.async_write_ha_state
        self.monitor.listeners.add(fn)
        self.async_on_remove(lambda: self.monitor.listeners.discard(fn))
