// Result boards: CPU / GPU / Memory / Optimized tabs, a top-5 podium,
// search, filters, sortable columns, best per device.
(() => {
  const all = JSON.parse(document.getElementById("data").textContent);
  const placeholders = JSON.parse(document.getElementById("placeholders").textContent);
  const $ = (id) => document.getElementById(id);
  const thead = document.querySelector("#list thead");
  const tbody = document.querySelector("#list tbody");

  const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const score = (v) => (!v ? "—" : v < 10 ? v.toFixed(1) : Math.round(v).toLocaleString("en-US"));
  const gbs = (v) => (!v ? "—" : v.toFixed(v < 100 ? 1 : 0) + " GB/s");
  const ns = (v) => (!v ? "—" : v.toFixed(v < 10 ? 2 : 0) + " ns");
  const platform = (v) => ({ android: "Android", windows: "Windows", linux: "Linux" })[v] || v;
  const pic = (r, big) => {
    const src = big ? r.photo : r.thumb;
    return src ? `<img class="dev-img" src="${esc(src)}" alt=""${big ? "" : " loading=\"lazy\""}>`
               : (r.platform === "android" ? placeholders.android : placeholders.desktop);
  };

  // Per board: the ranking value (higher first unless lowerIsBetter) and the columns.
  const boards = {
    cpu: {
      note: "One complete run: ten workloads, multi-core then single-core (TB-9.5 scale).",
      main: "multi", fmt: score, label: "Multi-core",
      cols: [["single", "Single-core", score, true], ["multi", "Multi-core", score, true]],
    },
    gpu: {
      note: "Six GPU tests (five on OpenGL 3.3 / ES 3.0), scored against the Galaxy S24 Ultra (1000 each).",
      main: "gpuScore", fmt: score, label: "GPU score",
      cols: [["gpuScore", "GPU score", score, true], ["apiName", "API", esc, false]],
    },
    memory: {
      note: "Large-array STREAM TRIAD bandwidth ranks the board; every result page has the full cache sweep, all STREAM kernels and the latency curve.",
      main: "triad", fmt: gbs, label: "TRIAD",
      cols: [["triad", "TRIAD", gbs, true], ["copy", "Copy", gbs, false], ["cachePeak", "Cache peak", gbs, false],
             ["latency", "DRAM latency", ns, false], ["memMode", "Cores", esc, false]],
    },
    optimized: {
      note: "Score Builder: the best of many runs per workload. Higher than a single run by design, so listed on its own.",
      main: "multi", fmt: score, label: "Multi-core",
      cols: [["single", "Single-core", score, true], ["multi", "Multi-core", score, true]],
    },
  };
  const lowerIsBetter = new Set(["latency"]);
  const textCols = new Set(["device", "platform", "status", "submitter", "apiName", "memMode", "createdAt"]);

  // Phone = Android, computer = Windows and Linux.
  const kindOf = (r) => (r.platform === "android" ? "phone" : "computer");
  let kind = "";

  let board = boards[location.hash.slice(1)] ? location.hash.slice(1) : "cpu";
  let sort = { key: boards[board].main, asc: false };

  function filtered() {
    const q = $("q").value.trim().toLowerCase();
    const plat = $("platform").value, status = $("status").value, api = $("api").value, mem = $("memmode").value, tag = $("tag").value;
    const b = boards[board];
    let rows = all.filter((r) => r.board === board && r[b.main] > 0)
      .filter((r) => !kind || kindOf(r) === kind)
      .filter((r) => !plat || r.platform === plat)
      .filter((r) => !status || r.status === status)
      .filter((r) => board !== "gpu" || !api || r.api === api)
      .filter((r) => board !== "memory" || !mem || r.memMode === mem)
      .filter((r) => !tag || (tag.startsWith("!") ? !r.tags.includes(tag.slice(1)) : r.tags.includes(tag)))
      .filter((r) => !q || [r.device, r.sub, r.chip, r.cpu, r.gpu, r.os, r.submitter, r.model].join(" ").toLowerCase().includes(q));
    if ($("best").checked) {
      const best = new Map();
      for (const r of rows) {
        const key = [r.device, r.chip, board === "gpu" ? r.api : "", board === "memory" ? r.memMode : ""].join("|").toLowerCase();
        if (!best.has(key) || r[b.main] > best.get(key)[b.main]) best.set(key, r);
      }
      rows = [...best.values()];
    }
    return rows;
  }

  function sorted(rows) {
    const k = sort.key === "rank" ? boards[board].main : sort.key;
    return rows.slice().sort((a, b) => {
      const x = a[k], y = b[k];
      const c = typeof x === "number" ? x - y : String(x).localeCompare(String(y));
      return sort.asc ? c : -c;
    });
  }

  // A real podium: 4 2 1 3 5 from left to right, step height by place.
  function podium(rows) {
    const b = boards[board];
    const top = rows.slice().sort((x, y) => y[b.main] - x[b.main]).slice(0, 5);
    const order = [3, 1, 0, 2, 4].filter((i) => i < top.length);
    $("podium").innerHTML = order.map((i) => {
      const r = top[i];
      return `<a class="pod p${i + 1}" href="r/${esc(r.id)}.html">
        <div class="pod-img">${pic(r, true)}</div>
        <div class="step">
          <span class="place">${i + 1}</span>
          <b>${esc(r.device)}</b>
          <small>${esc(r.sub || r.chip)}</small>
          <span class="pod-score">${b.fmt(r[b.main])}</span>
          <small>${esc(b.label)}${r.status === "verified" ? ' · <span class="ok">Verified</span>' : ""}</small>
        </div>
      </a>`;
    }).join("");
    $("podium").hidden = top.length === 0;
  }

  function render() {
    const b = boards[board];
    document.querySelectorAll(".tabs a").forEach((a) => a.classList.toggle("active", a.dataset.board === board));
    document.querySelectorAll(".gpu-only").forEach((el) => (el.hidden = board !== "gpu"));
    document.querySelectorAll(".memory-only").forEach((el) => (el.hidden = board !== "memory"));
    $("board-note").textContent = b.note;
    const cols = [["rank", "#"], ["device", "Device"], ...b.cols.map(([k, l]) => [k, l]),
                  ["platform", "Platform"], ["status", "Status"], ["submitter", "By"], ["createdAt", "Date"]];
    thead.innerHTML = "<tr>" + cols.map(([k, l]) => {
      const num = b.cols.some(([ck, , , n]) => ck === k && n) || (b.cols.some(([ck]) => ck === k) && !textCols.has(k));
      const small = ["platform", "submitter", "createdAt"].includes(k);
      const cls = [num ? "num" : "", small ? "hide-small" : "", sort.key === k ? "sorted" + (sort.asc ? " asc" : "") : ""].join(" ");
      return `<th data-key="${k}" class="${cls}">${l}</th>`;
    }).join("") + "</tr>";

    const rows = filtered();
    podium(rows);
    const list = sorted(rows);
    const max = {};
    for (const [k, , , bar] of b.cols) if (bar) max[k] = Math.max(1e-9, ...list.map((r) => r[k] || 0));
    tbody.innerHTML = list.map((r, i) => `<tr data-id="${esc(r.id)}">` + cols.map(([k]) => {
      switch (k) {
        case "rank": return `<td class="rank">${i + 1}</td>`;
        case "device": return `<td class="dev"><span class="thumb">${pic(r, false)}</span><span><b>${esc(r.device)}</b><small>${esc(r.sub || r.chip)}</small></span></td>`;
        case "status": return `<td><span class="badge ${esc(r.status)}">${r.status === "verified" ? "Verified" : "Checked"}</span>${r.tags.includes("unlocked bootloader") ? '<span class="tag">unlocked</span>' : ""}</td>`;
        case "platform": return `<td class="hide-small">${esc(platform(r.platform))}</td>`;
        case "submitter": return `<td class="hide-small">${esc(r.submitter || "anonymous")}</td>`;
        case "createdAt": return `<td class="hide-small">${esc(r.createdAt.slice(0, 10))}</td>`;
        default: {
          const col = b.cols.find(([ck]) => ck === k);
          if (textCols.has(k)) return `<td>${col[2](r[k])}</td>`;
          const bar = col[3] && r[k] ? `<span class="bar" style="width:${(100 * r[k] / max[k]).toFixed(1)}%"></span>` : "";
          return `<td class="num"><b>${col[2](r[k])}</b>${bar}</td>`;
        }
      }
    }).join("") + "</tr>").join("");
    $("empty").hidden = list.length > 0;
  }

  thead.addEventListener("click", (ev) => {
    const th = ev.target.closest("th");
    if (!th) return;
    const key = th.dataset.key;
    const ascDefault = textCols.has(key) || lowerIsBetter.has(key);
    sort = { key, asc: sort.key === key ? !sort.asc : ascDefault };
    render();
  });
  tbody.addEventListener("click", (ev) => {
    const tr = ev.target.closest("tr[data-id]");
    if (tr) location.href = "r/" + tr.dataset.id + ".html";
  });
  window.addEventListener("hashchange", () => {
    board = boards[location.hash.slice(1)] ? location.hash.slice(1) : "cpu";
    sort = { key: boards[board].main, asc: false };
    render();
  });
  $("kind").addEventListener("click", (ev) => {
    const b = ev.target.closest("button[data-kind]");
    if (!b) return;
    kind = b.dataset.kind;
    $("kind").querySelectorAll("button").forEach((x) => x.classList.toggle("active", x === b));
    // Only the platforms of that device type stay selectable.
    for (const o of $("platform").options) o.hidden = !!o.value && !!kind && kindOf({ platform: o.value }) !== kind;
    if ($("platform").selectedOptions[0].hidden) $("platform").value = "";
    render();
  });
  ["q", "platform", "status", "api", "memmode", "tag", "best"].forEach((id) => $(id).addEventListener("input", render));
  render();
})();
