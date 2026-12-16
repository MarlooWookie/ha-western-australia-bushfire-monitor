"use strict";
const byId = id => document.getElementById(id);
const selected = {fire_districts: new Set(), local_governments: new Set()};
let catalog = {}, csrf = "", dirty = false;
const status = (text, error = false) => { byId("status").textContent = text; byId("status").classList.toggle("error", error); };
const changed = () => { dirty = true; status("Unsaved changes"); };

async function api(path, options) {
  const response = await fetch(path, {credentials: "same-origin", ...options});
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "Request failed. Please try again.");
  return result;
}

function render(kind, prefix) {
  const query = byId(`${prefix}-search`).value.trim().toLocaleLowerCase();
  const choices = catalog[kind].filter(name => name.toLocaleLowerCase().includes(query));
  const list = byId(`${prefix}-options`), chips = byId(`${prefix}-selected`);
  list.replaceChildren(); chips.replaceChildren();
  for (const name of selected[kind]) {
    const chip = document.createElement("button");
    chip.type = "button"; chip.className = "chip"; chip.textContent = `${name} ×`;
    chip.setAttribute("aria-label", `Remove ${name}`);
    chip.addEventListener("click", () => { selected[kind].delete(name); changed(); render(kind, prefix); byId(`${prefix}-search`).focus(); });
    chips.append(chip);
  }
  for (const name of choices) {
    const label = document.createElement("label"), checkbox = document.createElement("input");
    label.className = "choice"; checkbox.type = "checkbox"; checkbox.checked = selected[kind].has(name);
    checkbox.addEventListener("change", () => {
      if (checkbox.checked && selected[kind].size >= 30) { checkbox.checked = false; status("Choose at most 30 of each area type.", true); return; }
      if (checkbox.checked) selected[kind].add(name); else selected[kind].delete(name);
      changed(); render(kind, prefix);
      // Keep keyboard focus on the same choice after updating the selected chips.
      const index = choices.indexOf(name); byId(`${prefix}-options`).querySelectorAll("input")[index]?.focus();
    });
    label.append(checkbox, document.createTextNode(name)); list.append(label);
  }
  if (!choices.length) { const p = document.createElement("p"); p.textContent = "No matching areas. Try a shorter name."; list.append(p); }
  byId(`${prefix}-count`).textContent = `${selected[kind].size} selected · ${choices.length} matching areas`;
}

function coordinates() {
  const text = byId("coordinates").value.trim();
  if (!text) return {latitude: null, longitude: null};
  const match = text.match(/^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$/);
  if (!match) throw new Error("Paste two numbers separated by a comma: latitude, longitude.");
  const latitude = Number(match[1]), longitude = Number(match[2]);
  if (latitude < -90 || latitude > 90 || longitude < -180 || longitude > 180) throw new Error("Those coordinates are out of range. Check the order: latitude, longitude.");
  return {latitude, longitude};
}

byId("coordinates").addEventListener("input", changed);
byId("incident-radii").addEventListener("input", changed);
byId("bom-district-fbi").addEventListener("change", changed);
byId("use-home").addEventListener("click", async () => {
  byId("use-home").disabled = true;
  try {
    const home = await api("api/home-location");
    byId("coordinates").value = `${home.latitude}, ${home.longitude}`;
    byId("location-note").textContent = `Copied from “${home.name}”. Check this is the property you want to monitor, then save.`;
    changed();
  } catch (error) { status(error.message, true); }
  finally { byId("use-home").disabled = false; }
});
for (const [kind, prefix] of [["fire_districts", "district"], ["local_governments", "government"]]) {
  byId(`${prefix}-search`).addEventListener("input", () => render(kind, prefix));
}
byId("settings").addEventListener("submit", async event => {
  event.preventDefault();
  try {
    const distances = byId("incident-radii").value.split(",").map(value => Number(value.trim()));
    if (distances.length > 8 || new Set(distances).size !== distances.length ||
        distances.some(value => !Number.isFinite(value) || value < 0.1 || value > 500)) {
      byId("incident-radii").focus();
      throw new Error("Check Incident distances. Enter 20 for one distance or 5, 10, 20 for several. Use up to eight different distances between 0.1 and 500 km.");
    }
    const payload = {...coordinates(), radii_km: distances, bom_district_fbi: byId("bom-district-fbi").checked, fire_districts: [...selected.fire_districts], local_governments: [...selected.local_governments]};
    byId("form-fields").disabled = true;
    await api("api/settings", {method: "POST", headers: {"Content-Type": "application/json", "X-CSRF-Token": csrf}, body: JSON.stringify(payload)});
    dirty = false; status("Saved. Monitoring will use these settings on its next cycle; no restart needed.");
  } catch (error) { status(error.message, true); }
  finally { byId("form-fields").disabled = false; }
});
window.addEventListener("beforeunload", event => { if (dirty) { event.preventDefault(); event.returnValue = ""; } });

async function load() {
  try {
    const [settings, areas] = await Promise.all([api("api/settings"), api("api/areas")]);
    catalog = areas; csrf = settings.csrf;
    byId("coordinates").value = settings.latitude === null ? "" : `${settings.latitude}, ${settings.longitude}`;
    byId("incident-radii").value = settings.radii_km.join(", ");
    byId("bom-district-fbi").checked = settings.bom_district_fbi;
    for (const [kind, prefix] of [["fire_districts", "district"], ["local_governments", "government"]]) {
      selected[kind] = new Set(settings[kind]); render(kind, prefix);
    }
    byId("form-fields").disabled = false; status("Ready. Choose your areas and save.");
  } catch (error) { status(error.message, true); }
}
load();

async function updateConnection() {
  try {
    const connection = await api("api/connection");
    byId("connection-status").textContent = connection.message;
  } catch (error) {
    byId("connection-status").textContent = "Cannot check the connection. Reopen this page from Home Assistant to try again.";
  }
}
updateConnection();
setInterval(updateConnection, 15000);

async function updateCards() {
  try {
    const cards = await api("api/cards");
    byId("cards-status").textContent = cards.message;
    const resource = byId("cards-resource");
    resource.hidden = cards.state !== "yaml";
    resource.textContent = cards.state === "yaml" ? `- url: ${cards.resource_url}\n  type: module` : "";
  } catch (error) {
    byId("cards-status").textContent = "Cannot check card installation. Reopen this page from Home Assistant to try again.";
  }
}
updateCards();
setInterval(updateCards, 15000);
