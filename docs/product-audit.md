# Product audit coverage

Review each user task from a stated starting condition through its observable
result. Status refers to inspected evidence, not the existence of implementation
or tests. Keep outstanding findings attached to the affected task.

| User task                                   | Variants and recovery to inspect                                                                                                             | Status                                                                   |
| ------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------ |
| Configure and capture a photo preset        | Ranged Pi camera; discrete USB modes; automatic FPS; invalid saved FPS; camera disconnected; refresh; save rejected; capture restores stream | Source, API, and browser-fixture checks passed; physical capture pending |
| Select a live camera and stream mode        | Backend and device switch; discrete/ranged capabilities; unavailable format; recording conflict                                              | Pending                                                                  |
| Change exposure and focus                   | Automatic/manual/default; unavailable controls; device switch; capture versus stream settings                                                | Pending                                                                  |
| Enable position estimation and mapping      | Missing measurements and disabled dependencies; direct links; apply together; preserve unsaved edits                                         | Pending                                                                  |
| Calibrate steering, speed, and geometry     | Initial setup; progress; repeat measurements; rejected trial; connection loss; apply result                                                  | Pending                                                                  |
| Drive and stop the robot                    | Keyboard/touch; limits; authoritative actuator state; emergency/watchdog stop; reconnect                                                     | Pending                                                                  |
| Change robot settings during operation      | Persist/apply; failure rollback; retained maps and trials; service replacement; all clients                                                  | Pending                                                                  |
| Map, save, restore, and navigate            | Empty/active/saved map; obstacles; cancellation; recovery; simulation versus physical state                                                  | Pending                                                                  |
| Select detection models and overlays        | Local/loadable models; capability-specific output; settings; live/photo/video consistency                                                    | Pending                                                                  |
| Record and play media                       | Start/stop/failure; download; file identity; audio; camera lifetime                                                                          | Pending                                                                  |
| Manage files and models                     | Search/filter/group/order; empty results; uploads; errors; retained selection                                                                | Pending                                                                  |
| Configure general settings and shortcuts    | Applied behavior; persistence; conflicting keys; keyboard access; compact layout                                                             | Pending                                                                  |
| Use music and text to speech                | Select/play/stop; unavailable backend; error recovery; reconnect                                                                             | Pending                                                                  |
| Start, disconnect, reconnect, and shut down | State snapshots; pending requests; stale displays; cleanup; disabled hardware                                                                | Pending                                                                  |

## Photo preset acceptance evidence

- `frontend/src/features/settings/photo.test.ts`: device mode validation including bounds, steps, format, and automatic FPS.
- `frontend/src/features/settings/components/camera/PhotoPresets.test.ts`: real PrimeVue input and slider behavior, discrete modes, and unavailable cameras.
- `backend/tests/api/test_photo_settings.py`: real settings endpoint and persistence with enumerated camera fixtures; invalid modes rejected before writes or broadcasts.
- `backend/tests/services/test_photo_capture.py`: isolated capture lifecycle and stream restoration.
- `frontend/review/photo-presets.html`: browser fixture surface using production components; it does not operate hardware.

Physical capture on Pi and USB cameras requires a connected test device. Keep
that result separate from fixture and unit-test results.

## Review automation acceptance

The local command adapter is exercised from a repository subdirectory with real
SessionStart and Stop JSON input. Tests cover unchanged sessions, staged and
unstaged divergence, untracked files, task commits, deletions, stale reports,
missing session scope, and bounded continuation. Independent source review
checks the index as well as the working tree.

Host hook loading, trust, and delivery require a disposable session in the target
client. Their status is unverified. The tooling does not claim automatic host
enforcement from command-protocol tests alone.

## Reviewer evaluation evidence

A fresh reviewer examined the historical mapping setup changes through
`6b8ce657`, using the original feature request and source without expected
findings. It reproduced omitted configuration sections serialized as null,
identified incomplete runtime transitions, and demonstrated a magnetic-encoder
prerequisite mismatch. This establishes detection of those cases, not general
reviewer accuracy. Corrected photo code was separately reviewed; inactive-preset
recovery, same-camera editor reset, and stale-capability refresh were exercised
with regression coverage.

## Open findings

- Mapping prerequisite checks need review against the full hardware validator,
  including native magnetic-encoder resolution. This was demonstrated in the
  historical snapshot; verify current behavior before changing it.
- Position-estimate setup needs a complete visible dependency path, rather than
  discovering missing dependencies through failed saves.
- Physical Pi/USB capture and actual target-client hook delivery remain outside
  the completed fixture checks.
