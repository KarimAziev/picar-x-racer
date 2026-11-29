![Platform](<https://img.shields.io/badge/Platform-Raspberry%20PI%204%20%26%205-hsl(340%2C%2070%25%2C%2050%25)>) ![Node.js Support](https://img.shields.io/badge/Node.js-20%2B-green?logo=node.js) ![License](https://img.shields.io/github/license/KarimAziev/picar-x-racer) ![Picar-X Racer](https://img.shields.io/badge/Picar--X%20Racer-Powered%20Car-8A2BE2?logo=https://github.com/user-attachments/assets/9a735e3f-a0dd-4cff-aa90-19b28e251317)

# Picar-X Racer

Picar-X Racer is a robotics and AI platform designed to control either the [Picar-X vehicle](https://docs.sunfounder.com/projects/picar-x/en/stable/) running on a Raspberry Pi or a custom robot (e.g., using Waveshare's [RPi Motor Driver Board](https://www.waveshare.com/rpi-motor-driver-board.htm), [Servo Driver HAT](https://www.waveshare.com/wiki/Servo_Driver_HAT), and [UPS Module S3](https://www.waveshare.com/wiki/UPS_Module_3S)). It also supports AI, camera operations, multimedia functionality, and real-time object detection on other Unix-based systems (for example, Ubuntu and MacOS) without requiring a physical robot.

![Demo](./demo/picar-x-racer-demo.gif)

![Computer vision](./demo/computer-vision.gif)

![Cat](./demo/demo-picarx-cat.gif)

![Alt text](./demo/3d-picar-x.gif)

## Features

- Precise control and calibration of the Picar-X vehicle, with smooth, video-game-like responsiveness.
- Real-time object detection using YOLO-based models, with optional [Google Coral](#using-google-coral-accelerator) or [Hailo](#using-hailo-accelerator) accelerators support.
- On-the-fly camera management with `GStreamer`, `v4l2`, `Picamera2` and `libcamera`, allowing seamless swapping between Raspberry Pi Camera Modules 2/3 and USB cameras directly from the UI, without stopping the robot or restarting the application.
- Dynamic model management with support for pretrained YOLO-based models such as Ultralytics, as well as custom models, which can be uploaded and tested in real time without interrupting the running system.
- A standalone web interface for experiments or development, including object detection, video streaming, and data collection, operable independently of the robot.
- Photo capture tools with preview, downloading, and archiving options, useful for organizing data for AI projects.
- Browser compatibility for both desktop and mobile platforms (except Safari on iOS), with extensive customization features.
- Real-time 3D model visualization to monitor the robot's movement and orientation.
- Multimedia features including sound playback, music, and text-to-speech functionality.

<!-- markdown-toc start - Don't edit this section. Run M-x markdown-toc-refresh-toc -->

**Table of Contents**

> - [Picar-X Racer](#picar-x-racer)
>   - [Features](#features)
>   - [Prerequisites](#prerequisites)
>   - [Supported Camera Backends](#supported-camera-backends)
>   - [Raspberry OS Setup](#raspberry-os-setup)
>     - [Installation](#installation)
>     - [Usage](#usage)
>   - [Settings](#settings)
>     - [Robot](#robot)
>     - [General](#general)
>     - [Models](#models)
>     - [Keybindings](#keybindings)
>     - [Text-to-Speech (TTS)](#text-to-speech-tts)
>     - [Music](#music)
>     - [Photos](#photos)
>   - [Object Detection](#object-detection)
>     - [How to Use](#how-to-use)
>     - [Using Custom Models](#using-custom-models)
>     - [Using Hailo Accelerator](#using-hailo-accelerator)
>       - [Configuring Labels](#configuring-labels)
>       - [Image Size Configuration](#image-size-configuration)
>     - [Using Google Coral Accelerator](#using-google-coral-accelerator)
>       - [Google Coral Troubleshooting](#google-coral-troubleshooting)
>   - [Video Enhancers](#video-enhancers)
>     - [Available Enhancement Modes](#available-enhancement-modes)
>     - [How to Use](#how-to-use-1)
>     - [Applications](#applications)
>   - [Avoid Obstacles Mode](#avoid-obstacles-mode)
>   - [Calibration Mode](#calibration-mode)
>     - [3D Virtual Mode](#3d-virtual-mode)
>   - [Development](#development)
>     - [Development Environment Setup](#development-environment-setup)
>     - [Running Tests](#running-tests)
>     - [API Documentation](#api-documentation)
>   - [Print your own robot](#print-your-own-robot)
>   - [Project Status](#project-status)

<!-- markdown-toc end -->

## Prerequisites

- Python 3.10-3.14
- Node.js (version 24 or higher)
- make

## Supported Camera Backends

**Picar-X Racer** supports the **V4L2**, **libcamera**, and macOS **AVFoundation** stacks, with the following backends:

- `V4L2` - Uses ioctl for device enumeration and direct video capture.
- `GStreamer` (V4L2 & libcamera) - Interacts directly with GStreamer via PyGObject (gi.repository.Gst), eliminating the need for OpenCV compilation.
- `Picamera2` - Python API for libcamera, optimized for Raspberry Pi.
- `AVFoundation` (macOS) - Native macOS camera backend for device discovery and capture.

You can switch between them dynamically.

## Raspberry OS Setup

Use 64-bit Raspberry Pi OS Trixie for a fresh Pi 5 installation. Raspberry Pi
[recommends a fresh image for a major OS upgrade](https://www.raspberrypi.com/news/trixie-the-new-version-of-raspberry-pi-os/).
Back up `~/.config/picar-x-racer/` (hardware calibration, user settings, and model
profiles), the repository including local changes, `data/`, media files, and
`backend/.env` before imaging. Keep a separate copy of standalone Hailo models
and runners, such as `~/hailo10-setup/`. Restore data and configuration, then
create a fresh virtual environment for the new OS's Python version.

The backend installer supports Bookworm's Python 3.11 and Trixie's Python 3.13.
On a Raspberry Pi it installs Picamera2/libcamera and GStreamer through apt and
creates a virtual environment with system packages visible. Run it as your
normal user; it invokes sudo for system changes:

```bash
bash backend/setup_env.sh
```

For AI HAT+ 2, install the OS-supported accelerator stack before starting the app:

```bash
sudo apt update
sudo apt install dkms hailo-h10-all
sudo reboot
# After reconnecting:
hailortcli fw-control identify
backend/.venv/bin/python -c 'from picamera2.devices.hailo import Hailo; import hailo_platform'
sudo bash setup-service.sh install
```

Follow the [Raspberry Pi AI installation guide](https://www.raspberrypi.com/documentation/computers/ai.html)
for OS/firmware updates and the matching runtime. Python wheels are tied to the
interpreter: a `cp311` HailoRT wheel cannot be reused with Python 3.13. The service
runs as the sudo caller and enables user-session linger for audio at boot.
`bash setup-service.sh print` previews the generated systemd unit.

GStreamer camera modes appear under `libcamera:` device IDs; `picamera2:` IDs use
the Picamera2 backend. The GStreamer installer includes the libcamera source,
Python overrides, and appsink/video introspection bindings. Both backends can
feed Hailo inference.

Before proceeding, install make if it isn’t already installed:

```bash
sudo apt install make
```

Also, ensure that Node.js is installed, as it is used for building the UI.

<details>
  <summary><strong>Install Node.js via NVM (Recommended)</strong></summary>

Using [Node Version Manager (NVM)](https://github.com/nvm-sh/nvm?tab=readme-ov-file#installing-and-updating) is often the easiest and most flexible way to install Node.js. It allows you to easily manage multiple Node.js versions.

1. Install NVM by running the install script:

   ```bash
   wget -qO- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.1/install.sh | bash
   ```

   Then, restart your shell (or source your profile):

   ```bash
   source ~/.bashrc
   ```

2. Install the desired version of Node.js (for example, the latest LTS version):

   ```bash
   nvm install --lts
   ```

3. Verify the installation:

   ```bash
   node -v
   npm -v
   ```

For more details, refer to the [NVM repository](https://github.com/nvm-sh/nvm).

</details>

<details>
  <summary><strong>Standard Installation without NVM</strong></summary>

You can install Node.js using your package manager. Note that repositories sometimes offer older Node.js versions. To get a recent version, you might want to use NodeSource's binaries.

**Option A: Use your distribution’s package manager (might not be the latest version):**

```bash
sudo apt update
sudo apt install nodejs npm
```

**Option B: Use NodeSource to install a recent version (for example, version 20):**

1.  Add the NodeSource repository:

    ```bash
    curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
    ```

2.  Install Node.js:

    ```bash
    sudo apt-get install -y nodejs
    ```

3.  Verify the installation:
    ```bash
    node -v
    npm -v
    ```
    </details>

### Installation

1. Clone this repository to your Raspberry Pi:

   ```bash
   git clone https://github.com/KarimAziev/picar-x-racer.git ~/picar-x-racer/
   ```

2. Navigate to the project directory:

   ```bash
   cd ~/picar-x-racer/
   ```

3. Install dependencies and build the project in a virtual environment.

   ```bash
   make all
   ```

> [!NOTE]
> You may be prompted to enter your password to create a `polkit` rule. This rule allows the application to power off and restart the machine from the UI, as it does not run with `sudo` privileges.
> If you want to skip the creation of the `polkit` rule, run:

```bash
make all INSTALL_FLAGS="--skip-polkit"
```

You can view all available installation options by running:

```bash
make backend-venv-install INSTALL_FLAGS="--help"
```

To preview the installation steps before executing them, run:

```bash
make backend-venv-install INSTALL_FLAGS="--dry-run"
```

That's all! This is a one-time setup.

To update an installed checkout, run as the account that owns it:

```bash
make update
```

The current branch must have an upstream and no local or staged changes to
tracked files. The updater checks these conditions before stopping anything,
stops `picar_x_racer.service` when running, pulls with `git pull --ff-only`,
installs the checked-out Python requirements, installs frontend dependencies
with `npm ci`, and builds the frontend. It starts the service after every step
succeeds and confirms that systemd reports it active. When no service is
installed, it runs the application in the foreground. For a foreground
installation, stop its existing process with Ctrl+C before updating.

Automatic service detection checks the system scope first, then the current
user's scope. An unreachable service manager is an error, not evidence that a
service is absent. Select a scope or a custom unit when needed:

```bash
make update SERVICE_SCOPE=user
make update SERVICE_NAME=my_robot.service
make update SERVICE_SCOPE=none
```

`SERVICE_SCOPE=none` is for foreground installations, including Linux hosts
without a systemd manager. System service actions use `sudo`; Git, npm, and pip
run as the calling account. A failed stop, pull, installation, or build prevents
startup. A service stopped for an unsuccessful update stays stopped; resolve
the error and rerun the update. Concurrent updates are rejected. First-time
machine provisioning remains `make all`; `make update` installs Python packages
without running system package installation or changing Polkit rules.

Python synchronization satisfies `backend/requirements.txt`, including
`robot-hat[spi]>=3.3.4,<4`, and installs `requirements-no-deps.txt` with dependency
resolution disabled as declared. Packages already satisfying the requirements
can remain installed. This is not a locked Python environment or a package
pruning operation. The frontend uses its committed lockfile. The individual
steps are also available as `make backend-deps-sync`, `make frontend-ci`, and
`make frontend-build`.

### Usage

You can launch the project by running the following command in the project directory:

```bash
make backend-run
```

Alternatively, to avoid starting it manually every time, you can run the script below (in the root of the project directory) to configure the application to start automatically upon boot:

```bash
sudo bash ./setup-service.sh install
```

Once the application is running, open your browser and navigate to the following URL (replace `<your-raspberry-pi-ip>` with your Raspberry Pi's actual IP address):

```
http://<your-raspberry-pi-ip>:8000
```

After accessing the control interface, you can customize your experience through the settings panel. To configure your robot parameters, start with Settings -> Robot.

## Settings

The **Settings** menu enables you to manage every aspect of your Picar-X Racer experience. It provides customization for hardware peripherals, multimedia, object detection, keybindings, and much more.

To access settings:

1. Click on the settings icon in the top-left corner of the UI.
2. Alternatively, press:
   - `h` to open general settings.
   - `?` to directly access the keybindings menu.

Here are the key sections of the **Settings** menu:

### Robot

![Robot](./demo/robot-hardware-settings.gif)

Robot Configuration includes control settings, calibration, hardware config, pin mapping, etc.

Enabled motors and servos configured with the same I2C bus and address share one
physical PWM driver. Their driver type, frequency, and frame width must match;
`Sunfounder` and `PCA9685` select different register protocols and are not
interchangeable. To change a shared driver, update every consumer of that
bus/address in one full Robot settings save. Conflicting or hardware-invalid
updates are rejected before the configuration file is written and are reported
in the UI.

#### Guided motion calibration

**Measure robot motion & geometry** shows completion badges for its eight
guides and an overall progress bar. A guide is completed when its reviewed
measurements are successfully applied. LiDAR and IMU mounting are tracked
separately; both must be applied to complete Sensor mounting.

Completion records are saved atomically with the measurements in
`calibration_progress` and travel with exported robot configurations. A record
captures the settings used by that calibration. Changing those settings makes
the guide show **Needs review**. Configurations without completion records keep
their measurements and display existing values for review. Zero offsets and
zero IMU bias can be valid measurements and count as completed after review.

#### Servo angles and calibration

Servo movement uses two independent ranges:

- `min_angle` and `max_angle` limit movement in calibrated degrees relative to
  the centered position. Reducing these limits reduces travel.
- `real_min_angle` is the measured angle at `min_pulse`; `real_max_angle` is
  the measured angle at `max_pulse`. These four fields define the pulse
  calibration. The default angles of -90° and +90° are assumptions to verify
  for the particular servo, not its mechanical specifications.

For example, **if measured** calibration points are -45° at 1000 µs and +45°
at 2000 µs, this steering configuration limits travel to ±10°:

```json
{
  "min_angle": -10,
  "max_angle": 10,
  "dec_step": -5,
  "inc_step": 5,
  "min_pulse": 1000,
  "max_pulse": 2000,
  "real_min_angle": -45,
  "real_max_angle": 45,
  "calibration_offset": 0,
  "calibration_mode": "sum"
}
```

This produces approximately 1389–1611 µs. Change only the travel limits to
±15° for approximately 1333–1667 µs. Keep measured pulse calibration fixed.
`dec_step`/`inc_step` control keyboard and button increments; the joystick
uses the full travel limits at one-degree resolution. `calibration_offset`
sets the center in the same degree scale. `sum` applies offset + angle;
`negative` applies offset - angle. The UI's `reverse` option reverses the
direction of manual commands.

Calibrate with motor power disconnected and the linkage free to move safely.
Measure two positions within a safe range; do not drive into mechanical end
stops to find calibration points. Enter their pulse widths and measured angles,
then set the center offset and verify small positive and negative commands.
Measure shaft rotation if the configured units represent servo degrees. Wheel
angle requires measuring the linkage's response, which may be nonlinear;
these fields provide a linear calibration and do not provide position feedback.
The steering-position sensor configuration has a separate measured wheel-angle
calibration for localization. See
[Pololu's servo interface explanation](https://www.pololu.com/blog/17/servo-control-interface-in-detail)
for why pulse-to-angle response must be checked per servo.

The servo mapping and shutdown protections require `robot-hat>=3.3.3`.

Robot configuration schema v8 persists `real_min_angle=-90` and
`real_max_angle=90` for servos without explicit pulse-angle calibration.
Migration runs automatically through `JsonDataManager` when configuration is
loaded, including the v6 → v7 → v8 sequence. Existing calibration pairs,
travel limits, pulse widths, offsets, and enabled states are preserved. An
incomplete calibration pair is rejected. These nominal defaults are not
measurements inferred from the travel limits; verify them during commissioning.
Successful upgrades of the runtime configuration are written atomically.

#### Motor safety and commissioning

Each GPIO must have one hardware owner. An LED on GPIO26 conflicts with a
motor whose enable input uses GPIO26, including when the LED runs in a
separate process. Set `led` to `null` when no independent LED is wired.
LED and ultrasonic acquisition refuse GPIOs reserved for wired actuators or
encoders. Disabled actuators still reserve their pins for this check. Pin
names such as `26`, `GPIO26`, `BCM26`, `BOARD37`, and `D14` identify the same
GPIO on the supported 40-pin header.

Power-off and restart require a successful robot-service shutdown response.
Motor shutdown precedes telemetry cleanup, and shutdown rejects further
actuator commands and hardware reinitialization. A failed or timed-out
shutdown response prevents the host power action and must be investigated.
An unconfigured servo command reports an error without releasing motor
resources. Sensor reads, reconfiguration, and cleanup serialize adapter
ownership; a cancelled read completes its worker operation before the
adapter can be closed.

Software shutdown cannot guarantee a disabled motor after GPIOs are released
or the Pi loses power. The motor driver must have a defined inactive state
with the Pi unpowered, during boot, and during halt. Verify the board's
enable/inhibit truth table and biasing; use a hardware interlock or motor
supply cutoff that does not depend on the application. A supply fuse protects
against overcurrent and does not provide a motion stop. Treat even a brief
startup or shutdown movement as a failed safety check.

Validate hardware with the driven wheels lifted and a reachable motor-power
cutoff. Check boot and halt with motor power already present, service stop,
browser disconnection, disabled-servo commands, configuration saves, and
sensor enable/disable transitions. Confirm the driver's inhibit signal and
motor outputs electrically through each transition. Automated tests use
mock GPIO and I2C interfaces and cannot verify those voltage levels, wiring,
power transients, or the physical motor driver.

Robot settings apply when saved. Motion is stopped and stays disarmed while the
runtime applies the validated configuration. Motion control, odometry, localization,
LiDAR safety, mapping, navigation, and simulation can be enabled or reconfigured
without restarting the backend. If application fails, the previous configuration
is restored; a failed restore keeps control blocked.

Speed changes preserve the current map and recorded calibration trials. Changes
that reset the map, including disabling mapping or changing wheel geometry,
automatically save a nonempty map under Saved maps before starting an empty
session. A failed map save prevents the settings change. Unchanged sensor
publishers keep running through reconfiguration.

Rear-axle acquisition supports one or two
independent encoders using every current high-level robot-hat implementation:
AS5048A over SPI, AS5600L over managed I²C, GPIO A/B quadrature, or an explicit
mock. Each side retains its raw cumulative and delta ticks; Ackermann odometry
uses their mean, while telemetry preserves the left/right difference for
drivetrain and slip diagnostics. Python GPIO edge capture is intended for
low-rate bring-up; high-rate quadrature should use a hardware counter or
coprocessor backend when robot-hat gains one.

LiDAR, IMU, and each wheel encoder can instead select an explicit `mock` driver
in Robot settings. Explicit mocks use the normal publishers, topics, telemetry,
safety evaluator, mapping, and odometry code, including when the app runs on a
Raspberry Pi. The mock LiDAR represents a configurable uniform circular wall;
mock encoders advance by configurable ticks per sample.

Real IMU acquisition supports the Robot HAT's SH3001, the Raspberry Pi Sense
HAT's LSM9DS1, and the LSM6DS33 used by Pololu's MiniIMU-9 v5 and AltIMU-10 v5.
Each driver exposes its supported full-scale ranges in the schema-driven Robot
settings UI; LSM9DS1 and LSM6DS33 also expose hardware output rates.
`robot-hat>=3.3.4` supplies acceleration and angular velocity in each driver's
documented right-handed local frame. For LSM9DS1, this is native X, reversed
native Y, and native Z; LSM6DS33 and SH3001 use their native right-handed axes.
Configure the measured roll, pitch, and yaw from that local frame into
`base_link`; the publisher applies that rotation to both acceleration and
angular velocity before localization consumes them. The
MiniIMU-9 v5 contains two independently addressed sensors. Configure both to
read its gyro, accelerometer, and magnetic field:

| Sensor option | Robot settings location | Default I²C address | Address with `SA0` low |
| --- | --- | --- | --- |
| **LSM6DS33 (gyro and accelerometer)** | Localization sensors → IMU | `0x6b` | `0x6a` |
| **LIS3MDL (magnetometer)** | Auxiliary sensors → Add sensor | `0x1e` | `0x1c` |

Both use I²C bus 1 by default and receive the same manager-owned bus. Inertial
samples feed localization; native X/Y/Z magnetic-field samples are available in
the auxiliary-sensor API, WebSocket telemetry, and controller display. Magnetic
readings remain independent of heading estimation and sensor fusion.

For example, merge these sensor entries into your hardware configuration,
preserving any other configured sensors:

```json
{
  "localization_sensors": {
    "imu": {
      "enabled": true,
      "driver": "lsm6ds33",
      "bus": 1,
      "address": "0x6b",
      "sample_frequency_hz": 100,
      "output_data_rate_hz": 104
    }
  },
  "auxiliary_sensors": {
    "sensors": [
      {
        "name": "MiniIMU magnetometer",
        "enabled": true,
        "driver": "lis3mdl",
        "bus": 1,
        "address": "0x1e",
        "poll_interval_seconds": 0.1,
        "magnetic_field_range_gauss": 4,
        "output_data_rate_hz": 10,
        "performance_mode": "ultra_high"
      }
    ]
  }
}
```

Set the IMU's measured mounting transform before using its observations for
localization, then save to apply it.
See the [MiniIMU-9 v5 library guide](https://github.com/KarimAziev/robot-hat/blob/main/docs/pololu_miniimu9_v5.md)
for wiring and calibration details. This integration uses `robot-hat>=3.3.1`.

Optional steering feedback can use an AS5048A, AS5600L, or mock absolute-position
sensor mounted after the servo gear train. Center offset, direction, mechanical
ratio, and optional piecewise linkage calibration convert its absolute bearing
to physical road-wheel radians. The motion loop never waits for sensor I/O: it
embeds only a fresh cached measurement in `/steering/state`, and odometry falls
back to the commanded angle when feedback is disabled or stale.

Steering acquisition publishes `/steering/position` independently of motion
control. The `steering` telemetry channel includes the absolute sensor bearing
in degrees and the calibrated wheel angle in radians. Robot settings diagnostics
show the steering sensor's publication count, running state, errors, and both
angles. Set the sensor center angle with the wheels straight before interpreting
the calibrated wheel angle. Restart the backend after enabling steering feedback.

### General

![Settings](./demo/general-settings.gif)

- Toggle visibility of interface components: gauges, speedometer, 3D car view, object detection panel, etc.
- Configure camera parameters: distance measure delay, video quality, and more.
- Enable or disable advanced features, such as automatic photo downloading and distance measurement.

### Models

![Models settings](./demo/models-settings.gif)

You can dynamically manage models either from the settings menu or from the quick panel:

- Load new models on the fly.
- Export models using `export_model.py` and specify the required parameters (e.g., resolution).
- Switch between YOLO models (e.g., `YOLOv8`, `.pt`) or Google Coral `.tflite` models without restarting the server.

### Keybindings

Every function of the car and interface can be mapped to specific keys.

- Default values are provided, but you can edit any setting directly from this tab.
- Alternatively, use the "Shortcuts Settings Menu" on screen (`?`).

### Text-to-Speech (TTS)

![TTS](./demo/demo-tts.gif)

Set up predefined language packs and save custom lines of text for real-time conversion to speech.

### Music

- Upload background tracks or sound effects.
- Manage existing multimedia files via the interface.
- Choose default background music to be played while operating the car.

### Photos

Manage and download photos taken with the Picar-X into your local environment.

In **Settings → General → Camera → Photos**, choose **Current stream snapshot**
to save the current preview, or create a photo preset for a specific camera.
Presets store capture dimensions, frame rate, pixel format, JPEG or PNG output,
JPEG quality, rotation, image effect, and an exposure/focus settling interval.
Selecting an available camera mode fills in its capture settings. Saving a preset
selects it for the photo button and the photo keyboard shortcut.

Preset capture pauses the preview, opens the selected camera in the photo mode,
captures a fresh image, and restores the streaming camera before encoding the
file. Picamera2 uses its native still-image configuration. The preview remains
connected during the pause; switching time depends on the camera and driver.
Temporary capture settings do not overwrite the saved streaming settings.
Unavailable modes and unexpected image dimensions produce an error.

Stop video recording before using a photo preset. Current stream snapshots are
available during recording and respect the media detection-overlay setting.
When detection and media overlays are enabled, preset photos run inference on
the captured image using the loaded model and current detection settings. Boxes,
keypoints, segmentation masks, and depth overlays are mapped to the photo
resolution and applied before rotation. Photo results are kept separate from live
detections. The stream resumes before photo inference and encoding; an inference
failure or timeout reports an error instead of saving a photo without its overlay.

API clients can send `{"preset_id": "<saved-preset-id>"}` to
`POST /api/camera/capture-photo`. A request without a preset captures the current
stream image. Presets and the UI selection are stored in the `photo` section of
`/api/settings`.

### Exposure and focus

**Settings → General → Camera → Exposure and focus** configures the streaming
camera. Photo presets have independent controls in their editor. Choose **Camera
default** to leave a control untouched, **Automatic** for continuous adjustment,
or **Manual** to supply a value. Only modes reported by the selected camera are
offered. Applying streaming controls restarts the camera and saves the settings;
photo capture restores the stream's settings before returning.

Exposure is entered in microseconds (1,000 µs = 1 ms), up to one second, and must
fit the selected frame interval. Lower the capture FPS for longer exposures.
Manual focus uses the camera's native scale: Picamera2 uses dioptres (0 for
infinity, 1 for approximately 1 metre), AVFoundation uses a lens position from
0 to 1, and V4L2 uses device-specific integer positions. The form displays the
reported limits and increments. Allow settling time for automatic adjustment
and lens movement before a photo.

Picamera2, native V4L2, V4L2 through GStreamer, and OpenCV AVFoundation capture
support these controls when the device exposes them. Fixed-focus cameras and
some Mac cameras expose no adjustable controls. Libcamera through GStreamer
requires selecting the Picamera2 backend for exposure/focus control; the macOS
FFmpeg fallback does not support overrides. Unsupported modes and invalid values
report errors rather than silently ignoring a preset.

`GET /api/camera/controls?device=<device>` reports available modes, units, and
ranges. Camera settings and `photo.presets[].camera` accept a `controls` object:

```json
{
  "exposure_mode": "manual",
  "exposure_time_us": 10000,
  "focus_mode": "manual",
  "focus_position": 2.0
}
```

This example uses a Picamera2 focus scale. A manual mode requires its value;
automatic and default modes require that value to be omitted or `null`.

## Object Detection

![Object detection](./demo/demo-vision-custom.gif)

The application integrates object detection capabilities using custom and pretrained machine learning models, allowing to identify and track specific objects in real time.

- **Dynamically load and select YOLO-based models** directly through the interface. Models can be added and configured via the "Available Models" panel.
- Set **confidence thresholds**, **detection styles**, and **labels** flexibly using the detection panel's UI settings.
- Use **Google Coral Accelerator** for better performance on edge devices.
- Export models with different image sizes and specify these sizes in the interface, removing the limitation on model export resolutions.

### How to Use

Follow these steps to enable real-time object detection:

1. Access the **Detection Panel** from the left side of your interface.
2. Use the **"Available Models"** dropdown to select or load your YOLO model.
3. Configure the detection panel with appropriate parameters:
   - **Image size**: Match the size your model expects (e.g., `320`, `640`).
   - **Threshold**: Control overlay synchronization (e.g., `1.2` seconds).
   - **Detail**: Control segmentation overlay detail. `Fast` sends smaller masks/polygons, `Balanced` is the default, and `Detailed` preserves more segmentation detail at a higher rendering cost.
4. Select the **Style** you want for detection overlays and start detection.
   - **Box**: Bounding boxes with class labels and confidence.
   - **Aim**: A minimalistic crosshair over detected objects.
   - **Mixed**: A combination of box annotations and aim visuals.
   - **Pose**: Draws keypoints representing specific body joints without boxes. Requires pose estimation model, i.e. yolo11n-pose.pt.
   - **Bbox Segment**: Draws segmentation masks with bounding boxes, class labels, and confidence. Requires segmentation model, i.e. yolo11n-seg.pt.
   - **No Bbox Segment**: Draws only segmentation masks without bounding boxes or labels. Requires segmentation model, i.e. yolo11n-seg.pt.
   - **Semantic**: Draws a dense semantic segmentation class map. Requires semantic segmentation model, i.e. yolo26n-sem.pt.
5. Toggle switch to activate detection.

Output results, such as bounding boxes and labels, will immediately appear on the live camera feed.

### Using Custom Models

You can upload pre-trained YOLO (.pt), Hailo (.hef), or TFLite models for Edge TPU via the UI. Simply click **Add Model**, browse for your file, and verify that the settings correspond to your model's requirements.

> [!NOTE]
> Ensure that the configuration (for example, the image size) matches your model during export or detection, unless you are using a Hailo model (its input shape is extracted automatically).

### Using Hailo Accelerator

If you want to harness the Hailo Accelerator for real-time object detection, you can load your Hailo model (in the `.hef` format) via the UI - just as you would with any custom model.

To use it, simply upload your Hailo model via the **Add Model** button in the UI. Alternatively, you can manually place your model file (ensuring it has a `.hef` extension) into the project's data directory.

#### Hardware and Runtime Compatibility

The app uses Picamera2's Hailo inference wrapper with the matching HailoRT runtime and Python bindings. Hailo-8/8L and Hailo-10H require HEFs compiled for their respective architectures. Keep models in architecture-specific directories, such as `data/hailo8l/` and `data/hailo10h/`, and select the model for the connected device.

For Raspberry Pi OS Trixie, follow the [Raspberry Pi AI setup guide](https://www.raspberrypi.com/documentation/computers/ai.html): AI HAT+ uses `hailo-all`; AI HAT+ 2 uses `hailo-h10-all`. These software stacks cannot coexist. The driver, runtime, Python bindings, and model compilation version must be compatible. Verify the installed hardware with `hailortcli fw-control identify` before loading a model in the app.

Supported Hailo-10H vision models include these [Hailo Model Zoo](https://github.com/hailo-ai/hailo_model_zoo) v5.3.0 HEFs:

| Model | Task | Overlay | Native input |
| --- | --- | --- | --- |
| `yolov8n.hef`, `yolov11s.hef` | COCO object detection | Box | 640 × 640 |
| `yolov8s_pose.hef` | 17 human keypoints | Pose | 640 × 640 |
| `yolov8n_seg.hef` | COCO instance segmentation | Bbox Segment / No Bbox Segment | 640 × 640 |
| `scdepthv3.hef` | Relative monocular depth | Depth | 320 × 256 |

Download HEFs compiled for the connected architecture and compatible runtime;
matching filenames alone do not establish compatibility. For example, the v5.3.0
Hailo-10H files are available under
`https://hailo-model-zoo.s3.eu-west-2.amazonaws.com/ModelZoo/Compiled/v5.3.0/hailo10h/`.
Place them in `data/hailo10h/` to select them in the app. Preserve the task suffixes
in filenames so new profiles receive the appropriate overlay defaults.

Object detection HEFs must provide decoded, per-class NMS output. YOLOv8 pose
and instance segmentation use host decoding and NMS, with the selected confidence,
IoU, and maximum-detection settings. Pose keypoint confidence controls joint
visibility. Instance masks are rendered as polygons. Depth is sent as a separate
compact map and rendered in live video, photos, and recordings: red is nearer,
blue is farther, normalized independently for each frame. It is **relative depth,
not a calibrated distance measurement**.

Keep LLM and VLM models outside the app's detection model directory and run them
through HailoRT's GenAI API or [Hailo Apps](https://github.com/hailo-ai/hailo-apps).
Other HEF output formats require a matching decoder.

The app applies the selected confidence threshold to decoded object detections. The HEF's compiled NMS score floor and IoU settings still constrain the available results.

#### Configuring Labels

Unlike other models, the Hailo Accelerator requires you to explicitly specify detection labels. By default, the system uses the standard [coco2017](./coco2017.txt) labels. To customize these labels, set the `HAILO_LABELS` environment variable (or configure it in the `.env` file) to point to your custom labels file. If your labels file resides in the project's data directory, you can specify a relative path; otherwise, provide an absolute path.

#### Image Size Configuration

The Hailo adapter reads the HEF's native input shape and resizes frames to fit it. Set the UI image size to the model's input resolution (640 for the YOLOv8n and YOLO11s models above) to preserve detail through the camera preprocessing stage. Object detection boxes are mapped back through letterbox padding into the source frame.

Once loaded, your Hailo-based model will deliver fast and efficient object detection on your Raspberry Pi or other supported platforms.

### Using Google Coral Accelerator

Inference performance directly on the Raspberry Pi can be suboptimal due to limited processing power. A great way to enhance this is by using the **Google Coral Edge TPU** in combination with the Raspberry Pi, which significantly boosts inference speed.

To set up your model with Coral Edge TPU, make sure to follow the [Ultralytics guide](https://docs.ultralytics.com/guides/coral-edge-tpu-on-raspberry-pi/), but take note of specific steps required for exporting your model as a Coral-compatible `.tflite` file.

The image size for the model should be set to `320x320` before exporting to ensure optimal performance on the Coral TPU. You can use our provided `export_model.py` script to assist with exporting your YOLO model for Coral TPU use.

Run the export script as follows:

```sh
cd /path/to/picar-x-racer/backend/
source .venv/bin/activate
pip install tensorflow
python export_model.py
```

For more options, run the script with the help argument:

```bash
python export_model.py --help
```

By default, the script will read from `data/yolov8n.pt` and export the model to `data/yolov8n_full_integer_quant_edgetpu.tflite`. If you're using relative paths for input or output, they will be resolved into the `data/` directory automatically.

For instance:

- Input: `my_model.pt` becomes `/path-to-repo/data/my_model.pt`
- Output: The model will be saved as `/path-to-repo/data/yolov8n_full_integer_quant_edgetpu.tflite`.

You can then copy the exported `.tflite` model to your Picar-X Racer using the following command:

```bash
scp /path/to/picar-x-racer/data/yolov8n_full_integer_quant_edgetpu.tflite pi@raspberrypi.local:/home/pi/picar-x-racer/data/
```

Ensure that `/path/to/picar-x-racer/` is your local project path and `raspberrypi.local` is replaced with your Raspberry Pi's actual hostname or IP address. This loads the Coral Edge TPU-optimized model directly onto the Pi's file system, ready for use.

On the Raspberry Pi, follow these steps to install `tflite-runtime`:

```sh
cd picar-x-racer/backend/
source .venv/bin/activate
pip uninstall tensorflow tensorflow-aarch64
pip install tflite-runtime
```

Then you can run the application. If you encounter errors, such as `Failed to load delegate from libedgetpu.so.1.0 with tflite_runtime`, you may need to download a pre-built wheel that matches your `libedgetpu` version and Python version.

**Steps:**

1. **Identify Python Version:**

   ```bash
   python --version
   ```

   Assume Python 3.10 (`Python 3.10.x`).

2. **Download the Matching tflite-runtime Wheel:**

   From [feranick/TFlite-builds](https://github.com/feranick/TFlite-builds/releases), download the wheel for **TensorFlow Lite Runtime 2.17.0**.

   For Python 3.10 on aarch64:

   ```bash
   wget https://github.com/feranick/TFlite-builds/releases/download/v2.17.0/tflite_runtime-2.17.0-cp310-cp310-linux_aarch64.whl
   ```

3. **Install the Wheel:**

   ```bash
   pip install tflite_runtime-2.17.0-cp310-cp310-linux_aarch64.whl
   ```

> [!IMPORTANT]
> If your Python version or architecture is different, download the appropriate wheel.

#### Google Coral Troubleshooting

If you face issues with recognizing the device, you can try adding the following udev rules and configurations:

**Edit udev rules:**

```sh
sudo nano /etc/udev/rules.d/65-edgetpu.rules
```

**Add:**

```udev
SUBSYSTEM=="apex", GROUP="users", MODE="0660"

# Edge TPU in application mode
SUBSYSTEM=="usb", ATTRS{idVendor}=="1a6e", ATTRS{idProduct}=="089a", \
    ACTION=="bind", RUN+="/sbin/modprobe gasket", RUN+="/sbin/modprobe apex"

# Edge TPU in bootloader mode
SUBSYSTEM=="usb", ATTRS{idVendor}=="18d1", ATTRS{idProduct}=="9302", \
    ACTION=="bind", RUN+="/sbin/modprobe gasket", RUN+="/sbin/modprobe apex"
```

**Reload udev rules:**

```sh
sudo udevadm control --reload-rules
sudo udevadm trigger
sudo usermod -aG plugdev $USER
```

Then reboot.

## Video Enhancers

Enhance your video streaming experience with real-time video effects modes.

### Available Enhancement Modes

- **None**: No enhancement is applied. The standard video feed is displayed.
- **RoboCop Vision**: Simulates the visual effects seen in the RoboCop movies, including grayscale conversion, edge detection, scan lines, targeting reticles, and a heads-up display (HUD) overlay.
- **Predator Vision**: Simulates the thermal vision effect from the Predator movies, applying a thermal color map to highlight heat signatures.
- **Infrared Vision**: Highlights warmer areas in the image to simulate infrared imaging, useful for detecting heat sources.
- **Ultrasonic Vision**: Creates a monochromatic sonar effect by applying edge detection and a bone color map, simulating ultrasonic imaging.

### How to Use

- **Switch Enhancement Modes**: Use the keybindings `e` (Next Enhance Mode) and `E` (Previous Enhance Mode) to cycle through the available video enhancer modes.
- **Real-time Application**: Enhancements are applied in real-time to the live video feed, providing immediate visual feedback.

### Applications

- **Improved Visibility**: Enhance video feed visibility in low-light conditions or high-contrast environments.
- **Edge Detection for Navigation**: Use edge detection modes to assist with navigation and obstacle avoidance.
- **Educational and Research**: Experiment with different image processing techniques for educational purposes or computer vision research.

## Avoid Obstacles Mode

Activates a mode where the car automatically adjusts its movements to avoid obstacles based on distance measurements from a sensor.

## Calibration Mode

![Calibration](./demo/calibration.gif)

While you can calibrate directly in the settings popup, doing so is not very convenient. You can start the calibration either from the settings menu by clicking the "Start calibration" button or by using the keybinding (default is "C").

In this mode, you can adjust the angle for servo direction, camera pan, and camera tilt. Some commands are remapped:

| Original Command Label   | Original Key | New Command Label         | New Command Description                                  |
| ------------------------ | ------------ | ------------------------- | -------------------------------------------------------- |
| Move Left                | `a`          | Decrease Servo Direction  | Decreases the calibration angle for the servo direction. |
| Move Right               | `d`          | Increase Servo Direction  | Increases the calibration angle for the servo direction. |
| Camera Down              | `ArrowDown`  | Decrease Camera Tilt Cali | Decreases the calibration angle for the camera's tilt.   |
| Camera Up                | `ArrowUp`    | Increase Camera Tilt Cali | Increases the calibration angle for the camera's tilt.   |
| Camera Left              | `ArrowLeft`  | Decrease Camera Pan Cali  | Decreases the calibration angle for the camera's pan.    |
| Camera Right             | `ArrowRight` | Increase Camera Pan Cali  | Increases the calibration angle for the camera's pan.    |
| Reset Camera Orientation | `0`          | Reset Calibration         | Resets all calibration settings.                         |

### 3D Virtual Mode

![Virtual mode](./demo/3D-mode-demo.png)

Hides a video stream view and focuses on controlling the car using just a 3D model visualization.
The mode is supposed to be used with active Auto Measure Distance Mode, which activates the ultrasonic measurement, and the 3D visualization will visualize the ultrasonic distance.

## Development

### Development Environment Setup

To install dependencies, run:

```bash
make frontend-install backend-venv-install
```

To start both the backend and frontend servers in watch mode (automatically reloading on file save), run:

```bash
make dev
```

On macOS and other non-Raspberry-Pi hosts, the startup path automatically uses
GPIO, SMBus, and AS5048A SPI protocol mocks. The Linux-only `spidev` dependency
is not installed on macOS and is not imported during normal mocked startup.
Localization sensors additionally have explicit persisted mock drivers, which
are preferable when a repeatable scenario must not depend on host detection.
Mocked motor and sensor values are simulations rather than hardware validation.

### Running Tests

Run the following command to execute the tests:

```bash
make test
```

To run the complete local CI check suite—including Pyright, Black, backend and
frontend tests, Vue type checking, and the production frontend build—run:

```bash
make check
```

The check target expects the backend and frontend development dependencies to
already be installed and `pyright` to be available on `PATH`, as it is in CI.

To format the backend Python code with Black, run:

```bash
make format-backend
```

Use `make format-check-backend` to verify formatting without changing files.

### API Documentation

You can access the API documentation at:

- `http://<your-raspberry-pi-ip>:8000/docs` or `http://<your-raspberry-pi-ip>:8000/redoc`
- `http://<your-raspberry-pi-ip>:8001/docs` or `http://<your-raspberry-pi-ip>:8001/redoc` (for the car control server)

Two servers are used, with the car control server running in a separate process from the main server to ensure that control operations are never blocked.

## Print your own robot

If you want to print a ready-to-use model, you may want to look at the [picar-cad](https://github.com/KarimAziev/picar-cad/tree/main) project.

## Project Status

This project is a work in progress. New features and improvements are being continuously added.
