export const cameraHelp = {
  exposure:
    "Start with Automatic to let the camera adjust brightness as the light changes. Manual lets you choose the exposure time. Camera default uses the camera’s default settings when it opens. Choose Automatic explicitly for automatic brightness adjustment. Available choices depend on the camera.",
  exposureTime:
    "How long each frame collects light. 10,000 µs = 10 ms = 1/100 second. Longer times brighten the image but blur movement. The maximum depends on the camera and FPS. If the image stays dark at the maximum, try Automatic exposure or add light. Keep Gain on Automatic to let the camera adjust brightness while you choose exposure time.",
  gain: "Gain amplifies the sensor signal to brighten the image. Start with Automatic, including when choosing a manual exposure time. Manual lets you fix the amplification. Higher gain can make noise more visible. Independent modes are available only when supported by the camera.",
  analogueGain:
    "Sensor amplification: 4× amplifies the signal more than 2×. Increase gain if a manual exposure remains too dark; reduce it when there is enough light to limit noise. Try Automatic gain first. The allowed range comes from the selected camera.",
  focus:
    "Focus controls sharpness. Start with Automatic when available; it adjusts continuously. Manual fixes the lens position for a chosen distance. Camera default uses the camera’s default focus settings when it opens. For a sharp photo, keep the camera and subject still while focus settles.",
  focusPosition:
    "Adjust the lens position until your subject looks sharp in a test image. This changes sharpness, not brightness. The range and units depend on the camera.",
  fps: "Frames per second. Lower FPS allows more time to collect light per frame, but does not brighten a manual exposure by itself. At 15 FPS, a frame lasts about 66.7 ms (66,667 µs); the camera may allow less exposure time. Use a supported lower FPS and then increase exposure time, or choose Automatic exposure.",
  photoMode:
    "Choose a resolution and frame rate supported by this camera. More pixels give a larger photo. Lower FPS can allow longer exposures in dim light, with more motion blur. FPS describes the camera frames used to capture the photo, not a burst of saved photos.",
  settling:
    "Time to let automatic exposure and focus adjust after opening the camera, before saving a frame. Start with 0.5 seconds; try 1–2 seconds if the first photo is dark or blurry. This wait does not lengthen a manual exposure. Save the preset, then take a new photo to compare.",
  capture:
    "Current stream snapshot saves a frame with the stream’s effects and overlay settings. A photo preset temporarily pauses the preview and takes a fresh photo using its own camera settings. Save preset, then use the photo capture button to try it. Stop video recording before using a preset. Enabled detection and media overlays are applied to the captured photo.",
} as const;
