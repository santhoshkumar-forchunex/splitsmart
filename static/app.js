/* SplitSmart frontend: vanilla JS, talks to the FastAPI backend under /api. */
"use strict";

const CATEGORIES = ["food", "travel", "stay", "fun", "other"];
const CATEGORY_LABELS = { food: "Food", travel: "Travel", stay: "Stay", fun: "Fun", other: "Other" };

const state = {
  user: null,         // { id, email, name } once logged in
  groups: [],
  group: null,        // { id, name, currency, members: [{id, name}] }
  expenses: [],
  balances: null,
  plan: null,
  settlements: [],
  summary: null,
  activity: [],       // newest first
  editingId: null,    // expense id being edited, or null
};

const $ = (sel) => document.querySelector(sel);

/* ---------- helpers ---------- */

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key === "dataset") Object.assign(node.dataset, value);
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value !== undefined && value !== null && value !== false) node.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

/** Format integer cents for display: 1234567 -> "12,345.67". */
function fmt(cents) {
  const sign = cents < 0 ? "-" : "";
  const abs = Math.abs(cents);
  const whole = Math.floor(abs / 100).toLocaleString("en-US");
  return `${sign}${whole}.${String(abs % 100).padStart(2, "0")}`;
}

/** Parse "12.5" / "12.50" / "12" into integer cents; NaN if invalid or more than 2 decimals. */
function parseCents(text) {
  const t = String(text).trim().replace(/,/g, "");
  if (!/^\d+(\.\d{0,2})?$/.test(t)) return NaN;
  const [whole, frac = ""] = t.split(".");
  return Number(whole) * 100 + Number(frac.padEnd(2, "0"));
}

function today() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function describeError(detail, status) {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((d) => {
      const loc = (d.loc || []).filter((p) => p !== "body").join(" → ");
      const msg = String(d.msg || "invalid value").replace(/^Value error, /, "");
      return loc ? `${loc}: ${msg}` : msg;
    }).join("; ");
  }
  return `Request failed (HTTP ${status}).`;
}

async function api(method, path, body) {
  const options = { method, headers: {} };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error("Cannot reach the SplitSmart server. Is it running?");
  }
  if (response.status === 204) return null;
  if (response.status === 401 && !path.startsWith("/api/auth/")) {
    showAuth();
    throw new Error("Please log in.");
  }
  let data = null;
  try { data = await response.json(); } catch { /* non-JSON body */ }
  if (!response.ok) throw new Error(describeError(data && data.detail, response.status));
  return data;
}

function showError(message) {
  $("#error-text").textContent = message;
  $("#error").hidden = false;
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function clearError() { $("#error").hidden = true; }

/** Run an async UI action: clear old errors, disable the trigger, show failures. */
async function run(action, trigger) {
  clearError();
  if (trigger) trigger.disabled = true;
  try { await action(); }
  catch (err) { showError(err.message); }
  finally { if (trigger) trigger.disabled = false; }
}

/* ---------- loading ---------- */

async function loadGroups() {
  state.groups = await api("GET", "/api/groups");
  renderGroupList();
}

async function selectGroup(id) {
  if (id === null) {
    state.group = null;
    history.replaceState(null, "", location.pathname);
    renderAll();
    return;
  }
  state.group = await api("GET", `/api/groups/${id}`);
  history.replaceState(null, "", `#group=${id}`);
  resetExpenseForm();
  await refreshGroupData();
}

async function refreshGroupData() {
  const id = state.group.id;
  const [group, expenses, balances, plan, settlements, summary, activity] = await Promise.all([
    api("GET", `/api/groups/${id}`),
    api("GET", `/api/groups/${id}/expenses`),
    api("GET", `/api/groups/${id}/balances`),
    api("GET", `/api/groups/${id}/settle-up`),
    api("GET", `/api/groups/${id}/settlements`),
    api("GET", `/api/groups/${id}/summary`),
    api("GET", `/api/groups/${id}/activity?limit=50`),
  ]);
  Object.assign(state, { group, expenses, balances, plan, settlements, summary, activity });
  renderAll();
}

async function refreshAll() {
  await loadGroups();
  if (state.group) await refreshGroupData();
}

/* ---------- rendering ---------- */

function renderAll() {
  renderGroupList();
  const has = Boolean(state.group);
  $("#welcome").hidden = has;
  $("#group-view").hidden = !has;
  if (!has) return;
  renderHeader();
  renderInvite();
  renderMe();
  renderMembers();
  renderBalances();
  renderPlan();
  renderSettlements();
  renderExpenses();
  renderSplitRows();
  renderSummary();
  renderActivity();
}

function renderGroupList() {
  const list = $("#group-list");
  list.replaceChildren(...state.groups.map((g) =>
    el("li", {},
      el("button", {
        type: "button",
        class: state.group && state.group.id === g.id ? "active" : "",
        onclick: () => run(() => selectGroup(g.id)),
      },
      g.name,
      el("span", { class: "meta" }, `${g.currency} · ${g.member_count} members · ${g.expense_count} expenses${g.is_demo ? " · demo" : ""}`)))
  ));
  $("#no-groups").hidden = state.groups.length > 0;
}

function renderHeader() {
  const g = state.group;
  $("#group-name").textContent = g.name;
  $("#group-currency").textContent = g.currency;
  $("#group-role").textContent = g.role === "owner" ? "you own this trip" : "member";
  $("#delete-group").hidden = g.role !== "owner";
  $("#export-balances").href = `/api/groups/${g.id}/export/balances.csv`;
  $("#export-plan").href = `/api/groups/${g.id}/export/settle-up.csv`;
}

function renderInvite() {
  const g = state.group;
  $("#invite-code").textContent = g.invite_code;
  $("#regen-invite").hidden = g.role !== "owner";
}

function inviteLink() {
  return `${location.origin}/#join=${state.group.invite_code}`;
}

/** "You" card: who I am in this trip, my balance, my payments. */
function renderMe() {
  const g = state.group;
  const cur = g.currency;
  const me = g.members.find((m) => m.id === g.me_member_id) || null;
  const parts = [];
  if (me === null) {
    parts.push(el("p", { class: "muted" },
      "Which member are you? Click \"This is me\" on your name below, so SplitSmart can show what you owe."));
  } else {
    const balance = state.balances.balances.find((b) => b.member_id === me.id);
    const net = balance ? balance.net_cents : 0;
    const line = net > 0 ? el("span", { class: "pos" }, `you get back ${fmt(net)} ${cur}`)
      : net < 0 ? el("span", { class: "neg" }, `you owe ${fmt(-net)} ${cur}`)
        : el("span", {}, "you are settled up");
    const mine = state.plan.payments.filter((p) => p.from_member_id === me.id || p.to_member_id === me.id);
    parts.push(
      el("p", { class: "me-line" }, `You are ${me.name}: `, line, "."),
      mine.length
        ? el("ul", {}, ...mine.map((p) => el("li", {}, p.from_member_id === me.id
          ? `Pay ${p.to_name} ${fmt(p.amount_cents)} ${cur}`
          : `${p.from_name} pays you ${fmt(p.amount_cents)} ${cur}`,
          pendingFor(p) ? el("span", { class: "status pending" }, "awaiting confirmation") : "")))
        : el("p", { class: "muted small" }, "No payments to make or receive."),
    );
  }
  // Confirmations are shown even before "This is me": an owner confirms for friends without an account.
  const toConfirm = state.settlements.filter((s) => s.can_confirm);
  const forMe = toConfirm.filter((s) => me && s.to_member_id === me.id);
  const forOthers = toConfirm.filter((s) => !(me && s.to_member_id === me.id));
  if (forMe.length) parts.push(confirmBox("Did you receive this money?", forMe, cur));
  if (forOthers.length) {
    parts.push(confirmBox("As trip owner, confirm for friends without an account: did they receive this money?",
      forOthers, cur));
  }
  const waiting = me ? state.settlements.filter((s) => s.status === "pending" && s.from_member_id === me.id) : [];
  if (waiting.length) {
    parts.push(el("p", { class: "muted small" },
      `${waiting.length} of your payment${waiting.length === 1 ? " is" : "s are"} waiting for the receiver to confirm.`));
  }
  $("#me-body").replaceChildren(...parts);
}

function confirmBox(question, settlements, cur) {
  return el("div", { class: "confirm-box" },
    el("p", { class: "small" }, el("strong", {}, question)),
    el("ul", { class: "rows" }, ...settlements.map((s) => el("li", {},
      el("span", {}, `${s.from_name} says they paid ${s.to_name} `, el("span", { class: "amount" }, `${s.amount} ${cur}`)),
      decisionButtons(s)))));
}

/** A pending payment that matches a settle-up line (same people), if any. */
function pendingFor(p) {
  return state.settlements.find((s) => s.status === "pending"
    && s.from_member_id === p.from_member_id && s.to_member_id === p.to_member_id);
}

function decisionButtons(s) {
  const decide = (verb) => (e) => run(async () => {
    if (verb === "reject" && !confirm(`Reject: you did not receive ${s.amount} from ${s.from_name}?`)) return;
    const gid = state.group.id;
    await api("POST", verb === "confirm"
      ? `/api/groups/${gid}/settlements/${s.id}/confirm`
      : `/api/groups/${gid}/settlements/${s.id}/reject`);
    await refreshAll();
  }, e.currentTarget);
  return el("span", { class: "decide" },
    el("button", { type: "button", class: "primary small-btn", onclick: decide("confirm") }, "Confirm"),
    el("button", { type: "button", class: "secondary small-btn", onclick: decide("reject") }, "Reject"));
}

function renderMembers() {
  const members = state.group.members;
  const isOwner = state.group.role === "owner";
  const iHaveMember = state.group.me_member_id !== null;
  const gid = state.group.id;
  $("#member-list").replaceChildren(...members.map((m) =>
    el("li", { class: m.is_me ? "me" : "" }, m.name,
      m.is_me ? el("span", { class: "you" }, "you") : m.linked ? el("span", { class: "linked" }, "✓ joined") : null,
      !m.linked && !iHaveMember
        ? el("button", {
          type: "button", class: "link", title: `I am ${m.name}`,
          onclick: (e) => run(async () => {
            await api("POST", `/api/groups/${gid}/members/${m.id}/claim`);
            await refreshAll();
          }, e.currentTarget),
        }, "This is me")
        : null,
      m.is_me
        ? el("button", {
          type: "button", class: "link", title: "Unlink my account from this member",
          onclick: (e) => run(async () => {
            await api("DELETE", `/api/groups/${gid}/members/${m.id}/claim`);
            await refreshAll();
          }, e.currentTarget),
        }, "Not me")
        : null,
      isOwner
        ? el("button", {
          type: "button", class: "link del", title: `Remove ${m.name}`, "aria-label": `Remove ${m.name}`,
          onclick: (e) => run(async () => {
            await api("DELETE", `/api/groups/${gid}/members/${m.id}`);
            await refreshAll();
          }, e.currentTarget),
        }, "✕")
        : null)
  ));
  if (!members.length) $("#member-list").append(el("li", { class: "muted" }, "Add the people on this trip."));

  for (const select of [
    $("#expense-form").payer_id,
    $("#settlement-form").from_member_id,
    $("#settlement-form").to_member_id,
  ]) {
    const previous = select.value;
    select.replaceChildren(...members.map((m) => el("option", { value: m.id }, m.name)));
    if (members.some((m) => String(m.id) === previous)) select.value = previous;
  }
  const to = $("#settlement-form").to_member_id;
  if (to.value === $("#settlement-form").from_member_id.value && members.length > 1) to.selectedIndex = 1;
}

function renderBalances() {
  const cur = state.group.currency;
  const rows = state.balances.balances;
  $("#balance-list").replaceChildren(...rows.map((b) => {
    const cls = b.net_cents > 0 ? "pos" : b.net_cents < 0 ? "neg" : "zero";
    const label = b.net_cents > 0 ? "gets back" : b.net_cents < 0 ? "owes" : "settled";
    return el("li", {},
      el("span", {}, b.name, el("span", { class: `badge ${cls}` }, label)),
      el("span", { class: `amount ${cls === "zero" ? "muted" : cls}` },
        `${b.net_cents > 0 ? "+" : ""}${fmt(b.net_cents)} ${cur}`));
  }));
  if (!rows.length) $("#balance-list").append(el("li", { class: "muted" }, "No members yet."));
  $("#balance-check").textContent = rows.length
    ? `Paid minus share of expenses, plus payments made minus payments received. Sum of all balances: ${fmt(state.balances.sum_cents)} ${cur}.`
    : "";
}

function renderPlan() {
  const plan = state.plan;
  const list = $("#plan-list");
  if (!plan.payments.length) {
    list.replaceChildren(el("li", { class: "muted" }, "Everyone is settled up. 🎉"));
    $("#plan-method").textContent = "";
    return;
  }
  const n = plan.payment_count;
  $("#plan-method").textContent = plan.method === "exact"
    ? `${n} payment${n === 1 ? "" : "s"} (exact search; greedy would need ${plan.greedy_payment_count}).`
    : plan.exact_payment_count === null
      ? `${n} payment${n === 1 ? "" : "s"} (greedy plan, at most one fewer than the number of people with a balance; too many people for the exact search).`
      : `${n} payment${n === 1 ? "" : "s"} — the minimum possible.`;
  list.replaceChildren(...plan.payments.map((p) =>
    el("li", {},
      el("span", {}, `${p.from_name} pays ${p.to_name} ${fmt(p.amount_cents)}`, " ",
        el("span", { class: "muted small" }, state.group.currency)),
      pendingFor(p) ? el("span", { class: "status pending" }, "awaiting confirmation") : el("button", {
        type: "button", class: "secondary",
        onclick: (e) => run(async () => {
          await api("POST", `/api/groups/${state.group.id}/settlements`, {
            from_member_id: p.from_member_id, to_member_id: p.to_member_id,
            amount: p.amount, date: today(), note: "Settle-up",
          });
          await refreshAll();
        }, e.currentTarget),
      }, "Mark paid"))
  ));
}

function renderSettlements() {
  const cur = state.group.currency;
  const label = { pending: "awaiting confirmation", confirmed: "confirmed", rejected: "rejected: not received" };
  $("#settlement-list").replaceChildren(...state.settlements.map((s) =>
    el("li", { class: s.status === "rejected" ? "rejected" : "" },
      el("span", {}, `${s.from_name} paid ${s.to_name} `, el("span", { class: "amount" }, `${s.amount} ${cur}`),
        el("span", { class: `status ${s.status}`, title: decidedText(s) }, label[s.status]),
        el("span", { class: "muted small meta-line" },
          [s.date, s.note, s.recorded_by && `recorded by ${s.recorded_by}`].filter(Boolean).join(" · "))),
      el("span", { class: "row-actions" },
        s.can_confirm ? decisionButtons(s) : "",
        !s.can_delete ? "" : el("button", {
        type: "button", class: "link del",
        onclick: (e) => run(async () => {
          if (!confirm(`Delete the payment ${s.from_name} → ${s.to_name} ${s.amount}?`)) return;
          await api("DELETE", `/api/groups/${state.group.id}/settlements/${s.id}`);
          await refreshAll();
        }, e.currentTarget),
      }, "Delete")))
  ));
  $("#no-settlements").hidden = state.settlements.length > 0;
}

function decidedText(s) {
  const by = s.recorded_by ? `Recorded by ${s.recorded_by}.` : "";
  const decided = s.decided_by ? ` ${s.status === "rejected" ? "Rejected" : "Confirmed"} by ${s.decided_by}.` : "";
  return (by + decided).trim();
}

/** "5 min ago", "yesterday", or a date. */
function timeAgo(iso) {
  const then = new Date(iso);
  const seconds = Math.max(0, (Date.now() - then.getTime()) / 1000);
  if (seconds < 60) return "just now";
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} h ago`;
  if (seconds < 172800) return "yesterday";
  return then.toLocaleDateString();
}

function renderActivity() {
  $("#activity-list").replaceChildren(...state.activity.map((a) =>
    el("li", {},
      el("span", {}, el("strong", {}, a.is_me ? "You" : a.user_name), " ", a.summary),
      el("time", { class: "muted small", datetime: a.at, title: new Date(a.at).toLocaleString() }, timeAgo(a.at)))));
  $("#no-activity").hidden = state.activity.length > 0;
}

function renderExpenses() {
  const rows = state.expenses.map((x) => {
    const splitText = x.split_type === "equal"
      ? `Equally: ${x.splits.map((s) => s.member_name).join(", ")}`
      : x.splits.map((s) => `${s.member_name} ${x.split_type === "percent" ? s.percent + "%" : s.share}`).join(", ");
    return el("tr", {},
      el("td", { class: "nowrap" }, x.date),
      el("td", {}, x.description),
      el("td", {}, el("span", { class: "cat" }, CATEGORY_LABELS[x.category])),
      el("td", {}, x.payer_name),
      el("td", { class: "num" }, fmt(x.amount_cents)),
      el("td", {}, x.split_type, el("span", { class: "splits" }, splitText)),
      el("td", { class: "num" }, x.can_edit
        ? [
          el("button", { type: "button", class: "link", onclick: () => startEdit(x) }, "Edit"),
          el("button", {
            type: "button", class: "link del",
            onclick: (e) => run(async () => {
              if (!confirm(`Delete "${x.description}"?`)) return;
              await api("DELETE", `/api/groups/${state.group.id}/expenses/${x.id}`);
              if (state.editingId === x.id) resetExpenseForm();
              await refreshAll();
            }, e.currentTarget),
          }, "Delete"),
        ]
        : el("span", { class: "muted small", title: "Only the person who added it or the trip owner can change it" }, "–")));
  });
  $("#expense-rows").replaceChildren(...rows);
  $("#no-expenses").hidden = state.expenses.length > 0;
}

function renderSummary() {
  const s = state.summary;
  const cur = state.group.currency;
  $("#stat-total").textContent = `${fmt(s.total_cents)} ${cur}`;
  $("#stat-per-person").textContent = s.member_count ? `${fmt(s.per_person_cents)} ${cur}` : "–";
  $("#stat-spender").textContent = s.biggest_spender
    ? `${s.biggest_spender.name} (${fmt(s.biggest_spender_paid_cents)})` : "–";
  $("#stat-count").textContent = String(s.expense_count);
  $("#category-rows").replaceChildren(...s.by_category.map((c) =>
    el("tr", {}, el("td", {}, CATEGORY_LABELS[c.category]), el("td", { class: "num" }, `${fmt(c.total_cents)} ${cur}`))));
  drawChart();
}

/* ---------- category bar chart (canvas) ---------- */

let chartBars = []; // hit areas for the hover tooltip

function niceMax(value) {
  if (value <= 0) return 100;
  const magnitude = 10 ** Math.floor(Math.log10(value));
  for (const step of [1, 2, 2.5, 5, 10]) {
    if (step * magnitude >= value) return step * magnitude;
  }
  return 10 * magnitude;
}

function compact(units) {
  if (units >= 1e6) return `${+(units / 1e6).toFixed(1)}M`;
  if (units >= 1e3) return `${+(units / 1e3).toFixed(1)}k`;
  return String(Math.round(units));
}

function roundedTopRect(ctx, x, y, w, h, r) {
  r = Math.min(r, w / 2, h);
  ctx.beginPath();
  ctx.moveTo(x, y + h);
  ctx.lineTo(x, y + r);
  ctx.arcTo(x, y, x + r, y, r);
  ctx.lineTo(x + w - r, y);
  ctx.arcTo(x + w, y, x + w, y + r, r);
  ctx.lineTo(x + w, y + h);
  ctx.closePath();
  ctx.fill();
}

function drawChart() {
  const canvas = $("#category-chart");
  if (!state.summary || canvas.offsetParent === null) return;
  const css = getComputedStyle(document.documentElement);
  const color = (name) => css.getPropertyValue(name).trim();
  const dpr = window.devicePixelRatio || 1;
  const width = canvas.clientWidth;
  const height = 220;
  canvas.width = Math.round(width * dpr);
  canvas.height = Math.round(height * dpr);
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, width, height);

  const data = state.summary.by_category;
  const pad = { top: 12, right: 8, bottom: 28, left: 44 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;
  const maxUnits = niceMax(Math.max(...data.map((d) => d.total_cents)) / 100);
  const font = "12px system-ui, -apple-system, Segoe UI, sans-serif";

  // Recessive grid and y-axis labels.
  ctx.font = font;
  ctx.textBaseline = "middle";
  ctx.textAlign = "right";
  for (let i = 0; i <= 4; i++) {
    const y = pad.top + plotH - (plotH * i) / 4;
    ctx.strokeStyle = i === 0 ? color("--line") : color("--grid");
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(pad.left, Math.round(y) + 0.5);
    ctx.lineTo(width - pad.right, Math.round(y) + 0.5);
    ctx.stroke();
    ctx.fillStyle = color("--ink-2");
    ctx.fillText(compact((maxUnits * i) / 4), pad.left - 8, y);
  }

  // Bars: thin, single hue, 4px rounded data end anchored to the baseline.
  const slot = plotW / data.length;
  const barW = Math.min(48, slot * 0.5);
  chartBars = [];
  ctx.textAlign = "center";
  ctx.textBaseline = "top";
  data.forEach((d, i) => {
    const x = pad.left + slot * i + (slot - barW) / 2;
    const h = (d.total_cents / 100 / maxUnits) * plotH;
    ctx.fillStyle = color("--bar");
    if (h > 0) roundedTopRect(ctx, x, pad.top + plotH - h, barW, h, 4);
    ctx.fillStyle = color("--ink-2");
    ctx.fillText(CATEGORY_LABELS[d.category], pad.left + slot * (i + 0.5), pad.top + plotH + 8);
    chartBars.push({ x0: pad.left + slot * i, x1: pad.left + slot * (i + 1), cx: x + barW / 2, top: pad.top + plotH - h, d });
  });
}

function onChartHover(event) {
  const tip = $("#chart-tip");
  const rect = event.currentTarget.getBoundingClientRect();
  const x = event.clientX - rect.left;
  const bar = chartBars.find((b) => x >= b.x0 && x < b.x1); // whole column is the hit target
  if (!bar) { tip.hidden = true; return; }
  tip.textContent = `${CATEGORY_LABELS[bar.d.category]}: ${fmt(bar.d.total_cents)} ${state.group.currency}`;
  tip.style.left = `${bar.cx}px`;
  tip.style.top = `${Math.min(bar.top, 190)}px`;
  tip.hidden = false;
}

/* ---------- expense form ---------- */

function splitType() {
  return $("#expense-form").querySelector('input[name="split_type"]:checked').value;
}

/** Build one row per member; keep values the user already typed when re-rendering. */
function renderSplitRows(values = null) {
  const type = splitType();
  const container = $("#split-rows");
  const previous = values || readSplitInputs();
  container.dataset.type = type;
  container.replaceChildren(...state.group.members.map((m) => {
    const prev = previous[m.id];
    const control = type === "equal"
      ? el("input", { type: "checkbox", name: `split-${m.id}`, checked: prev === undefined ? true : Boolean(prev.checked), oninput: updateSplitStatus })
      : el("input", { type: "text", inputmode: "decimal", name: `split-${m.id}`, placeholder: type === "percent" ? "%" : "0.00", value: prev && prev.value ? prev.value : "", oninput: updateSplitStatus, "aria-label": `${m.name} ${type === "percent" ? "percentage" : "amount"}` });
    return type === "equal"
      ? el("label", { class: "split-row" }, el("span", { class: "who" }, control, m.name))
      : el("label", { class: "split-row" }, el("span", { class: "who" }, m.name), control, type === "percent" ? "%" : "");
  }));
  updateSplitStatus();
}

function readSplitInputs() {
  const out = {};
  for (const input of $("#split-rows").querySelectorAll("input")) {
    const id = Number(input.name.replace("split-", ""));
    out[id] = input.type === "checkbox" ? { checked: input.checked } : { value: input.value };
  }
  // Values typed for one split type do not carry over to another.
  return $("#split-rows").dataset.type === splitType() ? out : {};
}

const ZERO_SHARE_MESSAGE = "Each amount must be greater than 0. Clear the box for members who owe nothing.";

function updateSplitStatus() {
  const status = $("#split-status");
  const type = splitType();
  const total = parseCents($("#expense-form").amount.value);
  const inputs = [...$("#split-rows").querySelectorAll("input")];
  let ok = false;
  let text;
  if (type === "equal") {
    const n = inputs.filter((i) => i.checked).length;
    ok = n > 0;
    text = !ok ? "Select at least one member."
      : Number.isNaN(total) ? `Split equally among ${n}.`
        : `Split equally among ${n}: about ${fmt(Math.floor(total / n))} each.`;
  } else if (type === "exact") {
    const filled = inputs.filter((i) => i.value.trim() !== "");
    const cents = filled.map((i) => parseCents(i.value));
    if (cents.some(Number.isNaN)) { text = "Amounts must be numbers with at most 2 decimals."; }
    else if (cents.some((c) => c === 0)) { text = ZERO_SHARE_MESSAGE; }
    else {
      const sum = cents.reduce((a, b) => a + b, 0);
      if (Number.isNaN(total)) text = `Assigned ${fmt(sum)}. Enter the total amount above.`;
      else {
        const left = total - sum;
        ok = filled.length > 0 && Math.abs(left) <= 1;
        text = `Assigned ${fmt(sum)} of ${fmt(total)} · ${left === 0 ? "all assigned" : left > 0 ? `${fmt(left)} left` : `${fmt(-left)} too much`}`;
      }
    }
  } else {
    const filled = inputs.filter((i) => i.value.trim() !== "");
    const bps = filled.map((i) => parseCents(i.value));
    if (bps.some(Number.isNaN)) { text = "Percentages must be numbers with at most 2 decimals."; }
    else if (bps.some((b) => b === 0)) { text = ZERO_SHARE_MESSAGE; }
    else {
      const sum = bps.reduce((a, b) => a + b, 0);
      ok = filled.length > 0 && Math.abs(10000 - sum) <= 1;
      text = `Total ${fmt(sum)}% · ${sum === 10000 ? "adds up to 100%" : sum < 10000 ? `${fmt(10000 - sum)}% left` : `${fmt(sum - 10000)}% too much`}`;
    }
  }
  status.textContent = text;
  status.className = `small ${ok ? "split-ok" : "split-bad"}`;
}

function collectExpense() {
  const form = $("#expense-form");
  const type = splitType();
  const splits = [];
  for (const input of $("#split-rows").querySelectorAll("input")) {
    const memberId = Number(input.name.replace("split-", ""));
    if (type === "equal") {
      if (input.checked) splits.push({ member_id: memberId });
    } else if (input.value.trim() !== "") {
      const value = input.value.trim().replace(/,/g, "");
      splits.push(type === "exact" ? { member_id: memberId, amount: value } : { member_id: memberId, percent: value });
    }
  }
  if (!splits.length) throw new Error("Choose at least one member to split this expense with.");
  return {
    description: form.description.value.trim(),
    amount: form.amount.value.trim().replace(/,/g, ""),
    payer_id: Number(form.payer_id.value),
    date: form.date.value,
    category: form.category.value,
    split_type: type,
    splits,
  };
}

function startEdit(expense) {
  const form = $("#expense-form");
  state.editingId = expense.id;
  form.description.value = expense.description;
  form.amount.value = expense.amount;
  form.payer_id.value = String(expense.payer_id);
  form.date.value = expense.date;
  form.category.value = expense.category;
  form.querySelector(`input[name="split_type"][value="${expense.split_type}"]`).checked = true;
  const values = {};
  for (const m of state.group.members) {
    const share = expense.splits.find((s) => s.member_id === m.id);
    if (expense.split_type === "equal") values[m.id] = { checked: Boolean(share) };
    else if (share) values[m.id] = { value: expense.split_type === "percent" ? share.percent : share.share };
  }
  renderSplitRows(values);
  $("#expense-form-title").textContent = `Edit expense: ${expense.description}`;
  $("#expense-submit").textContent = "Save changes";
  $("#expense-cancel").hidden = false;
  form.scrollIntoView({ behavior: "smooth", block: "center" });
}

function resetExpenseForm() {
  const form = $("#expense-form");
  form.reset();
  form.date.value = today();
  state.editingId = null;
  $("#expense-form-title").textContent = "Add expense";
  $("#expense-submit").textContent = "Add expense";
  $("#expense-cancel").hidden = true;
  if (state.group) renderSplitRows({});
}

/* ---------- accounts ---------- */

function showAuth() {
  const appearing = $("#auth-view").hidden;
  state.user = null;
  state.group = null;
  $("#auth-view").hidden = false;
  $("#app-view").hidden = true;
  $("#user-box").hidden = true;
  $("#join-hint").hidden = !sessionStorage.getItem("pendingJoin");
  // Returning users log in; "Create account" is one click away. Only when the view appears,
  // so a tab the user already picked is never switched under them.
  if (appearing) switchTab(false);
}

async function showApp(user) {
  state.user = user;
  $("#auth-view").hidden = true;
  $("#app-view").hidden = false;
  $("#user-box").hidden = false;
  $("#user-name").textContent = `${user.name} (${user.email})`;
  $("#group-form").my_name.value = user.name;
  const pending = sessionStorage.getItem("pendingJoin");
  if (pending) {
    sessionStorage.removeItem("pendingJoin");
    try {
      const group = await api("POST", "/api/groups/join", { code: pending });
      await loadGroups();
      await selectGroup(group.id);
      return;
    } catch (err) {
      // A stale or mistyped invite link must not hide the user's own trips.
      showError(`Could not join with the invite link: ${err.message}`);
    }
  }
  await loadGroups();
  const match = location.hash.match(/group=(\d+)/);
  const wanted = match && state.groups.find((g) => g.id === Number(match[1]));
  const first = wanted || state.groups[0];
  if (first) await selectGroup(first.id);
  else { state.group = null; renderAll(); }
}

function switchTab(register) {
  $("#tab-login").classList.toggle("active", !register);
  $("#tab-register").classList.toggle("active", register);
  $("#login-form").hidden = register;
  $("#register-form").hidden = !register;
}

/* ---------- event wiring ---------- */

function wire() {
  $("#error-close").addEventListener("click", clearError);

  $("#tab-login").addEventListener("click", () => switchTab(false));
  $("#tab-register").addEventListener("click", () => switchTab(true));
  $("#login-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    run(async () => {
      const { user } = await api("POST", "/api/auth/login", { email: form.email.value.trim(), password: form.password.value });
      form.reset();
      await showApp(user);
    }, form.querySelector("button[type=submit]"));
  });
  $("#register-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    run(async () => {
      const { user } = await api("POST", "/api/auth/register", {
        name: form.name.value.trim(), email: form.email.value.trim(), password: form.password.value,
      });
      form.reset();
      await showApp(user);
    }, form.querySelector("button[type=submit]"));
  });
  $("#logout").addEventListener("click", () => run(async () => {
    await api("POST", "/api/auth/logout");
    // A fresh page load: no trip data of this user stays behind in the (hidden) page.
    location.replace(location.pathname);
  }));

  $("#join-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    run(async () => {
      const group = await api("POST", "/api/groups/join", { code: form.code.value.trim() });
      form.reset();
      await loadGroups();
      await selectGroup(group.id);
    }, form.querySelector("button[type=submit]"));
  });

  $("#copy-invite").addEventListener("click", (e) => run(async () => {
    const link = inviteLink();
    try {
      await navigator.clipboard.writeText(link);
      e.target.textContent = "Link copied ✓";
    } catch {
      window.prompt("Copy this invite link:", link);
    }
    setTimeout(() => { e.target.textContent = "Copy invite link"; }, 2000);
  }));
  $("#regen-invite").addEventListener("click", (e) => run(async () => {
    if (!confirm("Make a new invite code? The old link will stop working.")) return;
    await api("POST", `/api/groups/${state.group.id}/invite`);
    await refreshAll();
  }, e.currentTarget));

  $("#load-demo").addEventListener("click", (e) => run(async () => {
    const group = await api("POST", "/api/demo");
    await loadGroups();
    await selectGroup(group.id);
  }, e.currentTarget));

  $("#group-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    run(async () => {
      const members = form.members.value.split(",").map((s) => s.trim()).filter(Boolean);
      const myName = form.my_name.value.trim();
      const group = await api("POST", "/api/groups", {
        name: form.name.value.trim(), currency: form.currency.value.trim(), members,
        ...(myName ? { my_name: myName } : {}),
      });
      form.reset();
      form.currency.value = "INR";
      form.my_name.value = state.user.name;
      await loadGroups();
      await selectGroup(group.id);
    }, form.querySelector("button[type=submit]"));
  });

  $("#delete-group").addEventListener("click", (e) => run(async () => {
    if (!confirm(`Delete the trip "${state.group.name}" with all its expenses?`)) return;
    await api("DELETE", `/api/groups/${state.group.id}`);
    state.group = null;
    await loadGroups();
    await selectGroup(null);
  }, e.currentTarget));

  $("#member-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    run(async () => {
      await api("POST", `/api/groups/${state.group.id}/members`, { name: form.name.value.trim() });
      form.reset();
      await refreshAll();
    }, form.querySelector("button[type=submit]"));
  });

  const expenseForm = $("#expense-form");
  expenseForm.addEventListener("change", (e) => {
    if (e.target.name === "split_type") renderSplitRows();
  });
  expenseForm.amount.addEventListener("input", updateSplitStatus);
  $("#expense-cancel").addEventListener("click", resetExpenseForm);
  expenseForm.addEventListener("submit", (e) => {
    e.preventDefault();
    run(async () => {
      const body = collectExpense();
      const base = `/api/groups/${state.group.id}/expenses`;
      if (state.editingId) await api("PUT", `${base}/${state.editingId}`, body);
      else await api("POST", base, body);
      resetExpenseForm();
      await refreshAll();
    }, $("#expense-submit"));
  });

  $("#settlement-form").addEventListener("submit", (e) => {
    e.preventDefault();
    const form = e.currentTarget;
    run(async () => {
      await api("POST", `/api/groups/${state.group.id}/settlements`, {
        from_member_id: Number(form.from_member_id.value),
        to_member_id: Number(form.to_member_id.value),
        amount: form.amount.value.trim().replace(/,/g, ""),
        date: today(),
        note: form.note.value.trim(),
      });
      form.amount.value = "";
      form.note.value = "";
      await refreshAll();
    }, form.querySelector("button[type=submit]"));
  });

  const canvas = $("#category-chart");
  canvas.addEventListener("mousemove", onChartHover);
  canvas.addEventListener("mouseleave", () => { $("#chart-tip").hidden = true; });
  window.addEventListener("resize", drawChart);
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", drawChart);
}

async function init() {
  wire();
  $("#expense-form").date.value = today();
  const join = location.hash.match(/join=([A-Za-z0-9-]+)/);
  if (join) {
    sessionStorage.setItem("pendingJoin", join[1]);
    history.replaceState(null, "", location.pathname);
  }
  await run(async () => {
    let user = null;
    try { user = await api("GET", "/api/auth/me"); } catch { /* not logged in */ }
    if (user) await showApp(user);
    else showAuth();
  });
}

init();
