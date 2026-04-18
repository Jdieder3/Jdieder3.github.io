import { sparkline } from "/lib/sparkline.js";

const LIST = document.getElementById("cluster-list");
const SUMMARY = document.querySelector("#summary .summary-inner");
const TEMPLATE = document.getElementById("cluster-template");

async function load() {
  let data;
  try {
    const res = await fetch("/data/trends.json", { cache: "no-cache" });
    if (!res.ok) throw new Error(`${res.status}`);
    data = await res.json();
  } catch (e) {
    SUMMARY.innerHTML = `<span class="warn">no trends published yet.</span> the detector runs daily via GitHub Actions and needs ~2 weeks of history before growth scores are meaningful. check back soon.`;
    return;
  }
  render(data);
}

function render(data) {
  const { updated, clusters, total_clusters, total_tracks_with_features } = data;
  const parts = [
    `updated <strong>${updated}</strong>`,
    `${total_clusters ?? clusters.length} clusters`,
    `${total_tracks_with_features ?? "?"} tracks analyzed`,
  ];
  SUMMARY.innerHTML = parts.join(" · ");

  LIST.innerHTML = "";
  if (!clusters.length) {
    SUMMARY.innerHTML += ` · <span class="warn">no clusters ranked yet — still collecting data</span>`;
    return;
  }

  clusters.forEach((c, i) => LIST.appendChild(card(c, i + 1)));
}

function card(c, rank) {
  const node = TEMPLATE.content.firstElementChild.cloneNode(true);
  const link = node.querySelector(".cluster-link");
  link.href = `/cluster.html?id=${encodeURIComponent(c.id)}`;

  node.querySelector(".cluster-rank").textContent = String(rank).padStart(2, "0");
  node.querySelector(".cluster-descriptor").textContent = c.descriptor;

  node.querySelector(".cluster-size").textContent = `${c.size} tracks`;

  const growthEl = node.querySelector(".cluster-growth");
  const growthPct = (c.growth_score * 100).toFixed(0);
  growthEl.textContent = `growth ${growthPct}`;
  if (c.growth_score > 1.3) growthEl.classList.add("rising");
  else if (c.growth_score < 0.9) growthEl.classList.add("falling");

  const spark = node.querySelector(".cluster-spark");
  spark.appendChild(sparkline(c.size_series || []));

  const reps = node.querySelector(".cluster-reps");
  (c.representatives || []).slice(0, 3).forEach((t) => {
    const li = document.createElement("li");
    const artist = t.artist ? `${t.artist} — ` : "";
    li.innerHTML = `<span class="platform">${t.platform ?? ""}</span>${escapeHtml(artist + (t.title ?? "untitled"))}`;
    reps.appendChild(li);
  });

  return node;
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
  ));
}

load();
