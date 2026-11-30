const MAX_LENGTH = 280;
const REPO = "tomi-sormunen/subversion-joke-generator";
const API = `https://api.github.com/repos/${REPO}`;
const FEEDBACK_URL = `${API}/contents/docs/data/feedback.json`;
const DISPATCH_URL = `${API}/actions/workflows/oneoff.yml/dispatches`;
const ACTIONS_PAGE = `https://github.com/${REPO}/actions/workflows/oneoff.yml`;
const TOKEN_KEY = "github-token";
const POLL_MS = 30_000;
const POLL_GIVE_UP_MS = 15 * 60_000;

const select = document.getElementById("batch-select");
const postsEl = document.getElementById("posts");
const runnersUpEl = document.getElementById("runners-up");
const runnersUpPostsEl = document.getElementById("runners-up-posts");
const metaEl = document.getElementById("meta");
const statusEl = document.getElementById("status");
const archiveEl = document.getElementById("archive-tree");
const template = document.getElementById("post-template");
const settings = document.getElementById("settings");
const settingsReason = document.getElementById("settings-reason");
const tokenInput = document.getElementById("token-input");
const requestForm = document.getElementById("request-form");
const requestInput = document.getElementById("request-input");
const requestStatus = document.getElementById("request-status");

let index = [];

// ---------- token (per-browser convenience, so storage errors are tolerated) ----------

function readToken() {
  try { return localStorage.getItem(TOKEN_KEY); } catch { return null; }
}

function writeToken(value) {
  try {
    if (value) localStorage.setItem(TOKEN_KEY, value);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    showStatus("This browser blocks local storage, so the token can't be saved.");
  }
}

function showStatus(message) {
  statusEl.textContent = message;
  statusEl.hidden = !message;
}

function openSettings(reason) {
  settingsReason.textContent = reason ?? "";
  settingsReason.hidden = !reason;
  tokenInput.value = readToken() ?? "";
  settings.showModal();
}

function githubHeaders() {
  return {
    Authorization: `Bearer ${readToken()}`,
    Accept: "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
  };
}

// ---------- feedback store: docs/data/feedback.json via the GitHub contents API ----------

let feedback = null; // { ratings: {key: "up"|"down"}, sha } once loaded with a token
let writeQueue = Promise.resolve();

function decodeBase64(b64) {
  const bytes = Uint8Array.from(atob(b64.replace(/\n/g, "")), (c) => c.charCodeAt(0));
  return new TextDecoder().decode(bytes);
}

function encodeBase64(text) {
  return btoa(String.fromCharCode(...new TextEncoder().encode(text)));
}

async function loadFeedback() {
  feedback = null;
  if (!readToken()) return;
  const res = await fetch(`${FEEDBACK_URL}?ref=main`, { headers: githubHeaders(), cache: "no-store" });
  if (!res.ok) throw new Error(`Loading ratings failed (${res.status}). Check the token under Setup.`);
  const file = await res.json();
  feedback = { ratings: JSON.parse(decodeBase64(file.content)), sha: file.sha };
}

function saveRating(key, value) {
  // Serialize writes: each commit needs the sha returned by the previous one.
  writeQueue = writeQueue.then(async () => {
    const ratings = { ...feedback.ratings };
    if (value) ratings[key] = value;
    else delete ratings[key];
    const sorted = Object.fromEntries(Object.entries(ratings).sort());
    const res = await fetch(FEEDBACK_URL, {
      method: "PUT",
      headers: githubHeaders(),
      body: JSON.stringify({
        message: `Rate ${key}: ${value ?? "cleared"}`,
        content: encodeBase64(JSON.stringify(sorted, null, 2) + "\n"),
        sha: feedback.sha,
        branch: "main",
      }),
    });
    if (!res.ok) throw new Error(`Saving rating failed (${res.status}). Reload and try again.`);
    feedback = { ratings: sorted, sha: (await res.json()).content.sha };
  });
  return writeQueue;
}

// ---------- formatting ----------

function formatDate(iso) {
  return new Date(iso).toLocaleString(undefined, {
    weekday: "short", year: "numeric", month: "short", day: "numeric",
    hour: "2-digit", minute: "2-digit",
  });
}

function formatTime(iso) {
  return new Date(iso).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
}

// ---------- posts ----------

function paintRating(container, value) {
  for (const button of container.querySelectorAll(".rate")) {
    button.classList.toggle("active", button.dataset.value === value);
  }
}

function renderPost(post, key) {
  const node = template.content.cloneNode(true);
  const kind = node.querySelector(".kind");
  kind.textContent = post.kind === "news" ? "News" : "Free-form";
  kind.classList.add(post.kind);

  const length = node.querySelector(".length");
  length.textContent = `${post.length} / ${MAX_LENGTH}`;
  length.classList.toggle("over", post.length > MAX_LENGTH);

  node.querySelector(".text").textContent = post.text;
  node.querySelector(".angle").textContent = post.angle;
  node.querySelector(".editor-note").textContent = `Editor: ${post.editor_note}`;

  const source = node.querySelector(".source");
  if (post.article) {
    const link = document.createElement("a");
    link.href = post.article.link;
    link.target = "_blank";
    link.rel = "noopener";
    link.textContent = post.article.title;
    source.append(`${post.article.source}: `, link);
  } else {
    source.remove();
  }

  const copy = node.querySelector(".copy");
  copy.addEventListener("click", async () => {
    await navigator.clipboard.writeText(post.text);
    copy.textContent = "Copied";
    setTimeout(() => { copy.textContent = "Copy"; }, 1500);
  });

  node.querySelector(".share").href =
    `https://x.com/intent/tweet?text=${encodeURIComponent(post.text)}`;

  const rating = node.querySelector(".rating");
  paintRating(rating, feedback?.ratings[key]);
  for (const button of rating.querySelectorAll(".rate")) {
    button.addEventListener("click", async () => {
      if (!feedback) {
        openSettings("To rate posts, add a GitHub token first.");
        return;
      }
      const value = feedback.ratings[key] === button.dataset.value ? null : button.dataset.value;
      paintRating(rating, value);
      try {
        await saveRating(key, value);
        showStatus("");
      } catch (err) {
        paintRating(rating, feedback.ratings[key]);
        showStatus(err.message);
      }
    });
  }
  return node;
}

async function showBatch(id) {
  const res = await fetch(`data/batches/${id}.json`, { cache: "no-cache" });
  if (!res.ok) throw new Error(`Batch ${id}: ${res.status}`);
  const batch = await res.json();
  metaEl.textContent = batch.type === "oneoff"
    ? `One-off request: “${batch.request}” · ${formatDate(batch.generated_at)}`
    : `Generated ${formatDate(batch.generated_at)} · ${batch.model}`;

  const rendered = batch.posts.map((post, i) => ({ post, node: renderPost(post, `${id}/${i}`) }));
  postsEl.replaceChildren(...rendered.filter((r) => r.post.picked).map((r) => r.node));
  const rest = rendered.filter((r) => !r.post.picked).map((r) => r.node);
  runnersUpPostsEl.replaceChildren(...rest);
  runnersUpEl.querySelector("summary").textContent = `Runners-up (${rest.length})`;
  runnersUpEl.hidden = rest.length === 0;

  for (const link of archiveEl.querySelectorAll("a")) {
    link.classList.toggle("active", link.dataset.id === id);
  }
}

function selectBatch(id) {
  select.value = id;
  history.replaceState(null, "", `?batch=${id}`);
  return showBatch(id);
}

// ---------- batch list: dropdown + archive tree (year > month > day) ----------

function groupBy(items, keyFn) {
  const groups = new Map();
  for (const item of items) {
    const key = keyFn(item);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(item);
  }
  return groups;
}

function details(label, count, open) {
  const el = document.createElement("details");
  el.open = open;
  const summary = document.createElement("summary");
  summary.append(label, " ");
  const counter = document.createElement("span");
  counter.className = "count";
  counter.textContent = `(${count})`;
  summary.append(counter);
  el.append(summary);
  return el;
}

function batchLink(entry) {
  const link = document.createElement("a");
  link.href = `?batch=${entry.id}`;
  link.dataset.id = entry.id;
  link.textContent = formatTime(entry.generated_at);
  if (entry.type === "oneoff") {
    const tag = document.createElement("span");
    tag.className = "tag";
    tag.textContent = "one-off";
    link.append(" ", tag);
  }
  link.addEventListener("click", (event) => {
    event.preventDefault();
    selectBatch(entry.id);
  });
  return link;
}

function renderArchive() {
  const dated = index.map((entry) => ({ entry, date: new Date(entry.generated_at) }));
  const years = groupBy(dated, (d) => d.date.getFullYear());
  const nodes = [...years].map(([year, inYear], yi) => {
    const yearEl = details(String(year), inYear.length, yi === 0);
    const months = groupBy(inYear, (d) => d.date.toLocaleString(undefined, { month: "long" }));
    [...months].forEach(([month, inMonth], mi) => {
      const monthEl = details(month, inMonth.length, yi === 0 && mi === 0);
      const days = groupBy(inMonth, (d) => d.date.getDate());
      for (const [, inDay] of days) {
        const day = document.createElement("div");
        day.className = "day";
        const label = document.createElement("span");
        label.className = "day-label";
        label.textContent = inDay[0].date.toLocaleDateString(undefined, { weekday: "short", day: "numeric" });
        const links = document.createElement("span");
        links.className = "day-links";
        links.append(...inDay.map((d) => batchLink(d.entry)));
        day.append(label, links);
        monthEl.append(day);
      }
      yearEl.append(monthEl);
    });
    return yearEl;
  });
  archiveEl.replaceChildren(...nodes);
}

function renderDropdown() {
  select.replaceChildren(...index.map((entry) => {
    const option = document.createElement("option");
    option.value = entry.id;
    option.textContent = formatDate(entry.generated_at) + (entry.type === "oneoff" ? " · one-off" : "");
    return option;
  }));
}

async function loadIndex() {
  const res = await fetch(`data/index.json?t=${Date.now()}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`index.json: ${res.status}`);
  index = await res.json();
  renderDropdown();
  renderArchive();
}

// ---------- one-off requests: dispatch the workflow, then wait for the batch ----------

async function dispatchRequest(request) {
  const res = await fetch(DISPATCH_URL, {
    method: "POST",
    headers: githubHeaders(),
    body: JSON.stringify({ ref: "main", inputs: { request } }),
  });
  if (!res.ok) {
    throw new Error(`Request failed (${res.status}). The token needs Actions: Read and write.`);
  }
}

function waitForNewBatch(knownIds) {
  const started = Date.now();
  const timer = setInterval(async () => {
    if (Date.now() - started > POLL_GIVE_UP_MS) {
      clearInterval(timer);
      requestStatus.replaceChildren("Still not here. Check the ");
      const link = document.createElement("a");
      link.href = ACTIONS_PAGE;
      link.target = "_blank";
      link.rel = "noopener";
      link.textContent = "workflow runs";
      requestStatus.append(link, ".");
      return;
    }
    try {
      await loadIndex();
    } catch {
      return; // transient; try again next tick
    }
    const fresh = index.find((e) => e.type === "oneoff" && !knownIds.has(e.id));
    if (fresh) {
      clearInterval(timer);
      requestStatus.textContent = "Ready.";
      await selectBatch(fresh.id);
      postsEl.scrollIntoView({ behavior: "smooth" });
    }
  }, POLL_MS);
}

requestForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!readToken()) {
    openSettings("To request one-off jokes, add a GitHub token first.");
    return;
  }
  const request = requestInput.value.trim();
  const button = requestForm.querySelector("button");
  button.disabled = true;
  try {
    await dispatchRequest(request);
    requestInput.value = "";
    requestStatus.textContent = "On it. This usually takes 3–5 minutes, and this page updates itself.";
    waitForNewBatch(new Set(index.map((e) => e.id)));
  } catch (err) {
    requestStatus.textContent = err.message;
  } finally {
    button.disabled = false;
  }
});

// ---------- settings dialog ----------

document.getElementById("settings-open").addEventListener("click", () => openSettings());

async function applyToken(value) {
  writeToken(value);
  settings.close();
  try {
    await loadFeedback();
    showStatus("");
  } catch (err) {
    showStatus(err.message);
  }
  if (select.value) await showBatch(select.value);
}

document.getElementById("token-save").addEventListener("click", () => applyToken(tokenInput.value.trim()));
document.getElementById("token-clear").addEventListener("click", () => applyToken(null));

// ---------- startup ----------

async function init() {
  await loadIndex();
  if (index.length === 0) {
    metaEl.textContent = "No batches yet. Run the workflow to generate the first one.";
    return;
  }
  select.addEventListener("change", () => selectBatch(select.value));
  try {
    await loadFeedback();
  } catch (err) {
    showStatus(err.message);
  }
  const requested = new URLSearchParams(location.search).get("batch");
  await selectBatch(index.some((e) => e.id === requested) ? requested : index[0].id);
}

init().catch((err) => {
  metaEl.textContent = `Failed to load: ${err.message}`;
});
