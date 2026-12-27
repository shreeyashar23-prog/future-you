const $ = (id) => document.getElementById(id);
const form = $("inputs");
const STORE = "future-you-profile";

let profile;
let now = null; // projection for the current inputs
let choice = null; // comparison being shown, if any
let history = [];
let latest = 0;

const dollars = (n) => (n < 0 ? "-" : "") + "$" + Math.abs(Math.round(n)).toLocaleString("en-CA");
const short = (n) => {
  const a = Math.abs(n);
  const text = a >= 1e6 ? +(a / 1e6).toFixed(2) + "M" : a >= 1000 ? +(a / 1000).toFixed(1) + "k" : String(a);
  return (n < 0 ? "-$" : "$") + text;
};

async function post(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) throw new Error(`${url} returned ${response.status}`);
  return response;
}

/* Inputs */

function fillForm() {
  for (const field of form.elements) if (field.name) field.value = profile[field.name];
  showSliderValues();
}

function showSliderValues() {
  for (const slider of form.querySelectorAll("[type=range]")) slider.nextElementSibling.value = slider.value + "%";
}

function readForm() {
  const next = {};
  for (const field of form.elements) {
    if (field.name) next[field.name] = field.tagName === "SELECT" ? field.value : field.valueAsNumber;
  }
  return next;
}

form.addEventListener("submit", (event) => event.preventDefault());
form.addEventListener("input", () => {
  showSliderValues();
  const bad = [...form.elements].find((field) => field.name && (field.value === "" || !field.checkValidity()));
  if (bad) {
    $("input-error").textContent = `${bad.closest("label").textContent.trim()}: enter a number from ${bad.min} to ${Number(bad.max).toLocaleString("en-CA")}.`;
    return;
  }
  $("input-error").textContent = "";
  profile = readForm();
  saveProfile();
  refresh();
});

function saveProfile() {
  localStorage.setItem(STORE, JSON.stringify(profile));
  $("example-note").hidden = true;
}

async function refresh() {
  const turn = ++latest;
  try {
    const showing = choice;
    const result = showing
      ? await (await post("/api/compare", { profile, choice: showing.choice })).json()
      : null;
    const projection = result ? result.before : await (await post("/api/project", profile)).json();
    if (turn !== latest) return; // a newer change is on its way
    now = projection;
    choice = result;
    $("input-error").textContent = "";
    render();
  } catch {
    if (turn === latest) $("input-error").textContent = "Couldn't update your future. Is the app still running?";
  }
}

/* The future */

function render() {
  const shown = choice ? choice.after : now;
  $("net").textContent = dollars(shown.net_worth_at_40);
  $("range").textContent = `${dollars(shown.low_at_40)} to ${dollars(shown.high_at_40)} if investments do 2 points a year worse or better`;
  $("debt-free").textContent = shown.debt_free_age === null ? "Not by 40" : shown.debt_free_age <= profile.age ? "No debt now" : shown.debt_free_age;
  $("years").textContent = shown.years_of_living_costs === null ? "–" : `${shown.years_of_living_costs} years`;
  $("spend40").textContent = dollars(shown.monthly_spending_at_40);

  $("choice-key").hidden = $("choice-bar").hidden = !choice;
  if (choice) {
    const gap = choice.difference_at_40;
    $("choice-name").textContent = choice.choice.label;
    $("choice-text").textContent = gap === 0
      ? `${choice.choice.label}: no difference at 40.`
      : `${choice.choice.label}: ${dollars(Math.abs(gap))} ${gap < 0 ? "less" : "more"} at 40.`;
  }

  $("rows").replaceChildren(...shown.points.map((p) => {
    const row = document.createElement("tr");
    row.append(...[p.age, dollars(p.net_worth), dollars(p.low), dollars(p.high)].map((value) => {
      const cell = document.createElement("td");
      cell.textContent = value;
      return cell;
    }));
    return row;
  }));
  drawChart();
}

function niceStep(span) {
  const raw = span / 4;
  const power = 10 ** Math.floor(Math.log10(raw));
  return [1, 2, 2.5, 5, 10].find((m) => m * power >= raw) * power;
}

function svg(tag, attributes, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  if (text !== undefined) node.textContent = text;
  return node;
}

function drawChart() {
  const box = $("chart");
  const width = box.clientWidth, height = 280;
  const pad = { left: 56, right: 16, top: 16, bottom: 28 };
  const base = now.points, alt = choice && choice.after.points;

  const values = base.flatMap((p) => [p.low, p.high]).concat(alt ? alt.map((p) => p.net_worth) : [], 0);
  const lowest = Math.min(...values), highest = Math.max(...values, 1);
  const step = niceStep(highest - lowest);
  const min = Math.floor(lowest / step) * step, max = Math.ceil(highest / step) * step;
  const first = base[0].age, last = base.at(-1).age;
  const x = (age) => pad.left + ((age - first) / (last - first)) * (width - pad.left - pad.right);
  const y = (value) => pad.top + ((max - value) / (max - min)) * (height - pad.top - pad.bottom);
  const line = (points, key) => points.map((p, i) => `${i ? "L" : "M"}${x(p.age)} ${y(p[key])}`).join("");

  const root = svg("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": `Net worth from age ${first} to 40. The year by year table below has the values.` });
  for (let v = min; v <= max + step / 2; v += step) {
    const zero = Math.abs(v) < step / 1000;
    root.append(
      svg("line", { x1: pad.left, x2: width - pad.right, y1: y(v), y2: y(v), stroke: zero ? "var(--muted)" : "var(--line)", "stroke-width": 1 }),
      svg("text", { x: pad.left - 8, y: y(v) + 4, "text-anchor": "end" }, zero ? "$0" : short(v)),
    );
  }
  const every = last - first > 10 ? 5 : last - first > 4 ? 2 : 1;
  for (let age = last; age >= first; age -= every) {
    root.append(svg("text", { x: x(age), y: height - 6, "text-anchor": age === last ? "end" : "middle" }, age - every < first ? `Age ${age}` : age));
  }
  const upper = line(base, "high");
  const lower = [...base].reverse().map((p) => `L${x(p.age)} ${y(p.low)}`).join("");
  root.append(svg("path", { d: `${upper}${lower}Z`, fill: "var(--band)" }));
  const paths = [[base, "var(--now)"], ...(alt ? [[alt, "var(--alt)"]] : [])];
  for (const [points, color] of paths) {
    root.append(
      svg("path", { d: line(points, "net_worth"), fill: "none", stroke: color, "stroke-width": 2, "stroke-linejoin": "round" }),
      svg("circle", { cx: x(last), cy: y(points.at(-1).net_worth), r: 5, fill: color, stroke: "var(--surface)", "stroke-width": 2 }),
    );
  }
  const cross = svg("line", { y1: pad.top, y2: height - pad.bottom, stroke: "var(--muted)", "stroke-width": 1, visibility: "hidden" });
  root.append(cross);

  const tip = $("tip");
  root.addEventListener("pointermove", (event) => {
    const at = event.clientX - root.getBoundingClientRect().left;
    const i = Math.max(0, Math.min(base.length - 1, Math.round(((at - pad.left) / (width - pad.left - pad.right)) * (last - first))));
    const px = x(base[i].age);
    cross.setAttribute("x1", px);
    cross.setAttribute("x2", px);
    cross.setAttribute("visibility", "visible");
    tip.textContent = `Age ${base[i].age}\nCurrent path ${dollars(base[i].net_worth)}` + (alt ? `\n${choice.choice.label} ${dollars(alt[i].net_worth)}` : "");
    tip.hidden = false;
    tip.style.left = Math.max(8, Math.min(px + 28, box.offsetWidth - tip.offsetWidth)) + "px";
  });
  root.addEventListener("pointerleave", () => {
    tip.hidden = true;
    cross.setAttribute("visibility", "hidden");
  });
  tip.hidden = true;
  box.replaceChildren(root);
}

new ResizeObserver(() => now && drawChart()).observe($("chart"));

$("clear").addEventListener("click", () => {
  choice = null;
  refresh();
});
$("keep").addEventListener("click", () => {
  profile = choice.profile_after;
  choice = null;
  fillForm();
  saveProfile();
  refresh();
});

/* Chat */

function say(who, text) {
  const node = document.createElement("div");
  node.className = `turn ${who}`;
  node.textContent = text;
  $("log").append(node);
  scrollLog();
  return node;
}

function note(text, bad) {
  const node = document.createElement("p");
  node.className = bad ? "note bad" : "note";
  node.textContent = text;
  $("log").append(node);
  scrollLog();
}

function scrollLog() {
  $("log").scrollTop = $("log").scrollHeight;
}

async function* events(response) {
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    buffer += value;
    const parts = buffer.split("\n\n");
    buffer = parts.pop();
    for (const part of parts) yield JSON.parse(part.slice(6));
  }
}

async function ask(message) {
  const button = $("ask").querySelector("button");
  button.disabled = true;
  $("prompts").hidden = true;
  say("me", message);
  const bubble = say("them", "…");
  let text = "", failed = false;
  try {
    const response = await post("/api/chat", { profile, message, history: history.slice(-20) });
    for await (const event of events(response)) {
      if (event.type === "text") {
        text += event.text;
        bubble.textContent = text.trimEnd() || "…";
        scrollLog();
      } else if (event.type === "choice") {
        choice = event.result;
        refresh();
      } else if (event.type === "check") {
        if (event.unsupported.length) note(`Not from your projection: ${event.unsupported.join(", ")}. Don't rely on it.`, true);
        else if (event.has_amounts) note("Dollar figures checked against your projection.");
      } else if (event.type === "error") {
        failed = true;
        note(event.text, true);
      }
    }
  } catch {
    failed = true;
    note("Lost the connection to the app. Check it's still running, then ask again.", true);
  }
  if (!text.trim()) bubble.remove();
  if (!failed && text.trim()) {
    history.push({ role: "user", content: message }, { role: "assistant", content: text.trim().slice(0, 4000) });
  }
  button.disabled = false;
}

$("ask").addEventListener("submit", (event) => {
  event.preventDefault();
  const message = $("message").value.trim();
  if (!message || !profile || $("ask").querySelector("button").disabled) return;
  $("message").value = "";
  ask(message);
});

/* Start */

async function start() {
  const { live, example } = await (await fetch("/api/status")).json();
  let saved = null;
  try {
    saved = JSON.parse(localStorage.getItem(STORE));
  } catch {
    localStorage.removeItem(STORE);
  }
  profile = { ...example, ...saved };
  $("example-note").hidden = Boolean(saved);
  $("mode").textContent = live ? "Ask before you spend." : "Demo mode: replies are scripted, the numbers are real. Add an AI key for a real conversation.";
  say("them", "Hey, it's you at 40. Ask me about anything you're about to spend money on.");
  const prompts = ["Should I buy a $1,400 phone?", "What if I cut $80 a month on takeout?"];
  if (live) prompts.push("What should I change first?");
  for (const text of prompts) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = text;
    button.addEventListener("click", () => ask(text));
    $("prompts").append(button);
  }
  fillForm();
  await refresh();
}

start().catch(() => note("Couldn't start. Reload the page, and check the terminal if that doesn't help.", true));
