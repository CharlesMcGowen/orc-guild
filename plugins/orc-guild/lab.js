"use strict";

(() => {
  const session = document.querySelector('meta[name="guild-session"]')?.content;
  const pending = new Map();
  let seq = 1;
  let lab;
  let active;
  let pane = "guild";
  let busy = false;
  const modes = {
    auto: "Sol starts. Luna can try once if Sol’s direct repair still fails a local check.",
    economy: "Sol Medium builds · Luna High reviews · Luna High scouts when research is attached.",
    balanced: "Sol High builds · Sol Medium reviews · Luna High scouts when research is attached.",
    solo: "One Sol Medium lead builds and checks the result."
  };
  $("mode").onchange = () => { $("mode-detail").textContent = modes[$("mode").value]; };
  const stamp = t => new Date(t * 1000).toLocaleString();
  const message = text => { $("lab-message").textContent = text; };
  $("researcher").src = portraits.planner;

  window.addEventListener("message", event => {
    if (event.source !== window.parent || event.data?.jsonrpc !== "2.0") return;
    const request = pending.get(event.data.id);
    if (!request) return;
    pending.delete(event.data.id);
    clearTimeout(request.timer);
    const result = event.data.result;
    if (!result || result.isError) request.reject(new Error(result?.content?.[0]?.text || "Tool unavailable."));
    else request.resolve(result.structuredContent);
  });

  async function invoke(name, args = {}) {
    if (session) {
      const resp = await fetch("/guild", {method: "POST", headers: {
        "Content-Type": "application/json", "X-ORC-Session": session
      }, body: JSON.stringify({name, arguments: args})});
      if (!resp.ok) throw new Error("Reopen the local reader.");
      const result = await resp.json();
      if (result.error) throw new Error(result.error);
      return result.data;
    }
    if (!window.guildBridge) throw new Error("Open the Codex plugin or run Open ORC Guild.cmd to connect.");
    return new Promise((resolve, reject) => {
      const id = ++seq;
      const timer = setTimeout(() => {
        pending.delete(id);
        reject(new Error("No reply from Codex. Refresh project activity before retrying."));
      }, 45000);
      pending.set(id, {resolve, reject, timer});
      window.guildBridge({id, method: "tools/call", params: {name, arguments: args}});
    });
  }

  function call(name, fields = {}) {
    return invoke("orc_" + name, {project: lab.project, ...fields});
  }

  async function work(btn, action, error = "lab-message") {
    if (busy) return;
    busy = true;
    const original = btn.textContent;
    btn.disabled = true;
    btn.textContent = "Working…";
    $("lab-message").textContent = "";
    $(error).textContent = "";
    try {
      await action();
    } catch (err) {
      $(error).textContent = err.message === "Failed to fetch" ?
        "Local reader is offline. Open it again with Open ORC Guild.cmd." : err.message;
    } finally {
      btn.disabled = false;
      btn.textContent = original;
      busy = false;
    }
  }

  function view(next) {
    message("");
    if (next !== "guild" && !lab?.connected) {
      setup();
      return;
    }
    pane = next;
    for (const tab of document.querySelectorAll("[data-pane]")) {
      const show = tab.dataset.pane === next;
      $(tab.dataset.pane + "-pane").hidden = !show;
      if (show) tab.setAttribute("aria-current", "page");
      else tab.removeAttribute("aria-current");
    }
  }
  for (const tab of document.querySelectorAll("[data-pane]")) tab.onclick = () => view(tab.dataset.pane);
  $("go-plan").onclick = () => { view("guild"); $("brief").focus(); };

  function setup() {
    $("setup-error").textContent = "";
    $("project-options").hidden = !lab?.connected || !!lab.sample;
    $("setup-note").hidden = !!lab?.connected;
    $("sample-start").hidden = !(session || window.guildBridge) || !!lab?.sample;
    $("sample-exit").hidden = !lab?.sample;
    $("connection-detail").textContent = lab?.sample ? "Sample project. Research uses bundled fictional notes." : lab?.connected ?
      "Paired with your local ORC installation. Search reads the matching Forgejo pages through ORC." :
      session || window.guildBridge ? "No lab paired yet. You can keep using the companion designer." :
      "This file is the offline designer. Open ORC Guild in Codex, or double-click Open ORC Guild.cmd in the plugin folder for the local lab reader.";
    if (!$("lab-setup").open) $("lab-setup").showModal();
  }
  $("lab-badge").onclick = setup;

  async function load(project, probe = false) {
    const args = project ? {project} : {};
    if (probe) args.probe = true;
    const next = await invoke("orc_lab_status", args);
    if (!next) throw new Error("Lab tools are unavailable in this host. Open the local reader.");
    const changed = next.project !== lab?.project;
    lab = next;
    $("lab-badge").textContent = lab.connected ? lab.project : "Set up lab";
    $("research-description").textContent = lab.sample ? "Search two bundled notes about the fictional Lantern Trail team." :
      "Find earlier work in Paper Vault and check it against Forgejo.";
    $("topic").placeholder = lab.sample ? "Try lantern inventory" : "Try graph retrieval";
    $("coordination").hidden = !lab.connected;
    if (!lab.connected) {
      view("guild");
      return;
    }
    if (changed) {
      active = undefined;
      $("mode").value = lab.mode || "auto";
      $("mode").onchange();
      $("include-voices").checked = false;
      $("topic").value = "";
      $("attach").checked = false;
      $("refresh-sources").checked = false;
    }
    $("project-choice").replaceChildren(...lab.projects.map(p => new Option(p, p)));
    $("project-choice").value = lab.project;
    $("default-roster").textContent = "Codex default · " + (lab.guild || "Lantern Guild") + " · " + (lab.mode || "auto");
    showResults(lab.recent.find(r => r.lookup === active?.lookup) || lab.recent[0]);
    const note = lab.handoff;
    $("handoff-body").textContent = note.summary ? note.summary + "\n\nNext · " + note.next_step :
      "Save a short decision and the next step so another Codex chat can pick up here.";
    if (!$("cost-panel").open && [...$("usage-rows").querySelectorAll("input")].every(field => !field.value)) {
      resetUsage(false);
    }
    drawRuns();
  }

  $("check-pair").onclick = () => work($("check-pair"), async () => {
    await load(lab?.project, true);
    setup();
    if (lab.check && lab.sample) $("setup-error").textContent = lab.check.sample ? "Sample notes available." : "Sample notes unavailable.";
    else if (lab.check) $("setup-error").textContent = "Paper Vault " + (lab.check.index ? "ready" : "unavailable") +
      " · Forgejo " + (lab.check.forgejo ? "reachable" : "unavailable");
  }, "setup-error");
  $("sample-start").onclick = () => work($("sample-start"), async () => {
    await load("guild-sample");
    $("lab-setup").close();
    view("lab");
    $("topic").focus();
  }, "setup-error");
  $("sample-exit").onclick = () => work($("sample-exit"), async () => {
    await load();
    setup();
  }, "setup-error");
  $("project-choice").onchange = async () => {
    if (busy) { $("project-choice").value = lab.project; return; }
    await work($("check-pair"), async () => {
      await load($("project-choice").value);
      $("lab-setup").close();
      view("lab");
    }, "setup-error");
  };
  $("project-add").onclick = () => work($("project-add"), async () => {
    const project = $("project-new").value.trim().toLowerCase();
    if (!/^[a-z0-9][a-z0-9_-]{0,39}$/.test(project)) throw new Error("Use a short ID such as garden-journal.");
    await invoke("orc_add_project", {project});
    await load(project);
    $("project-new").value = "";
    $("lab-setup").close();
    view("lab");
  }, "setup-error");
  $("reload-lab").onclick = () => work($("reload-lab"), () => load(lab.project));

  const statuses = {
    verified: "Pages checked", no_match: "No matching pages", partial: "Some pages unavailable",
    index_only: "Enter a more specific topic", skipped: "Search skipped",
    unreachable: "Forgejo unavailable", wiki_index_unavailable: "Local index unavailable"
  };
  function showResults(result) {
    if (result?.lookup !== active?.lookup) $("attach").checked = false;
    active = result;
    const items = result?.sources || [];
    const verified = items.filter(s => s.verified).length;
    $("attach-row").hidden = $("use-results").hidden = !verified;
    $("attach-label").textContent = "Use " + count(verified, "source") +
      (verified ? " · " + result.lookup.slice(0, 6) : "");
    $("source-list").replaceChildren();
    $("result-title").textContent = result ? statuses[result.status] || "Results" : "No searches yet";
    $("result-info").textContent = result ?
      [count(verified, "page") + " read", stamp(result.at || Date.now() / 1000),
       result.cached ? "Reused earlier check" : count(result.reads, "read attempt")].join(" · ") :
      lab.sample ? "Try lantern inventory to find both sample notes." :
        "Search with a short topic. The three strongest index matches are checked against the live wiki.";
    for (const s of items) {
      const row = el("div", "evidence-row");
      const icon = el("div", "paper");
      icon.innerHTML = '<svg viewBox="0 0 24 24"><path d="M5 3h10l4 4v14H5zM14 3v5h5M9 12h6m-6 4h5"/></svg>';
      const details = el("div", "grow");
      details.append(el("strong", "", s.title || s.ref));
      const full = s.verified && s.matched === s.terms && s.terms > 0;
      details.append(el("div", "soft", s.verified ?
        (s.title ? s.ref + " · " : "") + "Revision " + s.revision + " · lines " + s.lines.join("–") +
        (s.amendments ? " · includes notes" : "") : "Index hit only · could not read page"));
      row.append(icon, details, el("span", "label-chip" + (full ? "" : " caution"),
        s.verified ? s.matched + "/" + s.terms + " terms together" : "Unverified"));
      if (session && s.verified) {
        const read = button("mini", "Read", () => work(read, () => readSource(s.ref)));
        row.append(read);
      }
      $("source-list").append(row);
    }
    const saved = result?.approved_handoff;
    $("saved-takeaway").hidden = !saved && !result?.review_prior_handoff;
    $("saved-takeaway").textContent = saved ? "Saved handoff · " + saved.summary + "\nNext · " + saved.next_step :
      "The earlier handoff needs review. The source checks no longer match.";
    $("past-searches").replaceChildren();
    for (const r of lab.recent) {
      const item = button("mini" + (r.lookup === result?.lookup ? " add" : ""),
        (r.topic || r.lookup.slice(0, 6)) + " · " + new Date(r.at * 1000).toLocaleTimeString([], {hour: "2-digit", minute: "2-digit"}),
        () => showResults(r));
      item.title = statuses[r.status];
      $("past-searches").append(item);
    }
    $("research-policy").textContent = lab.sample ? "These notes are fictional. The sample uses its own local project history." : session ?
      "Read opens a fresh, private passage. Codex receives references and term counts. Review the evidence before drawing conclusions." :
      "Open ORC Guild.cmd to read private passages locally. Only references and term counts reach Codex.";
  }

  async function readSource(ref) {
    const src = await invoke("local_excerpt", {project: lab.project, lookup: active.lookup, ref});
    $("source-title").textContent = src.title;
    $("source-caption").textContent = (src.changed ? "Revision changed. Refresh your search. " : "") +
      "Revision " + src.revision + " · lines " + src.lines.join("–");
    $("source-text").textContent = src.passage;
    $("amendments").textContent = src.notes || "No amendment section found.";
    $("source-reader").showModal();
  }
  $("source-reader").onclose = () => {
    for (const id of ["source-title", "source-text", "amendments", "source-caption"]) $(id).textContent = "";
  };
  $("search-lab").onclick = () => work($("search-lab"), async () => {
    const topic = $("topic").value.trim();
    if (!topic) throw new Error("Enter a short research topic.");
    const result = await call("research", {topic, refresh: $("refresh-sources").checked});
    $("refresh-sources").checked = false;
    await load(lab.project);
    showResults(result);
  });
  $("topic").onkeydown = e => { if (e.key === "Enter") $("search-lab").click(); };
  $("use-results").onclick = () => {
    $("attach").checked = true;
    view("guild");
    $("brief").focus();
    message("References selected. Enter a short, non-sensitive task label and choose Create plan.");
  };

  $("edit-handoff").onclick = () => {
    $("memory").value = lab.handoff.summary || "";
    $("next-step").value = lab.handoff.next_step || "";
    $("note-error").textContent = "";
    $("tie-note-label").hidden = active?.status !== "verified";
    $("tie-note").checked = active?.status === "verified" && active.lookup === lab.handoff.lookup;
    $("note-editor").showModal();
  };
  $("save-note").onclick = () => work($("save-note"), async () => {
    const summary = $("memory").value.trim(), next_step = $("next-step").value.trim();
    if (!summary || !next_step) throw new Error("Write both a summary and a next step.");
    await call("checkpoint", {summary, next_step, lookup: $("tie-note").checked ? active?.lookup : undefined});
    $("note-editor").close();
    await load(lab.project);
    message("Saved this project’s handoff for Codex.");
  }, "note-error");

  function rosterRequest() {
    if (!selected().length) throw new Error("Select at least one companion.");
    const request = {guild: guild().name, mode: $("mode").value, members: selected().map(p => p.name)};
    if ($("include-voices").checked) request.personalities = selected().map(p => p.personality);
    return request;
  }
  $("sync-guild").onclick = () => work($("sync-guild"), async () => {
    const result = await call("save_guild", rosterRequest());
    await load(lab.project);
    message(result.guild + " is the default GPT guild for " + lab.project + ". Use $guild followed by your task.");
  });
  $("make-plan").onclick = () => work($("make-plan"), async () => {
    const task = $("brief").value.trim();
    if (!task || task.length > 180) throw new Error("Use a non-sensitive task label under 181 characters.");
    const plan = await call("plan", {task, ...rosterRequest(),
      lookup: $("attach").checked ? active?.lookup : undefined});
    await load(lab.project);
    view("runs");
    message((plan.reused ? "Resumed existing plan " : "Created plan ") + plan.run +
            ". Copy the request into Codex to start work.");
    if (!lab.runs.some(r => r.run === plan.run)) $("run-cards").prepend(runCard(plan));
  });

  function runCard(run) {
    const card = el("article", "lab-card run-card");
    const top = el("div", "bar");
    top.append(el("strong", "grow", run.task), el("span", "label-chip", run.status));
    const info = el("div", "soft", [run.guild, run.preset, run.run, stamp(run.at)].filter(Boolean).join(" · ") +
      (run.evidence ? " · " + count(run.evidence.sources.filter(s => s.verified).length, "verified source") : ""));
    card.append(top, info, el("div", "inline-note", run.reason));
    const checks = run.coordination;
    if (checks) {
      const label = {verify: checks.local ? "Auto will check Sol’s answer." : "No local check registered. Luna will review.",
        verified: "Verified solo. No review or coordinator call.",
        pending: "Coordinator waits for a review issue or failing tests.",
        direct: "Coordinator skipped. Return the builder’s answer.",
        coordinate: "Coordinator requested once.", fallback: "Luna requested for one final repair.",
        blocked: "Incomplete evidence. No coordinator requested."};
      const suite = checks.local?.delivery;
      const probe = checks.local?.review?.probe;
      const repair = checks.local?.repair;
      const evidence = [suite && (suite.total ? "Local checks " + suite.passed + "/" + suite.total : "Checks " + suite.status),
        checks.review && "Luna: " + checks.review,
        probe && "Example " + probe,
        checks.tests && "Tests: " + checks.tests.replace("_", " "),
        checks.recheck && "Recheck: " + checks.recheck.replace("_", " "),
        repair?.probe && "After repair: " + repair.probe].filter(Boolean);
      const result = checks.stale ? "Files or checks changed. Verify again before reuse." :
        checks.selected === "repair" ? "Kept Sol’s higher-scoring repair." : label[checks.action];
      card.append(el("div", "soft", [result, ...evidence].join(" · ")));
    }
    for (const worker of run.workers) {
      const row = el("div", "line-row");
      const body = el("div", "grow");
      if (worker.model) body.append(el("div", "soft", worker.model + " · " + worker.effort));
      body.append(el("strong", "accent", worker.member + " · " + worker.role), el("div", "soft", worker.brief));
      if (worker.note) body.append(el("div", "work-note", worker.note));
      row.append(body, el("span", "label-chip" + (["failed", "blocked"].includes(worker.state) ?
        " caution" : ""), worker.state));
      card.append(row);
    }
    const reference = "project " + lab.project + " and run " + run.run;
    const request = "$guild Use project " + lab.project + " and resume run " + run.run +
      (run.status === "open" ? ". Work on the ready roles" + (run.workers.length > 1 ?
        " with independent Codex subagents where available" : "") +
        ". Reuse the shared research, report real outcomes, and leave a brief non-sensitive handoff." :
        ". Summarize recorded outcomes and the next step without repeating work.");
    function copyButton(style, label, text, instructions) {
      return button(style, label, async () => {
        try {
          await navigator.clipboard.writeText(text);
          message(instructions);
        } catch {
          const field = el("textarea");
          field.readOnly = true;
          field.value = text;
          field.setAttribute("aria-label", label);
          card.append(field);
          field.select();
          message("Copy the selected text. " + instructions);
        }
      });
    }
    const actions = el("div", "fields");
    actions.append(copyButton("add mini", "Copy Codex request", request, "Paste the request into Codex."));
    if (run.status === "open") {
      const objective = "Use $guild to finish the existing Guild task in " + reference + ". " +
        "Resume ready assignments and check the result against the task's acceptance criteria. " +
        "End with the verified result or explain what remains blocked. Keep this run ID on continuation.";
      actions.append(copyButton("mini", "Copy goal objective", objective, "Open /goal in Codex and paste the objective."));
    }
    card.append(actions);
    return card;
  }

  function drawRuns() {
    const m = lab.metrics;
    const stat = (title, value) => {
      const box = el("div", "stat");
      box.append(el("b", "", value), el("small", "", title));
      return box;
    };
    $("scores").replaceChildren(stat("Page reads reused", m.reads_reused), stat("Plans resumed", m.plan_reuses),
      stat("Assignments done", m.done + "/" + m.assignments), stat("Reported tokens", m.tokens ?? "—"));
    const completed = m.closed ? m.completed + "/" + m.closed + " closed plans completed" : "No closed plans yet";
    $("metric-detail").textContent = completed + " · " + count(m.reads, "page read attempt") + " · " + count(m.cache_hits, "cache hit") +
      " · " + count(m.issues, "lookup issue") + " · " + m.metered + "/" + m.reports + " reports with token counts";
    $("role-history").hidden = !lab.outcomes.length;
    $("role-list").replaceChildren(...lab.outcomes.map(item =>
      el("div", "inline-note", item.member + " · " + item.role + " · " + item.wins + "/" + item.n + " done")));
    $("run-cards").replaceChildren(...lab.runs.map(runCard));
    if (!lab.runs.length) $("run-cards").append(el("div", "empty", "Create a guild plan to track the work here."));
  }

  const models = {"gpt-6.2-sol": "Sol 6.2", "gpt-6-luna": "Luna 6", "gpt-6.3-astra": "Astra 6.3"};
  function usageRow(label, model, values, fixed = false) {
    const row = el("div", "usage");
    const header = el("div", "fields");
    const pick = el("select");
    pick.setAttribute("aria-label", label + " model");
    for (const [id, name] of Object.entries(models)) pick.add(new Option(name, id));
    pick.value = model;
    pick.disabled = fixed;
    header.append(el("strong", "grow", label), pick);
    if (label === "Extra role" || label === "Coordinator") header.append(button("quiet", "Remove", () => {
      row.remove(); $("estimate-result").textContent = "";
    }));
    row.append(header);
    const counts = el("div", "usage-fields");
    ["Uncached", "Cached", "Output"].forEach((key, i) => {
      const wrapper = el("label", "soft", key);
      const field = el("input");
      field.type = "number"; field.min = "0"; field.step = "1";
      field.value = values ? values[i] : "";
      field.setAttribute("aria-label", label + " " + key);
      wrapper.append(field);
      counts.append(wrapper);
    });
    row.append(counts);
    $("usage-rows").append(row);
  }
  function resetUsage(example) {
    const preset = lab?.runs[0]?.preset || lab?.mode;
    $("usage-rows").replaceChildren();
    $("quality").value = "unknown";
    usageRow("One-shot Max", "gpt-6.3-astra", example && [10000, 0, 4000], true);
    usageRow(preset === "solo" ? "Solo" : "Builder", "gpt-6.2-sol", example && [10000, 0, 4000]);
    if (preset !== "solo") usageRow("Reviewer", preset === "balanced" ? "gpt-6.2-sol" : "gpt-6-luna",
      example && [10000, 0, 4000]);
    $("estimate-result").textContent = example ? "Example counts only. No models ran." : "";
  }
  resetUsage(false);
  $("sample-usage").onclick = () => resetUsage(true);
  $("add-coordinator").onclick = () => {
    if ($("usage-rows").children.length < 25 && !$("usage-rows").querySelector('[aria-label="Coordinator model"]')) {
      usageRow("Coordinator", "gpt-6.2-sol");
      $("estimate-result").textContent = "";
    }
  };
  $("add-row").onclick = () => {
    if ($("usage-rows").children.length < 25) usageRow("Extra role", "gpt-6-luna");
    $("estimate-result").textContent = "";
  };
  $("cost-panel").oninput = () => { $("estimate-result").textContent = ""; };
  $("estimate").onclick = () => work($("estimate"), async () => {
    const [baseline, ...usage] = Array.from($("usage-rows").children, row => {
      const [uncached, cached, output] = Array.from(row.querySelectorAll("input"), input => {
        const n = input.valueAsNumber;
        if (!Number.isInteger(n) || n < 0 || n > 1e9) throw new Error("Fill all counts. Use zero for no cached input.");
        return n;
      });
      return {model: row.querySelector("select").value, uncached, cached, output};
    });
    const result = await invoke("orc_compare", {baseline, usage, quality: $("quality").value});
    const delta = result.percent_less;
    $("estimate-result").textContent = "Estimate · " + result.guild_credits + " guild credits vs " +
      result.astra_credits + " Astra credits (" + Math.abs(delta) + "% " + (delta < 0 ? "more" : "less") + "). " +
      (result.quality === "both_passed" ? "Both marked as passing." : "Comparable quality has not been established.");
  }, "estimate-result");

  async function boot() {
    if (session) {
      let saving = Promise.resolve();
      window.saveLocalRoster = data => {
        const snapshot = JSON.parse(JSON.stringify(data));
        saving = saving.then(() => invoke("local_save", snapshot)).then(() => statusText("Roster saved locally"))
          .catch(() => statusText("Couldn’t save · Export to keep changes"));
      };
      try {
        const saved = await invoke("local_load");
        if (saved) { state = readSetup(JSON.stringify(saved)); render(); }
        statusText("Roster saves on this device");
      } catch {
        canSave = false;
        statusText("Couldn’t load local roster · Export to keep changes");
      }
    }
    try { await load(); } catch (err) { message(err.message); }
  }
  if (session || window.guildBridge) boot();
  else window.addEventListener("guild-tools", boot, {once: true});
})();
