# Adjustable Sofa

Independent Home Assistant integration for standard GS SF sofas. Uses HA Bluetooth
routing and existing ESPHome proxies.

Version 0.11.0 added separate per-seat opening and closing endpoint buffers.
Configure 0–10 extra seconds for each direction; both default to zero. Only
full 100%/0% runs add the configured buffer, including All seats. Saving extra
time preserves calibration and position and sends no sofa commands. Intermediate
positions, native taps/holds and guided calibration retain their existing timing.

## Install

<!-- ha-marketplace:exclude-start -->
### HACS (recommended)

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=vijayarajng&repository=Adjustable-Sofa&category=integration)

1. In HACS, open the top-right menu > **Custom repositories**, add
   `https://github.com/vijayarajng/Adjustable-Sofa` with type **Integration**
   (or use the button above).
2. Find **Adjustable Sofa** in HACS and select **Download**.
3. Restart HA and refresh the browser/app dashboard.

Updates appear in HACS like any other integration. After updating, restart HA and
refresh the browser/app dashboard. Existing entries, device/entity IDs and action
names are preserved; keep Reverse directions ON for your sofa.

### Manual (fallback)

Use this if you do not use HACS.

1. Download the Source code ZIP from the
   [latest release](https://github.com/vijayarajng/Adjustable-Sofa/releases/latest)
   and extract it.
2. Copy its `custom_components/adjustable_sofa` folder to
   `config/custom_components/adjustable_sofa`, replacing any existing copy.
3. Restart HA and refresh the browser/app dashboard.
4. When upgrading, keep the existing entry and Reverse directions ON for your
   sofa. Existing device/entity IDs and action names are preserved.

Do not install the same copy through both HACS and a manual copy.
<!-- ha-marketplace:exclude-end -->

### First setup

After installing, add Adjustable Sofa from discovery or its integration
picker. Manual address setup needs a visible connectable standard-GS advertisement.
Close the GS mini-app before connecting. Only one integration can hold the sofa's
Bluetooth connection at a time, so disable any other integration entry for this sofa.

Intended baseline: HA 2026.11+ / Python 3.14.2+. Tests run on HA 2026.12.0b2;
earlier versions have not been run.

## Add the dashboard card

After installing, restart HA and fully reload the dashboard/browser or reopen
the app. Edit dashboard > Add card > Adjustable Sofa, then choose your sofa.
The integration automatically registers a versioned JavaScript module resource
when resources are managed in the UI, and also provides HA's frontend loader hook.

If Adjustable Sofa is missing from the picker:

1. Open Settings > Dashboards > top-right menu > Resources.
2. Add this URL with type **JavaScript module**:
   `/adjustable_sofa_frontend/adjustable-sofa-card.js?v=0.12.8`
   Update an existing Adjustable Sofa resource instead of adding duplicate copies.
3. Fully reload the page, then reopen Add card. If necessary, choose Manual and
   enter the following, then use Show visual editor to choose your sofa:

```yaml
type: custom:adjustable-sofa-card
```

For YAML-managed resources, add that URL with `type: module` to your existing
`lovelace.resources` list, reload resources or restart, then reload the browser.
A 404 for the card URL means the static file route is not available: check that
the updated component folder is installed and loaded after restart. An error
saying the custom element does not exist means its module has not loaded.
Diagnostics include the served URL and frontend/module/resource registration flags.

The resource and refresh steps follow [HA's resource guide](https://contributors.home-assistant.io/frontend/custom-ui/resources/).

## Quick controls card

A ready-made control panel that needs no other custom cards, so Bubble Card or any
other add-on is not required. It is laid out like a compact Bubble Card button:

- **Header**: a sofa icon, the name (All seats) and its state and position, for
  example "Open • 40%". Tap it to open the cover's more-info dialog. On the right:
  - a **Connection** pill ("Connection · On" when connected, filled with your theme's
    primary colour) that connects or disconnects with one tap, and
  - a **seat icon** button, about a fifth of the card wide like Bubble Card's, that
    opens Individual seats.
- **Presets**: one row of buttons for the cover's native favorite positions (see
  [Favorite positions](#favorite-positions)). More than four wrap onto two rows.
- **Open / Stop / Close** on one row.

**Individual seats** opens a pop-up styled like Bubble Card's adaptive dialog: a title
pill with a round close button, then one compact panel per calibrated seat (name, state,
presets and Open / Stop / Close) in your mapped physical order (1–4 seats). Each seat's
icon shows where it sits on the sofa (left, middle or right; outer or inner on a
four-seat sofa), taken from the seat mapping rather than the seat's name. Seats without
a mapping show a plain seat icon. On larger screens it is a dialog centred on the
dashboard beside the sidebar, as Bubble Card's is, and it follows the sidebar if you
collapse or hide it; the dimmed backdrop still covers the whole screen. On phones it is
a full-width bottom sheet. Close it with its close button, Escape, or a tap outside it.

The card has no theme of its own. It reads the same theme variables as Bubble Card, so
it looks like your Bubble cards under any theme: the card body and the pop-up's seat
panels use `--secondary-background-color`, while buttons and icon tiles use
`--card-background-color`. A translucent or "glass" theme makes both translucent.
Themes that set Bubble Card's own variables (`--bubble-main-background-color`,
`--bubble-sub-button-background-color`, `--bubble-icon-background-color`,
`--bubble-accent-color`, `--bubble-border-radius` and so on) style this card the same
way. Text sizes follow the theme's `--ha-font-size-s`. Like Bubble Card, the pop-up
uses your theme's card background at 88% opacity over a 10px blur of the dashboard
(or `--bubble-pop-up-main-background-color` if your theme sets it), so text behind it
never shows through sharply.

Add it with Edit dashboard > Add card > **Adjustable Sofa Quick Controls**, then
choose your sofa. Entities are found automatically. Or use YAML (the visual editor is
the easiest way to pick `device_id`):

```yaml
type: custom:adjustable-sofa-quick-card
device_id: replace_with_your_sofa_device_id
name: All seats            # optional title for the all seats control
show_seats: true           # optional: false hides Individual seats
# presets: [0, 55, 90, 100]  # optional, YAML only: overrides the covers' favorites
```

Tap a title to open that cover's more-info dialog. Controls use the same native
cover entities and estimated Jog timed moves described below, so seats must be
calibrated first; until then the card says so. Stop always stops the whole sofa,
even when pressed in an individual seat. It loads from the same resource as the
Adjustable Sofa card, so the resource steps above apply if it is missing from the picker.

## Standard cards only: generate dashboard YAML

If you prefer Home Assistant's built-in cards, the **Get dashboard YAML** action
returns paste-ready YAML for your sofa, using your real entity IDs and seat names.
In Developer tools > Actions, run:

```yaml
action: adjustable_sofa.get_dashboard_yaml
data:
  device_id: replace_with_your_sofa_device_id
  presets: "0, 55, 90, 100"   # optional: overrides the covers' favorites
  show_seats: true            # optional
```

Copy the `yaml` value from the response into Add card > Manual. It builds one stack of
standard Tile cards (position slider and Open/Close/Stop) with a row of preset Button
cards, a Connection toggle, and one section per calibrated seat. It sends no sofa
commands. Home Assistant's standard cards cannot open a pop-up on their own, so
individual seats are listed inline in this YAML. The Quick controls card above does
open them in a pop-up. The YAML is a snapshot: run the action again if
you rename entities, change the seat mapping, or calibrate more seats or change
favorites. Without `presets`, each cover's own favorite positions are used.

## Favorite positions

Home Assistant gives every cover **favorite positions** (the preset buttons in its
more-info dialog, and the cover Position favorite feature on Tile cards). They live in
Home Assistant's entity settings and default to 0, 25, 75 and 100%. The Quick controls
card shows the same values for each cover, so the card, the more-info dialog and
native favorite features always agree.

Home Assistant has no built-in action to change them, so this integration adds one.
The easiest way is the **Favorite positions** section at the bottom of the Adjustable
Sofa card (`adjustable-sofa-card`): type up to six percentages such as `0, 55, 90, 100`
and press **Save favorites**. The field shows the current values and is available to
administrators only. You can also run the action yourself in Developer tools > Actions:

```yaml
action: adjustable_sofa.set_favorite_positions
data:
  device_id: replace_with_your_sofa_device_id
  positions: "0, 55, 90, 100"   # 1 to 6 different whole percentages
```

It writes the same list to the All seats cover and every seat cover that exists, and
returns the covers it updated. Notes:

- Only administrators can run it, matching Home Assistant's own rule for changing
  entity settings. Automations and scripts run without a user and are allowed.
- It replaces only the position favorites. Tilt favorites and other entity options are
  kept.
- Covers appear only after calibration, so run it again after calibrating more seats.
- You can still tune one cover on its own in Settings > Entities > the cover > Settings.
  The card follows that change straight away.
- Until you run the action, covers use Home Assistant's defaults (0/25/75/100%).
  The favorites are also exposed as a `favorite_positions` attribute on each cover.
- This relies on Home Assistant's entity registry options rather than a documented
  integration API, so a future Home Assistant release could change it.

## Compact card and theme

Operation mode, Calibration & position setup, and Seat mapping start collapsed.
The current mode remains visible in its summary. Expand calibration, then the
seat you need, to find guided calibration, closed reference and manual times.
An active guide stays visible outside the collapsed settings. Saving calibration
closes setup again; a cancelled One-touch guide retains its continuing-travel
warning. Expanding sections sends no commands and preserves unsaved input.

The card inherits HA's card surface, border radius and shadow; controls use HA
text, input, divider, accent and error theme variables. Theme behavior is checked
in source/simulated-DOM tests; it has not been visually verified in a live HA UI.

If using native cover tiles, turn off Show estimated position sliders in the
card editor (or set `show_positions: false`) to reduce its size further. Calibration
and grouped hold/tap controls remain accessible.

## Native cover entities

A seat with both full opening and closing times gets one `cover` entity,
including previously saved calibration on upgrade. Its name follows the physical
seat mapping. No calibration movement or connection happens when it is created.
Existing position Number entities are preserved for existing automations.

To use a standard dashboard slider, add a Tile card, choose the seat's cover,
and add the Cover position feature. Add Cover open/close for endpoint and Stop
buttons. See [HA's card features](https://www.home-assistant.io/dashboards/features/).
For example, replace the placeholder entity with your actual cover ID:

```yaml
type: tile
entity: cover.replace_with_your_left_seat_entity
features:
  - type: cover-position
  - type: cover-open-close
```

Cover 0% is closed/retracted; 100% is open/extended. Open, Close and Set position
use the same estimated Jog timed moves as the card. Stop uses the existing global
Jog neutral release and can interrupt the shared sofa command; it is not isolated
to the seat named on the tile. Only one movement request owns the sofa at a time. A target sent
while another command/guide owns the sofa is rejected rather than queued.

Calibrated covers stay available without a Bluetooth connection. Open, Close
or Set position connects when needed, verifies SF identity and current Jog mode,
then performs the timed move. An established ready link is reused. Connection
setup and movement share one operation lock: Stop/Disconnect can cancel the
pending move before its first motor frame, and overlapping targets are rejected
rather than retained as a delayed queue. Offline Stop and unchanged intermediate targets need no connection; received
0%/100% requests always run their full calibrated stroke. No mode is changed automatically.

Saved positions resume automatically after restart/reload or an idle disconnect,
including valid unconfirmed estimates saved by older versions. This assumes the
seats have stayed unchanged; it reuses their saved percentages, not a fabricated
0% reference. Use Remote / app used after outside movement. Unknown estimates
from failed/untracked movement, missing references or manual calibration edits
remain unknown. Their cover stays visible/available: full Open/Close runs can
restore the endpoint, while intermediate targets require a known reference.

A cover may similarly report an error if the sofa is in One-touch or calibration
is active. Timed movement remains Jog-only. Opening/closing states describe HA's
commanded movement for the whole request, including All seats pauses between
batches, so HomeKit does not snap Target back to Current mid-run. The reported
cover percentage advances on a travel-time estimate during the hold (for HomeKit
Current) and is committed after successful release cleanup. Full Open/Close runs
keep exposing a numeric Current while the endpoint is in progress instead of
clearing it. Apple Home writes several target positions while its slider moves;
those calls wait until the percentage stops changing, then one timed move runs
to the last value. A later percentage replaces a cover move already in progress.
The All seats slider keeps that shared move if HomeKit also writes the individual
seats, and its opening/closing state follows the average so a mid target is not
rewritten to fully open or closed.
A failed connect sends no motor command. A failed motor
write/release never triggers automatic reconnection and retry.

**Recalibration updates the same cover.** Manual time edits replace its rates
and require a new closed reference. Successful guided recalibration saves both
new times and the closed reference. A full timed endpoint run restores only the
position reference; it never re-measures the travel times. One-touch calibration updates the shared
times too; choose Jog and establish the closed reference before timed positioning.
Mapping renames the cover while preserving its ID and original section's data.

## Configure endpoint extra time

Expand Calibration & position setup on the card, then the physical seat. Enter
Extra opening (seconds) and Extra closing (seconds), then Save extra time. Each
accepts 0–10 seconds in 0.1-second steps; 0 disables the extra time and is the
default on upgrade. The same values are HA configuration Number entities named
Opening endpoint extra time and Closing endpoint extra time for each seat.

Saving is local, requires no sofa connection, and preserves both the current
estimate and measured travel times. Finish active movements/guides first. Both
fields save atomically through `adjustable_sofa.configure_endpoint_buffers`, with
`opening_buffer_seconds` and `closing_buffer_seconds` for an original section ID.
Buffers persist in the existing per-section store through restart and seat mapping.
Guided recalibration updates the measured times and preserves the extra-time settings.

100% / Open uses opening calibration + extra opening time. 0% / Close uses closing
calibration + extra closing time. For example, closing time 20 s plus extra closing
1.5 s plans 21.5 s of held movement, excluding release cleanup. All seats applies
each seat's own buffer when planning its coordinated full strokes. Intermediate
percentages, manual Jog/One-touch commands and guided time measurements ignore it.

Calibration stays bounded to 60 s and extra time to 10 s: a planned full endpoint
can therefore be up to 70 s, plus existing settled-write/release cleanup and minimum
hold rounding. Normal timed-action and browser-hold limits remain unchanged.
An assumed endpoint is recorded only after both calibrated time and buffer finish,
with successful uninterrupted release. Stop or a failure during extra time does
not count as a completed endpoint. This is still timed control, not end-stop feedback.

For focused offline checks in the prepared development environment, run
`python -m pytest -q tests/test_endpoint_buffers.py` and
`node --test tests/frontend.test.cjs`.

## Full opening/closing endpoint runs

A received target of 0% always runs the full calibrated closing time plus its
closing buffer; 100% runs the full opening time plus its opening buffer. Native Close/Open buttons use the same behavior.
The previous percentage is ignored for these endpoint moves, including when it
is already 0%/100% or unknown. Use the Open/Close buttons to issue another run
when the slider is already displayed at its endpoint.

After the complete timed run and successful release cleanup, HA records an
**assumed** 0% or 100% reference. This restores intermediate positioning without
using Confirm fully closed or Remote / app used first. Intermediate targets
still use the percentage difference and require a known position. Calibration,
seat mapping, direction reversal, automatic connection and Jog-only admission
remain in effect. No calibration/configuration register is written.

The All seats cover accumulates each seat's full calibrated held time across
fully released batches, then records each completed seat's endpoint. A tiny
remaining top-up is rounded up to the existing 0.1-second minimum rather than
silently skipped. The configured direction buffer is included; no other automatic
extra margin is added. Already-completed
seats do not continue into later batches.

Stop, disconnect, cancellation, failed writes/releases or changed estimate
generations prevent an unfinished seat from being marked at the endpoint.
A clean stop or a replacement target keeps the live travel-time percent and
does not record 0% or 100%. Disconnect and failed release still leave that
seat unknown until another explicit full Open/Close request.
Seats completed in an earlier successful batch retain their endpoint estimate
after an explicit Stop. Transport failures retain the existing sofa-wide
position-invalidation behavior.
The integration never automatically retries a failed/interrupted motor command.

These are timed endpoint assumptions, not measured end-stop feedback or automatic
travel-time calibration. A full calibrated time cannot prove the physical seat
arrived if its real travel time has changed. Remote/app movement between endpoints
also remains undetectable: before another intermediate target, issue a full
Open/Close run or explicitly establish the actual closed reference. The legacy
Remote / app used control remains available to mark untracked movement unknown.

## All seats cover

Once every seat of a multi-seat sofa has both travel times, a native All seats
cover appears automatically, including from existing saved calibration. Add it
to a normal Tile with Cover position and Cover open/close features. It uses
standard HA cover services; do not create an HA cover group around the individual
seat entities. Only one coordinated request owns the sofa at a time.

Open targets 100% for every seat; Close targets 0%. A shared slider target such
as 50% means each seat should reach its own estimated 50%, using its own current
percentage and opening/closing rate. The displayed percentage is the mean of all
known seat estimates. A mean of 50% does not mean every seat is at 50%: a request
for 50% still aligns seats individually. Individual estimates remain visible on
their covers and in the All seats entity's `positions` attributes.

### How simultaneous movement is coordinated

The verified protocol holds one direction for a constant selected-seat mask.
Same-direction seats start together. Each batch runs until the shortest required
travel completes, then its whole selected mask receives the normal neutral release
and full cleanup. Seats still short of target resume together in the next batch.
Different required directions run in separate phases, closing first, then opening.
This introduces brief pauses, including the normal 800 ms release tail, between
batches. No independent seat-stop command or mask change during a held gesture
is assumed.

Example: all seats start at 0%, full opening times are 10, 20 and 30 seconds,
and the shared target is 50%:

| Batch | Moving seats | Held time | Estimated positions afterward |
| --- | --- | --- | --- |
| 1 | 1, 2, 3 | 5 s | 50%, 25%, 16.7% |
| 2 | 2, 3 | 5 s | 50%, 50%, 33.3% |
| 3 | 3 | 5 s | 50%, 50%, 50% |

The example excludes status-read and release time. Actual estimates use measured
held-to-neutral elapsed time, then each remaining batch is replanned. This is not
perfectly synchronized physical arrival or hardware position feedback. A seat
already at an intermediate target stays idle. Sub-minimum intermediate remainders
keep their actual estimate; endpoint remainders round up to the minimum hold.
Timing overshoot does not trigger reverse correction.
Intermediate stages use calibration up to 60 seconds; endpoint stages can include
up to 10 additional buffer seconds. There is at most one stage per advertised seat,
plus status/write/release cleanup and the existing minimum-hold rounding.

Intermediate group targets use each seat's displayed percent, including a seat whose estimate was not marked tracking. A seat with no percent at all is left out.
Endpoint group targets require calibration but can start from unknown positions. The cover stays
available offline when all seats are calibrated, connects on demand, verifies SF
identity and fresh Jog mode, and reuses the same link for later stages. It does
not switch modes or reconnect to resume an interrupted group. Stop or Disconnect
cancels the current batch and all remaining stages. Invalidation, link/mode changes
or transport/release failure prevent later stages. Intermediate estimates follow measured elapsed time. Endpoint references are
recorded only after the full calibrated held time and successful, uninterrupted
release cleanup; interrupted endpoint runs stay unknown.

Recalibration updates the same entity and the next request's rates. Mapping changes
preserve calibration against original sections. Clearing a seat's calibration makes
the existing All seats cover unavailable until all seats are calibrated again.

### Offline review

`tests/test_all_seats.py` contains 35 planner and actual HA-service cases. In the
prepared development environment run:

```sh
python -m pytest -q tests/test_all_seats.py
node --test tests/frontend.test.cjs
```

Python tests disable Internet sockets and replace real BLE connection with a
failure. Motor frames, connection delays and failures are simulated. Coverage
includes same/mixed directions, average-equals-target cases, updated calibration,
reversal, full release before resuming, Stop during travel/setup, cancellation,
stage-boundary failures and stable entities. Live physical group operation and
native dashboard rendering have not been tested by the agent. See VALIDATION.txt.

## Connect and set operation mode

Use the card's Connect button, or the device's Connection switch. Connect reads
identity and mode and makes controls ready; it does not move the sofa or change
its mode. Disconnect closes the connection. The old Read status action remains
available for diagnostics, but is not part of the normal flow.

With the sofa stationary, expand Operation mode and choose Jog or One-touch, or use the device's
Operation mode selector. You can stay connected. Mode changes are rejected
during a command, held gesture or calibration guide. One-touch physical travel
can continue after its command finishes, so check the sofa is stationary first.

A requested change writes the mode register once and verifies readback before
restoring readiness. It never retries the setting write. Failed verification
disconnects. Selecting the current mode needs no write. Connect, startup and
status refresh never change mode. Combined and Nonstop modes are not offered.
The last confirmed mode remains visible during a fresh read, but movement still
requires a fresh supported-mode reply; the display cache cannot authorize it.

## Guided calibration: tap at each endpoint

Use this later when ready for physical testing. Preparing this package has not
run calibration, connected to the sofa or sent motor commands. In HA:

1. Start with the sofa stationary. Connect, then select Jog or One-touch. The guide captures that mode and rejects mode changes
   during the session; it never selects a mode for you.
2. Expand Calibration & position setup, expand the seat, then select Guided calibration. Opening the
   guide reserves the sofa's controls and sends no motor command.
3. Choose Close this seat and tap Fully closed at the endpoint. If it is already
   fully closed and stationary, use Already fully closed (no movement).
4. Select Start opening, then tap Fully open when the seat reaches its endpoint.
   Wait for the guide to offer the next step.
5. Select Start closing, then tap Fully closed when it reaches the endpoint.
6. Review both times and select Save calibration. Save records the times and
   the closed reference, keeps the connection ready and leaves the mode unchanged.
   Repeat for each seat. No next movement starts automatically.

The initial closing run establishes the starting point; it is not the measured
full closing time. Opening and closing measurements must each be 1–60 seconds,
recorded to 0.1-second precision. Time starts at first held-frame submission and
ends at the endpoint tap received by HA. Read/setup latency before the press
and cleanup after the tap are excluded. Draft times replace old times only on
Save after successful pulse/command cleanup. Reaction time, network delay and
motor behavior affect accuracy; no verified endpoint feedback is available.

### Jog guide

Each Start begins leased held movement. The endpoint tap requests release;
the measurement is accepted after release cleanup. Each moving phase has a
60-second cap. Cancel/Stop, a lost browser connection or missing renewals ends
the held command. Physical stopping and radio-loss timing remain unverified.

### One-touch guide

Each Start sends one short native direction pulse, then clears the held bits
normally. The sofa continues travelling under its own One-touch behavior.
Fully open / Fully closed taps only record time. They do not send another
press, request a stop or start the next direction. An endpoint tap received
while the starting pulse is finishing waits for its existing cleanup; it does
not shorten or replace that pulse.

Wait until the seat has physically finished at each endpoint before tapping
and starting the next direction. Do not press other direction/seat buttons
during a measurement: any button can interrupt global sofa travel. If travel
was interrupted, cancel the recording and start again from a known closed seat.

**Cancel recording, timeout, disabling controls, closing/hiding the page,
losing browser focus, disconnecting or losing power to HA cannot guarantee a
One-touch stop.** The guide never sends an automatic interrupt press. A direction
button can interrupt a moving sofa, while a press on an idle sofa can start
travel. The card shows this warning before movement and after recording ends.
The 60-second phase deadline limits recording, not physical One-touch travel.

The ordinary starting pulse still completes/clears its held bits on cleanup.
No later pulse is generated by an endpoint, cancellation, timeout or Save.
Sliders stay disabled in One-touch mode. To test them after calibration, keep
the seat closed, select Jog, then confirm fully closed again while connected and idle. Times measured in One-touch are reused for Jog estimates;
verify small Jog moves later and adjust times if the modes travel differently.
Existing non-Jog status reads invalidate position trust;
the measured calibration times remain saved. The guide does not auto-switch
modes or restore a different mode.

### Ownership and saved data

Only the owning authenticated browser may advance/save. Other movement controls
are blocked through the review stage. A mode/link/epoch change, reported external
movement, failed press/release, cancellation or recording expiry discards the
draft. Previous times remain, and estimates stay unknown. Changing Reverse
directions still clears travel-time calibration, as before.

Browser renewals run every 250 ms; missing renewals expire after 1 second. A
session has a 10-minute overall cap and each phase a 60-second deadline. Jog
lease expiry releases held movement; One-touch expiry cancels the recording
without an interrupt press. Stale endpoints, messages and heartbeats cannot
revive an ended guide or act on another phase or sofa connection.

## Estimated position sliders (Jog only)

Each seat has an estimated opening slider. Closed-reference confirmation and
calibration are inside Calibration & position setup on the card. HA also exposes three Number entities per
seat: estimated opening (%), full opening time (seconds), and full closing time
(seconds). Calibration values can be entered manually or recorded with the guided flow
above. There is no unrequested calibration or hardware homing command.

1. Separately measure the full opening and closing travel times for each seat
   when you choose to perform physical calibration later. No times are assumed.
2. With the sofa stationary and no command or guide active, enter times in that
   seat's panel under Calibration & position setup and select Save times. Each time must be 1–60 seconds.
3. Only when that seat is physically fully closed, select Confirm fully closed
   (0%). Saving times and recording a reference are local HA changes: neither
   connects to the sofa nor sends a command.
4. Connect and select Jog. Release a position slider at the desired
   opening to start a bounded timed movement of that seat. Stop can interrupt
   it while the action is running. Other targets are rejected while busy.

The opening and closing rates are independent. For example, with a 20-second
full opening time, an estimated change from 20% to 50% requests a 6-second
opening hold. Selected-group taps/holds also update each selected seat's estimate
using its own travel time. Per-seat sliders each target one seat, regardless of
which seat checkboxes are selected. Separate slider requests are not queued.

These are software travel-time percentages, not actual position feedback,
measured angles, or a native GS target-position command. Timing runs from the
first held-frame submission to the first neutral-frame submission. It excludes
connection/status reads and release refresh tail; results are committed only
after cleanup succeeds. BLE delivery, motor startup/stop delay, loading and
nonlinear linkage can cause drift. The displayed 0/100% are also estimates.

Estimated-position travel is bounded by the calibrated time (at most 60 seconds)
plus settled-write/release cleanup. Existing move actions remain limited to
0.1–10 seconds and browser holds to 30 seconds. Changes requiring less than
0.1 seconds are rejected; the estimate is not silently assigned the target.
Closing/removing the card does not cancel an already submitted timed slider
move. Use Stop or disable motion to interrupt it; these controls do not promise
a measured physical stopping latency.

Calibration and last estimates persist in this integration's local HA storage,
keyed by config entry and original controller section. A restart, reload or idle
disconnect preserves a trusted percentage and assumes it has not changed. No
routine Confirm unchanged / fully closed step is required. Unknown estimates
stay unknown until a full timed endpoint run or an actual closed reference.

A movement/write/release failure or lost connection during movement makes
estimates unknown. Selecting Remote / app used invalidates every seat estimate
without sending motor commands; use it after untracked movement. Unknown values
cannot be recovered by Confirm unchanged: establish a fully closed reference.
The integration cannot automatically detect every physical remote/mini-app move.
Changing calibration clears trust. Changing Reverse directions clears travel-time
calibration as well, because the opening/closing meaning changed. Physical seat
label mapping preserves calibration against the original section IDs.

Timed positioning rejects One-touch mode; no operation mode is changed implicitly.
Entering or observing a non-Jog mode invalidates position trust. All seats provides
a shared estimated target; saved-position recall and automatic end-stop detection
are not implemented.

## Map sections to physical seats

Stop the sofa, then Disconnect. Expand Seat mapping on the card, choose the
controller section for each physical seat, and Save seat mapping. Saving requires
an HA administrator and uses the existing HA integration options flow. The same
settings remain at Settings > Devices & services > Adjustable Sofa > Configure.
For this sofa:

| Physical seat | Controller section |
| --- | --- |
| Left | 3 |
| Middle | 1 |
| Right | 2 |

The mapping must use each advertised section exactly once. It is stored for
this sofa and used by every card and the individual movement button names.
Two-seat sofas have Left/Right; four-seat sofas also have Middle left/right.
Before configuration, labels remain Seat 1/2/3/4 rather than assuming placement.

Saving reloads only this sofa integration. The connection remains off; Connect again
when ready. No BLE connection, motor command or sofa settings write is needed to
save the mapping. Existing entry/entity IDs, custom entity names, reverse-direction
settings and automations are preserved. If the card sees a changed layout it
clears the old selection; choose seats again using the updated labels.

The card sends the original controller section IDs for the seats you select.
Actions still accept original section numbers: for example, this sofa's Left +
Right is section: ["3", "2"]. Existing automations are never renumbered.

## Choose seats together

Check any combination of seats, for example Seat 1 and Seat 3, then use the
shared Extend/Retract buttons. All seats selects every advertised seat; Clear
removes the selection. With nothing selected, movement buttons are disabled.
Selecting seats does not send a sofa command. Selection stays local to this card
and resets when the card is recreated or its configuration changes.

Each group is one native selected-seat bitmask, not a sequence of presses.
Jog holds freeze that selection through release; the picker is disabled until
cleanup finishes. One-touch sends one short group press. A later press still
interrupts global movement, even when you select a different group.
The jog Stop remains a global neutral release. Existing individual device
buttons and single/all actions keep their behavior. Seat numbers are controller
indexes; estimated sliders still target individual seats.

## Jog: press and hold

Edit dashboard > Add card > Adjustable Sofa, then choose the sofa in its editor.
Choose seats, Connect and hold an Extend/Retract arrow with a mouse, touchscreen,
Space or Enter. Lift to release.

The browser renews a hold every 250 ms; the backend refreshes held motor state
nominally every 150 ms. Missing renewals expire after 1 second, and each hold has
a 30-second hard cap. Release and press again after reaching that cap.

Pointer up/cancel, lost capture, key up, blur, hidden page, card removal and
connection loss end renewal. Browser WebSocket closure also ends its owned hold.
One-use prepared tokens bind direction/section, original connection, browser
owner and admission epoch. Late messages cannot resurrect an ended hold or target
a replacement link. Renewals require a strictly increasing sequence.

The lease bounds software-held commands, not physical stopping latency.
An in-flight write can take up to its 2-second backend timeout. Cleanup then
refreshes cleared state through an 800 ms release window. Radio-loss stopping
and physical watchdog behavior remain unverified.

Ordinary device buttons remain short taps. True hold/release uses the new card.
Fixed-duration jog automation still uses adjustable_sofa.move for 0.1–10 seconds.

For card loading and manual configuration, see Add the dashboard card above.

## One-touch: tap to start / tap any direction to interrupt

The user confirmed that another button, including another seat, interrupts
global sofa movement. This is firmware behavior, not an HA per-seat running flag.

Connect and select One-touch, then tap a direction on the card, a device
button, or adjustable_sofa.press. It sends one short native press, then clears
held bits. The firmware decides start versus interruption. HA does not infer
which seats are running or send a second press automatically.

Travel can continue after the action returns, after release, and after disabling
controls or closing the page. Tap any direction to interrupt while moving.
A tap while idle can start travel, so the dedicated neutral Stop is jog-only;
there is no unconditional one-touch Stop. Timed moves and browser jog leases
remain blocked in one-touch mode.

A native press is serialized through its release tail. Additional presses while
it is finishing are rejected, rather than queued as delayed toggles.

## Direction mapping and safeguards

Reverse directions is a persistent local HA setting. Keep it ON for the user's
sofa. It applies to sections, All sections, taps, holds and one-touch presses.
It does not change motor-direction registers. Changing reversal disarms controls,
rejects old queued gestures and waits for release before applying the new mapping.
The saved mapping persists; motion permission resets off on restart/disconnect.

Setup creates entities but does not connect/send GS commands. Connect and
diagnostic status refresh send identification/mode reads only. Movement requires current
SF identity and a fresh supported-mode reply. Only the explicit mode selector or
set_operation_mode action writes a setting, while no command or guide is active.

The connection occupies a proxy/adapter slot until Disconnect, unload or link
loss. No hardware position feedback, memory/homing/reset, motor-register
calibration, OTA, cloud or generic raw-write action is included. Travel-time
calibration and software estimated-position sliders are local to HA. Section
numbers are controller indexes.
No independently simultaneous gestures are claimed.

## Actions

All take HA's internal device_id, not a Bluetooth address.

- adjustable_sofa.configure_position: one original section, opening_seconds and
  closing_seconds (1–60); idle, local only.
- adjustable_sofa.set_position_reference: one original section, already fully
  closed; idle, local only.
- adjustable_sofa.set_position: one original section, position (0–100%); calibrated
  and referenced, motion enabled, Jog only.
- adjustable_sofa.confirm_positions: idle; legacy confirmation of unconfirmed
  estimates; normal restart/reconnect resumes them automatically. Unknown estimates stay unknown. Local only.
- adjustable_sofa.invalidate_positions: mark all estimates unknown after external
  remote/app movement. Local only.

- adjustable_sofa.connect: read identity/mode and make controls ready; no motion.
- adjustable_sofa.disconnect: close the connection.
- adjustable_sofa.read_status: connect and read identity/mode; no motion.
- adjustable_sofa.set_operation_mode: mode = jog or one_touch; idle and stationary;
  write once and confirm readback.
- adjustable_sofa.press: section and direction; native jog tap or one-touch
  start/interruption. It does not claim a bounded physical movement.
- adjustable_sofa.move: section, direction, duration (0.1–10 seconds), jog only.
- adjustable_sofa.stop: jog neutral release; not an unconditional one-touch stop.
- adjustable_sofa.set_favorite_positions: positions (1–6 whole percentages); writes
  Home Assistant's native favorites on the sofa's covers; no sofa commands.
- adjustable_sofa.get_dashboard_yaml: returns standard-card dashboard YAML; no sofa
  commands.

The section field accepts a string "1" through the advertised count (up to four),
"all", or a nonempty list such as ["1", "3"]. Existing single/all calls remain
valid. Choose All on its own in the multi-select action picker. Duplicate seats,
All mixed with individual seats, empty groups and unavailable seats are rejected.

Example group action (Jog mode):

```yaml
action: adjustable_sofa.move
data:
  device_id: YOUR_SOFA_DEVICE_ID
  section: ["1", "3"]
  direction: extend
  duration: 0.5
```
Directions are extend/retract. The card's WebSocket messages are internal,
authenticated and connection-owned. Device-control permissions apply.

## Verification and limits

All BLE clients are fake in tests; Internet sockets are blocked and real BLE
connect is patched to fail. Node's built-in test runner exercises gesture races
and simulated DOM/event handlers. These are not browser layout or real-touch
tests: browser policy blocked local-file preview, so no visual browser QA is claimed.
The offline fixture can be opened manually; it never connects to HA or Bluetooth.

The user reports working basic movement, corrected direction mapping and global
one-touch interruption using the original controls. Estimated positioning, group selection, mode writes and held/native one-touch
controls have not been physically tested by the agent. No deployment, live
sofa connection or motor command is performed while preparing this package.

See VALIDATION.txt, PROTOCOL.md and NOTICE for evidence and limitations.
Removal affects only this integration entry and its adjustable_sofa folder.

Development:
  python3 -m unittest discover -s tests -v      # dashboard YAML builder
  cd tests && npm install && npm test           # Quick controls card (jsdom)

Runtime BLE libraries come from HA's Bluetooth dependency; no shared Bluetooth
versions are pinned or upgraded here. The cards ship as unbundled JavaScript files.

## Credits

This integration is adapted in part from
[kristofferR/ha-adjustable-bed](https://github.com/kristofferR/ha-adjustable-bed)
(MIT License, Copyright (c) 2026 kristofferR), which is the source of the
cancellation-settling helper and the dashboard resource registration approach.
The GS protocol, the sofa controller and both cards are original to this project.
The calibration guide and position estimator were informed by that project's
design, without copying its code. See NOTICE for the file-by-file attribution.
