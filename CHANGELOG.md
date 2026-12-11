# Changelog

## 0.12.12

- All seats keeps one shared mask: every seat that needs the same direction
  moves together. A seat that still has a displayed percent stays in that mask
  even when its estimate was not marked tracking, so one closed seat is not
  left out of the simultaneous move.

## 0.12.11

- The All seats HomeKit slider runs one shared move again. Individual seat
  updates while that move is active no longer cancel it, and All seats reports
  opening or closing from the average versus the target so HomeKit does not
  rewrite a mid percentage to 0% or 100%. One seat without a known position no
  longer blocks the seats that still have one.

## 0.12.10

- Apple Home's position slider sends several targets while it moves. Cover
  position commands now wait until the percentage settles, then run one timed
  move to the latest value, including a full 0% or 100% stroke with its extra
  endpoint time. A new percentage replaces a cover move already in progress.
  Stopping a full stroke early keeps the live percent instead of dropping the
  estimate.

## 0.12.9

- HomeKit-friendly cover state while timed moves run: keep exposing a numeric
  `current_position` during full Open/Close (instead of clearing it while the
  endpoint is in progress), keep opening/closing true across All seats batch
  gaps so Target is not snapped mid-run, and advance the reported percent on the
  travel-time estimate during the hold. Trust and endpoint anchoring still commit
  only after successful release cleanup; intermediate targets still require a
  tracking estimate.

## 0.12.8

- Fix the Individual seats pop-up jumping when it opens on phones. The bottom sheet
  slides in from below, and the browser treats a modal dialog as a scroll container:
  focusing the close button while it was still below the screen scrolled the dialog,
  so the sheet first appeared near the top of the screen and then snapped down. The
  dialog now clips instead of scrolling, `showModal()` focuses the full-screen dialog
  itself, and focus moves to the close button (and back to the seats button on close)
  without scrolling. The sheet's height limit also uses `dvh`, so iOS's toolbar does
  not change it.

## 0.12.7

- The Individual seats pop-up is centred on the dashboard area beside the sidebar
  instead of on the whole window, like Bubble Card's pop-up. The card measures where
  Home Assistant's content area starts (falling back to `--ha-sidebar-width`, then no
  offset) when the pop-up opens, and follows window resizes and the sidebar being
  collapsed or hidden while it is open. The backdrop still covers the whole screen, and
  the phone bottom sheet stays full width.
- The seats button in the card header is wider, about a fifth of the card like Bubble
  Card's (about 100px on a 500px card), and shrinks back to its compact size on narrow
  cards.

## 0.12.6

- The Individual seats pop-up shows each seat's position in its icon instead of the
  same seat icon for every seat: left / middle / right alignment icons on two- and
  three-seat sofas, and outer / inner dock icons on four-seat sofas. Unmapped seats
  keep a plain seat icon. The All seats header and single-seat cards keep the sofa icon.
- The `adjustable_sofa/hold` `info` response now includes a `position` for each seat
  (`single`, `left`, `middle`, `right`, `middle_left`, `middle_right`, or `null` when
  the seats are not mapped), so the icon does not depend on the seat's display name.
- Quick controls text sizes follow the theme's `--ha-font-size-s` (default 12px, with
  names one pixel larger), as Bubble Card's do.
- The pop-up surface matches Bubble Card's: the theme's card colour at 88% opacity
  and 2% lighter over a 10px blur, or `--bubble-pop-up-main-background-color` when the
  theme sets it.

## 0.12.5

Quick controls card colours now come from the same theme variables Bubble Card uses,
so buttons and icon tiles pick up a theme's translucency instead of a flat fill:
buttons, the Connection pill, the seats button and icon tiles use
`--card-background-color` (or the theme's `--bubble-*` overrides), and the card body
and pop-up seat panels use `--secondary-background-color`. The icon colour follows
`--bubble-accent-color` when the theme sets it. Sizes are reduced to match Bubble
Card's large button: 42px icon tile, 13px name and 36px buttons.

## 0.12.4

Redesign the Individual seats pop-up to match Bubble Card's adaptive dialog: a title
pill with a seat icon and a round close button, then one compact rounded panel per
seat. The pop-up surface is the theme's card background over a strong blur of the
dashboard, as in Bubble Card, instead of a solid page-colour base.

## 0.12.3

Fix covers always reporting `favorite_positions: null`, so the Quick controls card
and generated dashboard YAML showed Home Assistant's defaults instead of the
favorites saved in the more-info dialog. The cover options were unwrapped twice
before reading the favorites.

## 0.12.2

Lay out the Quick controls card like a compact Bubble Card button: a header with a
sofa icon, the name and "Open • 40%", a Connection pill ("Connection · On") and an
icon-only Individual seats button, then one row of presets and one row of Open / Stop /
Close. The separate bottom toolbar is gone. On narrow cards the pill shows only its
state.

Make the Individual seats pop-up adaptive: a centred dialog on larger screens and a
bottom sheet with a drag handle on phones. Each seat uses the same compact layout.

Take every colour, fill, corner radius and background from the Home Assistant theme;
the card no longer sets borders or colours of its own, so the user's theme decides the
look. The pop-up keeps the theme's solid page background under its card background so
the dashboard does not show through.

## 0.12.1

Fix the Individual seats pop-up showing the dashboard through it on translucent themes:
it is now a native modal dialog above the dashboard, over a blurred backdrop, with a
solid base under the card colour. Opening a seat's details closes the pop-up first.

Read favorite positions the way Home Assistant's own dialog does, so favorites set there
show on the card: any number of positions, non-whole values and out-of-range values
clamped to 0-100. A seat with no favorites of its own uses the All seats favorites.
More than four presets wrap onto two rows. Generated dashboard YAML follows the same
rules.

## 0.12.0

Add an Adjustable Sofa Quick Controls card with preset positions (each cover's native
favorite positions), Open/Stop/Close, a Connection button and an Individual seats
pop-up that opens with a button and closes with its close button, Escape or a
tap outside it. It uses the sofa's own cover entities, follows the configured seat
count and mapping, and needs no other custom cards. The dashboard info request now
also returns the all seats and per-seat cover entity IDs.

Add a `get_dashboard_yaml` action that returns paste-ready YAML built only from
Home Assistant's standard cards, using the sofa's real entity IDs and seat names.
It reads entity IDs only and sends no sofa commands.

Add a `set_favorite_positions` action that writes Home Assistant's native favorite
positions (1 to 6 whole percentages) to the All seats and per-seat covers, so the
Quick controls card, the more-info dialog and Tile favorite features share one set of
values. Administrators only when run from a user session; other favorite options are
kept. Expose `favorite_positions` as a cover attribute and refresh it when the favorites
change. Without a stored list the card and generated YAML use Home Assistant's defaults
(0/25/75/100%). The card's visual editor no longer has a presets field; a YAML
`presets` list still overrides the favorites, as does `presets` in `get_dashboard_yaml`.

Add a Favorite positions section to the Adjustable Sofa card, where administrators can
view and save the favorites without opening Developer tools.

Declare `http` as an `after_dependencies` entry, as `hassfest` requires. Add HACS
metadata, the HACS-first install instructions and a validation workflow.

Credit kristofferR/ha-adjustable-bed (MIT) in NOTICE and README, naming the
adapted cancellation helper and frontend resource registration.

Add Python tests for the YAML builder and jsdom tests for the new card
(`tests/`). Not yet run inside a live Home Assistant instance.

## 0.11.0

Add separate 0–10 s opening/closing endpoint buffers per original controller
section, defaulting to zero. Apply them only to full 100%/0% targets, including
coordinated All seats runs. Require completion of the buffer and normal settled
release before recording an endpoint. Keep intermediate rates, manual gestures
and guided calibration timing unchanged.

Expose extra time inside the collapsed per-seat card setup, through configuration
Number entities, and an atomic permission-checked local action. Save while idle
without connecting, sending motor/settings commands, or invalidating calibration/
position. Persist through restart/remapping; preserve through recalibration.
Missing/corrupt saved buffers fall back to zero without losing calibration.

Keep measured times bounded to 60 s and extra time to 10 s (planned endpoint up
to 70 s plus cleanup/minimum rounding). Add 38 buffer-specific Python/HA cases
and 7 simulated card cases for validation, storage/migration, permissions, new
native numbers, per-direction/group timing and dirty/disabled configuration UI.

## 0.10.0

Make per-seat and All seats 0%/100% targets full calibrated closing/opening runs,
including repeated requests at the displayed endpoint and unknown starting
positions. Open/Close buttons use the same path. Keep intermediate targets
position-based and reject unknown references there.

Mark selected endpoint runs unknown when their first hold starts. Re-anchor to
an assumed endpoint only after the full calibrated held time and successful,
uninterrupted release cleanup. Fence generations/epoch and leave incomplete
runs unknown on Stop, disconnect, cancellation or failures. Group endpoint
batches accumulate each seat's own full time; round tiny remaining holds up to
the existing minimum. Preserve completed earlier seats and do not auto-retry.

Keep calibration times, mapping, reversal, IDs and codec/transport unchanged.
These timed runs restore position references; they do not measure end stops,
validate/re-measure calibration, or detect later external remote/app movement.
Add 26 endpoint-specific offline cases and update endpoint/no-op expectations.

## 0.9.0

Add an All seats native cover once every seat of a multi-seat sofa is calibrated.
Expose Open/Close/Stop and Set position; report the mean of known estimates and
retain individual positions in attributes. Use the original section IDs and each
seat's live opening/closing calibration, with connection on demand and stable IDs.

Plan constant-mask Jog batches with a full release between stages. Start seats
moving the same direction together, retire the shortest participant, then replan
remaining seats from actual elapsed-time estimates. Run mixed directions in
separate closing/opening phases. Skip sub-0.1-second remainders without faking
target arrival or reversing overshoot. Bound stages by calibration and seat count.

Reserve the sofa across the entire plan. Fence every stage and held frame by
captured estimate generations/epoch and reuse the original link. Stop, disconnect,
cancellation, invalidation, changed mode or a failed write/release prevents further
stages; do not reconnect-and-retry. Keep grouped busy state visible through release
boundaries. No protocol encoding or transport changes, deployment or live commands.

Add 35 offline planner/HA cases for 1–4 seats, distinct direction times, mixed
positions/directions, mean-equals-target behavior, recalibration, reversal, entity
lifecycle, release completion, Stop/setup cancellation and stage-boundary failures.

## 0.8.0

Resume trusted saved percentages after restart/reload and idle disconnect,
including older unconfirmed records. Assume the sofa remained unchanged rather
than asking for routine confirmation; never replace the saved percentage with
zero. Keep genuinely unknown/uncalibrated positions unknown.

Keep calibrated covers available without a live link. A native cover target
reserves one operation for connection, verified SF identity/fresh Jog mode and
timed positioning. Reuse a ready link, never auto-change mode, and reject other
targets while busy. Stop/Disconnect during setup fence the pending move; offline
Stop and already-at-target requests do not connect. Preserve references, original
section mapping, calibration and entity IDs. Failed movement invalidates position
and is never retried automatically.

Retain manual Connect for grouped/tap/hold/card controls. Add offline regressions
for nonzero saved estimates, legacy migration, idle radio disconnect, lazy native
cover services, connect failures, cancellation/Stop/Disconnect/invalidation
before a motor frame, and refusal to reconnect after a failed move.

## 0.7.0

Compact the everyday card; collapse operation mode, calibration/reference setup
and seat mapping by default. Keep active guides visible, close setup on Save,
and preserve the One-touch cancellation warning. Offer a visual-editor option
to hide custom sliders when native cover tiles are preferred. Inherit HA card
surface/radius/shadow and use theme variables for native input/button colors.

Create a native cover once both travel times exist. Share the existing Jog
position engine, trust rules and live calibration data; preserve cover identity
on recalibration and remapping. Advertise Open/Close/Set position/Stop, estimated
state and global Stop scope. Keep Stop usable during an active Jog command.
No automatic connection, mode change, calibration movement or One-touch cover
positioning is introduced.

Add mapping selectors directly to the card via HA's administrator-only options
flow. Require a disconnected, idle sofa and a complete one-to-one map. Update
all physical names in left-to-right order while preserving original sections,
entity IDs, reversal and per-section calibration. Add offline regressions for
manual/Jog/One-touch recalibration, cover reload/identity/names/services, mapping
validation, collapsed state and theme-variable use.

## 0.6.0

Replace the card's Read status/Enable controls sequence with Connect/Disconnect.
Connection verifies identity/mode and makes controls ready without motor writes.
Keep legacy IDs and diagnostic read actions, label device buttons as taps, and
retain genuine pointer/touch/keyboard holds in the custom card.

Keep the mode selector available while connected and preserve the last confirmed
mode during fresh mode checks. Fresh readback still gates every movement. Allow
explicit mode changes while connected and idle, retaining readiness only after
verified readback. Allow local calibration/reference confirmation while idle,
including connected sessions; block it during commands/guides. Guide Save keeps
the connection ready and fences old gestures without issuing motor commands.

Register the card through both the frontend module hook and a durable Lovelace
resource. Use content-versioned asset paths, retain a no-cache manual alias,
update only owned resources, and expose loader status in diagnostics. Add offline
HTTP-router/resource tests and a manual resource/card setup fallback.

## 0.5.0

Add a captured-mode One-touch calibration path alongside the existing Jog guide.
Each Start sends one native direction pulse with a fresh mode-1 read. Endpoint
taps record time without cancelling or replacing the pulse; wait for the
existing cleanup before accepting the measurement. Save sends no motor action
or mode write. Preserve mapping, reversal, storage keys and manual calibration.

Retain connection ownership, phase/epoch/generation fences and recording
expiration. One-touch cancellation/timeout/disconnection ends recording without
a synthetic interrupt or restart pulse. Display the continuing-travel limitation
before movement and after cancellation. Keep sliders and bounded positioning
strictly Jog-only in both backend and frontend.

## 0.4.0

Add a per-seat guided calibration panel: optional initial closing, explicit
opening/closing starts and endpoint taps, review, then atomic replacement of
travel times and a fully-closed reference. Saving disarms controls and sends no
extra movement. Keep original controller IDs, saved mapping and direction logic.

Own each guide by its authenticated WebSocket connection and token. A 1-second
renewable lease, 60-second moving-phase cap, 10-minute session cap, phase/revision
fences and original-link/epoch checks reject expired or delayed steps. Other
movement/calibration entry points are blocked while the guide owns the sofa.

Cancellation, browser closure/blur/hidden page, permission loss, Stop, disabled
controls, unload, invalidation and failed release discard draft measurements.
Previous times stay intact until Save. Record time from first held submission
to the endpoint tap received by HA; validate only after release settles.

Treat a normal bounded-frame deadline as an interruption rather than a transport
failure, so a late refresh cannot disarm subsequent one-touch presses.

## 0.3.0

Add one Jog-only estimated-position slider per seat, separate full opening and
closing time calibration, fully-closed reference buttons and explicit restored
estimate confirmation. Calibration/reference changes are local, with controls
off. Persist calibration and last estimates in HA storage by original section.

Track actual software-held intervals for manual taps, group moves and renewable
holds; exclude read/setup and release tail time. Failed movement/release or
reported external use invalidates estimates. Generation checks prevent stale
results from restoring trust. Sliders reject concurrent targets and remain
blocked in One-touch mode. Stop stays available during timed slider actions.

Position plans are bounded by 1–60-second calibration; existing timed move and
hold caps are unchanged. No automatic movement calibration or hardware position
command is introduced. Preserve seat mapping, IDs and saved direction reversal.

## 0.2.2

Add an integration options form for a complete one-to-one physical seat mapping.
Cards show seats left to right, and individual movement buttons use physical
names. Keep protocol section IDs, existing entity IDs and automations unchanged.
Preserve saved direction reversal when mapping changes.

Mapping changes require controls off, reload only this sofa, and need no BLE
connection or settings write. Unconfigured sofas retain numbered labels. Cards
clear selection when the layout changes.

## 0.2.1

Add seat checkboxes, All seats/Clear, and shared Extend/Retract controls. Send
selected seats together in one native mask for jog holds, taps, and one-touch
presses. Freeze the selected group through hold release. Selection alone sends
no command, and empty selection disables movement.

Accept seat lists in existing move/press actions and hold preparation while
preserving single/all calls, entity IDs, direction reversal and global one-touch
interruption. Reject empty, duplicate, mixed-All or unavailable groups.

## 0.2.0

Add an auto-loaded card with real jog press/release and mouse/touch/keyboard
cleanup. One-use, browser-owned tokens, 1-second leases and a 30-second cap
prevent stale holds from restarting. Preserve existing entries and reversal.

Support native one-touch presses based on the user's confirmed global
interruption behavior, including another seat's button. No per-seat running
inference or automatic second press. Neutral Stop, timed moves and held leases
stay jog-only.

Add a Jog/One-touch selector/action: explicitly write register 0x77 once with
controls disabled and verify readback. No automatic mode change at startup.
Enforce device-control permissions for actions and browser hold requests.

## 0.1.1

Saved Reverse directions corrects the user's inverted physical mapping.
Changing it disarms controls and waits for release; no direction-register write.

## 0.1.0

Independent GS standard-SF integration with read-only status, opt-in jog taps,
connection/mode sensors, neutral Stop and HA Bluetooth routing.
