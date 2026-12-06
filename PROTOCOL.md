# GS standard SF protocol

Evidence: GS智享生活 WeChat mini-app `wx8c8105006bbb2853`.
Input package SHA256:
`bbedb009d174e9c41ed208aa881157808ebd21aa734846a9d0f1414e57eef931`.
The app's JavaScript was inspected as text, never executed.

The prior read-only live capture through an existing ESPHome proxy confirms
standard-sofa manufacturer data, FF00 service, FF02 write/write-without-response,
FF01 notify/indicate and successful notification subscription. It contains no GS
FF01 identification/mode replies or motor traffic. Its SHA256 is
`65a889ef0a7599bd7ffb6db29c3c45cca75f21273ee52734bd270e8be92a203e`.

## Route and transport

HA manufacturer company ID is `0x4753`. The separate payload starts
`38 4A 5A 3A 27`, followed by section count 1–4 and an optional BLE version.
The original WeChat byte string includes company-ID bytes `53 47` first.
RGB routes 3C/3D, beds 3B, fans 50 and non-SF serials are not admitted.

Inside service `0000ff00-0000-1000-8000-00805f9b34fb`:
write `0000ff02-0000-1000-8000-00805f9b34fb` without response;
subscribe `0000ff01-0000-1000-8000-00805f9b34fb` notifications.
Exactly one service, writer and notifier must match, with the expected properties.
There is no UUID-only fallback to a different device or service.

## Carrier

`AA 95 source destination function command N payload checksum-low checksum-high`

The checksum is the one's complement of the 16-bit sum from source through
payload. It excludes the AA95 prefix. App is 50, host is 10, function is 00.
Reads use command 01; read acknowledgments use 02. State is 20, event is 21.

Only a complete checksum-valid host-to-app, function-zero read acknowledgment
with the current requested address/length and original notifier is accepted.
Fragmented/coalesced packets fail closed. There is no readback reassembly until
live evidence establishes it is needed and how fragments are delimited. The
read carrier has no transaction ID; a delayed duplicate for the same register
on the same connection cannot be distinguished from a newly requested reply.
Freshness is bounded by the pending request and connection, not cryptographically
or by a request counter.

- Identification: address 00, length 20, reply payload 34 bytes including address
  and length. Payload bytes 8–33 pack 13 PN + 16 SN seven-bit characters.
- Mode: address 73, length 07. Mode is payload byte 6: 0 jog, 1 one-touch,
  2 combined, 3 nonstop. No child-lock interpretation is exposed because source
  readback indexes conflict.

## Standard sofa state and release

A ten-byte payload contains sequence, selected-section mask, held-button mask,
a second held byte, a zero position byte, packed events and four zero bytes.
Fold is held bit 01; unfold 02. They cannot be combined. A mask selects one
controller or all configured controllers; sequence increments modulo 256.

The source sends immediately, then nominally every 150 ms. SF masks the packed
fold/unfold event nibble on release, but the event opcode can remain 21. Release
clears all held bits; the standard-sofa tail is 800 ms, then sequence resets.

This component sends the first cleared state immediately instead of waiting
for the app's next timer tick, then refreshes at 150 ms through the release
window. Explicit Stop sends ordinary neutral STATE to all configured sections.
There is no separately verified sofa STOP opcode, measured physical stop delay,
or known radio-loss watchdog guarantee.

The user reports that 0.1.0's Extend and Retract intents operate in the opposite
physical directions on this sofa. Version 0.1.1 adds a persistent local reversal:
with reversal on, Extend uses FOLD (01) and Retract uses UNFOLD (02). With it off,
the original intent mapping remains. Protocol literals and zero-held release/Stop
frames are unchanged. This does not write the sofa's direction register; the
setting applies only after the original gesture has released and motion is disarmed.

Integration-specific limits: native press 250 ms, fixed jog hold 0.1–10 s,
renewable jog hold up to 30 s with a 1 s lease, readback timeout 1.5 s,
backend write timeout 2 s. They are safeguards, not firmware capabilities.
Motion writes are never blindly retried. A pending write settles before release;
cleanup keeps the original client and ignores cancellation intended for the hold.
Queued gestures admitted before Stop/disarm/disconnect cannot run afterward.

## Native one-touch and browser holds (0.2.0)

The user confirmed that a direction press starts one-touch travel and a second
button press interrupts globally, including a button for another seat. The app
uses the same button sender in each mode; firmware interprets the held edges.
This driver reproduces one native press with cleared held state afterward. It
does not infer per-seat movement or generate an automatic second press.
Neutral release is not claimed to stop one-touch travel. The unconditional
neutral Stop action, timed movement and renewable jog holds require mode 0.

The card's hold tokens are prepared once with a 2 s acceptance window. They bind
browser connection, original GATT link, intent and admission epoch. Start consumes
the token; release before start removes it. Renewals cannot create a hold, revive
an expired lease or reuse an older sequence. A 1 s lease and 30 s hard deadline
bound software-held commands; underlying write/clear-state timing still applies.
WebSocket closure, disarm, Stop, reversal and teardown cancel the original hold.

## Explicit mode write (0.2.0)

The MoreSettings source sends host function 0, command 05 (write-no-response),
payload [77, 01, mode]. Mode 0 is jog and 1 one-touch. Readback is still the
address-73/length-7 block, payload byte 6. The app polls on a 300 ms timer.
The component restricts writes to modes 0/1, requires controls disabled, sends
one write, then polls readback up to three times, 300 ms apart. It reports failure
and leaves controls disabled if the target is not confirmed; it never retries
the persistent write. The user must make the change while stationary.

Frozen independent literals:
- Jog: AA9550100005037701001FFF
- One-touch: AA9550100005037701011EFF

These mode writes have not been tested on the sofa by the agent. No mode is
changed automatically at setup, status read or enabling controls. Other registers,
including motor-direction register 73, remain read-only/out of scope.

## Literal requests

| Meaning | Hex |
|---|---|
| Identification | AA95501000010200207CFF |
| Existing mode | AA955010000102730722FF |
| Section 1 fold, sequence 0 | AA95501000200A0001010000000000000073FF |
| Section 1 unfold, sequence 0 | AA95501000200A0001020000000000000072FF |
| Section 1 SF release, sequence 1 | AA95501000210A0101000000000000000072FF |

These are source-derived vectors, not live movement captures. Tests include
synthetic PN/SN and mode replies and label them accordingly.

## Deliberately absent

Memory recall/saving, homing/reset/calibration, direction/alignment/child-lock
configuration, identity/parameter writes, firmware/OTA, cloud/accounts,
optional BLE-module/remote administration, RGB/bed/fan/non-SF routes, position
targets and calibrated feedback. There is no generic raw-command action to
bypass admission. Except for explicit mode writes above, recovered settings are
not written. No settings are written during initialization.

The supplied HA diagnostics confirm connected status, SF identity and decoded
mode 1 (one-touch). The user subsequently reports working controls with reversed
physical directions after resolving the mode gate, confirmed direction correction
in 0.1.1, and global one-touch interruption using the original controls. No raw reply or motor trace
was supplied with that report. Open hardware questions include exact reply/MTU
framing and security details, per-section mapping, release timing and behavior
after a proxy/radio failure. Resolve readback first, then
use separately supervised motion tests; the offline component cannot prove them.

Primary HA references:
- https://developers.home-assistant.io/docs/bluetooth/
- https://developers.home-assistant.io/docs/config_entries_config_flow_handler/
- https://www.home-assistant.io/docs/configuration/troubleshooting/#debug-logs-and-diagnostics


## Arbitrary seat groups (0.2.1)

The existing selected-section byte is a bitmask: seat 1 = 0x01, seat 2 =
0x02, seat 3 = 0x04, seat 4 = 0x08. Seats 1 and 3 therefore use 0x05; all
three seats use 0x07. The card combines the selection into one gesture and
keeps that mask unchanged through held-state refresh and release. It never
loops over individual presses (which could trigger global interruption in
one-touch mode). Group semantics come from static mini-app seat selection
and serialization; simultaneous physical group motion has not been validated
by the agent. No percentage-position command is inferred from the UI slider.

## Software estimated positions (0.3.0)

No target-position byte or percentage opcode is inferred. HA plans a single
seat's Jog STATE/EVENT gesture as abs(target-current)/100 multiplied by that
seat's calibrated opening or closing full-travel time (1–60 seconds). Existing
wire encoding, checksum, selected mask and release behavior are unchanged.

Timing is monotonic, from submission of the first held frame to submission of
the first neutral frame, with neither read latency nor release-tail refreshes
counted as travel. A complete successful release is required before committing
the update. In-flight invalidation is fenced by per-seat generations. Physical
radio delivery, motor reaction time and actual percent/angle remain unmeasured.

## Guided time measurement (0.4.0)

The guide sends only the existing Jog STATE held bits and EVENT release for one
selected controller mask. It never writes a calibration or operation-mode
register. Each phase requires an explicit request and a fresh Jog-mode read;
there is no automatic transition into another movement. The optional initial
close establishes the start point and is not a full-travel measurement.

Opening/closing time is the monotonic interval from first held-frame submission
to the accepted endpoint tap at HA, rounded to 0.1 s and accepted only after
release cleanup succeeds. Draft values are not persisted; Save commits both
measurements together and sets the user-confirmed fully-closed reference.
Session ownership, phase, epoch/link and selected estimate generation are
checked before accepting movement, endpoint taps or Save.

## One-touch time measurement (0.5.0)

The guide captures mode 0 or 1 when admitted. A mode-1 Start sends the existing
short native press (nominally 250 ms), followed by its normal held-bit-clear
release tail. It requires the original BLE link/epoch and a fresh mode-1 reply.
No operation-mode register is written. Recording remains active after the
pulse finishes; time runs from first held submission to the endpoint tap at HA.

Mode-1 endpoints do not cancel the pulse lease, call Stop, emit another native
press or automatically start a new direction. If the pulse is still finishing,
its already-scheduled cleanup completes before validating the measurement.
Cancellation ends recording and clears any in-flight held press normally; it
never synthesizes an interrupt pulse. A 60-second recording timeout likewise
sends no new pulse and cannot establish that physical travel stopped.

One-touch admission invalidates position trust across the sofa. Expected guide
pulses do not re-invalidate their own captured generation; mode changes, external
invalidation and transport failures still fence the session. Sliders retain
their cached and fresh Jog-mode checks.


## Native covers and physical seat labels (0.7.0)

HA cover Open/Close/Set position use the existing single-section Jog target
planner and the same live PositionEstimates data. No wire opcode, checksum,
initialization or target-position register is added. Opening/closing indicators
reflect commanded Jog masks and physical intent after the local reversal map;
they do not establish motor movement or hardware endpoint feedback. Position
percentages commit only after the existing release cleanup succeeds.

Both manual time edits and guided Save update the shared calibration on existing
covers. IDs stay tied to the original section. The physical seat map only labels
and orders controls; HA's existing options flow saves it while disconnected and
idle. No sofa configuration register is changed by mapping or cover creation.


## Saved position continuity and lazy cover connection (0.8.0)

A native cover command performs the same FF00/FF02/FF01 setup, SF identity query,
mode reads and existing Jog timed gesture. Connection and motion use one operation
lane and the same captured epoch/generation fences; no setting write or new wire
opcode is introduced. Stop/Disconnect can cancel setup before a motor frame.

Known percentages survive idle disconnect and are restored as tracking at startup,
assuming no outside movement. Older unconfirmed records with a valid percentage
are migrated to tracking. This is a software assumption, not new position feedback.
Failed/untracked movement and manual calibration changes remain unknown, with no
automatic reference or reconnect-and-retry of an interrupted motor command.


## All seats shared targets (0.9.0)

The planner uses only existing constant-mask Jog STATE holds and their complete
EVENT neutral-release cleanup. All 3 sections start with mask 0x07 when they need
the same direction. After a complete release, still-moving cohorts may use masks
such as 0x06 then 0x04. No mask changes while held, mixed held directions, per-seat
stop opcode, new checksum or native percentage/position command is introduced.

A batch duration is the minimum remaining calibrated travel time for its selected
seats. Successful cleanup commits measured elapsed time to each seat's existing
estimator; remaining cohorts are replanned. Mixed directions close first, open
second. Targets are never assigned as measured positions; sub-0.1-second remnants
stay at their estimate and overshoot is not reverse-corrected automatically.

The request captures all seat generations and one admission epoch, reserves the
sofa across stages and reuses its original link. Every stage reads fresh Jog mode;
every held frame checks the captured generations. Interruptions and failures
prevent continuation, without reconnecting or synthesizing a One-touch interrupt.
These staged group semantics are verified offline only; physical operation remains
unvalidated by the agent. The controller's existing code/codec is used throughout.


## Full timed endpoint references (0.10.0)

Native cover 0%/100% commands use the existing Jog held/release frames for the
full saved closing/opening time, ignoring starting percentage. Unknown positions
are admissible for endpoints, but not intermediate percentages. No hardware
homing opcode, position feedback, automatic time calibration or motor-setting
write is inferred or added.

An endpoint captures calibration generations and becomes unknown when its first
held frame is submitted. Only uninterrupted full calibrated held time plus
successful settled release cleanup records the assumed endpoint. Group runs
accumulate held durations across constant-mask batches; a sub-0.1-second final
remainder is rounded up to the minimum hold. Epoch/generation changes and write/
release failures prevent unfinished references. Completed earlier batches remain
known on a later explicit Stop; transport failures keep existing invalidation rules.

A completed timed stroke is not physical end-stop verification. Outside movement
afterward still cannot be inferred; another full stroke or actual closed reference
is necessary before trusting intermediate timed positioning.


## Configurable endpoint buffers (0.11.0)

Full endpoints add the selected seat's saved opening/closing buffer (0–10 s,
default 0) to its corresponding measured time (1–60 s). All seats uses these
padded durations for its existing constant-mask stages and accumulates actual
held time until each padded full stroke completes. No endpoint reference is
recorded after only the measured portion while the buffer remains unfinished.

Extra time is local state, not a GS motor/calibration setting. Intermediate
percentage calculations and guided measurements continue using unpadded travel
times. Buffer edits preserve calibration/reference and are idle-only; generations
fence plans admitted before a settings change. The same old wire/transport code
is used; planned endpoint holds may reach 70 seconds before cleanup/top-ups.
