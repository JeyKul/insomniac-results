#!/usr/bin/env python3
"""Build the Insomniac results website from results/<kind>/<id>.insomniac.json
(+ .meta.json written by the bot) into public/. No dependencies.

    python site/build.py [--out public]
"""
from __future__ import annotations

import argparse
import html
import re
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = Path(__file__).resolve().parent
CPU_NAMES = ["Video encoding", "Route planning", "AES-256", "Ray tracing", "Molecular dynamics",
             "Lattice fluid", "Tensor fields", "Finite elements", "Network simulation", "Compression"]
CPU_SECTIONS = {"Integer": [0, 1, 8, 9], "Floating point": [3, 4, 5, 6, 7], "Crypto": [2]}
GPU_NAMES = ["Geometry", "Texture & fill", "Shader math", "Compute", "Bandwidth", "Sakura scene"]


def clean_cpu(name: str) -> str:
    """"13th Gen Intel(R) Core(TM) i7-13700K" -> "Intel Core i7-13700K"."""
    name = re.sub(r"\((R|TM|tm|r)\)", "", name)
    name = re.sub(r"^\d+(st|nd|rd|th) Gen ", "", name)
    name = re.sub(r"\s+(CPU|Processor)\b.*$", "", name)
    name = re.sub(r"\s+\d+-Core\b.*$", "", name)
    return re.sub(r"\s+", " ", name).strip()


def clean_gpu(name: str) -> str:
    """Drop driver details: "AMD Radeon RX 6700 XT (radeonsi, navi22, ...)" -> "AMD Radeon RX 6700 XT"."""
    name = re.sub(r"\s*\((radeonsi|RADV|LLVM|ACO|DRM|navi|gfx)[^)]*\)", "", name, flags=re.I)
    name = re.sub(r"\s*\((TM|R)\)", "", name)
    return re.sub(r"\s+", " ", name).strip()


def payload_of(text: str) -> dict:
    return json.loads(text)["payload"]


def load_results() -> list[dict]:
    out = []
    for path in sorted((ROOT / "results").glob("*/*.insomniac.json")):
        meta_path = path.with_name(path.name.replace(".insomniac.json", ".meta.json"))
        if not meta_path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        p, meta = payload_of(text), json.loads(meta_path.read_text(encoding="utf-8"))
        d, app = p.get("device", {}), p.get("app", {})
        if app.get("platform") == "android":
            # Phones: the model is the name, the SoC the subtitle.
            chip = d.get("soc") or d.get("cpu") or ""
            name = " ".join(x for x in (d.get("manufacturer", ""), d.get("model", "")) if x).strip() or chip
        else:
            # Desktops: the processor (CPU list) or graphics card (GPU list) is what was measured.
            board = " ".join(x for x in (d.get("manufacturer", ""), d.get("model", "")) if x).strip()
            cpu, gpu = clean_cpu(d.get("cpu", "")), clean_gpu(d.get("gpu", ""))
            name = (gpu if p["kind"] == "gpu" and gpu else cpu) or board or "Desktop"
            chip = " · ".join(x for x in ((cpu if p["kind"] == "gpu" else ""), d.get("os", "")) if x)
        out.append({
            "id": meta["id"],
            "kind": p["kind"],
            "status": meta.get("status", "checked"),
            "tags": meta.get("tags", []),
            "submitter": meta.get("submitter") or "",
            "publishedAt": meta.get("publishedAt", ""),
            "createdAt": p.get("createdAt", ""),
            "device": name,
            "manufacturer": d.get("manufacturer", ""),
            "chip": chip,
            "cpu": d.get("cpu", ""),
            "gpu": d.get("gpu", ""),
            "os": d.get("os", ""),
            "cores": d.get("cores", 0),
            "board": "" if app.get("platform") == "android" else
                     " ".join(x for x in (d.get("manufacturer", ""), d.get("model", "")) if x).strip(),
            "platform": app.get("platform", ""),
            "frontend": app.get("frontend", ""),
            "version": app.get("version", ""),
            "api": p.get("api", ""),
            "scoreVersion": p.get("scoreVersion", ""),
            "single": round(p["scores"].get("single", 0) or 0, 1),
            "multi": round(p["scores"].get("multi", 0) or 0, 1),
            "gpuScore": round(p["scores"].get("gpu", 0) or 0, 1),
            "tests": p.get("tests", []),
            "settings": p.get("settings", {}),
            "attestation": meta.get("attestation"),
            "notes": meta.get("notes", []),
            "path": path,
        })
    return out


def e(v) -> str:
    return html.escape(str(v))


def fmt_score(v: float) -> str:
    return "—" if not v else (f"{v:.1f}" if v < 10 else f"{v:,.0f}")


SHORT_UNITS = {
    "pixels/s": "px/s", "pair interactions/s": "pairs/s", "FP32 lattice-cell updates/s": "cells/s",
    "field-cell updates/s": "cells/s", "finite-element DOF iterations/s": "DOF it/s", "network events/s": "events/s",
    "input bytes/s (DEFLATE round-trip)": "bytes/s", "triangles/s": "tris/s", "interactions/s": "pairs/s",
}


def fmt_throughput(v: float, unit: str) -> str:
    unit = SHORT_UNITS.get(unit, unit)
    prefixes = ["", "K", "M", "G", "T"]
    p = 0
    if unit != "frames/s":
        while v >= 1000 and p < 4:
            v /= 1000
            p += 1
    num = f"{v:.0f}" if v >= 100 else (f"{v:.1f}" if v >= 10 else f"{v:.2f}")
    if unit == "bytes/s":
        return f"{num} {prefixes[p]}B/s"
    return f"{num} {prefixes[p]} {unit}".replace("  ", " ")


def page(title: str, body: str, depth: int = 0) -> str:
    up = "../" * depth
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title><link rel="stylesheet" href="{up}style.css"><link rel="icon" href="{up}icon.svg"></head>
<body><header class="top"><a class="brand" href="{up}index.html"><img src="{up}icon.svg" alt="">Insomniac results</a></header>
<main>{body}</main>
<footer>Results are submitted through the Insomniac Telegram bot and checked before publishing.
<a href="https://github.com/JeyKul/insomniac/blob/main/docs/RESULT_FORMAT.md">How verification works</a></footer>
</body></html>
"""


def status_badge(r: dict) -> str:
    label = "Verified" if r["status"] == "verified" else "Checked"
    tip = ("Official app, hardware-backed signature, engine proof and scores correct" if r["status"] == "verified"
           else "Engine proof and scores correct; no hardware attestation")
    return f'<span class="badge {e(r["status"])}" title="{e(tip)}">{label}</span>'


def result_page(r: dict) -> str:
    title = f"{r['device']} · " + ("GPU " + fmt_score(r["gpuScore"]) if r["kind"] == "gpu"
                                  else f"CPU {fmt_score(r['single'])} / {fmt_score(r['multi'])}")
    if r["kind"] == "gpu":
        api = {"vulkan": "Vulkan", "opengl": "OpenGL ES" if r["platform"] == "android" else "OpenGL",
               "opengl3": "OpenGL ES 3.0" if r["platform"] == "android" else "OpenGL 3.3"}.get(r["api"], r["api"])
        note = " · 5 tests, no compute" if r["api"] == "opengl3" else ""
        big = f'<div class="score"><span>GPU · {e(api)}{e(note)}</span><b>{fmt_score(r["gpuScore"])}</b></div>'
        groups = {"Graphics": [0, 1, 2], "Compute & memory": [3, 4], "Scene": [5]}
        names, phases = GPU_NAMES, [("gpu", "GPU")]
    else:
        big = "".join(f'<div class="score"><span>{label}</span><b>{fmt_score(r[key])}</b></div>'
                      for key, label in (("single", "Single-core"), ("multi", "Multi-core")) if r[key])
        groups = {**CPU_SECTIONS}
        names, phases = CPU_NAMES, [("multi", "Multi-core"), ("single", "Single-core")]
    tables = ""
    for phase, label in phases:
        rows = {t["id"]: t for t in r["tests"] if t.get("phase") == phase}
        if not rows:
            continue
        body = ""
        for group, ids in groups.items():
            body += f'<tr class="group"><td colspan="3">{e(group)}</td></tr>'
            for i in ids:
                t = rows.get(i)
                if t:
                    body += (f'<tr><td>{e(names[i])}</td><td class="num">{e(fmt_throughput(t["throughput"], t["unit"]))}</td>'
                             f'<td class="num"><b>{fmt_score(t["score"])}</b></td></tr>')
        tables += f'<section class="card wide"><h2>{e(label)}</h2><table class="tests">{body}</table></section>'
    a = r.get("attestation") or {}
    verification = [("Status", status_badge(r))]
    if a:
        verification += [("Key storage", "StrongBox" if a.get("strongbox") else "TEE (secure hardware)"),
                         ("Bootloader", "locked" if a.get("device_locked") else "unlocked"),
                         ("Verified boot", e(a.get("boot_state") or "unknown")),
                         ("App signature", e(a.get("signer", "")))]
    verification += [("Engine proof", "matches"), ("Scores", "recomputed and matching")]
    facts = [("Device", e(r["device"])), ("Chip", e(r["chip"]) if r["platform"] == "android" else ""), ("CPU", e(r["cpu"])), ("GPU", e(r["gpu"])), ("Board", e(r["board"])),
             ("OS", e(r["os"])), ("Cores", e(r["cores"] or "")), ("App", e(f"Insomniac {r['version']} ({r['frontend']})")),
             ("Score version", e(r["scoreVersion"])), ("Measured", e(r["createdAt"].replace("T", " ").replace("Z", " UTC"))),
             ("Submitted by", e(r["submitter"] or "anonymous"))]
    dl = lambda rows: "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows if v)
    tags = "".join(f'<span class="tag">{e(t)}</span>' for t in r["tags"])
    body = f"""<p class="crumbs"><a href="../index.html#{e(r['kind'])}">← all {e(r['kind'].upper())} results</a></p>
<h1>{e(r['device'])}</h1><p class="sub">{status_badge(r)} {tags}</p>
<div class="scores">{big}</div>
<div class="grid">{tables}
<section class="card"><h2>Device</h2><dl>{dl(facts)}</dl></section>
<section class="card"><h2>Verification</h2><dl>{dl(verification)}</dl>
<p><a class="button" href="../files/{e(r['id'])}.insomniac.json" download>Download result file</a></p></section></div>"""
    return page(title, body, depth=1)


def index_page(results: list[dict]) -> str:
    rows = [{k: r[k] for k in ("id", "kind", "status", "tags", "submitter", "createdAt", "device", "manufacturer", "chip",
                                "cpu", "gpu", "os", "platform", "api", "version", "single", "multi", "gpuScore")}
            for r in results]
    data = json.dumps(rows, ensure_ascii=False).replace("</", "<\\/")
    body = f"""<h1>Benchmark results</h1>
<p class="sub">Every result here was sent to the Insomniac bot and checked: <b>Verified</b> results come from the official
Android app with a hardware-backed signature; <b>Checked</b> results (desktops, older phones) passed the engine proof and
score checks.</p>
<nav class="tabs"><a href="#cpu" data-kind="cpu">CPU</a><a href="#gpu" data-kind="gpu">GPU</a></nav>
<div class="filters">
  <input id="q" type="search" placeholder="Search device, chip, CPU, GPU, submitter…">
  <select id="platform"><option value="">All platforms</option><option value="android">Android</option><option value="windows">Windows</option><option value="linux">Linux</option></select>
  <select id="status"><option value="">Verified + checked</option><option value="verified">Verified only</option><option value="checked">Checked only</option></select>
  <select id="api" class="gpu-only"><option value="">All APIs</option><option value="vulkan">Vulkan</option><option value="opengl">OpenGL / ES 3.1</option><option value="opengl3">OpenGL 3.3 / ES 3.0 (5 tests)</option></select>
  <select id="tag"><option value="">All tags</option><option value="unlocked bootloader">Unlocked bootloader</option><option value="!unlocked bootloader">Locked bootloader</option></select>
  <label class="check"><input id="best" type="checkbox"> Best per device</label>
</div>
<div class="table-wrap"><table id="list" class="list"><thead></thead><tbody></tbody></table></div>
<p id="empty" class="sub" hidden>No results match.</p>
<script id="data" type="application/json">{data}</script>
<script src="list.js"></script>"""
    return page("Insomniac results", body)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "public")
    args = ap.parse_args()
    out = args.out
    if out.exists():
        shutil.rmtree(out)
    (out / "r").mkdir(parents=True)
    (out / "files").mkdir()
    for asset in ("style.css", "list.js", "icon.svg"):
        shutil.copy(SITE / asset, out / asset)
    results = load_results()
    for r in results:
        (out / "r" / f"{r['id']}.html").write_text(result_page(r), encoding="utf-8")
        shutil.copy(r["path"], out / "files" / f"{r['id']}.insomniac.json")
    (out / "index.html").write_text(index_page(results), encoding="utf-8")
    (out / ".nojekyll").write_text("")
    print(f"built {len(results)} results into {out}")


if __name__ == "__main__":
    main()
