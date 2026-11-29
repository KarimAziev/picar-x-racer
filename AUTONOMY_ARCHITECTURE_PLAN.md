# Autonomy Architecture Implementation Plan

This document describes a practical path for evolving the current PiCar-X Racer
application into an autonomous robot system with ROS-like concepts, while keeping
the existing web app as the operator interface and control plane.

The planned hardware baseline is:

- Existing RGB camera system.
- IMU.
- 2D LiDAR.
- Drive encoder.
- Ackermann steering with calibrated steering angle, preferably with feedback.

The core goal is not to clone ROS 2 inside the app. The goal is to define clean
robotics boundaries now, so the system can either stay native or bridge to ROS 2
later without a major rewrite.

## Strategic Direction

The existing app should remain the product layer:

- browser UI;
- camera and detection views;
- settings;
- model selection;
- manual control;
- telemetry visualization;
- map visualization;
- start/stop autonomy modes;
- user-friendly packaging.

The autonomy system should become a modular backend:

- sensor drivers;
- state estimation;
- mapping;
- localization;
- planning;
- command arbitration;
- safety enforcement;
- hardware control.

The safest long-term architecture is a hybrid-friendly design:

```text
Vue UI
  |
FastAPI backend
  |
Autonomy services and typed internal messages
  |
Hardware controller / optional ROS 2 bridge
```

If ROS 2 is adopted later, the app should not disappear. It should become the
clean UI and orchestration layer around a ROS-backed autonomy engine.

## Non-Goals

Do not begin with full autonomous navigation.

Do not make YOLO or semantic segmentation the main SLAM input.

Do not let several services write directly to motors.

Do not make the web request/response path responsible for time-sensitive motor
control.

Do not require ROS 2 for basic use of the app.

## Core Architectural Rule

Only one subsystem may physically command the robot hardware.

Everything else submits intent, requests, goals, constraints, or candidate
motion commands.

Bad:

```text
Manual control -> motors
Obstacle avoidance -> motors
Navigation -> motors
YOLO follow mode -> motors
Safety stop -> motors
```

Good:

```text
Manual control -> MotionCommand(source="manual")
Navigation -> MotionCommand(source="autonomy")
Safety -> SafetyConstraint / stop request
MotionArbiter -> final allowed command
HardwareController -> motors
```

This is the difference between a debuggable robot and a robot whose subsystems
fight each other.

## High-Level System

```text
                                Browser UI
          manual control, map, camera, telemetry, goals, settings
                                    |
                                    v
                              FastAPI App
             API, websockets, persistence, model/camera management
                                    |
                                    v
                         Autonomy Supervisor
         mode selection, mission state, recovery, user-intent handling
                                    |
      +-----------------------------+-----------------------------+
      |                             |                             |
      v                             v                             v
 Geometry Sensors              Perception                    Navigation
 LiDAR, IMU, encoder           camera, YOLO, semantic         planner, controller
 odometry                      segmentation                   local avoidance
      |                             |                             |
      +-----------------------------+-----------------------------+
                                    |
                                    v
                              Robot State
                 pose, odom, scan, map, detections, safety
                                    |
                                    v
                             Motion Arbiter
              command priority, timeout, limits, safety override
                                    |
                                    v
                         Low-Level Hardware Control
                  robot-hat, steering, throttle, motor drivers
```

## Recommended Process Boundaries

The app can keep its existing split between the main process and the robot
control process. Autonomy should not be a single monolithic loop inside a route
handler.

Recommended process/task layout:

```text
Main API process
  - FastAPI routes
  - settings
  - websockets
  - file/model management
  - camera stream orchestration
  - detection orchestration
  - autonomy service lifecycle
  - telemetry aggregation

Robot control process
  - motor commands
  - steering commands
  - encoder reads
  - IMU reads if timing-sensitive
  - hardware watchdog
  - emergency stop enforcement

Autonomy process or background task group
  - LiDAR reads if not handled by robot process
  - odometry integration
  - mapping
  - localization
  - planning
  - local avoidance
  - candidate motion commands

Detection process
  - existing YOLO inference
  - object, pose, instance segmentation, semantic segmentation
```

The exact process split can change, but the contracts should stay stable.

## ROS-Like Concepts To Adopt

Use ROS concepts as internal architecture even if ROS is not initially used.

### Frames

Adopt standard frame names:

```text
map
odom
base_link
laser
camera
imu
```

Frame meaning:

- `base_link`: robot body frame.
- `odom`: locally smooth odometry frame; drifts over time.
- `map`: globally corrected frame; can jump when localization corrects drift.
- `laser`: LiDAR sensor frame.
- `camera`: camera optical or camera mount frame.
- `imu`: IMU frame.

Initial native implementation can store static transforms in configuration.
Future ROS 2 bridge can translate these directly into TF transforms.

### Topics

Use topic-like streams for continuous state:

```text
/camera/frame
/detection/result
/detection/semantic_mask
/lidar/scan
/imu/data
/encoder/state
/odom
/pose
/map
/navigation/state
/navigation/path
/safety/state
/motion/candidate
/motion/commanded
/autonomy/state
```

In the native app these can be implemented using multiprocessing queues,
asyncio queues, service state, and websocket broadcast. The important part is
that the data model is topic-like: producers publish; consumers subscribe.

### Services

Use service-like request/response APIs for short operations:

```text
start_mapping()
stop_mapping()
save_map(name)
load_map(name)
set_autonomy_mode(mode)
set_navigation_goal(goal)
cancel_navigation()
reset_odometry()
calibrate_steering()
calibrate_encoder()
emergency_stop()
clear_emergency_stop()
```

### Actions

Use action-like APIs for long-running behaviors:

```text
navigate_to_pose(goal)
follow_object(label)
map_area()
return_home()
```

Actions should expose:

- current state;
- feedback;
- cancellation;
- final result;
- error reason.

## Proposed Backend Modules

Add new services incrementally.

```text
backend/app/services/autonomy/
  __init__.py
  messages.py
  autonomy_service.py
  autonomy_supervisor.py
  motion_arbiter.py
  safety_service.py
  navigation_service.py
  mapping_service.py
  localization_service.py

backend/app/services/lidar/
  __init__.py
  lidar_service.py
  adapters/
    __init__.py
    fake_lidar_adapter.py
    robot_hat_lidar_adapter.py

backend/app/services/odometry/
  __init__.py
  ackermann_odometry.py
  encoder_service.py
  imu_service.py

backend/app/api/endpoints/autonomy.py
backend/app/api/endpoints/lidar.py
backend/app/api/endpoints/map.py
```

Keep hardware-specific code behind adapters. The autonomy layer should not
directly import vendor-specific LiDAR, IMU, or motor APIs.

## Core Message Types

Create typed internal messages. These can start as Pydantic models or typed
dataclasses. If they cross process boundaries, ensure they are serializable.

### Time And Frame Metadata

```python
class Header:
    timestamp: float
    frame_id: str
```

### Pose

```python
class Pose2D:
    x: float
    y: float
    theta: float
    frame_id: str
    timestamp: float
```

### Velocity

```python
class Velocity2D:
    linear: float
    angular: float
    timestamp: float
```

### Ackermann Command

```python
class AckermannCommand:
    speed: float
    steering_angle: float
    timestamp: float
    source: str
    ttl: float
```

### Motion Command

```python
class MotionCommand:
    source: Literal["manual", "autonomy", "safety", "idle"]
    priority: int
    speed: float
    steering_angle: float
    created_at: float
    expires_at: float
    reason: Optional[str]
```

### Encoder State

```python
class EncoderState:
    ticks: int
    ticks_per_revolution: int
    wheel_radius: float
    gear_ratio: float
    timestamp: float
```

### Steering State

```python
class SteeringState:
    command_angle: float
    measured_angle: Optional[float]
    timestamp: float
```

### IMU

```python
class ImuData:
    angular_velocity_z: float
    acceleration_x: float
    acceleration_y: float
    acceleration_z: float
    yaw: Optional[float]
    timestamp: float
    frame_id: str
```

### LiDAR Scan

```python
class LaserScan:
    angle_min: float
    angle_max: float
    angle_increment: float
    range_min: float
    range_max: float
    ranges: list[float]
    timestamp: float
    frame_id: str
```

### Occupancy Grid

```python
class OccupancyGrid:
    width: int
    height: int
    resolution: float
    origin_x: float
    origin_y: float
    origin_theta: float
    data: list[int]
    timestamp: float
    frame_id: str
```

Occupancy values should follow a ROS-compatible convention if possible:

- `-1`: unknown;
- `0`: free;
- `100`: occupied.

### Navigation Goal

```python
class NavigationGoal:
    x: float
    y: float
    theta: Optional[float]
    frame_id: Literal["map", "odom"]
    timestamp: float
```

### Safety State

```python
class SafetyState:
    emergency_stop: bool
    forward_blocked: bool
    reverse_blocked: bool
    max_allowed_speed: float
    reason: Optional[str]
    timestamp: float
```

## Motion Arbiter

The motion arbiter is the first autonomy component to implement.

Responsibilities:

- accept candidate commands from manual control, autonomy, safety, and idle;
- reject stale commands;
- enforce speed and steering limits;
- apply safety constraints;
- choose the highest-priority allowed command;
- emit exactly one final command to the hardware controller;
- publish the final commanded state for the UI.

Priority model:

```text
emergency stop       highest
safety stop
manual command
autonomy command
idle stop            lowest
```

Timeout behavior:

- every command must have a TTL;
- stale manual/autonomy commands become stop;
- hardware controller should also have its own watchdog.

The arbiter should be testable without hardware.

## Ackermann Odometry

For the planned RC-style Ackermann platform, do not use differential-drive
odometry.

Minimum useful odometry inputs:

- drive encoder speed or distance;
- steering angle estimate;
- wheelbase;
- optional IMU yaw rate.

Basic bicycle model:

```text
x_dot = v * cos(theta)
y_dot = v * sin(theta)
theta_dot = v / wheelbase * tan(steering_angle)
```

Implementation notes:

- Encoder on motor shaft is acceptable if gear ratio is known.
- Encoder on rear axle or driveshaft is often better for a single-motor RC car.
- Wheel-mounted encoders are possible but mechanically harder with suspension.
- Steering servo command is not the same as measured steering angle.
- Add steering angle feedback if possible, or maintain a calibration curve.
- IMU yaw rate can improve short-term heading estimates.
- Wheel slip must be expected; LiDAR SLAM/localization should correct drift.

## LiDAR Integration

Start with one 360-degree 2D LiDAR.

Mounting guidance:

- rigidly attach to chassis, not to a pan/tilt camera head;
- place near the vehicle centerline;
- place high enough to avoid chassis blockage;
- keep it level with the ground plane;
- measure the transform from `base_link` to `laser`.

Initial service behavior:

- connect to LiDAR;
- publish latest `LaserScan`;
- expose scan diagnostics;
- expose a fake/simulated adapter for tests and UI development;
- broadcast scan preview to UI.

Do not start with multiple LiDARs. Add another only if one sensor leaves
unacceptable blind spots.

## IMU Integration

The IMU should initially be used for:

- yaw-rate smoothing;
- detecting abnormal motion;
- improving odometry during turns;
- detecting bumps or collisions if useful.

Do not rely on low-cost IMU yaw as a global heading source unless it is known to
be stable. Expect drift. Fuse IMU with encoder and LiDAR localization rather
than trusting it alone.

## Camera, YOLO, And Semantic Segmentation

The camera stack is already valuable and should stay.

Use camera perception for semantic understanding:

- object labels;
- person/car/chair detection;
- semantic floor/wall/object labels;
- target following;
- map annotations;
- behavior decisions.

Do not use YOLO as the primary metric mapping sensor.

Recommended role:

```text
LiDAR + odometry = geometry and navigation backbone
YOLO/semantic = scene understanding and behavior context
ultrasonic = fallback safety only
```

Examples:

```text
LiDAR sees obstacle at 1.2m.
YOLO says it is a person.
Behavior: slow down, keep distance, do not push through.
```

```text
Semantic segmentation says floor ahead.
LiDAR says area is open.
Behavior: path is likely drivable.
```

## Mapping And Localization

Start with a simple local occupancy grid before full SLAM.

Phase one:

- use LiDAR scans;
- use approximate odometry;
- draw local obstacles around the robot;
- visualize in UI.

Phase two:

- integrate scans over motion;
- maintain a rolling local map;
- validate frame transforms.

Phase three:

- add persistent map saving/loading;
- add scan matching;
- add loop-closure or bridge to ROS 2 SLAM.

The native data model should be compatible with ROS concepts so a future bridge
can translate:

```text
LaserScan -> sensor_msgs/LaserScan
Pose2D -> geometry_msgs/PoseStamped or nav_msgs/Odometry
OccupancyGrid -> nav_msgs/OccupancyGrid
MotionCommand -> geometry_msgs/Twist or ackermann_msgs/AckermannDrive
```

## Navigation

Do not start with global path planning.

Recommended progression:

1. Stop if obstacle is inside front safety zone.
2. Slow down when obstacle is near.
3. Drive simple relative commands:
   - forward distance;
   - reverse distance;
   - steering arc;
   - stop.
4. Follow a local waypoint in `odom`.
5. Follow a path of local waypoints.
6. Add a global map and global planner.
7. Add recovery behavior.
8. Add semantic behavior.

For Ackermann steering, path following must respect turning radius. Avoid
controllers that assume the robot can rotate in place.

## API And Websocket Surface

Add explicit endpoints instead of overloading existing camera or detection APIs.

Suggested endpoints:

```text
GET  /api/autonomy/state
POST /api/autonomy/mode
POST /api/autonomy/goal
POST /api/autonomy/cancel
POST /api/autonomy/emergency-stop
POST /api/autonomy/clear-emergency-stop

GET  /api/lidar/status
POST /api/lidar/start
POST /api/lidar/stop

GET  /api/map/current
POST /api/map/save
POST /api/map/load
POST /api/map/clear

WS   /api/ws/autonomy
WS   /api/ws/lidar-scan
WS   /api/ws/map
```

The UI should use websockets for continuous telemetry and normal HTTP for
commands.

## UI Plan

Add autonomy UI incrementally.

Initial panels:

- autonomy mode selector;
- emergency stop indicator/button;
- current command source;
- LiDAR status;
- encoder status;
- IMU status;
- simple scan visualization;
- safety zone visualization.

Later panels:

- map view;
- robot pose;
- goal picker;
- path visualization;
- navigation action feedback;
- map save/load;
- sensor calibration.

The UI should make autonomy understandable:

```text
Mode: NAVIGATING
Command source: autonomy
Safety: forward blocked
Reason: obstacle at 0.38m
Pose: x=1.24 y=0.52 theta=84deg
Goal: x=3.0 y=1.2
```

## Hardware Implementation Order

Recommended order:

1. Motion arbiter and command watchdog.
2. Drive encoder adapter.
3. Steering calibration and optional steering feedback.
4. Ackermann odometry.
5. IMU service.
6. LiDAR service.
7. LiDAR safety zone.
8. Scan visualization.
9. Local occupancy map.
10. Navigation goals.

This order gives useful safety and debugging value before full SLAM.

## Phase Plan

### Phase 0: Architecture Foundation

Deliverables:

- `autonomy/messages.py`;
- `MotionCommand`;
- `SafetyState`;
- `AutonomyState`;
- `MotionArbiter`;
- unit tests for command priority, timeout, and safety override.

Success criteria:

- manual control still works;
- stale commands stop the robot;
- emergency stop always wins;
- no subsystem writes directly to motors except hardware controller.

### Phase 1: Encoder And Ackermann Odometry

Deliverables:

- encoder adapter interface;
- fake encoder for tests;
- drive encoder reader;
- steering angle calibration model;
- Ackermann odometry integration;
- odometry websocket/debug endpoint.

Success criteria:

- robot reports approximate speed;
- robot reports approximate odom pose;
- turning direction and magnitude are plausible;
- odometry can be recorded and plotted.

### Phase 2: IMU Integration

Deliverables:

- IMU adapter interface;
- IMU data model;
- yaw-rate stream;
- basic odometry fusion hook;
- diagnostics.

Success criteria:

- IMU stream is stable;
- yaw-rate sign matches steering direction;
- odometry improves during turns or at least remains observable.

### Phase 3: LiDAR Integration

Deliverables:

- LiDAR adapter interface;
- fake LiDAR adapter;
- hardware LiDAR adapter;
- `LaserScan` stream;
- scan diagnostics;
- scan UI visualization.

Success criteria:

- scan updates continuously;
- angle/range values are correct;
- sensor frame transform is configured;
- UI displays obstacles in robot-relative coordinates.

### Phase 4: Safety Layer

Deliverables:

- configurable safety zones;
- front obstacle stop;
- speed limiting near obstacles;
- safety state websocket;
- tests for blocked/clear cases.

Success criteria:

- robot refuses forward motion into close obstacle;
- manual control cannot override emergency stop;
- safety status is visible in UI.

### Phase 5: Local Mapping

Deliverables:

- local occupancy grid;
- scan insertion;
- rolling map centered around robot or local odom frame;
- map websocket;
- map UI visualization.

Success criteria:

- obstacles appear in local map;
- map updates as robot moves;
- drift is visible and debuggable.

### Phase 6: Basic Navigation

Deliverables:

- local waypoint command;
- Ackermann-aware path follower;
- navigation state;
- cancelable navigation action;
- UI goal input.

Success criteria:

- robot can drive toward a simple local goal;
- robot stops when blocked;
- user can cancel navigation;
- manual override works.

### Phase 7: Persistent Mapping Or ROS 2 Bridge

Decision point.

Native path:

- implement persistent map;
- implement scan matching;
- implement localization against saved map;
- implement global planner.

ROS bridge path:

- create ROS bridge process;
- publish `LaserScan`;
- publish odometry;
- publish transforms;
- consume navigation goals;
- consume navigation feedback;
- display ROS map and pose in existing UI.

Success criteria:

- app can start/stop mapping;
- app can display map;
- app can send navigation goal;
- robot can localize and navigate in a saved map.

### Phase 8: Semantic Autonomy

Deliverables:

- combine detections/semantic masks with map/scan data;
- label map regions or obstacle clusters;
- object-following behavior;
- person-aware safety behavior;
- semantic goal selection.

Success criteria:

- robot can treat detected people differently from static obstacles;
- robot can follow or approach selected object classes;
- semantic layer enhances navigation without replacing geometry.

## ROS 2 Transition Strategy

Do not make ROS 2 mandatory for basic users.

Build a bridge when the native interfaces are stable:

```text
Native app message             ROS equivalent
---------------------------------------------------------
LaserScan                      sensor_msgs/LaserScan
Pose2D / odom                  nav_msgs/Odometry
OccupancyGrid                  nav_msgs/OccupancyGrid
MotionCommand                  geometry_msgs/Twist or AckermannDrive
NavigationGoal                 NavigateToPose action goal
AutonomyState                  action feedback / custom status
```

Bridge process responsibilities:

- translate native messages to ROS topics;
- translate ROS map/pose/path/status back to app messages;
- keep ROS launch/config complexity outside the normal user UI;
- allow advanced users to enable ROS-backed autonomy.

The UI should not expose raw ROS complexity unless an advanced/debug mode is
enabled.

## Logging And Replay

Add recording early.

Record:

- LiDAR scans;
- encoder states;
- IMU data;
- odometry;
- motion commands;
- safety states;
- detections;
- semantic masks if bandwidth allows;
- camera frame timestamps.

Replay is essential for autonomy development. A bug that only reproduces while
the robot is driving is expensive and unsafe.

Native replay format can be JSONL or SQLite at first. If ROS is adopted later,
ROS bags can become the advanced replay path.

## Configuration

Add explicit configuration for:

- wheel radius;
- wheelbase;
- gear ratio;
- encoder ticks per revolution;
- steering center;
- steering min/max;
- steering command-to-angle calibration;
- LiDAR frame transform;
- IMU frame transform;
- safety zone dimensions;
- max manual speed;
- max autonomous speed;
- command timeout;
- map resolution.

For hardware configuration changes that invalidate existing robot config, follow
the repository JSON schema migration rules in `AGENTS.md`.

## Safety Requirements

Minimum safety behavior:

- command timeout stops robot;
- emergency stop stops robot;
- sensor failure stops or degrades autonomy;
- autonomy cannot override manual emergency stop;
- forward safety zone blocks forward motion;
- low battery can block autonomous starts;
- hardware controller has its own watchdog.

Safety should not depend only on the browser remaining connected.

## Testing Strategy

Use focused backend tests for:

- arbiter priority;
- command timeout;
- safety override;
- Ackermann odometry math;
- encoder tick conversion;
- steering calibration;
- LiDAR scan validation;
- occupancy grid insertion;
- API state transitions.

Use fake adapters for:

- LiDAR;
- IMU;
- encoder;
- hardware controller.

Use frontend tests where practical for:

- autonomy store state;
- mode switching;
- map/scan rendering utilities;
- emergency stop UI behavior.

Validation commands:

```bash
cd backend && . .venv/bin/activate && pyright
cd backend && . .venv/bin/activate && black --check app tests
cd backend && . .venv/bin/activate && python -m unittest discover
cd frontend && npm run build
cd frontend && npm test
git diff --check
```

## First Concrete Pull Request

The first implementation PR should not include LiDAR or SLAM.

Scope:

- add autonomy message models;
- add `MotionArbiter`;
- route manual motor commands through the arbiter;
- add command timeout;
- add emergency stop state;
- add tests;
- expose current command source in the UI.

Reason:

Every later autonomy feature depends on safe command ownership. Build that
foundation before adding more sensors.

## Summary

The recommended direction is:

```text
Keep the app as the user-friendly robot product.
Add ROS-like internal architecture.
Use LiDAR + encoder + steering angle + IMU as the geometry backbone.
Use camera/YOLO/semantic segmentation as the semantic layer.
Add one motion arbiter as the only authority over motor commands.
Make ROS 2 an optional future backend, not an immediate rewrite.
```

This keeps the project approachable for users while moving it toward a serious
robotics architecture.
