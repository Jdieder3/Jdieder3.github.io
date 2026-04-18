import { sparkline, radar, scatter } from "/lib/sparkline.js";

const params = new URLSearchParams(location.search);
const id = params.get("id");

async function load() {
  if (!id) {
    document.getElementById("descriptor").textContent = "no cluster selected";
    return;
  }

  let detail;
  try {
    const res = await fetch(`/data/clusters/${encodeURIComponent(id)}.json`, { cache: "no-cache" });
    if (!res.ok) throw new Error(`${res.status}`);
    detail = await res.json();
  } catch (e) {
    document.getElementById("descriptor").textContent = "cluster not found";
    return;
  }

  render(detail);
}

function render(d) {
  document.title = `${d.descriptor} · dieder/sounds`;
  document.getElementById("descriptor").textContent = d.descriptor;
  document.getElementById("detail-size").textContent = `${d.size} tracks`;
  document.getElementById("detail-growth").textContent = `growth ${(d.growth_score * 100).toFixed(0)}`;
  document.getElementById("detail-updated").textContent = `updated ${d.updated}`;

  const growthEl = document.getElementById("growth-chart");
  growthEl.appendChild(sparkline(d.size_series || [], { width: 280, height: 90 }));

  renderRadar(d.feature_centroid);
  renderScatter(d);
  renderTracks(d.tracks || []);
}

function renderRadar(centroid) {
  const host = document.getElementById("radar-chart");
  if (!centroid) return;

  // Normalized axes: each mapped into 0..1 via reasonable empirical ranges.
  const axes = [
    { label: "tempo", value: normalize(centroid.tempo, 60, 180) },
    { label: "bright", value: normalize(centroid.spec_centroid, 400, 4500) },
    { label: "energy", value: normalize(centroid.rms_mean, 0.005, 0.22) },
    { label: "busy", value: normalize(centroid.onset_rate, 0.5, 8) },
    { label: "noise", value: normalize(centroid.zcr_mean, 0.02, 0.22) },
    { label: "width", value: normalize(centroid.spec_bandwidth, 600, 3500) },
  ];
  host.appendChild(radar(axes.map((a) => a.label), axes.map((a) => a.value), { size: 240 }));
}

function renderScatter(d) {
  const host = document.getElementById("scatter-chart");
  const memberIds = new Set((d.tracks || []).map((t) => t.id));
  const points = (d.tracks || []).map((t) => ({ id: t.id, x: t.embedding?.[0] ?? 0, y: t.embedding?.[1] ?? 0 }));
  host.appendChild(scatter(points, memberIds, { size: 240 }));
}

function renderTracks(tracks) {
  const list = document.getElementById("track-list");
  list.innerHTML = "";
  tracks
    .slice()
    .sort((a, b) => (b.velocity ?? 0) - (a.velocity ?? 0))
    .forEach((t) => {
      const li = document.createElement("li");
      const artist = t.artist ? escapeHtml(t.artist) : "—";
      const title = escapeHtml(t.title || "untitled");
      li.innerHTML = `
        <div class="track-main">
          <a href="${escapeAttr(t.url)}" target="_blank" rel="noopener noreferrer">
            <span class="artist">${artist}</span> <span class="title">— ${title}</span>
          </a>
        </div>
        <div class="platform">${escapeHtml(t.platform || "")}</div>
      `;
      list.appendChild(li);
    });
}

function normalize(v, lo, hi) {
  if (v === null || v === undefined || Number.isNaN(v)) return 0;
  return Math.max(0, Math.min(1, (v - lo) / (hi - lo)));
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
  ));
}
function escapeAttr(s) { return escapeHtml(s); }

load();
