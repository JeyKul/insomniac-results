// Result list: CPU / GPU tabs, search, filters, sortable columns, best per device.
(() => {
  const all = JSON.parse(document.getElementById("data").textContent);
  const $ = (id) => document.getElementById(id);
  const thead = document.querySelector("#list thead");
  const tbody = document.querySelector("#list tbody");
  const columns = {
    cpu: [
      { key: "rank", label: "#" },
      { key: "device", label: "Device" },
      { key: "single", label: "Single-core", num: true, bar: true },
      { key: "multi", label: "Multi-core", num: true, bar: true },
      { key: "platform", label: "Platform", small: true },
      { key: "status", label: "Status" },
      { key: "submitter", label: "By", small: true },
      { key: "createdAt", label: "Date", small: true },
    ],
    gpu: [
      { key: "rank", label: "#" },
      { key: "device", label: "Device" },
      { key: "gpuScore", label: "GPU score", num: true, bar: true },
      { key: "api", label: "API" },
      { key: "platform", label: "Platform", small: true },
      { key: "status", label: "Status" },
      { key: "submitter", label: "By", small: true },
      { key: "createdAt", label: "Date", small: true },
    ],
  };
  let kind = location.hash === "#gpu" ? "gpu" : "cpu";
  let sort = { key: kind === "gpu" ? "gpuScore" : "multi", asc: false };

  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const score = (v) => (!v ? "—" : v < 10 ? v.toFixed(1) : Math.round(v).toLocaleString("en-US"));
  const api = (v, platform) => ({ vulkan: "Vulkan", opengl: platform === "android" ? "OpenGL ES" : "OpenGL",
    opengl3: platform === "android" ? "OpenGL ES 3.0" : "OpenGL 3.3" })[v] || "";
  const platform = (v) => ({ android: "Android", windows: "Windows", linux: "Linux" })[v] || v;

  function filtered() {
    const q = $("q").value.trim().toLowerCase();
    const plat = $("platform").value, status = $("status").value, gapi = $("api").value, tag = $("tag").value;
    let rows = all.filter((r) => r.kind === kind)
      .filter((r) => !plat || r.platform === plat)
      .filter((r) => !status || r.status === status)
      .filter((r) => kind !== "gpu" || !gapi || r.api === gapi)
      .filter((r) => !tag || (tag.startsWith("!") ? !r.tags.includes(tag.slice(1)) : r.tags.includes(tag)))
      .filter((r) => !q || [r.device, r.chip, r.cpu, r.gpu, r.os, r.submitter, r.manufacturer].join(" ").toLowerCase().includes(q));
    if ($("best").checked) {
      const main = kind === "gpu" ? "gpuScore" : "multi";
      const best = new Map();
      for (const r of rows) {
        const key = (r.device + "|" + r.chip + "|" + (kind === "gpu" ? r.api : "")).toLowerCase();
        if (!best.has(key) || r[main] > best.get(key)[main]) best.set(key, r);
      }
      rows = [...best.values()];
    }
    const k = sort.key === "rank" ? (kind === "gpu" ? "gpuScore" : "multi") : sort.key;
    rows.sort((a, b) => {
      const x = a[k], y = b[k];
      const c = typeof x === "number" ? x - y : String(x).localeCompare(String(y));
      return sort.asc ? c : -c;
    });
    return rows;
  }

  function render() {
    document.querySelectorAll(".tabs a").forEach((a) => a.classList.toggle("active", a.dataset.kind === kind));
    document.querySelectorAll(".gpu-only").forEach((el) => (el.hidden = kind !== "gpu"));
    const cols = columns[kind];
    thead.innerHTML = "<tr>" + cols.map((c) =>
      `<th data-key="${c.key}" class="${c.num ? "num" : ""} ${c.small ? "hide-small" : ""} ${sort.key === c.key ? "sorted" + (sort.asc ? " asc" : "") : ""}">${c.label}</th>`).join("") + "</tr>";
    const rows = filtered();
    const max = {};
    for (const c of cols) if (c.bar) max[c.key] = Math.max(1, ...rows.map((r) => r[c.key] || 0));
    tbody.innerHTML = rows.map((r, i) => "<tr data-id=\"" + esc(r.id) + "\">" + cols.map((c) => {
      switch (c.key) {
        case "rank": return `<td class="rank">${i + 1}</td>`;
        case "device": return `<td class="dev"><b>${esc(r.device)}</b><small>${esc(r.chip || r.cpu)}${kind === "gpu" && r.gpu ? " · " + esc(r.gpu) : ""}</small></td>`;
        case "status": return `<td><span class="badge ${esc(r.status)}">${r.status === "verified" ? "Verified" : "Checked"}</span>${r.tags.includes("unlocked bootloader") ? '<span class="tag">unlocked</span>' : ""}</td>`;
        case "api": return `<td>${api(r.api, r.platform)}</td>`;
        case "platform": return `<td class="hide-small">${esc(platform(r.platform))}</td>`;
        case "submitter": return `<td class="hide-small">${esc(r.submitter || "anonymous")}</td>`;
        case "createdAt": return `<td class="hide-small">${esc(r.createdAt.slice(0, 10))}</td>`;
        default: return `<td class="num"><b>${score(r[c.key])}</b>${c.bar && r[c.key] ? `<span class="bar" style="width:${(100 * r[c.key] / max[c.key]).toFixed(1)}%"></span>` : ""}</td>`;
      }
    }).join("") + "</tr>").join("");
    $("empty").hidden = rows.length > 0;
  }

  thead.addEventListener("click", (ev) => {
    const th = ev.target.closest("th");
    if (!th) return;
    const key = th.dataset.key;
    sort = { key, asc: sort.key === key ? !sort.asc : ["device", "platform", "status", "submitter", "api"].includes(key) };
    render();
  });
  tbody.addEventListener("click", (ev) => {
    const tr = ev.target.closest("tr[data-id]");
    if (tr) location.href = "r/" + tr.dataset.id + ".html";
  });
  window.addEventListener("hashchange", () => {
    kind = location.hash === "#gpu" ? "gpu" : "cpu";
    sort = { key: kind === "gpu" ? "gpuScore" : "multi", asc: false };
    render();
  });
  ["q", "platform", "status", "api", "tag", "best"].forEach((id) => $(id).addEventListener("input", render));
  render();
})();
