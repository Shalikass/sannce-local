"""Offline behavior checks with synthetic JPEGs. No connection to HA or a camera."""
import asyncio, importlib, io, sys, tempfile, types, unittest
from pathlib import Path
from unittest.mock import Mock, AsyncMock
from PIL import Image, ImageDraw

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
for mod, fields in {
    "":{}, "components":{}, "components.camera":{"async_get_image":None},
    "const":{"Platform":Mock(),"EVENT_CALL_SERVICE":"call_service"},
    "exceptions":{"HomeAssistantError":RuntimeError},"helpers":{"entity_registry":Mock()},
    "helpers.entity":{"Entity":object},"core":{"callback":lambda f:f},
    "helpers.event":{"async_track_time_interval":None}
}.items():
    name = "homeassistant" + ("."+mod if mod else "")
    m = types.ModuleType(name)
    vars(m).update(fields)
    sys.modules[name] = m
    if mod:
        parent,child = name.rsplit(".",1)
        setattr(sys.modules[parent],child,m)
lib=importlib.import_module("custom_components.sannce_local")
from custom_components.sannce_local.vision import compare, rectangle

def jpeg(box=None):
    im=Image.new("RGB",(640,360),"#555555")
    if box:
        ImageDraw.Draw(im).rectangle(box,fill="white")
    buf=io.BytesIO()
    im.save(buf,"JPEG")
    return buf.getvalue()

class Tests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.hass=Mock()
        self.hass.config.media_dirs={"local":self.temp.name}
        self.hass.async_add_executor_job=asyncio.to_thread
        self.m=lib.Monitor(self.hass,dict(camera="camera.test",left=25,right=75,top=25,bottom=75,seconds=2,percent=4))
        self.raw=jpeg()
        async def image():
            return self.raw
        self.m.image=image

    async def test_inside_outside_and_hold(self):
        m=self.m
        m.arm(True)
        await m.poll(None)
        self.assertFalse(m.motion)
        self.raw=jpeg((8,5,120,115))
        await m.poll(None)
        self.assertFalse(m.motion)
        self.raw=jpeg((200,100,310,210))
        await m.poll(None)
        self.assertTrue(m.motion)
        await m.poll(None)
        self.assertTrue(m.motion)
        m.until=0
        await m.poll(None)
        self.assertFalse(m.motion)

    async def test_off(self):
        m=self.m
        m.image=Mock(side_effect=AssertionError)
        await m.poll(None)
        m.image.assert_not_called()

    async def test_failure_and_recovery(self):
        m=self.m
        m.arm(True)
        self.raw=b"invalid"
        with self.assertLogs(lib.__name__,level="WARNING"):
            await m.poll(None)
        self.assertTrue(m.failed)
        self.raw=jpeg()
        await m.poll(None)
        self.assertFalse(m.failed)
        self.assertFalse(m.motion)

    async def test_ptz_disarm(self):
        m=self.m
        m.arm(True)
        for mode,expected in [("Stop",True),("ContinuousMove",False)]:
            m.on_service(types.SimpleNamespace(data={"domain":"onvif","service":"ptz","service_data":{"move_mode":mode,"entity_id":"camera.test"}}))
            self.assertEqual(m.armed,expected)

    async def test_late_frame(self):
        m=self.m
        m.arm(True)
        await m.poll(None)
        async def delayed():
            m.arm(False)
            return jpeg((200,100,310,210))
        m.image=delayed
        await m.poll(None)
        self.assertFalse(m.motion)
        self.assertIsNone(m.previous)

    async def test_files(self):
        m=self.m
        await m.save(False)
        a=m.last_file
        await m.save(True)
        self.assertNotEqual(a,m.last_file)
        with Image.open(Path(self.temp.name)/m.last_file) as preview:
            self.assertGreater(preview.getpixel((161,91))[1],150)
        with Image.open(Path(self.temp.name)/a) as clean:
            self.assertLess(clean.getpixel((161,91))[1],120)

    async def test_dashboard_ptz(self):
        service = self.hass.services.async_call = AsyncMock()
        for direction in ("left", "up", "right", "down"):
            for fast in (False, True):
                self.m.arm(True)
                await self.m.move(direction, fast)
                self.assertFalse(self.m.armed)
                args = service.await_args
                self.assertEqual(args.kwargs["target"], {"entity_id":"camera.test"})
                self.assertEqual(args.args[:2], ("onvif","ptz"))
                data=args.args[2]
                axis="tilt" if direction in ("up","down") else "pan"
                self.assertEqual(data[axis],direction.upper())
                self.assertEqual(data["distance"], 1.0 if fast else 0.3)
                self.assertGreater(data["continuous_duration"],0)
        await self.m.move("stop", False)
        self.assertEqual(service.await_args.args[2], {"move_mode":"Stop"})

    def test_bad_zone(self):
        with self.assertRaises(ValueError):
            rectangle((1280,720),(80,20,10,90))

if __name__=="__main__":
    unittest.main()
