"use strict";

const $ = id => document.getElementById(id);
const storageKey = "orc.guild.designer.v1";
const portraits = {
  captain: "assets/captain.webp", planner: "assets/planner.webp", scout: "assets/scout.webp",
  builder: "assets/builder.webp", verifier: "assets/verifier.webp", courier: "assets/courier.webp"
};
const traits = {
  Warm: "Be encouraging and patient. Give a clear next step.",
  Playful: "Bring a little mischief. Offer an unexpected idea and a practical way to try it.",
  Analytical: "Test assumptions. Compare the tradeoffs and explain your recommendation.",
  Curious: "Look for overlooked possibilities. Ask one thoughtful question."
};
const providers = {
  OpenAI: ["GPT-6.2 Sol", "GPT-6 Luna", "GPT-6.3 Astra"],
  "Google Gemini": ["Gemini Flash", "Gemini Pro"],
  Anthropic: ["Claude Sonnet", "Claude Opus"],
  Ollama: ["qwen3:14b", "llama3.2"],
  OpenRouter: []
};
const harnesses = ["ORC Native", "Codex", "Gemini CLI", "Claude Code", "API only", "No tools"];
const initial = {
  version: 1, active: "lantern",
  people: [
    {id: "j", name: "Juniper", portrait: "scout", personality: "Curious scout. Find a fresh angle and sketch two possibilities.", provider: "OpenAI", model: "GPT-6 Luna", harness: "Codex"},
    {id: "b", name: "Bram", portrait: "builder", personality: "Practical builder. Turn the idea into small, testable steps.", provider: "OpenAI", model: "GPT-6.2 Sol", harness: "Codex"},
    {id: "l", name: "Lumi", portrait: "verifier", personality: "Kind critic. Spot weak points and suggest a gentle fix.", provider: "OpenAI", model: "GPT-6 Luna", harness: "Codex"}
  ],
  guilds: [{id: "lantern", name: "Lantern Guild", members: ["j","b","l"]}]
};

function readSetup(text) {
  const data = JSON.parse(text);
  function requireValid(valid) {
    if (!valid) throw new Error("Invalid ORC Guild setup");
  }
  function field(value, limit) {
    requireValid(typeof value === "string" && value.trim() && value.length <= limit);
    return value.trim();
  }
  function unique(items, key) {
    const values = items.map(item => item[key].toLowerCase());
    requireValid(new Set(values).size === items.length);
  }
  function identity(item, limit) {
    const id = field(item.id, 80);
    requireValid(/^[\w-]+$/.test(id));
    return {id, name: field(item.name, limit)};
  }
  requireValid(data.version === 1 && Array.isArray(data.people) && Array.isArray(data.guilds));
  const people = data.people.map(p => {
    requireValid(typeof p.portrait === "string" && Object.hasOwn(portraits, p.portrait));
    return {...identity(p, 36), portrait: p.portrait, personality: field(p.personality, 600),
      provider: field(p.provider, 60), model: field(p.model, 120), harness: field(p.harness, 80)};
  });
  const ids = new Set(people.map(p => p.id));
  const guilds = data.guilds.map(g => {
    requireValid(Array.isArray(g.members) && g.members.every(id => ids.has(id)));
    return {...identity(g, 48), members: [...new Set(g.members)]};
  });
  for (const items of [people, guilds]) {
    unique(items, "id");
    unique(items, "name");
  }
  requireValid(guilds.some(g => g.id === data.active));
  return {version: 1, active: data.active, people, guilds};
}

let state = initial;
let canSave = true;
const drafts = new Map();
const guild = () => state.guilds.find(g => g.id === state.active);
const selected = () => state.people.filter(p => guild().members.includes(p.id));
const newId = () => Array.from(crypto.getRandomValues(new Uint32Array(4))).join("-");
const statusText = text => { $("storage").textContent = text; };

function restore() {
  let stored;
  try {
    stored = localStorage.getItem(storageKey);
    statusText("Setup saves on this device");
  } catch {
    statusText("Session only · Export to keep your setup");
    return;
  }
  if (!stored) return;
  try {
    state = readSetup(stored);
  } catch {
    canSave = false;
    statusText("Couldn’t read saved setup · Export to keep changes");
  }
}

function save() {
  if (window.saveLocalRoster && canSave) {
    window.saveLocalRoster(state);
    return;
  }
  if (canSave) {
    try {
      localStorage.setItem(storageKey, JSON.stringify(state));
      statusText("Setup saved on this device");
    } catch {
      statusText("Session only · Export to keep your setup");
    }
  }
}

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
}
function portrait(key) {
  const img = el("img");
  img.src = portraits[key];
  img.alt = "";
  return img;
}
function checkbox(person, checked) {
  const box = el("input");
  box.type = "checkbox";
  box.value = person.id;
  box.checked = checked;
  box.setAttribute("aria-label", "Include " + person.name);
  return box;
}
function button(cls, label, action) {
  const b = el("button", cls, label);
  b.type = "button";
  b.onclick = action;
  return b;
}
function count(n, noun) {
  return n + " " + noun + (n === 1 ? "" : "s");
}
function updateSummary() {
  const team = selected();
  const models = new Set(team.map(p => JSON.stringify([p.provider, p.model]).toLowerCase()));
  $("summary").textContent = count(team.length, "companion") + " · " + count(models.size, "model");
  $("party").replaceChildren(...team.slice(0, 3).map(p => portrait(p.portrait)));
  $("brief-help").textContent = team.length
    ? "Each member gets a separate brief. Nothing is sent."
    : "Choose at least one companion to preview a brief.";
  $("preview").disabled = !team.length || !$("brief").value.trim();
}

function rosterRow(person) {
  const row = el("div", "member");
  const label = el("label", "grow");
  const box = checkbox(person, guild().members.includes(person.id));
  box.onchange = () => {
    guild().members = [...$("roster").querySelectorAll(":checked")].map(input => input.value);
    updateSummary();
    save();
  };
  const info = el("span", "info");
  const identity = el("span");
  identity.append(el("strong", "", person.name), el("small", "intro", person.personality));
  const connection = el("span", "connection");
  connection.append(el("span", "", person.model), el("small", "", person.provider + " · " + person.harness));
  info.append(identity, connection);
  label.append(box, portrait(person.portrait), info);
  const edit = button("icon quiet", "", () => editPerson(person));
  edit.title = "Edit " + person.name;
  edit.setAttribute("aria-label", edit.title);
  edit.append($("edit-guild").querySelector("svg").cloneNode(true));
  row.append(label, edit);
  return row;
}
function render() {
  $("switcher").replaceChildren(...state.guilds.map(g => new Option(g.name, g.id)));
  $("switcher").value = state.active;
  $("guild-name").textContent = guild().name;
  $("brief").value = drafts.get(state.active) || "";
  $("roster").replaceChildren(...state.people.map(rosterRow));
  if (!state.people.length) $("roster").append(el("div", "empty", "Create your first companion to get started."));
  updateSummary();
}
function commit() {
  save();
  render();
}
$("switcher").onchange = () => {
  state.active = $("switcher").value;
  commit();
};
$("brief").oninput = () => {
  drafts.set(state.active, $("brief").value);
  $("preview").disabled = !guild().members.length || !$("brief").value.trim();
};

for (const close of document.querySelectorAll("[data-close]")) {
  close.onclick = () => close.closest("dialog").close();
}
// Some embedded views allow scripts and disallow native form submission.
function handleForm(id, action) {
  const form = $(id);
  const submit = form.querySelector("button[type=submit]");
  submit.type = "button";
  submit.onclick = () => { if (form.reportValidity()) action(); };
  form.onsubmit = e => e.preventDefault();
  form.onkeydown = e => {
    if (e.key === "Enter" && !e.isComposing && e.target.matches('input:not([type=checkbox])')) {
      e.preventDefault();
      submit.click();
    }
  };
}
let onConfirm;
function confirmChange(title, message, label, action) {
  $("confirm-heading").textContent = title;
  $("confirm-description").textContent = message;
  $("confirm-ok").textContent = label;
  onConfirm = action;
  $("confirm").showModal();
}
handleForm("confirm-form", () => {
  $("confirm").close();
  onConfirm();
});
function suggestions(id, choices) {
  $(id).replaceChildren(...choices.map(s => new Option(s, s)));
}
function modelChoices() {
  const value = $("provider").value.trim().toLowerCase();
  const provider = Object.keys(providers).find(k => k.toLowerCase() === value);
  suggestions("models", provider ? providers[provider] : []);
}
suggestions("providers", Object.keys(providers));
suggestions("harnesses", harnesses);
$("provider").oninput = () => {
  const previous = Array.from($("models").options, option => option.value);
  modelChoices();
  if (previous.includes($("model").value) &&
      !Array.from($("models").options, option => option.value).includes($("model").value)) {
    $("model").value = "";
  }
};

let personId;
let chosenPortrait;
function choosePortrait(key) {
  chosenPortrait = key;
  $("portrait").src = portraits[key];
  for (const item of $("portraits").children) item.setAttribute("aria-pressed", item.value === key);
}
for (const key of Object.keys(portraits)) {
  const name = key[0].toUpperCase() + key.slice(1);
  const choice = button("", "", () => choosePortrait(key));
  choice.value = key;
  choice.title = name;
  choice.setAttribute("aria-label", name + " portrait");
  choice.append(portrait(key));
  $("portraits").append(choice);
}
function markTrait() {
  for (const item of $("traits").children) {
    item.setAttribute("aria-pressed", traits[item.textContent] === $("personality").value);
  }
}
for (const [label, text] of Object.entries(traits)) {
  $("traits").append(button("", label, () => {
    $("personality").value = text;
    markTrait();
  }));
}
$("personality").oninput = markTrait;
const personFields = ["name", "personality", "provider", "model", "harness"];
function editPerson(p) {
  personId = p?.id;
  $("profile-heading").textContent = p ? "Edit companion" : "New companion";
  $("member-error").textContent = "";
  $("remove-member").hidden = !p;
  for (const key of personFields) $(key).value = p?.[key] || "";
  choosePortrait(p?.portrait || "captain");
  markTrait();
  modelChoices();
  $("profile").showModal();
  $("profile").scrollTop = 0;
}
$("new-member").onclick = () => editPerson();
function duplicate(items, id, name) {
  return items.some(item => item.id !== id && item.name.toLowerCase() === name.toLowerCase());
}
handleForm("member-form", () => {
  const p = {id: personId || newId(), portrait: chosenPortrait};
  for (const key of personFields) {
    p[key] = $(key).value.trim();
    if (!p[key]) {
      $("member-error").textContent = "Fill in every field to save this companion.";
      $(key).focus();
      return;
    }
  }
  if (duplicate(state.people, personId, p.name)) {
    $("member-error").textContent = "Choose a different name for this companion.";
    return;
  }
  if (personId) {
    state.people = state.people.map(old => old.id === personId ? p : old);
  } else {
    state.people.push(p);
    guild().members.push(p.id);
  }
  $("profile").close();
  commit();
});
$("remove-member").onclick = () => {
  const p = state.people.find(item => item.id === personId);
  confirmChange("Remove " + p.name + "?", "This will remove the companion from your roster and every guild.", "Remove", () => {
    state.people = state.people.filter(item => item.id !== p.id);
    for (const g of state.guilds) g.members = g.members.filter(id => id !== p.id);
    $("profile").close();
    commit();
  });
};

let groupId;
function editGroup(group) {
  groupId = group?.id;
  $("group-heading").textContent = group ? "Edit guild" : "New guild";
  $("group-error").textContent = "";
  $("group-name").value = group?.name || "";
  $("remove-guild").hidden = !group || state.guilds.length === 1;
  $("guild-choices").replaceChildren();
  if (!state.people.length) $("guild-choices").append(el("p", "soft", "You can add companions after saving."));
  for (const p of state.people) {
    const label = el("label");
    label.append(checkbox(p, group?.members.includes(p.id) || false), portrait(p.portrait), el("span", "break", p.name));
    $("guild-choices").append(label);
  }
  $("group").showModal();
  $("group").scrollTop = 0;
}
$("new-guild").onclick = () => editGroup();
$("edit-guild").onclick = () => editGroup(guild());
handleForm("guild-form", () => {
  const name = $("group-name").value.trim();
  if (!name || duplicate(state.guilds, groupId, name)) {
    $("group-error").textContent = "Give this guild a unique name.";
    return;
  }
  const members = [...$("guild-choices").querySelectorAll(":checked")].map(item => item.value);
  const g = {name, id: groupId || newId(), members};
  if (groupId) state.guilds = state.guilds.map(old => old.id === groupId ? g : old);
  else state.guilds.push(g);
  state.active = g.id;
  $("group").close();
  commit();
});
$("remove-guild").onclick = () => {
  confirmChange("Remove " + guild().name + "?", "Your companions will stay in the roster.", "Remove guild", () => {
    state.guilds = state.guilds.filter(g => g.id !== groupId);
    state.active = state.guilds[0].id;
    drafts.delete(groupId);
    $("group").close();
    commit();
  });
};

function planCard(person, task) {
  const card = el("article", "plan");
  const heading = el("div", "bar");
  const who = el("div", "grow");
  who.append(el("strong", "", person.name), el("div", "soft", [person.provider, person.model, person.harness].join(" · ")));
  const text = "You are " + person.name + ". " + person.personality + "\n\nWork independently on this task.\n" + task;
  const body = el("pre", "", text);
  const copy = button("", "Copy brief", async () => {
    try {
      await navigator.clipboard.writeText(text);
      copy.textContent = "Copied";
      setTimeout(() => { copy.textContent = "Copy brief"; }, 1800);
    } catch {
      const field = el("textarea", "select-copy");
      field.readOnly = true;
      field.value = text;
      field.setAttribute("aria-label", "Selected brief for " + person.name);
      body.replaceChildren(field);
      field.focus();
      field.select();
      copy.textContent = "Select text";
    }
  });
  heading.append(portrait(person.portrait), who, copy);
  card.append(heading, body);
  return card;
}
$("preview").onclick = () => {
  const team = selected();
  const totals = new Map();
  for (const p of team) {
    const key = p.provider + " / " + p.model;
    totals.set(key, (totals.get(key) || 0) + 1);
  }
  $("plan-totals").textContent = [...totals].map(([name, n]) => name + " × " + n).join("   ·   ");
  $("plan-list").replaceChildren(...team.map(p => planCard(p, $("brief").value.trim())));
  $("plan").showModal();
  $("plan").scrollTop = 0;
};
$("plan").onclose = () => $("plan-list").replaceChildren();

function downloadSetup() {
  const blob = new Blob([JSON.stringify(state, null, 2)], {type: "application/json"});
  const link = el("a");
  link.href = URL.createObjectURL(blob);
  link.download = "orc-guild.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
}
function openTransfer(exporting) {
  const field = $("setup-data");
  $("transfer-heading").textContent = exporting ? "Export setup" : "Import setup";
  $("transfer-hint").textContent = exporting
    ? "Save or copy your companions and guilds. Task drafts stay out of the export."
    : "Choose a file or paste an exported ORC Guild setup here.";
  field.readOnly = exporting;
  field.value = exporting ? JSON.stringify(state, null, 2) : "";
  $("transfer-error").textContent = "";
  $("transfer-file").textContent = exporting ? "Download file" : "Choose file";
  $("transfer-file").onclick = exporting ? downloadSetup : () => $("file").click();
  $("transfer-action").textContent = exporting ? "Copy setup" : "Review import";
  $("transfer-action").onclick = exporting ? async () => {
    try {
      await navigator.clipboard.writeText(field.value);
      $("transfer-action").textContent = "Copied";
    } catch {
      field.focus();
      field.select();
      $("transfer-hint").textContent = "Use your device’s Copy command to keep this setup.";
    }
  } : () => reviewImport(field.value);
  $("transfer").showModal();
  field.focus();
}
$("save-file").onclick = () => openTransfer(true);
$("load-file").onclick = () => openTransfer(false);
$("file").onchange = async () => {
  const file = $("file").files[0];
  if (!file) return;
  $("file").value = "";
  try {
    $("setup-data").value = await file.text();
    reviewImport($("setup-data").value);
  } catch {
    $("transfer-error").textContent = "Couldn’t open the file. Paste your setup instead.";
  }
};
function reviewImport(text) {
  let next;
  try {
    next = readSetup(text);
  } catch {
    $("transfer-error").textContent = "Choose a valid ORC Guild setup. Nothing changed.";
    return;
  }
  $("transfer-error").textContent = "";
  const summary = count(next.people.length, "companion") + " and " + count(next.guilds.length, "guild");
  confirmChange("Import setup?", "Replace this roster and its guilds with " + summary + "? Unsaved task drafts will be cleared.", "Import", () => {
    $("transfer").close();
    state = next;
    drafts.clear();
    canSave = true;
    commit();
  });
}

function initializeHost() {
  if (window.parent === window) return;
  function send(message) {
    window.parent.postMessage({jsonrpc: "2.0", ...message}, "*");
  }
  function ready(event) {
    const msg = event.data;
    if (event.source !== window.parent || msg?.jsonrpc !== "2.0" || msg.id !== 1 || !msg.result) return;
    window.removeEventListener("message", ready);
    send({method: "ui/notifications/initialized", params: {}});
    window.guildBridge = send;
    if (msg.result.hostCapabilities?.serverTools) window.dispatchEvent(new Event("guild-tools"));
    new ResizeObserver(() => {
      send({method: "ui/notifications/size-changed", params: {height: Math.ceil(document.body.getBoundingClientRect().height)}});
    }).observe(document.body);
  }
  window.addEventListener("message", ready);
  send({id: 1, method: "ui/initialize", params: {
    appInfo: {name: "orc-guild", version: "1.3.0"}, appCapabilities: {}, protocolVersion: "2026-01-26"
  }});
}

restore();
render();
initializeHost();
