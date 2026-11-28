const MAX_LENGTH = 280;

const select = document.getElementById("batch-select");
const postsEl = document.getElementById("posts");
const metaEl = document.getElementById("meta");
const template = document.getElementById("post-template");

async function getJSON(path) {
  const res = await fetch(path, { cache: "no-cache" });
  if (!res.ok) throw new Error(`${path}: ${res.status}`);
  return res.json();
}

function formatDate(iso) {
  return new Date(iso).toLocaleString(undefined, {
    weekday: "short", year: "numeric", month: "short", day: "numeric",
    hour: "2-digit", minute: "2-digit",
  });
}

function renderPost(post) {
  const node = template.content.cloneNode(true);
  const kind = node.querySelector(".kind");
  kind.textContent = post.kind === "news" ? "News" : "Free-form";
  kind.classList.add(post.kind);

  const length = node.querySelector(".length");
  length.textContent = `${post.length} / ${MAX_LENGTH}`;
  length.classList.toggle("over", post.length > MAX_LENGTH);

  node.querySelector(".text").textContent = post.text;
  node.querySelector(".angle").textContent = post.angle;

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
  return node;
}

async function showBatch(id) {
  const batch = await getJSON(`data/batches/${id}.json`);
  metaEl.textContent = `Generated ${formatDate(batch.generated_at)} · ${batch.model}`;
  postsEl.replaceChildren(...batch.posts.map(renderPost));
}

async function init() {
  const index = await getJSON("data/index.json");
  if (index.length === 0) {
    metaEl.textContent = "No batches yet. Run the workflow to generate the first one.";
    return;
  }
  for (const entry of index) {
    const option = document.createElement("option");
    option.value = entry.id;
    option.textContent = formatDate(entry.generated_at);
    select.append(option);
  }
  const requested = new URLSearchParams(location.search).get("batch");
  select.value = index.some((e) => e.id === requested) ? requested : index[0].id;
  select.addEventListener("change", () => {
    history.replaceState(null, "", `?batch=${select.value}`);
    showBatch(select.value);
  });
  await showBatch(select.value);
}

init().catch((err) => {
  metaEl.textContent = `Failed to load: ${err.message}`;
});
