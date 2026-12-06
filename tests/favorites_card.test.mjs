// Tests for the Favorite positions section of the main Adjustable Sofa card.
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

const flush = () => new Promise((resolve) => setTimeout(resolve, 0));
const same = (actual, expected) =>
  assert.deepStrictEqual(JSON.parse(JSON.stringify(actual)), expected);

const INFO = {
  motion_entity: "switch.sofa_connection",
  all_seats_entity: "cover.sofa_all_seats",
  mode_entity: "select.sofa_mode",
  section_count: 2,
  config_entry_id: "entry1",
  seats: [
    { section: "1", name: "Left", entity_id: "cover.sofa_left" },
    { section: "2", name: "Right", entity_id: "cover.sofa_right" },
  ],
};

function states(favorites) {
  const attributes = { current_position: 50 };
  if (favorites !== undefined) attributes.favorite_positions = favorites;
  return {
    "switch.sofa_connection": { state: "off", attributes: { section_count: 2 } },
    "cover.sofa_all_seats": { state: "open", attributes },
  };
}

function makeHass(options = {}) {
  const hass = {
    calls: [],
    user: { is_admin: options.admin !== false },
    states: options.states || states([0, 55, 90, 100]),
    async callWS() { return options.info || INFO; },
    async callService(domain, service, data) {
      hass.calls.push([domain, service, data]);
      if (options.serviceError) throw new Error(options.serviceError);
    },
  };
  return hass;
}

async function mount(hass) {
  const dom = new JSDOM("<!doctype html><body></body>", { runScripts: "outside-only" });
  dom.window.eval(source);
  const card = dom.window.document.createElement("adjustable-sofa-card");
  dom.window.document.body.append(card);
  card.setConfig({ device_id: "dev1" });
  card.hass = hass;
  await flush();
  return card;
}

const part = (card, id) => card.shadowRoot.getElementById(id);
const type = (card, text) => {
  const input = part(card, "favorites-input");
  input.value = text;
  input.dispatchEvent(new input.ownerDocument.defaultView.Event("input"));
};

test("shows the All seats cover's current favorites", async () => {
  const card = await mount(makeHass());
  assert.equal(part(card, "favorites-input").value, "0, 55, 90, 100");
  assert.equal(part(card, "favorites-save").disabled, false);
});

test("falls back to Home Assistant's defaults when none are stored", async () => {
  const card = await mount(makeHass({ states: states(undefined) }));
  assert.equal(part(card, "favorites-input").value, "0, 25, 75, 100");
});

test("saving calls set_favorite_positions with the whole numbers entered", async () => {
  const hass = makeHass();
  const card = await mount(hass);
  type(card, "10, 50 50; 90");
  part(card, "favorites-save").click();
  await flush();
  same(hass.calls, [["adjustable_sofa", "set_favorite_positions", { device_id: "dev1", positions: [10, 50, 90] }]]);
  assert.equal(part(card, "favorites-input").value, "10, 50, 90");
  assert.match(part(card, "favorites-status").textContent, /Saved: 10%, 50%, 90%/);
});

test("invalid input disables Save and explains why", async () => {
  const hass = makeHass();
  const card = await mount(hass);
  for (const bad of ["", "abc", "101", "-5", "12.5", "1 2 3 4 5 6 7"]) {
    type(card, bad);
    assert.equal(part(card, "favorites-save").disabled, true, bad);
    assert.notEqual(part(card, "favorites-status").textContent, "", bad);
  }
  part(card, "favorites-save").click();
  await flush();
  same(hass.calls, []);
});

test("only administrators can change favorites", async () => {
  const hass = makeHass({ admin: false });
  const card = await mount(hass);
  assert.equal(part(card, "favorites-input").disabled, true);
  assert.equal(part(card, "favorites-save").disabled, true);
  assert.match(part(card, "favorites-status").textContent, /administrator/i);
  part(card, "favorites-save").click();
  await flush();
  same(hass.calls, []);
});

test("is disabled until the covers exist", async () => {
  const hass = makeHass({ info: { ...INFO, all_seats_entity: null }, states: { "switch.sofa_connection": { state: "off", attributes: {} } } });
  const card = await mount(hass);
  assert.equal(part(card, "favorites-save").disabled, true);
  assert.match(part(card, "favorites-status").textContent, /Calibrate a seat first/);
});

test("a failed save keeps the text and shows the error", async () => {
  const hass = makeHass({ serviceError: "Only administrators can change favorite positions." });
  const card = await mount(hass);
  type(card, "20, 80");
  part(card, "favorites-save").click();
  await flush();
  assert.equal(part(card, "favorites-input").value, "20, 80");
  assert.match(part(card, "error").textContent, /administrators/);
});

test("follows favorites changed elsewhere unless the user is editing", async () => {
  const hass = makeHass();
  const card = await mount(hass);
  hass.states = states([5, 95]);
  card.hass = { ...hass, states: hass.states };
  assert.equal(part(card, "favorites-input").value, "5, 95");
  type(card, "1, 2");
  hass.states = states([7, 70]);
  card.hass = { ...hass, states: hass.states };
  assert.equal(part(card, "favorites-input").value, "1, 2");
});
