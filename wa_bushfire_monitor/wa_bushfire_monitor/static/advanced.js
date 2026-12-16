"use strict";
(() => {
  const panel = document.querySelector("#advanced-settings");
  const form = document.querySelector("#advanced-form");
  const fields = document.querySelector("#advanced-fields");
  const status = document.querySelector("#advanced-status");
  const connection = document.querySelector("#connection-fields");
  const collection = document.querySelector("#collection-fields");
  const manual = document.createElement("div");
  const controls = new Map();
  const brokerDefaults = {
    mqtt_host: "core-mosquitto", mqtt_port: 1883, mqtt_username: "", mqtt_password: "", mqtt_tls: false
  };
  const specs = {
    mqtt_host: ["Broker host"], mqtt_port: ["Broker port", "number", 1, 65535],
    mqtt_username: ["Broker username"], mqtt_password: ["New broker password", "password"],
    mqtt_tls: ["Use TLS", "checkbox"],
    location_name: ["Location name"], instance_id: ["Stable device ID"],
    discovery_prefix: ["MQTT discovery prefix"],
    incident_types: ["Incident types (comma-separated)", "list"],
    poll_seconds: ["Feed check interval (seconds)", "number", 300, 86400],
    stale_seconds: ["Mark data stale after (seconds)", "number", 600, 172800],
    retention_days: ["Keep snapshots (days)", "number", 1, 3650],
    retain_raw: ["Keep original feed payloads", "checkbox"],
    export_daily: ["Export daily snapshots", "checkbox"],
    dashboard_cards: ["Install dashboard cards", "checkbox"],
    research_enabled: ["Collect research history", "checkbox"],
    bom_stations: ["BOM station IDs (comma-separated)", "list"],
    bom_poll_seconds: ["BOM observations interval (seconds)", "number", 1800, 86400],
    research_snapshot_times: ["Research snapshot times in AWST (comma-separated)", "list"],
    significant_rain_mm: ["Significant rain threshold (mm)", "number", 0.1, 100, "any"],
    backup_daily: ["Back up research database daily", "checkbox"]
  };

  function addLabel(parent, input, title) {
    const label = document.createElement("label");
    label.htmlFor = input.id;
    label.textContent = title;
    parent.append(label, input);
  }

  const mode = document.createElement("select");
  mode.id = "advanced-mqtt-mode";
  mode.append(new Option("Automatic (Home Assistant MQTT)", "auto"), new Option("Manual broker", "manual"));
  addLabel(connection, mode, "MQTT connection");
  connection.append(manual);
  for (const [key, [title, type = "text", min, max, step = 1]] of Object.entries(specs)) {
    const input = document.createElement("input");
    input.id = "advanced-" + key;
    input.type = type === "list" ? "text" : type;
    if (type === "number") {
      input.min = min;
      input.max = max;
      input.step = step;
      input.required = true;
    }
    if (type === "password") {
      input.autocomplete = "new-password";
      input.placeholder = "Leave blank to keep current password";
    }
    controls.set(key, input);
    addLabel(key in brokerDefaults ? manual : collection, input, title);
  }
  const clearPassword = document.createElement("input");
  clearPassword.type = "checkbox";
  clearPassword.id = "advanced-clear-password";
  addLabel(manual, clearPassword, "Remove saved broker password");
  const displayMode = () => { manual.hidden = mode.value !== "manual"; };
  mode.addEventListener("change", displayMode);
  let csrf;

  panel.addEventListener("toggle", async () => {
    if (!panel.open || csrf) return;
    try {
      const data = await api("api/advanced");
      csrf = data.csrf;
      mode.value = data.mqtt_mode;
      for (const [key, input] of controls) {
        if (input.type === "checkbox") input.checked = data[key];
        else if (input.type !== "password") input.value = Array.isArray(data[key]) ? data[key].join(", ") : data[key];
      }
      displayMode();
      fields.disabled = false;
    } catch {
      status.textContent = "Could not load settings. Close and reopen this section to retry.";
    }
  });

  form.addEventListener("submit", async event => {
    event.preventDefault();
    const data = {mqtt_mode: mode.value};
    for (const [key, input] of controls) {
      if (key === "mqtt_password") continue;
      if (input.type === "checkbox") data[key] = input.checked;
      else if (input.type === "number") data[key] = input.valueAsNumber;
      else if (specs[key][1] === "list") data[key] = input.value.split(",").map(value => value.trim()).filter(Boolean);
      else data[key] = input.value.trim();
    }
    const password = controls.get("mqtt_password");
    if (mode.value === "auto") Object.assign(data, brokerDefaults);
    else if (clearPassword.checked || password.value) data.mqtt_password = clearPassword.checked ? "" : password.value;
    fields.disabled = true;
    try {
      await api("api/advanced", {
        method: "POST", headers: {"Content-Type": "application/json", "X-CSRF-Token": csrf},
        body: JSON.stringify(data)
      });
      password.value = "";
      clearPassword.checked = false;
      status.textContent = "Saved. Restart the add-on to apply advanced settings.";
    } catch (error) {
      status.textContent = error.message;
    } finally {
      fields.disabled = false;
    }
  });
})();
