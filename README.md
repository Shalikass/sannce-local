# Sannce Local

A custom Home Assistant integration for one ONVIF camera with pan and tilt. It uses the camera already configured in Home Assistant. The integration does not need a separate camera password, external service, Docker container or firmware change.

**0.2.1 is a prototype.** The offline tests use synthetic images and mocked Home Assistant calls. Confirm live behaviour before relying on alerts. This project is independent of Sannce.

## Install from GitHub

1. Set up [ONVIF](https://www.home-assistant.io/integrations/onvif/) in Home Assistant. Check live video and the onvif.ptz action. For some older Sannce cameras, ONVIF uses port 10080 and RTSP uses 10554. Leave your existing working setup alone.
2. Open **Settings → Marketplace → Add from link**. Connect GitHub if prompted. Add the repository below, open Sannce Local and select Install. On systems with HACS, use **HACS → ⋮ → Custom repositories**, add the same URL with type **Integration**, then open Sannce Local and select Download. Use one installer.
3. Restart Home Assistant and refresh the browser.
4. Go to **Settings → Devices & services → Add integration → Sannce Local**. Select the ONVIF camera entity. Start with the suggested region. The four edges are absolute percentages measured from the left and top of the image. For example, 25, 25, 75, 75 covers the central half of the width and height.

```text
https://github.com/Shalikass/sannce-local
```

If you previously copied the component manually, back up your config first. Keep the existing ONVIF entry. Keep only one copy of the sannce_local directory. To install manually, copy custom_components/sannce_local into /config/custom_components/ on the Home Assistant host, then follow steps 3 and 4.

## Use it

Open the Sannce Local device page to try the controls. The integration starts disarmed.

| Control | Behaviour |
| --- | --- |
| Left, up, down, right | Small movement at 0.3 velocity for 0.35 seconds |
| Fast directions | Short movement at 0.65 velocity for 0.35 seconds |
| Stop | Request an immediate stop |
| Take photo | Save a timestamped JPEG to local media |
| Preview zone | Save a JPEG with the detection area outlined in green |
| Zone alarm | Start or stop sampling. Disarming clears the previous frame |
| Zone motion | Report movement, or unavailable on image retrieval failure |

The camera must implement ONVIF ContinuousMove for the arrows to work. Camera auto infrared can remain enabled. This version does not implement microphone audio, talkback, manual IR control, camera-side alarms or a status LED.

Movements through Sannce Local use short timed commands. A second movement is rejected while one is pending. Stop remains available. If a movement call fails or takes over 850 ms, the integration attempts a separate Stop without replaying the movement. This cannot guarantee physical stopping if the network fails or the camera ignores a command. Stop using PTZ if movement continues unexpectedly. Dashboards that call onvif.ptz directly bypass these controls. Replace those cards with the examples below.

## Dashboard and alerts

The integration adds the controls automatically. The installer does not change dashboards or enable notifications. Copy the optional examples from GitHub.

- [Manual dashboard card](examples/manual-card.yaml) goes into one Manual card. Tap an arrow for a small step, or hold and release for a faster step.
- [Dashboard view](examples/dashboard-view.yaml) is the alternative for a view editor using a cards list. Use a new empty view or merge only the cards. Preserve unrelated settings.
- Both examples assume the video entity is camera.ip_camera_mediaprofile_000. Change that one line if necessary. Check the Sannce entity IDs too if your installation adds suffixes.
- [Alert automation](examples/alarm.yaml) goes into a new empty automation via Edit in YAML. This creates local notifications under the Home Assistant bell. To also push to a phone, append the following item to actions before mode, replacing the example service with the phone's actual notify action from Developer Tools → Actions.

```yaml
  - action: notify.mobile_app_your_phone
    data:
      title: Sannce camera
      message: "{{ messages[trigger.id] }}"
```

For two phones, add two separate actions. Push delivery may depend on internet access. This automation sends no photographs. Test with actual motion because Run actions has no trigger ID.

## Photo storage

For Home Assistant Container, map a private writable NAS folder to /media for persistent storage. Preserve existing mounts. If using a custom media_dirs configuration, ensure it has a local entry. Avoid publicly shared folders. Monitoring uses images in memory without saving them to disk.
## First live test

- Press Photo and then Preview zone. Open Media → My media. Look for two UTC-timestamped JPEGs. The preview has a green outline. Repeat with your hand in view to check that stills are current. Photos remain until you delete them. No background images are written to disk by the detector.
- Photos, previews and motion use the next keyframe from Home Assistant's shared camera stream. Allow up to 12 seconds per request, plus any active capture. If no frame arrives, verify live view and try TCP for RTSP in ONVIF settings. If the error says a frame arrived but saving failed, check the media mount and available space. A failed motion sample pauses polling for 30 seconds. Manual requests can still run.
- The standalone Stop button uses the ONVIF integration's internal client if available to send the same explicit pan/tilt flags used after a timed movement. If those internals are absent it falls back to the standard action. Verify physical movement stops. Keep camera time synchronized with Home Assistant.
- Adjust the zone using Configure on Sannce Local. Keep the time overlay, windows and moving curtains outside. Tap Arm zone and wait for the first fresh sample. Default cadence is two seconds. Motion uses a six-second hold after the last qualifying sample. Move a large object outside the rectangle and then inside. Confirm the motion state and the notification. Lower the 4% threshold for smaller changes or increase it to reduce noise. Abrupt lighting changes can trigger it.
- Try each arrow. Tap requests a short nudge and hold then release requests one faster step. The centre sends Stop. The component listens for Home Assistant ONVIF movement requests and disarms conservatively, including ambiguous targets. Verify the switch turns off. Reframe the view, check a preview, wait for the motor to settle and rearm manually. Movement from the vendor app or physical movement is invisible to the listener. Disarm before either. Restart, reload and settings changes also leave monitoring off.
- Failed retrieval marks the motion entity unavailable and resets the baseline. A repeated frozen JPEG cannot be distinguished reliably from an unchanged room. The first frame after recovery is a new baseline. Check the alarm again after an outage. Short movements can fall between samples. A disarmed sensor showing Clear does not indicate active monitoring. Always check the arm switch.

## Scope and troubleshooting

This is frame comparison, not person recognition, a camera-side alarm or a safety monitor. The integration does not add audio, talkback, infrared switching or a status LED. Leave Sannce auto infrared enabled. PTZ requests are only sent when you use a movement control.

If setup fails, inspect Settings → System → Logs for sannce_local. If asked for diagnostics, redact passwords, tokens, camera identifiers and private imagery. For removal, disable the automation, remove the extra dashboard block, remove Sannce Local under Devices & services, then remove only its folder and restart. Original ONVIF, saved photos and the camera remain intact.

## Engineering notes

This build imports Home Assistant's camera image helper and uses Pillow supplied by HA. It uses no third-party binaries. The sensor downsamples the rectangular crop to 160 by 90 grayscale, smooths it and counts pixels changing by at least 30 out of 255 compared with the previous sample. Only one request runs at a time. Tests in tests/test_offline.py use Python, Pillow and small HA stubs. Run python tests/test_offline.py from this folder. This is a prototype. A live HA integration load, camera, Android phone, push delivery and NAS permissions have not been tested.

## Compatibility notes

The original Android app has separate listening and talkback operations. The two tested RTSP profiles provided H.264 video only. Decoded playback settings do not identify the audio codec sent over the network. A working offline session alone cannot establish compatibility with a desktop client. No vendor software is distributed in this project.

If reporting a problem, include your HA version, installation type, failed action and redacted error message. Keep camera credentials, camera IDs, private images and device logs out of public issues.
