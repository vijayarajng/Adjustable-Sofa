// Tests for the Quick controls card in a simulated browser.
// Run:  cd tests && npm install && npm test
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { JSDOM } from "jsdom";

const here = dirname(fileURLToPath(import.meta.url));
const source = readFileSync(
  join(here, "..", "custom_components", "adjustable_sofa", "frontend", "adjustable-sofa-card.js"),
  "utf8",
);

function load() {
  const dom = new JSDOM("<!doctype html><body></body>", { runScripts: "outside-only" });
  dom.window.eval(source);
  return dom.window;
}

const flush = () => new Promise((resolve) => setTimeout(resolve, 0));

// Objects created inside the simulated browser come from another JS realm, which makes
// strict deep equality fail on prototypes. Compare plain JSON data instead.
const same = (actual, expected) =>
  assert.deepStrictEqual(JSON.parse(JSON.stringify(actual)), expected);

const THREE = {
  motion_entity: "switch.sofa_connection",
  all_seats_entity: "cover.sofa_all_seats",
  section_count: 3,
  seats: [
    { section: "1", name: "Left", position: "left", entity_id: "cover.sofa_left" },
    { section: "2", name: "Middle", position: "middle", entity_id: "cover.sofa_middle" },
    { section: "3", name: "Right", position: "right", entity_id: "cover.sofa_right" },
  ],
};

const FAVORITES = [0, 55, 90, 100];

function cover(state, position, favorites = FAVORITES) {
  const attributes = {};
  if (position !== undefined) attributes.current_position = position;
  if (favorites !== undefined) attributes.favorite_positions = favorites;
  return { state, attributes };
}

function makeHass(info, states, options = {}) {
  const hass = {
    calls: [],
    ws: [],
    states,
    async callWS(message) {
      hass.ws.push(message);
      if (options.wsError) throw new Error(options.wsError);
      return info;
    },
    async callService(domain, service, data) {
      hass.calls.push([domain, service, data]);
      if (options.serviceError) throw new Error(options.serviceError);
    },
  };
  return hass;
}

const DEFAULT_STATES = () => ({
  "switch.sofa_connection": { state: "off", attributes: {} },
  "cover.sofa_all_seats": cover("open", 55),
  "cover.sofa_left": cover("open", 0),
  "cover.sofa_middle": cover("open", 90),
  "cover.sofa_right": cover("open", 100),
});

async function mount(window, config, hass) {
  const card = window.document.createElement("adjustable-sofa-quick-card");
  window.document.body.append(card);
  card.setConfig({ device_id: "dev1", ...config });
  card.hass = hass;
  await flush();
  return card;
}

const blocks = (card) => [...card.shadowRoot.querySelectorAll(".block")];
const titles = (card) => blocks(card).map((b) => b.querySelector(".title").textContent);
const seatsToggle = (card) => card.shadowRoot.querySelector("button.seats");
const buttonByText = (root, text) => [...root.querySelectorAll("button")].find((b) => b.textContent.trim() === text);

test("preset normalization", () => {
  const { AdjustableSofaQuickPresets: presets } = load();
  same(presets(undefined), [0, 25, 75, 100]);
  same(presets(null), [0, 25, 75, 100]);
  same(presets([25, "75", 25, 101, -1, 12.5, "x", ""]), [25, 75]);
  same(presets([]), [0, 25, 75, 100]);
  same(presets([1, 2, 3, 4, 5, 6, 7, 8]), [1, 2, 3, 4, 5, 6]);
});

test("both cards and picker entries are registered", () => {
  const window = load();
  assert.ok(window.customElements.get("adjustable-sofa-card"));
  assert.ok(window.customElements.get("adjustable-sofa-quick-card"));
  assert.ok(window.customElements.get("adjustable-sofa-quick-card-editor"));
  const types = window.customCards.map((card) => card.type);
  same(types.sort(), ["adjustable-sofa-card", "adjustable-sofa-quick-card"]);
});

test("asks the integration for the sofa's entities", async () => {
  const window = load();
  const hass = makeHass(THREE, DEFAULT_STATES());
  await mount(window, {}, hass);
  same(hass.ws, [{ type: "adjustable_sofa/hold", device_id: "dev1", action: "info" }]);
});

test("three-seat sofa renders all seats plus every seat in order", async () => {
  const window = load();
  const card = await mount(window, {}, makeHass(THREE, DEFAULT_STATES()));
  same(titles(card), ["All seats", "Left", "Middle", "Right"]);
  for (const block of blocks(card)) {
    const labels = [...block.querySelectorAll(".presets button")].map((b) => b.textContent);
    same(labels, ["0%", "55%", "90%", "100%"]);
  }
});

test("custom title and presets", async () => {
  const window = load();
  const card = await mount(window, { name: "Whole sofa", presets: [25, 75] }, makeHass(THREE, DEFAULT_STATES()));
  assert.equal(titles(card)[0], "Whole sofa");
  const labels = [...blocks(card)[0].querySelectorAll(".presets button")].map((b) => b.textContent);
  same(labels, ["25%", "75%"]);
});

test("preset buttons call cover.set_cover_position on the right entity", async () => {
  const window = load();
  const hass = makeHass(THREE, DEFAULT_STATES());
  const card = await mount(window, {}, hass);
  const [all, , middle] = blocks(card);
  buttonByText(all, "0%").click();
  buttonByText(middle, "55%").click();
  await flush();
  same(hass.calls, [
    ["cover", "set_cover_position", { entity_id: "cover.sofa_all_seats", position: 0 }],
    ["cover", "set_cover_position", { entity_id: "cover.sofa_middle", position: 55 }],
  ]);
});

test("Open, Stop and Close call the cover services", async () => {
  const window = load();
  const hass = makeHass(THREE, DEFAULT_STATES());
  const card = await mount(window, {}, hass);
  const right = blocks(card)[3];
  buttonByText(right, "Open").click();
  buttonByText(right, "Stop").click();
  buttonByText(right, "Close").click();
  await flush();
  same(hass.calls, [
    ["cover", "open_cover", { entity_id: "cover.sofa_right" }],
    ["cover", "stop_cover", { entity_id: "cover.sofa_right" }],
    ["cover", "close_cover", { entity_id: "cover.sofa_right" }],
  ]);
});

test("shows position, highlights the matching preset, and reports movement", async () => {
  const window = load();
  const states = DEFAULT_STATES();
  const hass = makeHass(THREE, states);
  const card = await mount(window, {}, hass);
  let [all, left] = blocks(card);
  assert.equal(all.querySelector(".state").textContent, "Open • 55%");
  assert.ok(buttonByText(all, "55%").classList.contains("active"));
  assert.ok(!buttonByText(all, "0%").classList.contains("active"));
  assert.ok(buttonByText(left, "0%").classList.contains("active"));

  states["cover.sofa_all_seats"] = cover("opening", 60);
  card.hass = { ...hass, states };
  [all] = blocks(card);
  assert.equal(all.querySelector(".state").textContent, "Opening • 60%");
  assert.ok(!buttonByText(all, "55%").classList.contains("active"));

  states["cover.sofa_all_seats"] = cover("open");
  card.hass = { ...hass, states };
  assert.equal(blocks(card)[0].querySelector(".state").textContent, "Open");

  states["cover.sofa_all_seats"] = cover("unknown");
  card.hass = { ...hass, states };
  assert.equal(blocks(card)[0].querySelector(".state").textContent, "Position unknown");
});

test("unavailable covers disable their controls", async () => {
  const window = load();
  const states = DEFAULT_STATES();
  states["cover.sofa_left"] = cover("unavailable");
  const card = await mount(window, {}, makeHass(THREE, states));
  const left = blocks(card)[1];
  assert.equal(left.querySelector(".state").textContent, "Unavailable");
  assert.ok([...left.querySelectorAll("button")].filter((b) => !b.classList.contains("head")).every((b) => b.disabled));
  assert.ok(![...blocks(card)[0].querySelectorAll("button")].some((b) => b.disabled));
});

test("connection pill sits in the header and reflects and toggles the switch", async () => {
  const window = load();
  const states = DEFAULT_STATES();
  const hass = makeHass(THREE, states);
  const card = await mount(window, {}, hass);
  const connection = () => card.shadowRoot.querySelector(".header .extras button.pill.connection");
  assert.ok(connection(), "the pill is in the main header");
  assert.equal(connection().textContent, "Connection · Off");
  assert.equal(connection().getAttribute("aria-label"), "Connection off");
  assert.equal(connection().getAttribute("aria-pressed"), "false");
  assert.ok(!connection().classList.contains("active"));
  connection().click();
  await flush();

  states["switch.sofa_connection"] = { state: "on", attributes: { connection_state: "connected" } };
  card.hass = { ...hass, states };
  assert.equal(connection().textContent, "Connection · On");
  assert.equal(connection().getAttribute("aria-pressed"), "true");
  assert.ok(connection().classList.contains("active"));
  connection().click();
  await flush();

  states["switch.sofa_connection"] = { state: "on", attributes: { connection_state: "connecting" } };
  card.hass = { ...hass, states };
  assert.equal(connection().textContent, "Connection · Connecting…");

  states["switch.sofa_connection"] = { state: "unavailable", attributes: {} };
  card.hass = { ...hass, states };
  assert.equal(connection().textContent, "Connection · Unavailable");
  assert.equal(connection().disabled, true);

  same(hass.calls, [
    ["switch", "turn_on", { entity_id: "switch.sofa_connection" }],
    ["switch", "turn_off", { entity_id: "switch.sofa_connection" }],
  ]);
});

test("main card is a compact header, one preset row and one action row, with no bottom toolbar", async () => {
  const window = load();
  const card = await mount(window, {}, makeHass(THREE, DEFAULT_STATES()));
  const content = card.shadowRoot.getElementById("content");
  assert.equal(card.shadowRoot.querySelector(".toolbar"), null);
  const main = content.querySelector(".block");
  same([...main.children].map((el) => el.className), ["header", "presets", "actions"]);
  const header = main.querySelector(".header");
  same([...header.children].map((el) => el.className), ["head", "extras"]);
  const head = header.querySelector(".head");
  assert.equal(head.querySelector(".icon-tile ha-icon").getAttribute("icon"), "mdi:sofa");
  assert.equal(head.querySelector(".title").textContent, "All seats");
  assert.equal(head.querySelector(".state").textContent, "Open • 55%");
  same([...header.querySelectorAll(".extras button")].map((b) => b.className.split(" ")[0]), ["pill", "seats"]);
  same([...main.querySelectorAll(".actions button")].map((b) => b.textContent), ["Open", "Stop", "Close"]);
  // Everything after the main block lives in the pop-up, not on the card.
  same([...content.children].map((el) => el.className), ["block"]);
});

test("the seats button is icon-only with an accessible name and expanded state", async () => {
  const window = load();
  const card = await mount(window, {}, makeHass(THREE, DEFAULT_STATES()));
  const toggle = seatsToggle(card);
  assert.equal(toggle.textContent, "");
  assert.equal(toggle.querySelector("ha-icon").getAttribute("icon"), "mdi:seat-outline");
  assert.equal(toggle.getAttribute("aria-label"), "Individual seats");
  assert.equal(toggle.getAttribute("aria-haspopup"), "dialog");
  assert.equal(toggle.getAttribute("aria-expanded"), "false");
  toggle.click();
  assert.equal(toggle.getAttribute("aria-expanded"), "true");
  assert.ok(toggle.classList.contains("active"));
});

test("card styling uses only theme variables, with no colours of its own", () => {
  const window = load();
  const card = window.document.createElement("adjustable-sofa-quick-card");
  const css = card.shadowRoot.querySelector("style").textContent;
  // The pop-up backdrop may dim with a neutral fallback; nothing else may set a colour.
  // Relative colours may only re-weight a theme variable, and the @supports probe is not painted.
  const relative = /rgb\(from var\(--[a-z-]+(,var\(--[a-z-]+\))?\) calc\(r \* [\d.]+\) calc\(g \* [\d.]+\) calc\(b \* [\d.]+\) \/ \d+%\)/g;
  const withoutScrim = css
    .replace(/\.scrim\{[^}]*\}/, "")
    .replace(/@supports \(background:rgb\(from red [^)]*\)[^)]*\)\)/g, "")
    .replace(relative, "");
  assert.doesNotMatch(withoutScrim, /#[0-9a-f]{3,8}\b|rgba?\(|hsla?\(|gradient/i);
  // Mixing is only allowed between theme variables and transparency.
  for (const mix of withoutScrim.match(/color-mix\([^;}]*\)/g) || []) {
    assert.match(mix, /^color-mix\(in srgb,var\(--[a-z-]+\) \d+%,transparent\)$/, mix);
  }
  // Blur is only for the pop-up surface, like Bubble Card; the card itself never blurs.
  const blurred = [...css.matchAll(/([^{}]+)\{[^}]*backdrop-filter/g)].map((m) => m[1].trim());
  same(blurred, [".dialog"]);
});

test("pop-up surface is Bubble Card's: theme card colour at 88% over a 10px blur, with no solid base", () => {
  const window = load();
  const css = window.document.createElement("adjustable-sofa-quick-card").shadowRoot.querySelector("style").textContent;
  const surfaces = [...css.matchAll(/\.dialog\{([^}]*)\}/g)].map((m) => m[1]);
  const backgrounds = surfaces.flatMap((rule) => [...rule.matchAll(/(?:^|;)background(?:-color|-image)?:([^;]*)/g)].map((m) => m[1]));
  same(backgrounds, [
    "var(--bubble-pop-up-main-background-color,var(--ha-card-background,var(--card-background-color)))",
    "var(--bubble-pop-up-main-background-color,rgb(from var(--ha-card-background,var(--card-background-color)) calc(r * 1.02) calc(g * 1.02) calc(b * 1.02) / 88%))",
  ]);
  // Older versions painted an opaque page colour under the card colour, which hid the theme's translucency.
  assert.doesNotMatch(surfaces.join(";"), /--primary-background-color|linear-gradient|box-shadow:inset/);
  assert.match(css, /@supports \(background:rgb\(from red calc\(r \* 1\.02\) g b \/ 88%\)\)\{\.dialog\{background:/);
  assert.match(surfaces[0], /backdrop-filter:blur\(10px\)/);
  // The scrim is a <dialog>; its own background must replace the browser's opaque Canvas default.
  assert.match(css, /\.scrim\{[^}]*background:var\(--mdc-dialog-scrim-color,/);
  assert.match(css, /\.scrim::backdrop\{background:transparent\}/);
});

test("buttons, icon tiles and the card body use Bubble Card's theme variable chains", () => {
  const window = load();
  const css = window.document.createElement("adjustable-sofa-quick-card").shadowRoot.querySelector("style").textContent;
  assert.match(css, /--sofa-button-background:var\(--bubble-sub-button-background-color,var\(--bubble-icon-background-color,var\(--bubble-secondary-background-color,var\(--card-background-color,var\(--ha-card-background\)\)\)\)\)/);
  assert.match(css, /--sofa-icon-background:var\(--bubble-icon-background-color,var\(--bubble-secondary-background-color,var\(--card-background-color,var\(--ha-card-background\)\)\)\)/);
  assert.match(css, /--sofa-body-background:var\(--bubble-main-background-color,var\(--background-color-2,var\(--secondary-background-color\)\)\)/);
  assert.match(css, /--sofa-icon-color:var\(--bubble-accent-color,/);
  assert.match(css, /(^|\})button\{[^}]*background:var\(--sofa-button-background\)/);
  assert.match(css, /\.icon-tile\{[^}]*background:var\(--sofa-icon-background\);color:var\(--sofa-icon-color\)/);
  assert.match(css, /ha-card\{[^}]*background:var\(--sofa-body-background\)/);
  // The old flat fill made every button an opaque input colour regardless of the theme's card colour.
  assert.doesNotMatch(css, /--input-fill-color/);
  // The pressed preset and Connected pill still use the theme's primary colour.
  assert.match(css, /button\.active\{background:var\(--primary-color\);color:var\(--text-primary-color\)\}/);
});

test("text follows the theme's typography variables with Bubble Card's sizes as defaults", () => {
  const window = load();
  const css = window.document.createElement("adjustable-sofa-quick-card").shadowRoot.querySelector("style").textContent;
  assert.match(css, /:host\{[^}]*font-family:var\(--ha-font-family-body,/);
  assert.match(css, /--sofa-font-size-small:var\(--ha-font-size-s,12px\)/);
  assert.match(css, /--sofa-font-size-name:calc\(var\(--sofa-font-size-small\) \+ 1px\)/);
  assert.match(css, /\.title\{[^}]*font-size:var\(--sofa-font-size-name\)/);
  assert.match(css, /\.state\{[^}]*font-size:var\(--sofa-font-size-small\)/);
  assert.match(css, /(^|\})button\{[^}]*font-size:var\(--sofa-font-size-small\)[^}]*min-height:36px/);
  assert.match(css, /\.dialog-head h3\{[^}]*font-size:var\(--sofa-font-size-name\)/);
  // No Quick card text size is a bare pixel value.
  assert.doesNotMatch(css, /font-size:\d/);
});

test("individual seats open in a modal pop-up and start closed", async () => {
  const window = load();
  const card = await mount(window, {}, makeHass(THREE, DEFAULT_STATES()));
  const scrim = card.shadowRoot.querySelector(".scrim");
  const toggle = seatsToggle(card);
  assert.equal(scrim.hidden, true);
  assert.equal(toggle.getAttribute("aria-expanded"), "false");
  toggle.click();
  assert.equal(scrim.hidden, false);
  assert.equal(toggle.getAttribute("aria-expanded"), "true");
  assert.equal(scrim.tagName, "DIALOG");
  assert.equal(scrim.getAttribute("aria-modal"), "true");
  assert.ok(scrim.hasAttribute("open"));
  const dialog = scrim.querySelector(".dialog");
  assert.equal(dialog.querySelector("h3").textContent, "Individual seats");
  assert.deepEqual([...dialog.querySelectorAll(".title")].map((t) => t.textContent), ["Left", "Middle", "Right"]);
});

test("the pop-up looks like Bubble Card's: title pill, round close, one panel per seat", async () => {
  const window = load();
  const card = await mount(window, {}, makeHass(THREE, DEFAULT_STATES()));
  seatsToggle(card).click();
  const dialog = card.shadowRoot.querySelector(".scrim .dialog");
  const head = dialog.querySelector(".dialog-head");
  same([...head.children].map((el) => el.className), ["handle", "title-pill", "close"]);
  const pill = head.querySelector(".title-pill");
  assert.equal(pill.querySelector(".icon-tile ha-icon").getAttribute("icon"), "mdi:seat-outline");
  assert.equal(pill.querySelector("h3").textContent, "Individual seats");
  assert.equal(head.querySelector(".close").getAttribute("aria-label"), "Close individual seats");
  assert.equal(dialog.querySelectorAll(".connection").length, 0, "no Connection pill in the pop-up");
  const panels = [...dialog.querySelectorAll(".block")];
  same(panels.map((b) => b.querySelector(".title").textContent), ["Left", "Middle", "Right"]);
  for (const panel of panels) {
    assert.ok(panel.querySelector(".icon-tile ha-icon"));
    assert.match(panel.querySelector(".state").textContent, /^Open \u2022 \d+%$/);
    same(presetLabels(panel), ["0%", "55%", "90%", "100%"]);
    same([...panel.querySelectorAll(".actions button")].map((b) => b.textContent.trim()), ["Open", "Stop", "Close"]);
    for (const button of panel.querySelectorAll(".actions button")) assert.ok(button.querySelector("ha-icon"));
  }
});

test("the pop-up is a centred dialog on large screens and a bottom sheet on small ones", () => {
  const window = load();
  const css = window.document.createElement("adjustable-sofa-quick-card").shadowRoot.querySelector("style").textContent;
  assert.match(css, /\.scrim\{[^}]*align-items:center;justify-content:center/);
  const small = css.slice(css.indexOf("@media (max-width:600px)"));
  assert.match(small, /\.scrim\{align-items:flex-end;padding:0\}/);
  assert.match(small, /\.dialog\{width:100%;max-height:85vh/);
});

test("the pop-up closes with its close button, Escape, or a backdrop tap", async () => {
  const window = load();
  const card = await mount(window, {}, makeHass(THREE, DEFAULT_STATES()));
  const scrim = card.shadowRoot.querySelector(".scrim");
  const toggle = seatsToggle(card);
  toggle.click();
  scrim.querySelector(".close").click();
  assert.equal(scrim.hidden, true);
  assert.equal(toggle.getAttribute("aria-expanded"), "false");

  toggle.click();
  scrim.dispatchEvent(new window.KeyboardEvent("keydown", { key: "Escape" }));
  assert.equal(scrim.hidden, true);

  toggle.click();
  scrim.querySelector(".dialog").click();
  assert.equal(scrim.hidden, false, "taps inside the dialog must not close it");
  scrim.click();
  assert.equal(scrim.hidden, true);
});

test("the toggle button closes the pop-up it opened", async () => {
  const window = load();
  const card = await mount(window, {}, makeHass(THREE, DEFAULT_STATES()));
  const scrim = card.shadowRoot.querySelector(".scrim");
  const toggle = seatsToggle(card);
  toggle.click();
  assert.equal(scrim.hidden, false);
  toggle.click();
  assert.equal(scrim.hidden, true);
});

test("focus moves into the pop-up on open and returns to the toggle on close", async () => {
  const window = load();
  const card = await mount(window, {}, makeHass(THREE, DEFAULT_STATES()));
  const toggle = seatsToggle(card);
  toggle.click();
  assert.equal(card.shadowRoot.activeElement.getAttribute("aria-label"), "Close individual seats");
  card.shadowRoot.querySelector(".scrim").querySelector(".close").click();
  assert.equal(card.shadowRoot.activeElement, toggle);
});

test("Tab keeps keyboard focus inside the pop-up", async () => {
  const window = load();
  const card = await mount(window, {}, makeHass(THREE, DEFAULT_STATES()));
  const scrim = card.shadowRoot.querySelector(".scrim");
  seatsToggle(card).click();
  const items = [...scrim.querySelectorAll("button:not([disabled])")];
  items.at(-1).focus();
  scrim.dispatchEvent(new window.KeyboardEvent("keydown", { key: "Tab" }));
  assert.equal(card.shadowRoot.activeElement, items[0]);
  scrim.dispatchEvent(new window.KeyboardEvent("keydown", { key: "Tab", shiftKey: true }));
  assert.equal(card.shadowRoot.activeElement, items.at(-1));
});

test("seat controls inside the pop-up still act on and reflect their covers", async () => {
  const window = load();
  const states = DEFAULT_STATES();
  const hass = makeHass(THREE, states);
  const card = await mount(window, {}, hass);
  seatsToggle(card).click();
  const middle = card.shadowRoot.querySelectorAll(".scrim .block")[1];
  buttonByText(middle, "55%").click();
  await flush();
  same(hass.calls, [["cover", "set_cover_position", { entity_id: "cover.sofa_middle", position: 55 }]]);

  states["cover.sofa_middle"] = cover("open", 55);
  card.hass = { ...hass, states };
  assert.equal(middle.querySelector(".state").textContent, "Open • 55%");
  assert.ok(buttonByText(middle, "55%").classList.contains("active"));
});

test("the pop-up is closed after changing the device", async () => {
  const window = load();
  const card = await mount(window, {}, makeHass(THREE, DEFAULT_STATES()));
  seatsToggle(card).click();
  card.setConfig({ device_id: "dev2" });
  await flush();
  const scrims = card.shadowRoot.querySelectorAll(".scrim");
  assert.equal(scrims.length, 1, "exactly one pop-up after reloading");
  assert.equal(scrims[0].hidden, true);
});

test("show_seats false removes the seats section", async () => {
  const window = load();
  const card = await mount(window, { show_seats: false }, makeHass(THREE, DEFAULT_STATES()));
  same(titles(card), ["All seats"]);
  assert.equal(seatsToggle(card), null);
});

test("one-seat sofa uses its seat as the main control with no seats section", async () => {
  const window = load();
  const info = {
    motion_entity: "switch.sofa_connection",
    all_seats_entity: null,
    seats: [{ section: "1", name: "Seat", entity_id: "cover.sofa_single" }],
  };
  const states = { ...DEFAULT_STATES(), "cover.sofa_single": cover("open", 90) };
  const card = await mount(window, {}, makeHass(info, states));
  same(titles(card), ["Seat"]);
  assert.equal(seatsToggle(card), null);
});

test("uncalibrated sofa explains what to do", async () => {
  const window = load();
  const info = { motion_entity: "switch.sofa_connection", all_seats_entity: null, seats: [] };
  const card = await mount(window, {}, makeHass(info, DEFAULT_STATES()));
  assert.equal(blocks(card).length, 0);
  assert.match(card.shadowRoot.textContent, /No calibrated seats yet/);
});

test("tapping a title opens more-info for that cover", async () => {
  const window = load();
  const card = await mount(window, {}, makeHass(THREE, DEFAULT_STATES()));
  const seen = [];
  card.addEventListener("hass-more-info", (event) => seen.push(event.detail.entityId));
  blocks(card)[2].querySelector(".head").click();
  same(seen, ["cover.sofa_middle"]);
});

test("a failed action is shown to the user", async () => {
  const window = load();
  const card = await mount(window, {}, makeHass(THREE, DEFAULT_STATES(), { serviceError: "Sofa is busy" }));
  buttonByText(blocks(card)[0], "Open").click();
  await flush();
  const status = card.shadowRoot.getElementById("status");
  assert.equal(status.textContent, "Sofa is busy");
  assert.ok(status.classList.contains("error"));
});

test("a failed lookup shows the error and does not hammer the server", async () => {
  const window = load();
  const hass = makeHass(THREE, DEFAULT_STATES(), { wsError: "You cannot control this sofa." });
  const card = await mount(window, {}, hass);
  assert.equal(card.shadowRoot.getElementById("status").textContent, "You cannot control this sofa.");
  for (let i = 0; i < 5; i += 1) card.hass = { ...hass };
  await flush();
  assert.equal(hass.ws.length, 1);
});

test("changing the device reloads the sofa", async () => {
  const window = load();
  const hass = makeHass(THREE, DEFAULT_STATES());
  const card = await mount(window, {}, hass);
  card.setConfig({ device_id: "dev2" });
  await flush();
  same(hass.ws.map((m) => m.device_id), ["dev1", "dev2"]);
  assert.equal(blocks(card).length, 4);
});

test("no device selected shows guidance and makes no requests", async () => {
  const window = load();
  const hass = makeHass(THREE, DEFAULT_STATES());
  const card = await mount(window, { device_id: "" }, hass);
  assert.equal(card.shadowRoot.getElementById("status").textContent, "Choose a sofa in the card editor.");
  assert.equal(hass.ws.length, 0);
});

test("editor offers no presets field and keeps a YAML presets override", async () => {
  const window = load();
  const editor = window.document.createElement("adjustable-sofa-quick-card-editor");
  window.document.body.append(editor);
  const changes = [];
  editor.addEventListener("config-changed", (event) => changes.push(event.detail.config));
  editor.setConfig({ device_id: "dev1", presets: [10, 20] });
  editor.hass = {};
  const form = editor.querySelector("ha-form");
  same(form.schema.map((field) => field.name), ["device_id", "name", "show_seats"]);
  form.dispatchEvent(new window.CustomEvent("value-changed", { detail: { value: { device_id: "dev2", name: "", show_seats: false } } }));
  same(changes.at(-1), { device_id: "dev2", show_seats: false, presets: [10, 20] });
  form.dispatchEvent(new window.CustomEvent("value-changed", { detail: { value: { device_id: "dev2", name: "Whole sofa", show_seats: true } } }));
  assert.equal(changes.at(-1).name, "Whole sofa");
});

test("stub config has no presets, so favorites apply by default", () => {
  const window = load();
  const stub = window.customElements.get("adjustable-sofa-quick-card").getStubConfig();
  assert.equal("presets" in stub, false);
});

const presetLabels = (block) => [...block.querySelectorAll(".presets button")].map((b) => b.textContent);

test("each cover's presets are its own native favorites", async () => {
  const window = load();
  const states = {
    ...DEFAULT_STATES(),
    "cover.sofa_all_seats": cover("open", 55, [0, 100]),
    "cover.sofa_left": cover("open", 0, [10, 20, 30]),
    "cover.sofa_middle": cover("open", 90, [50]),
  };
  const card = await mount(window, {}, makeHass(THREE, states));
  const [all, left, middle, right] = blocks(card);
  same(presetLabels(all), ["0%", "100%"]);
  same(presetLabels(left), ["10%", "20%", "30%"]);
  same(presetLabels(middle), ["50%"]);
  same(presetLabels(right), ["0%", "55%", "90%", "100%"]);
});

test("covers without usable favorites fall back to Home Assistant's defaults", async () => {
  const window = load();
  const states = {
    ...DEFAULT_STATES(),
    "cover.sofa_all_seats": { state: "open", attributes: { current_position: 55 } },
    "cover.sofa_left": cover("open", 0, null),
    "cover.sofa_middle": cover("open", 90, []),
    "cover.sofa_right": cover("open", 100, ["x", "50", null]),
  };
  const card = await mount(window, {}, makeHass(THREE, states));
  for (const block of blocks(card)) same(presetLabels(block), ["0%", "25%", "75%", "100%"]);
});

test("a presets list in the card config overrides the covers' favorites", async () => {
  const window = load();
  const card = await mount(window, { presets: [5, 95] }, makeHass(THREE, DEFAULT_STATES()));
  for (const block of blocks(card)) same(presetLabels(block), ["5%", "95%"]);
});

test("changing favorites in Home Assistant updates the buttons live", async () => {
  const window = load();
  const states = DEFAULT_STATES();
  const hass = makeHass(THREE, states);
  const card = await mount(window, {}, hass);
  same(presetLabels(blocks(card)[1]), ["0%", "55%", "90%", "100%"]);

  states["cover.sofa_left"] = cover("open", 20, [20, 40]);
  card.hass = { ...hass, states };
  const left = blocks(card)[1];
  same(presetLabels(left), ["20%", "40%"]);
  assert.ok(buttonByText(left, "20%").classList.contains("active"));
  buttonByText(left, "40%").click();
  await flush();
  same(hass.calls, [["cover", "set_cover_position", { entity_id: "cover.sofa_left", position: 40 }]]);
});

test("the seats pop-up stays open when favorites change underneath it", async () => {
  const window = load();
  const states = DEFAULT_STATES();
  const hass = makeHass(THREE, states);
  const card = await mount(window, {}, hass);
  seatsToggle(card).click();
  states["cover.sofa_right"] = cover("open", 100, [100]);
  card.hass = { ...hass, states };
  const scrims = card.shadowRoot.querySelectorAll(".scrim");
  assert.equal(scrims.length, 1);
  assert.equal(scrims[0].hidden, false);
  same(presetLabels(scrims[0].querySelectorAll(".block")[2]), ["100%"]);
});

test("seats without their own favorites use the All seats favorites", async () => {
  const window = load();
  const states = {
    ...DEFAULT_STATES(),
    "cover.sofa_all_seats": cover("open", 55, [0, 40, 90, 100]),
    "cover.sofa_left": { state: "open", attributes: { current_position: 0 } },
    "cover.sofa_middle": cover("open", 90, null),
    "cover.sofa_right": cover("open", 100, [10, 20]),
  };
  const card = await mount(window, {}, makeHass(THREE, states));
  const [all, left, middle, right] = blocks(card);
  same(presetLabels(all), ["0%", "40%", "90%", "100%"]);
  same(presetLabels(left), ["0%", "40%", "90%", "100%"]);
  same(presetLabels(middle), ["0%", "40%", "90%", "100%"]);
  same(presetLabels(right), ["10%", "20%"]);
});

test("favorites are read like Home Assistant: any count, non-whole values, clamped", async () => {
  const window = load();
  const { AdjustableSofaFavoritePresets: read } = window;
  same(read([0, 12.5, 40, 40, 150, -3, "x"]), [0, 12.5, 40, 100]);
  same(read([]), null);
  same(read(undefined), null);
  const states = { ...DEFAULT_STATES(), "cover.sofa_all_seats": cover("open", 55, [0, 10, 20, 30, 40, 50, 60, 70]) };
  const card = await mount(window, { show_seats: false }, makeHass(THREE, states));
  const row = blocks(card)[0].querySelector(".presets");
  same(presetLabels(blocks(card)[0]), ["0%", "10%", "20%", "30%", "40%", "50%", "60%", "70%"]);
  assert.equal(row.style.getPropertyValue("--preset-columns"), "4");
});

test("the browser's own Escape handling on the dialog keeps the card in step", async () => {
  const window = load();
  const card = await mount(window, {}, makeHass(THREE, DEFAULT_STATES()));
  const scrim = card.shadowRoot.querySelector(".scrim");
  const toggle = seatsToggle(card);
  toggle.click();
  const cancel = new window.Event("cancel", { cancelable: true });
  scrim.dispatchEvent(cancel);
  assert.equal(cancel.defaultPrevented, true);
  assert.equal(scrim.hidden, true);
  assert.equal(toggle.getAttribute("aria-expanded"), "false");
});

test("opening more-info from the pop-up closes the pop-up first", async () => {
  const window = load();
  const card = await mount(window, {}, makeHass(THREE, DEFAULT_STATES()));
  const seen = [];
  card.addEventListener("hass-more-info", (event) => seen.push(event.detail.entityId));
  seatsToggle(card).click();
  const scrim = card.shadowRoot.querySelector(".scrim");
  scrim.querySelectorAll(".block")[0].querySelector(".head").click();
  same(seen, ["cover.sofa_left"]);
  assert.equal(scrim.hidden, true);
});

test("pop-up seats use the same compact layout, without a Connection pill", async () => {
  const window = load();
  const card = await mount(window, {}, makeHass(THREE, DEFAULT_STATES()));
  seatsToggle(card).click();
  const scrim = card.shadowRoot.querySelector(".scrim");
  const sheet = scrim.querySelector(".dialog > .sheet");
  assert.ok(sheet, "the theme's card background sits on a solid base layer");
  assert.ok(sheet.querySelector(".dialog-head .handle"), "drag handle for the bottom sheet");
  const seats = [...sheet.querySelectorAll(".block")];
  same(seats.map((b) => b.querySelector(".title").textContent), ["Left", "Middle", "Right"]);
  for (const seat of seats) {
    same([...seat.children].map((el) => el.className), ["header", "presets", "actions"]);
    assert.equal(seat.querySelector(".extras"), null);
    assert.ok(seat.querySelector(".icon-tile ha-icon").getAttribute("icon"));
  }
  assert.equal(seats[2].querySelector(".state").textContent, "Open • 100%");
  assert.equal(card.shadowRoot.querySelectorAll(".pill.connection").length, 1);
});

test("two seats without an All seats cover still get Connection and the seats button", async () => {
  const window = load();
  const info = { ...THREE, all_seats_entity: null, seats: THREE.seats.slice(0, 2) };
  const card = await mount(window, { name: "Loveseat" }, makeHass(info, DEFAULT_STATES()));
  const header = card.shadowRoot.querySelector("#content > .header");
  assert.equal(header.querySelector(".title").textContent, "Loveseat");
  assert.equal(header.querySelector(".head").tagName, "DIV", "no more-info target without a whole-sofa cover");
  assert.ok(header.querySelector(".pill.connection"));
  assert.ok(seatsToggle(card));
  same(titles(card), ["Left", "Middle"]);
});

const popupIcons = (card) =>
  [...card.shadowRoot.querySelectorAll(".sheet .block .icon-tile ha-icon")].map((icon) => icon.getAttribute("icon"));
const headerIcon = (card) => card.shadowRoot.querySelector("#content .icon-tile ha-icon").getAttribute("icon");

test("pop-up seat icons show each seat's position, not one shared icon", async () => {
  const window = load();
  const card = await mount(window, {}, makeHass(THREE, DEFAULT_STATES()));
  same(popupIcons(card), ["mdi:align-horizontal-left", "mdi:align-horizontal-center", "mdi:align-horizontal-right"]);
  // The All seats header keeps the sofa icon.
  assert.equal(headerIcon(card), "mdi:sofa");
});

test("pop-up seat icons follow the position key even when seats are renamed or reordered", async () => {
  const window = load();
  const info = {
    ...THREE,
    section_count: 2,
    seats: [
      { section: "2", name: "Mum", position: "right", entity_id: "cover.sofa_middle" },
      { section: "1", name: "Dad", position: "left", entity_id: "cover.sofa_left" },
    ],
  };
  const card = await mount(window, {}, makeHass(info, DEFAULT_STATES()));
  same(popupIcons(card), ["mdi:align-horizontal-right", "mdi:align-horizontal-left"]);
});

test("four-seat sofas get distinct outer and inner seat icons", async () => {
  const window = load();
  const info = {
    ...THREE,
    section_count: 4,
    seats: [
      { section: "1", name: "Left", position: "left", entity_id: "cover.sofa_left" },
      { section: "2", name: "Middle left", position: "middle_left", entity_id: "cover.sofa_middle" },
      { section: "3", name: "Middle right", position: "middle_right", entity_id: "cover.sofa_right" },
      { section: "4", name: "Right", position: "right", entity_id: "cover.sofa_far_right" },
    ],
  };
  const states = { ...DEFAULT_STATES(), "cover.sofa_far_right": cover("open", 20) };
  const card = await mount(window, {}, makeHass(info, states));
  same(popupIcons(card), ["mdi:dock-left", "mdi:page-layout-sidebar-left", "mdi:page-layout-sidebar-right", "mdi:dock-right"]);
});

test("seats without a known position fall back to the generic seat icon", async () => {
  const window = load();
  const info = {
    ...THREE,
    seats: [
      { section: "1", name: "Seat 1", position: null, entity_id: "cover.sofa_left" },
      { section: "2", name: "Seat 2", entity_id: "cover.sofa_middle" },
      { section: "3", name: "Seat 3", position: "toString", entity_id: "cover.sofa_right" },
    ],
  };
  const card = await mount(window, {}, makeHass(info, DEFAULT_STATES()));
  same(popupIcons(card), ["mdi:seat-outline", "mdi:seat-outline", "mdi:seat-outline"]);
  const { AdjustableSofaSeatIcon: seatIcon } = window;
  assert.equal(seatIcon("middle_left", false), "mdi:seat-outline");
  assert.equal(seatIcon("middle", true), "mdi:seat-outline");
  assert.equal(seatIcon("single", false), "mdi:sofa-single-outline");
});

test("a single-seat sofa keeps the sofa icon on the main card", async () => {
  const window = load();
  const info = {
    motion_entity: "switch.sofa_connection",
    all_seats_entity: null,
    section_count: 1,
    seats: [{ section: "1", name: "Seat", position: "single", entity_id: "cover.sofa_left" }],
  };
  const card = await mount(window, {}, makeHass(info, DEFAULT_STATES()));
  assert.equal(headerIcon(card), "mdi:sofa");
});

// A stand-in for Home Assistant's content area: partial-panel-resolver in the light DOM,
// then a panel whose shadow root holds hui-root, whose shadow root holds the card.
function fakeDashboard(window, left) {
  const rect = (x) => () => ({ left: x, right: 1024, top: 0, bottom: 768, width: 1024 - x, height: 768, x, y: 0 });
  const resolver = window.document.createElement("partial-panel-resolver");
  resolver.style.display = "block";
  resolver.getBoundingClientRect = rect(left);
  const panel = window.document.createElement("ha-panel-lovelace");
  resolver.append(panel);
  const root = window.document.createElement("hui-root");
  root.style.display = "block";
  root.getBoundingClientRect = rect(left);
  panel.attachShadow({ mode: "open" }).append(root);
  const view = root.attachShadow({ mode: "open" });
  window.document.body.append(resolver);
  return {
    view,
    move(x) { resolver.getBoundingClientRect = rect(x); root.getBoundingClientRect = rect(x); },
  };
}

async function mountIn(window, parent, hass) {
  const card = window.document.createElement("adjustable-sofa-quick-card");
  parent.append(card);
  card.setConfig({ device_id: "dev1" });
  card.hass = hass;
  await flush();
  return card;
}

const insetOf = (card) => card.shadowRoot.querySelector(".scrim").style.getPropertyValue("--sofa-content-inset");

test("pop-up centres on the dashboard area beside the sidebar, measured across shadow roots", async () => {
  const window = load();
  const dash = fakeDashboard(window, 256);
  const card = await mountIn(window, dash.view, makeHass(THREE, DEFAULT_STATES()));
  assert.equal(insetOf(card), "");
  seatsToggle(card).click();
  assert.equal(insetOf(card), "256px");
  const css = card.shadowRoot.querySelector("style").textContent;
  assert.match(css, /\.scrim\{[^}]*padding:16px;padding-inline-start:calc\(16px \+ var\(--sofa-content-inset,0px\)\)/);
});

test("pop-up follows the sidebar when it is collapsed and the window resizes", async () => {
  const window = load();
  const dash = fakeDashboard(window, 256);
  const card = await mountIn(window, dash.view, makeHass(THREE, DEFAULT_STATES()));
  seatsToggle(card).click();
  dash.move(56);
  window.dispatchEvent(new window.Event("resize"));
  assert.equal(insetOf(card), "56px");
  // Closed pop-ups stop listening.
  card.shadowRoot.querySelector(".close").click();
  dash.move(0);
  window.dispatchEvent(new window.Event("resize"));
  assert.equal(insetOf(card), "56px");
  // Reopening measures again.
  seatsToggle(card).click();
  assert.equal(insetOf(card), "0px");
});

test("pop-up has no offset without a measurable content area, unless HA publishes --ha-sidebar-width", async () => {
  const window = load();
  const card = await mount(window, {}, makeHass(THREE, DEFAULT_STATES()));
  seatsToggle(card).click();
  assert.equal(insetOf(card), "0px");
  card.shadowRoot.querySelector(".close").click();
  card.style.setProperty("--ha-sidebar-width", "56px");
  seatsToggle(card).click();
  assert.equal(insetOf(card), "56px");
});

test("a content area that has not been laid out yet falls back instead of measuring 0", async () => {
  const window = load();
  const dash = fakeDashboard(window, 256);
  const empty = () => ({ left: 0, right: 0, top: 0, bottom: 0, width: 0, height: 0 });
  const card = await mountIn(window, dash.view, makeHass(THREE, DEFAULT_STATES()));
  for (const host of [window.document.querySelector("partial-panel-resolver"),
    window.document.querySelector("ha-panel-lovelace").shadowRoot.querySelector("hui-root")]) host.getBoundingClientRect = empty;
  // Empty boxes are skipped, so HA's published sidebar width decides.
  card.style.setProperty("--ha-sidebar-width", "256px");
  const { AdjustableSofaContentInset: measure } = window;
  same(measure(card), { inset: 256, box: null });
});

test("the bottom-sheet pop-up on phones gets no sidebar offset", async () => {
  const window = load();
  window.matchMedia = (query) => ({ matches: query.includes("max-width:600px"), media: query });
  const dash = fakeDashboard(window, 256);
  const card = await mountIn(window, dash.view, makeHass(THREE, DEFAULT_STATES()));
  seatsToggle(card).click();
  assert.equal(insetOf(card), "0px");
  const css = card.shadowRoot.querySelector("style").textContent;
  assert.match(css, /@media \(max-width:600px\)[^{]*\{\.scrim\{align-items:flex-end;padding:0\}/);
});

test("the seats button is about a fifth of the card wide, compact on narrow cards", () => {
  const window = load();
  const css = window.document.createElement("adjustable-sofa-quick-card").shadowRoot.querySelector("style").textContent;
  assert.match(css, /\.seats\{[^}]*min-width:56px;width:clamp\(56px,20cqw,120px\)/);
  assert.match(css, /@container \(max-width:260px\)\{[^}]*\}[^@]*\.seats\{width:auto;min-width:44px;padding:0 10px\}/);
});

test("opening the pop-up cannot scroll it: the dialog clips, and focus moves without scrolling", async () => {
  const window = load();
  const card = await mount(window, {}, makeHass(THREE, DEFAULT_STATES()));
  const css = card.shadowRoot.querySelector("style").textContent;
  // A modal <dialog> is a scroll container by default; the sliding sheet would make it scroll.
  assert.match(css, /\.scrim\{[^}]*overflow:hidden;overflow:clip;overscroll-behavior:contain/);
  assert.match(css, /\.dialog\{width:100%;max-height:85vh;max-height:85dvh;/);
  const scrim = card.shadowRoot.querySelector(".scrim");
  // showModal() focuses the full-screen dialog itself, never an off-screen button.
  assert.ok(scrim.hasAttribute("autofocus"));
  assert.equal(scrim.getAttribute("tabindex"), "-1");

  const focusCalls = [];
  const close = scrim.querySelector(".close");
  close.focus = (options) => focusCalls.push(["close", options]);
  const toggle = seatsToggle(card);
  toggle.focus = (options) => focusCalls.push(["seats", options]);
  toggle.click();
  close.click();
  same(focusCalls, [["close", { preventScroll: true }], ["seats", { preventScroll: true }]]);
});

test("the pop-up's layout and sidebar offset are applied before showModal() paints it", async () => {
  const window = load();
  const dash = fakeDashboard(window, 256);
  const card = await mountIn(window, dash.view, makeHass(THREE, DEFAULT_STATES()));
  const scrim = card.shadowRoot.querySelector(".scrim");
  const calls = [];
  scrim.showModal = function showModal() {
    calls.push({ inset: this.style.getPropertyValue("--sofa-content-inset"), hidden: this.hidden });
    this.setAttribute("open", "");
  };
  scrim.close = function close() { this.removeAttribute("open"); };
  seatsToggle(card).click();
  same(calls, [{ inset: "256px", hidden: false }]);
});

test("the bottom sheet gets its zero offset before showModal() too", async () => {
  const window = load();
  window.matchMedia = (query) => ({ matches: query.includes("max-width:600px"), media: query });
  const dash = fakeDashboard(window, 256);
  const card = await mountIn(window, dash.view, makeHass(THREE, DEFAULT_STATES()));
  const scrim = card.shadowRoot.querySelector(".scrim");
  const insets = [];
  scrim.showModal = function showModal() { insets.push(this.style.getPropertyValue("--sofa-content-inset")); this.setAttribute("open", ""); };
  seatsToggle(card).click();
  same(insets, ["0px"]);
});
