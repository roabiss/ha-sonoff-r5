/* Tests of the visual button editor, in jsdom with a fake Home Assistant. */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { JSDOM } from "jsdom";

const SOURCE = readFileSync(
  new URL("../../custom_components/sonoff_r5/frontend/panel.js", import.meta.url), "utf8");

const SAVE_DELAY = 250;
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const settle = () => sleep(10);

const STATES = {
  "light.a": { entity_id: "light.a", attributes: { friendly_name: "Lamp A" } },
  "light.b": { entity_id: "light.b", attributes: { friendly_name: "Lamp B" } },
  "scene.evening": { entity_id: "scene.evening", attributes: { friendly_name: "Evening" } },
  "cover.living": { entity_id: "cover.living", attributes: { friendly_name: "Living blinds", device_class: "blind" } },
  "cover.plain": { entity_id: "cover.plain", attributes: { friendly_name: "Awning" } },
  "cover.garage": { entity_id: "cover.garage", attributes: { friendly_name: "Garage door", device_class: "garage" } },
  "cover.gate": { entity_id: "cover.gate", attributes: { friendly_name: "Front gate", device_class: "gate" } },
};

const SWITCHABLE = ["light", "switch", "fan", "input_boolean", "media_player", "group", "humidifier", "siren"];
const KINDS = {
  toggle: [...SWITCHABLE, "script"],
  turn_on: [...SWITCHABLE, "scene", "script"],
  turn_off: [...SWITCHABLE, "script"],
  brightness_up: ["light"],
  brightness_down: ["light"],
  cover_open: ["cover"],
  cover_close: ["cover"],
  cover_stop: ["cover"],
};

function remote(id, name, mappings = [], buttons = 6) {
  return { subentry_id: id, name, remote_id: `ID${id}`, model: buttons === 6 ? "R5" : "S-MATE2", buttons, mappings };
}

/* A fake Home Assistant: the websocket commands of panel.py and the event bus. */
function fakeServer(remotes) {
  const server = {
    remotes,
    loaded: true,
    calls: [],
    listeners: new Set(),
    subscribed: 0,
    unsubscribed: 0,
    connectionListeners: new Map(),
    hold: null,           // set to a promise to keep the next answers waiting
    failSubscribe: false,
    saved() { return server.calls.filter((call) => call.type === "sonoff_r5/set_button"); },
    press(remoteId, button, type) {
      for (const listener of server.listeners) {
        listener({ data: { remote_id: remoteId, subtype: `button_${button}`, type } });
      }
    },
    reconnect() {
      for (const listener of server.connectionListeners.get("ready") || []) listener();
    },
  };
  server.hass = {
    language: "en",
    states: STATES,
    async callWS(message) {
      const msg = structuredClone(message);   // also out of the page's realm
      server.calls.push(structuredClone(msg));
      if (server.hold) await server.hold;
      if (msg.type === "sonoff_r5/remotes") {
        return structuredClone({
          loaded: server.loaded,
          remotes: server.loaded ? server.remotes : [],
          kinds: KINDS,
          barrier_cover_classes: ["garage", "gate", "door"],
        });
      }
      if (msg.type === "sonoff_r5/set_button") {
        const target = server.remotes.find((r) => r.subentry_id === msg.subentry_id);
        if (!target) throw { code: "not_found", message: "Remote not found" };
        const fresh = Object.entries(msg.actions)
          .filter(([, action]) => action.kind !== "none")
          .map(([press, action]) => ({ button: msg.button, action: press, kind: action.kind, entities: action.entities }));
        target.mappings = [...target.mappings.filter((m) => m.button !== msg.button), ...fresh];
        return structuredClone({ mappings: target.mappings });
      }
      if (msg.type === "sonoff_r5/copy") {
        const source = server.remotes.find((r) => r.subentry_id === msg.from_subentry_id);
        const target = server.remotes.find((r) => r.subentry_id === msg.to_subentry_id);
        target.mappings = structuredClone(source.mappings);
        return structuredClone({ mappings: target.mappings });
      }
      throw { code: "unknown_command", message: msg.type };
    },
    connection: {
      subscribeEvents(listener, eventType) {
        assert.equal(eventType, "sonoff_r5_press");
        server.subscribed += 1;
        if (server.failSubscribe) return Promise.reject(new Error("no events for you"));
        server.listeners.add(listener);
        return Promise.resolve(() => { server.unsubscribed += 1; server.listeners.delete(listener); });
      },
      addEventListener(type, listener) {
        if (!server.connectionListeners.has(type)) server.connectionListeners.set(type, new Set());
        server.connectionListeners.get(type).add(listener);
      },
      removeEventListener(type, listener) {
        (server.connectionListeners.get(type) || new Set()).delete(listener);
      },
    },
  };
  return server;
}

/* Open the page the way Home Assistant does: properties first, then attach. */
async function open(remotes, { url = "http://ha.local/sonoff-r5", wait = true, prepare } = {}) {
  const dom = new JSDOM("<!doctype html><body></body>", { url, runScripts: "outside-only", pretendToBeVisual: true });
  const { window } = dom;
  window.eval(SOURCE);
  window.confirm = () => true;
  const server = fakeServer(remotes);
  if (prepare) prepare(server);
  const panel = window.document.createElement("sonoff-r5-panel");
  panel.hass = server.hass;
  window.document.body.append(panel);
  if (wait) await settle();
  const root = panel.shadowRoot;
  const page = {
    dom, window, server, panel, root,
    all: (selector) => [...root.querySelectorAll(selector)],
    one: (selector) => root.querySelector(selector),
    text: () => root.querySelector(".wrap").textContent,
    key: (button) => root.querySelectorAll(".key")[button - 1],
    card: (press) => root.querySelectorAll(".card")[["short", "double", "hold"].indexOf(press)],
    kind(press, label) {
      const found = [...page.card(press).querySelectorAll(".kind")].find((b) => b.textContent.startsWith(label));
      assert.ok(found, `no action "${label}" on the ${press} card`);
      return found;
    },
    offered: (press) => [...page.card(press).querySelectorAll(".res span")].map((node) => node.textContent),
    pick(press, name) {
      const found = [...page.card(press).querySelectorAll(".res")].find((b) => b.querySelector("span").textContent === name);
      assert.ok(found, `"${name}" is not offered on the ${press} card`);
      found.click();
    },
    status: () => { const node = root.querySelector(".status"); return node ? node.textContent : null; },
    close: () => { panel.remove(); window.close(); },
  };
  return page;
}

const TOGGLE_A = { button: 1, action: "short", kind: "toggle", entities: ["light.a"] };

test("a change is saved after a short delay and reported", async () => {
  const page = await open([remote("r1", "Hall")]);
  page.key(2).click();
  page.kind("short", "Toggle").click();
  assert.equal(page.status(), "Not saved yet");
  page.pick("short", "Lamp B");
  assert.equal(page.server.saved().length, 0);
  await sleep(SAVE_DELAY + 60);
  assert.deepEqual(page.server.saved(), [{
    type: "sonoff_r5/set_button", subentry_id: "r1", button: 2,
    actions: {
      short: { kind: "toggle", entities: ["light.b"] },
      double: { kind: "none", entities: [] },
      hold: { kind: "none", entities: [] },
    },
  }]);
  assert.equal(page.status(), "Saved");
  assert.match(page.key(2).textContent, /Lamp B/);
  page.close();
});

test("opening another button sends the change that was still waiting", async () => {
  const page = await open([remote("r1", "Hall")]);
  page.kind("short", "Toggle").click();
  page.pick("short", "Lamp A");
  page.key(4).click();                        // well inside the delay
  await settle();
  const saved = page.server.saved();
  assert.equal(saved.length, 1);
  assert.equal(saved[0].button, 1);
  assert.deepEqual(saved[0].actions.short, { kind: "toggle", entities: ["light.a"] });
  assert.match(page.one("h2").textContent, /Button 4/);
  assert.equal(page.status(), null);          // "Saved" was about button 1
  await sleep(SAVE_DELAY + 60);
  assert.equal(page.server.saved().length, 1, "it is not sent twice");
  page.close();
});

test("opening another remote sends the change to the remote it was made on", async () => {
  const page = await open([remote("r1", "Hall"), remote("r2", "Kitchen")]);
  page.key(3).click();
  page.kind("hold", "Turn off").click();
  page.pick("hold", "Lamp B");
  page.all(".tab").find((tab) => tab.textContent === "Kitchen").click();
  await settle();
  const saved = page.server.saved();
  assert.equal(saved.length, 1);
  assert.deepEqual([saved[0].subentry_id, saved[0].button], ["r1", 3]);
  assert.equal(page.server.remotes[1].mappings.length, 0);
  page.close();
});

test("leaving the page sends the change that was still waiting", async () => {
  const page = await open([remote("r1", "Hall")]);
  page.kind("double", "Turn on").click();
  page.pick("double", "Evening");
  page.panel.remove();
  await settle();
  const saved = page.server.saved();
  assert.equal(saved.length, 1);
  assert.deepEqual(saved[0].actions.double, { kind: "turn_on", entities: ["scene.evening"] });
  page.window.close();
});

test("removing the last target is not saved, and the page says so", async () => {
  const page = await open([remote("r1", "Hall", [TOGGLE_A])]);
  page.card("short").querySelector(".chip button").click();
  await sleep(SAVE_DELAY + 60);
  assert.equal(page.server.saved().length, 0);
  assert.equal(page.status(), "Not saved yet");
  assert.equal(page.one(".status").classList.contains("wait"), true);
  assert.equal(page.card("short").querySelector(".warn").textContent, "Choose what it controls");
  assert.deepEqual(page.server.remotes[0].mappings, [TOGGLE_A]);
  // completing the button saves it and clears the notice
  page.pick("short", "Lamp B");
  await sleep(SAVE_DELAY + 60);
  assert.equal(page.status(), "Saved");
  assert.deepEqual(page.server.remotes[0].mappings[0].entities, ["light.b"]);
  page.close();
});

test("closing the page before the first answer leaves no subscription", async () => {
  let release;
  const page = await open([remote("r1", "Hall")], {
    wait: false,
    prepare: (server) => { server.hold = new Promise((resolve) => { release = resolve; }); },
  });
  page.panel.remove();                        // the remotes are still loading
  release();
  await settle();
  assert.equal(page.server.subscribed, page.server.unsubscribed);
  assert.equal(page.server.listeners.size, 0);
  page.window.close();
});

test("a page that is never attached does not subscribe", async () => {
  const dom = new JSDOM("<!doctype html><body></body>", { url: "http://ha.local/sonoff-r5", runScripts: "outside-only" });
  dom.window.eval(SOURCE);
  const server = fakeServer([remote("r1", "Hall")]);
  const panel = dom.window.document.createElement("sonoff-r5-panel");
  panel.hass = server.hass;
  await settle();
  assert.equal(server.subscribed, 0);
  dom.window.document.body.append(panel);     // attached later: now it does
  await settle();
  assert.equal(server.listeners.size, 1);
  panel.remove();
  await settle();
  assert.equal(server.listeners.size, 0);
  dom.window.document.body.append(panel);     // and again when it comes back
  await settle();
  assert.equal(server.listeners.size, 1);
  panel.remove();
  dom.window.close();
});

test("a refused subscription is not an unhandled error", async () => {
  const unhandled = [];
  const onUnhandled = (reason) => unhandled.push(reason);
  process.on("unhandledRejection", onUnhandled);
  try {
    const page = await open([remote("r1", "Hall")], { prepare: (server) => { server.failSubscribe = true; } });
    await sleep(30);
    assert.deepEqual(unhandled, []);
    assert.equal(page.all(".key").length, 6);  // the editor itself works
    page.close();
    await sleep(30);
    assert.deepEqual(unhandled, []);
  } finally {
    process.off("unhandledRejection", onUnhandled);
  }
});

test("a press on the real remote lights up the button", async () => {
  const page = await open([remote("r1", "Hall")]);
  page.server.press("IDr1", 5, "double");
  assert.equal(page.key(5).classList.contains("flash"), true);
  assert.match(page.one(".hint").textContent, /Button 5 · double/);
  page.server.press("other", 2, "short");
  assert.equal(page.key(2).classList.contains("flash"), false);
  page.close();
});

test("a remote removed elsewhere disappears when the page is looked at again", async () => {
  const page = await open([remote("r1", "Hall", [TOGGLE_A]), remote("r2", "Kitchen")], {
    url: "http://ha.local/sonoff-r5?remote=r2",
  });
  assert.equal(page.one(".tab.on").textContent, "Kitchen");
  page.server.remotes.pop();                  // deleted in another tab
  await sleep(1050);                          // refreshes are at least 1 s apart
  page.window.dispatchEvent(new page.window.Event("focus"));
  await settle();
  assert.equal(page.all(".tab").length, 0);
  assert.equal(page.status(), "The remote that was open has been removed.");
  assert.match(page.key(1).textContent, /Lamp A/);   // the one that is left
  page.close();
});

test("saving to a remote that is gone refreshes the list", async () => {
  const page = await open([remote("r1", "Hall"), remote("r2", "Kitchen")]);
  page.server.remotes.shift();
  page.kind("short", "Toggle").click();
  page.pick("short", "Lamp A");
  await sleep(SAVE_DELAY + 60);
  assert.equal(page.all(".tab").length, 0);
  assert.equal(page.status(), "The remote that was open has been removed.");
  assert.equal(page.server.remotes[0].mappings.length, 0);
  page.close();
});

test("an unloaded integration is not shown as 'no remote yet'", async () => {
  const page = await open([remote("r1", "Hall", [TOGGLE_A])], { prepare: (server) => { server.loaded = false; } });
  assert.match(page.text(), /The integration is not loaded/);
  assert.doesNotMatch(page.text(), /No remote yet/);
  page.server.loaded = true;
  page.server.reconnect();                    // or the retry a few seconds later
  await settle();
  assert.equal(page.all(".key").length, 6);
  assert.match(page.key(1).textContent, /Lamp A/);

  // a reload while the page is open keeps the open button
  page.key(3).click();
  page.server.loaded = false;
  page.server.reconnect();
  await settle();
  assert.match(page.text(), /The integration is not loaded/);
  page.server.loaded = true;
  page.server.reconnect();
  await settle();
  assert.match(page.one("h2").textContent, /Button 3/);
  page.close();
});

test("a refresh shows what is stored now, but not over a change in progress", async () => {
  const page = await open([remote("r1", "Hall", [TOGGLE_A])]);
  page.server.remotes[0].mappings = [{ ...TOGGLE_A, entities: ["light.b"] }];   // changed in the dialog
  page.server.reconnect();
  await settle();
  assert.equal(page.card("short").querySelector(".chip span").textContent, "Lamp B");

  page.card("short").querySelector(".chip button").click();   // now incomplete here
  page.server.remotes[0].mappings = [TOGGLE_A];
  page.server.reconnect();
  await settle();
  assert.equal(page.card("short").querySelectorAll(".chip").length, 0);
  assert.equal(page.status(), "Not saved yet");
  page.close();
});

test("a target that no longer exists is marked", async () => {
  const gone = { button: 2, action: "double", kind: "toggle", entities: ["light.gone", "light.a"] };
  const page = await open([remote("r1", "Hall", [gone])]);
  assert.match(page.key(2).textContent, /light\.gone \(missing\), Lamp A/);
  page.key(2).click();
  const chips = [...page.card("double").querySelectorAll(".chip")];
  assert.deepEqual(chips.map((chip) => chip.classList.contains("missing")), [true, false]);
  assert.equal(chips[0].querySelector("span").textContent, "light.gone (missing)");
  // it can be removed, and the rest is saved
  chips[0].querySelector("button").click();
  await sleep(SAVE_DELAY + 60);
  assert.deepEqual(page.server.remotes[0].mappings[0].entities, ["light.a"]);
  page.close();
});

test("garage doors and gates are not offered for the blinds actions", async () => {
  const kept = { button: 2, action: "short", kind: "cover_open", entities: ["cover.garage"] };
  const page = await open([remote("r1", "Hall", [kept])]);
  page.kind("short", "More").click();
  for (const label of ["Blinds up", "Blinds down", "Blinds stop"]) {
    page.kind("short", label).click();
    assert.deepEqual(page.offered("short"), ["Awning", "Living blinds"], label);
  }
  // one chosen with an earlier version stays, without an error
  page.key(2).click();
  assert.equal(page.card("short").querySelector(".chip span").textContent, "Garage door");
  assert.equal(page.card("short").querySelector(".warn"), null);
  const search = page.card("short").querySelector("input.search");
  search.value = "g";
  search.dispatchEvent(new page.window.Event("input"));
  assert.deepEqual(page.offered("short"), ["Awning", "Living blinds"]);
  page.close();
});

test("the server's refusal of a garage door is explained", async () => {
  const page = await open([remote("r1", "Hall")]);
  page.server.hass.callWS = async (msg) => {
    if (msg.type === "sonoff_r5/set_button") throw { code: "barrier_cover", message: "Action and target do not match" };
    return { loaded: true, remotes: page.server.remotes, kinds: KINDS, barrier_cover_classes: [] };
  };
  page.kind("short", "Toggle").click();
  page.pick("short", "Lamp A");
  await sleep(SAVE_DELAY + 60);
  assert.match(page.status(), /^Garage doors, gates and doors cannot be chosen/);
  assert.equal(page.one(".status").classList.contains("err"), true);
  page.close();
});

test("copying sends the waiting change first", async () => {
  const page = await open([remote("r1", "Hall"), remote("r2", "Kitchen", [TOGGLE_A])]);
  page.kind("hold", "Toggle").click();
  page.pick("hold", "Lamp B");
  page.one(".copy button").click();
  await settle();
  assert.deepEqual(page.server.calls.map((call) => call.type).slice(1), ["sonoff_r5/set_button", "sonoff_r5/copy"]);
  assert.deepEqual(page.server.remotes[0].mappings, [TOGGLE_A]);
  assert.equal(page.status(), "Copied");
  page.close();
});

test("selections and the search field are exposed to assistive technology", async () => {
  const page = await open([remote("r1", "Hall", [TOGGLE_A]), remote("r2", "Kitchen")]);
  const pressed = (nodes) => nodes.map((node) => node.getAttribute("aria-pressed"));
  assert.deepEqual(pressed(page.all(".tab")), ["true", "false"]);
  assert.deepEqual(pressed(page.all(".key")), ["true", "false", "false", "false", "false", "false"]);
  page.key(2).click();
  assert.deepEqual(pressed(page.all(".key")).slice(0, 2), ["false", "true"]);
  page.key(1).click();
  const kinds = [...page.card("short").querySelectorAll(".kinds:not(.extra) .kind:not(.more)")];
  assert.deepEqual(kinds.map((b) => [b.textContent, b.getAttribute("aria-pressed")]),
    [["Nothing", "false"], ["Toggle", "true"], ["Turn on", "false"], ["Turn off", "false"]]);
  const more = page.kind("short", "More");
  assert.equal(more.getAttribute("aria-expanded"), "false");
  more.click();
  assert.equal(page.kind("short", "More").getAttribute("aria-expanded"), "true");
  assert.equal(page.card("short").querySelector("input.search").getAttribute("aria-label"),
    "Short press: Search lights, switches, scenes, scripts…");
  assert.equal(page.card("short").querySelector(".chip button").getAttribute("aria-label"), "Remove: Lamp A");
  page.close();
});

test("the status is announced through a live region that stays in the page", async () => {
  const page = await open([remote("r1", "Hall")]);
  const live = page.one("[aria-live]");
  assert.equal(live.getAttribute("aria-live"), "polite");
  assert.equal(live.getAttribute("role"), "status");
  assert.equal(live.textContent, "");
  page.kind("short", "Toggle").click();
  assert.equal(live.textContent, "Not saved yet");
  page.pick("short", "Lamp A");
  assert.equal(live.textContent, "");
  await sleep(SAVE_DELAY + 60);
  assert.equal(live.textContent, "Saved");
  assert.equal(page.one("[aria-live]"), live, "redrawing must not replace it");
  page.close();
});

test("text and touch targets are large enough on a phone", () => {
  const style = SOURCE.slice(SOURCE.indexOf("const STYLE = `"), SOURCE.indexOf("`;", SOURCE.indexOf("const STYLE = `")));
  const rule = (selector) => {
    const start = style.indexOf(`  ${selector} {`);
    assert.notEqual(start, -1, selector);
    return style.slice(start, style.indexOf("}", start));
  };
  // iOS zooms into a field whose text is smaller than 16 px
  assert.match(rule("input.search"), /font-size:16px/);
  assert.match(rule(".copysel"), /font-size:16px/);
  assert.match(rule("input.search"), /min-height:44px/);
  assert.match(rule(".res"), /min-height:44px/);
  for (const selector of [".kind", ".tab", ".back", ".copysel"]) assert.match(rule(selector), /min-height:40px/, selector);
  assert.match(rule(".chip button"), /width:36px; height:36px/);
});
