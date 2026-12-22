#!/usr/bin/env python3
"""Build the Insomniac results website from results/<kind>/<id>.insomniac.json
(+ .meta.json written by the bot) and devices/ (product photos the bot
downloaded) into public/. No dependencies.

    python site/build.py [--out public]
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = Path(__file__).resolve().parent
CPU_NAMES = ["Video encoding", "Route planning", "AES-256", "Ray tracing", "Molecular dynamics",
             "Lattice fluid", "Tensor fields", "Finite elements", "Network simulation", "Compression"]
CPU_SECTIONS = {"Integer": [0, 1, 8, 9], "Floating point": [3, 4, 5, 6, 7], "Crypto": [2]}
GPU_NAMES = ["Geometry", "Texture & fill", "Shader math", "Compute", "Bandwidth", "Sakura scene"]
SHORT_UNITS = {
    "pixels/s": "px/s", "pair interactions/s": "pairs/s", "FP32 lattice-cell updates/s": "cells/s",
    "field-cell updates/s": "cells/s", "finite-element DOF iterations/s": "DOF it/s", "network events/s": "events/s",
    "input bytes/s (DEFLATE round-trip)": "bytes/s", "triangles/s": "tris/s", "interactions/s": "pairs/s",
}
API_NAMES = {"vulkan": ("Vulkan", "Vulkan"), "opengl": ("OpenGL ES", "OpenGL"), "opengl3": ("OpenGL ES 3.0", "OpenGL 3.3")}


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


def api_name(api: str, platform: str) -> str:
    names = API_NAMES.get(api)
    return (names[0] if platform == "android" else names[1]) if names else api


def device_photo(model: str, color: str) -> tuple[str, str, str]:
    """(large, small, marketing name) from devices/, preferring the device's own colour."""
    folder = ROOT / "devices"
    if not model or not folder.exists():
        return "", "", ""
    stems = ([f"{model}_{color}"] if color else []) + [f"{model}_default"] + sorted(p.stem for p in folder.glob(f"{model}_*.json"))
    for stem in stems:
        info = folder / f"{stem}.json"
        if (folder / f"{stem}.png").exists() and info.exists():
            name = json.loads(info.read_text(encoding="utf-8")).get("marketingName", "")
            small = f"devices/{stem}_small.png" if (folder / f"{stem}_small.png").exists() else f"devices/{stem}.png"
            return f"devices/{stem}.png", small, name
    return "", "", ""


# Phones this slow get a potato instead of their photo, on every board.
POTATO_MULTI, POTATO_SINGLE = 400, 50


def potato_models(paths) -> set[str]:
    models = set()
    for path in paths:
        p = json.loads(path.read_text(encoding="utf-8"))["payload"]
        s = p.get("scores", {})
        if (p.get("kind") == "cpu" and p.get("app", {}).get("platform") == "android"
                and 0 < (s.get("multi") or 0) < POTATO_MULTI and 0 < (s.get("single") or 0) < POTATO_SINGLE):
            models.add(p.get("device", {}).get("model", ""))
    return models - {""}


def load_results() -> list[dict]:
    out = []
    paths = sorted((ROOT / "results").glob("*/*.insomniac.json"))
    potatoes = potato_models(paths)
    for path in paths:
        meta_path = path.with_name(path.name.replace(".insomniac.json", ".meta.json"))
        if not meta_path.exists():
            continue
        p = json.loads(path.read_text(encoding="utf-8"))["payload"]
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        d, app, s = p.get("device", {}), p.get("app", {}), p.get("scores", {})
        system = p.get("system", {}) if isinstance(p.get("system"), dict) else {}
        if not d.get("cpu") and system.get("cpuName"):
            d = {**d, "cpu": system["cpuName"]}
        platform = app.get("platform", "")
        board_name, photo, thumb = "", "", ""
        if platform == "android":
            chip = d.get("soc") or d.get("cpu") or ""
            model = d.get("model", "")
            marketing = ""
            if d.get("manufacturer", "").lower() == "samsung":
                photo, thumb, marketing = device_photo(model, d.get("color", ""))
            if model in potatoes:
                photo = thumb = "potato.webp"
            name = marketing or " ".join(x for x in (d.get("manufacturer", "").capitalize(), model) if x).strip() or chip
            sub = (f"{model} · " if marketing else "") + chip
        else:
            board_name = " ".join(x for x in (d.get("manufacturer", ""), d.get("model", "")) if x).strip()
            cpu, gpu = clean_cpu(d.get("cpu", "")), clean_gpu(d.get("gpu", ""))
            name = (gpu if p["kind"] == "gpu" and gpu else cpu) or board_name or "Desktop"
            chip = cpu
            sub = " · ".join(x for x in ((cpu if p["kind"] == "gpu" else ""), d.get("os", "")) if x)
        # "Best per device": one entry per physical device. The anonymous device ID
        # from the result file; older files: same submitter and model; anonymous
        # results without an ID are never merged.
        if d.get("id"):
            device_key = "d:" + d["id"]
        elif meta.get("submitter"):
            device_key = "s:" + "|".join((meta["submitter"], name, chip)).lower()
        else:
            device_key = "r:" + meta["id"]
        mode = p.get("mode", "standard")
        board = "optimized" if p["kind"] == "cpu" and mode == "optimized" else p["kind"]
        out.append({
            "id": meta["id"], "kind": p["kind"], "board": board, "mode": mode,
            "status": meta.get("status", "checked"), "tags": meta.get("tags", []),
            "submitter": meta.get("submitter") or "", "publishedAt": meta.get("publishedAt", ""),
            "createdAt": p.get("createdAt", ""),
            "device": name, "deviceKey": device_key, "system": system, "sub": sub, "chip": chip, "manufacturer": d.get("manufacturer", ""),
            "model": d.get("model", ""), "cpu": d.get("cpu", ""), "gpu": d.get("gpu", ""), "os": d.get("os", ""),
            "cores": d.get("cores", 0), "board_name": board_name, "photo": photo, "thumb": thumb,
            "platform": platform, "frontend": app.get("frontend", ""), "version": app.get("version", ""),
            "api": p.get("api", ""), "apiName": api_name(p.get("api", ""), platform),
            "scoreVersion": p.get("scoreVersion", ""),
            "single": round(s.get("single", 0) or 0, 1), "multi": round(s.get("multi", 0) or 0, 1),
            "gpuScore": round(s.get("gpu", 0) or 0, 1),
            "triad": round((s.get("streamTriad", 0) or 0) / 1e9, 2), "copy": round((s.get("streamCopy", 0) or 0) / 1e9, 2),
            "scale": round((s.get("streamScale", 0) or 0) / 1e9, 2), "add": round((s.get("streamAdd", 0) or 0) / 1e9, 2),
            "cachePeak": round((s.get("cachePeak", 0) or 0) / 1e9, 1),
            "latency": round(s.get("latencyLargestNs", 0) or 0, 1), "latencyL1": round(s.get("latencySmallestNs", 0) or 0, 2),
            "memMode": mode if p["kind"] == "memory" else "",
            "tests": p.get("tests", []), "settings": p.get("settings", {}),
            "attestation": meta.get("attestation"), "notes": meta.get("notes", []), "path": path,
        })
    return out


def e(v) -> str:
    return html.escape(str(v))


def fmt_score(v: float) -> str:
    return "—" if not v else (f"{v:.1f}" if v < 10 else f"{v:,.0f}")


def fmt_throughput(v: float, unit: str) -> str:
    unit = SHORT_UNITS.get(unit, unit)
    prefixes = ["", "K", "M", "G", "T"]
    p = 0
    if unit not in ("frames/s", "ns"):
        while v >= 1000 and p < 4:
            v /= 1000
            p += 1
    num = f"{v:.0f}" if v >= 100 else (f"{v:.1f}" if v >= 10 else f"{v:.2f}")
    if unit == "bytes/s":
        return f"{num} {prefixes[p]}B/s"
    return f"{num} {prefixes[p]} {unit}".replace("  ", " ")


def fmt_bytes(n: float) -> str:
    for unit in ("B", "KiB", "MiB", "GiB"):
        if n < 1024 or unit == "GiB":
            return f"{n:.0f} {unit}" if n == int(n) else f"{n:.1f} {unit}"
        n /= 1024
    return str(n)


PHONE_SVG = ('<svg class="ph" viewBox="0 0 64 64" aria-hidden="true"><rect x="18" y="6" width="28" height="52" rx="6"/>'
             '<rect x="22" y="12" width="20" height="36" rx="2" class="screen"/><circle cx="32" cy="53" r="2"/></svg>')
DESKTOP_SVG = ('<svg class="ph" viewBox="0 0 64 64" aria-hidden="true"><rect x="8" y="12" width="48" height="32" rx="4"/>'
               '<rect x="12" y="16" width="40" height="24" rx="2" class="screen"/><rect x="26" y="46" width="12" height="6"/>'
               '<rect x="18" y="52" width="28" height="4" rx="2"/></svg>')


def picture(r: dict, depth: int, big: bool) -> str:
    src = r["photo"] if big else r["thumb"]
    if src:
        return f'<img class="dev-img" src="{"../" * depth}{e(src)}" alt="{e(r["device"])}"{"" if big else " loading=\"lazy\""}>'
    return PHONE_SVG if r["platform"] == "android" else DESKTOP_SVG


# Changes with the stylesheet and script, so browsers never mix a new page
# with a cached old stylesheet.
ASSET_VERSION = hashlib.sha256((SITE / "style.css").read_bytes() + (SITE / "list.js").read_bytes()).hexdigest()[:10]


def page(title: str, body: str, depth: int = 0) -> str:
    up = "../" * depth
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title><link rel="stylesheet" href="{up}style.css?v={ASSET_VERSION}"><link rel="icon" href="{up}icon.svg"></head>
<body><header class="top"><a class="brand" href="{up}index.html"><img src="{up}icon.svg" alt="">Insomniac results</a></header>
<main>{body}</main>
<footer>Results are submitted through the Insomniac Telegram bot <a href="https://t.me/ins0_mniacbot">@ins0_mniacbot</a> and checked before publishing.
<a href="https://github.com/JeyKul/insomniac/blob/main/docs/RESULT_FORMAT.md">How verification works</a>.
Samsung product images © Samsung Electronics.
<a href="https://www.magnific.com/free-psd/single-yellow-potato-closeup-studio-shot_409862634.htm">Potato image by tohamina on Magnific</a>.</footer>
</body></html>
"""


def status_badge(r: dict) -> str:
    label = "Verified" if r["status"] == "verified" else "Checked"
    tip = ("Official app, hardware-backed signature, engine proof and values correct" if r["status"] == "verified"
           else "Engine proof and values correct; no hardware attestation")
    return f'<span class="badge {e(r["status"])}" title="{e(tip)}">{label}</span>'


# ---------------------------------------------------------------- charts (inline SVG)

def line_chart(points: list[tuple[float, float]], label: str, y_fmt, log_y: bool = False) -> str:
    """Sizes in bytes on a log2 x axis; values on a linear (from 0) or log10 y axis."""
    if len(points) < 2:
        return ""
    w, h, left, right, top, bottom = 640, 250, 70, 16, 14, 38
    xs = [math.log2(x) for x, _ in points]
    ys = [math.log10(y) if log_y else y for _, y in points]
    x0, x1 = min(xs), max(xs)
    y0, y1 = (min(ys), max(ys)) if log_y else (0.0, max(ys) * 1.08)
    if y1 - y0 < 1e-9:
        y1 = y0 + 1
    X = lambda v: left + (v - x0) / (x1 - x0) * (w - left - right)
    Y = lambda v: h - bottom - (v - y0) / (y1 - y0) * (h - top - bottom)
    path = " ".join(f"{'M' if i == 0 else 'L'}{X(x):.1f},{Y(y):.1f}" for i, (x, y) in enumerate(zip(xs, ys)))
    dots = "".join(f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="3"><title>{e(fmt_bytes(px))}: {e(y_fmt(py))}</title></circle>'
                   for x, y, (px, py) in zip(xs, ys, points))
    grid = ""
    for k in range(5):
        v = y0 + (y1 - y0) * k / 4
        grid += (f'<line x1="{left}" x2="{w - right}" y1="{Y(v):.1f}" y2="{Y(v):.1f}"/>'
                 f'<text x="{left - 6}" y="{Y(v) + 4:.1f}" text-anchor="end">{e(y_fmt(10 ** v if log_y else v))}</text>')
    ticks = ""
    step = max(1, round((x1 - x0) / 6))
    k = math.ceil(x0)
    while k <= x1 + 1e-9:
        ticks += f'<text x="{X(k):.1f}" y="{h - bottom + 18}" text-anchor="middle">{e(fmt_bytes(2 ** k))}</text>'
        k += step
    return (f'<svg class="chart" viewBox="0 0 {w} {h}" role="img" aria-label="{e(label)}"><g class="grid">{grid}</g>'
            f'<g class="ticks">{ticks}</g><path d="{path}"/><g class="dots">{dots}</g></svg>')


# ---------------------------------------------------------------- pages

def memory_sections(r: dict) -> str:
    tests = r["tests"]
    cache = sorted((t for t in tests if t.get("category") == "CACHE"), key=lambda t: t.get("arrayBytes", 0))
    stream = [t for t in tests if t.get("category") == "STREAM"]
    latency = sorted((t for t in tests if t.get("category") == "LATENCY"), key=lambda t: t.get("arrayBytes", 0))
    out = ""
    if cache:
        per_core = lambda t: t.get("arrayBytes", 0) * 3  # three TRIAD arrays per core
        chart = line_chart([(per_core(t), t["throughput"] / 1e9) for t in cache], "Cache sweep", lambda v: f"{v:.0f} GB/s")
        rows = "".join(f'<tr><td>{e(fmt_bytes(per_core(t)))} per core</td><td class="num"><b>{t["throughput"] / 1e9:.1f} GB/s</b></td></tr>'
                       for t in cache)
        out += (f'<section class="card"><h2>Cache sweep · TRIAD · {e(r["memMode"])}-core</h2>{chart}'
                f'<details><summary>All {len(cache)} points</summary><table class="tests">{rows}</table></details></section>')
    if stream:
        top = max(t["throughput"] for t in stream)
        rows = "".join(f'<tr><td>{e(t.get("kernel", ""))}</td><td class="barcell"><span class="hbar" style="width:{100 * t["throughput"] / top:.1f}%"></span></td>'
                       f'<td class="num"><b>{t["throughput"] / 1e9:.1f} GB/s</b></td></tr>' for t in stream)
        out += (f'<section class="card"><h2>Large-array STREAM · {e(fmt_bytes(stream[0].get("arrayBytes", 0)))} per array · '
                f'{e(r["memMode"])}-core</h2><table class="tests">{rows}</table></section>')
    if latency:
        chart = line_chart([(t.get("arrayBytes", 0), t["throughput"]) for t in latency], "Latency",
                           lambda v: f"{v:.1f} ns" if v < 10 else f"{v:.0f} ns", log_y=True)
        rows = "".join(f'<tr><td>{e(fmt_bytes(t.get("arrayBytes", 0)))}</td><td class="num"><b>{t["throughput"]:.2f} ns</b></td></tr>'
                       for t in latency)
        out += (f'<section class="card"><h2>Latency · random pointer chase, one core</h2>{chart}'
                f'<details><summary>All {len(latency)} points</summary><table class="tests">{rows}</table></details></section>')
    return out


def score_sections(r: dict) -> str:
    if r["kind"] == "gpu":
        groups, names, phases = {"Graphics": [0, 1, 2], "Compute & memory": [3, 4], "Scene": [5]}, GPU_NAMES, [("gpu", "GPU tests")]
    else:
        groups, names, phases = CPU_SECTIONS, CPU_NAMES, [("multi", "Multi-core"), ("single", "Single-core")]
    out = ""
    for phase, label in phases:
        rows = {t["id"]: t for t in r["tests"] if t.get("phase") == phase}
        if not rows:
            continue
        body = ""
        for group, ids in groups.items():
            members = [rows[i] for i in ids if i in rows]
            if not members:
                continue
            body += f'<tr class="group"><td colspan="3">{e(group)}</td></tr>'
            for t in members:
                body += (f'<tr><td>{e(names[t["id"]])}</td><td class="num">{e(fmt_throughput(t["throughput"], t["unit"]))}</td>'
                         f'<td class="num"><b>{fmt_score(t["score"])}</b></td></tr>')
        out += f'<section class="card"><h2>{e(label)}</h2><table class="tests">{body}</table></section>'
    return out


def headline_scores(r: dict) -> str:
    if r["kind"] == "memory":
        items = [("STREAM TRIAD", f"{r['triad']:.1f} GB/s" if r["triad"] else "—"),
                 ("DRAM latency", f"{r['latency']:.0f} ns" if r["latency"] else "—"),
                 ("Cache peak", f"{r['cachePeak']:,.0f} GB/s" if r["cachePeak"] else "—")]
    elif r["kind"] == "gpu":
        note = " · 5 tests" if r["api"] == "opengl3" else ""
        items = [(f"GPU · {r['apiName']}{note}", fmt_score(r["gpuScore"]))]
    else:
        items = [(label, fmt_score(r[key])) for key, label in (("single", "Single-core"), ("multi", "Multi-core")) if r[key]]
    return "".join(f'<div class="score"><span>{e(label)}</span><b>{e(value)}</b></div>' for label, value in items)


def result_page(r: dict) -> str:
    board_label = {"cpu": "CPU", "gpu": "GPU", "memory": "memory", "optimized": "optimized"}[r["board"]]
    title = f"{r['device']} · {board_label}"
    sections = memory_sections(r) if r["kind"] == "memory" else score_sections(r)
    a = r.get("attestation") or {}
    verification = [("Status", status_badge(r))]
    if a:
        verification += [("Key storage", "StrongBox" if a.get("strongbox") else "TEE (secure hardware)"),
                         ("Bootloader", "locked" if a.get("device_locked") else "unlocked"),
                         ("Verified boot", e(a.get("boot_state") or "unknown")),
                         ("App signature", e(a.get("signer", "")))]
    verification += [("Engine proof", "matches"), ("Values", "recomputed and matching")]
    android = r["platform"] == "android"
    facts = [("Device", e(r["device"])), ("Model", e(r["model"]) if android else ""), ("Chip", e(r["chip"]) if android else ""),
             ("CPU", e(r["cpu"])), ("GPU", e(r["gpu"])), ("Board", e(r["board_name"])), ("OS", e(r["os"])),
             ("Cores", e(r["cores"] or "")), ("App", e(f"Insomniac {r['version']} ({r['frontend']})")),
             ("Score version", e(r["scoreVersion"].replace("-NOKIA8-SD835", ""))), ("Measured", e(r["createdAt"].replace("T", " ").replace("Z", " UTC"))),
             ("Uploaded", e(r["publishedAt"][:16].replace("T", " ") + (" UTC" if r["publishedAt"] else ""))),
             ("Submitted by", e(r["submitter"] or "anonymous"))]
    dl = lambda rows: "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows if v)
    tags = "".join(f'<span class="tag">{e(t)}</span>' for t in r["tags"])
    optimized = ('<p class="note">Optimized result: Score Builder keeps the best of many runs per workload. '
                 'Listed separately from single runs.</p>' if r["board"] == "optimized" else "")
    body = f"""<p class="crumbs"><a href="../index.html#{e(r['board'])}">← all {e(board_label)} results</a></p>
<div class="result">
<div class="result-main">
<h1>{e(r['device'])}</h1><p class="sub">{e(r['sub'])}</p><p class="sub">{status_badge(r)} {tags}</p>
<div class="scores">{headline_scores(r)}</div>{optimized}
{sections}
</div>
<aside class="result-side">
<div class="photo-card">{picture(r, 1, True)}</div>
<section class="card"><h2>Device</h2><dl>{dl(facts)}</dl></section>{system_card(r["system"])}
<section class="card"><h2>Verification</h2><dl>{dl(verification)}</dl>
<p><a class="button" href="../files/{e(r['id'])}.insomniac.json" download>Download result file</a></p></section>
</aside>
</div>"""
    return page(title, body, depth=1)


def size_text(n) -> str:
    n = float(n or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if n >= 10 or unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return ""


def ghz(khz) -> str:
    return f"{khz / 1e6:.2f} GHz" if khz else ""


def system_card(s: dict) -> str:
    """CPU, topology, clocks, caches, RAM, board: the payload's "system" object (newer result files)."""
    if not s:
        return ""
    rows = [("CPU", e(s.get("cpuName", ""))), ("Architecture", e(s.get("architecture", ""))),
            ("Identifier", e(s.get("identifier", ""))), ("SoC", e(s.get("soc", "")))]
    p, c, t = s.get("packages", 0), s.get("cores", 0), s.get("threads", 0)
    if c:
        rows.append(("Topology", e(f"{p or 1} processor{'s' if (p or 1) > 1 else ''}, {c} cores, {t} threads")))
    for cl in s.get("clusters", []):
        clocks = ghz(cl.get("maxKHz"))
        if cl.get("minKHz") and cl.get("maxKHz"):
            clocks = f"{cl['minKHz'] / 1e6:.2f}–{cl['maxKHz'] / 1e6:.2f} GHz"
        if cl.get("baseKHz"):
            clocks += f" (base {ghz(cl['baseKHz'])})"
        caches = " · ".join(f"{k} {size_text(v)}" for k, v in (cl.get("caches") or {}).items() if v)
        n = len(cl.get("cpus", []))
        cores = cl.get("cores") or n
        count = f"{cores}× " if cores > 1 else ""
        threads = f", {n} threads" if n != cores else ""
        rows.append(("Cluster", e(f"{count}{cl.get('name', '')}{threads} · {clocks}") +
                     (f'<br><small>{e(caches)}</small>' if caches else "")))
    shared = " · ".join(f"{k} {size_text(v)}" for k, v in (s.get("sharedCaches") or {}).items() if v)
    rows += [("Shared cache", e(shared)), ("Memory", e(size_text(s.get("ramBytes")) if s.get("ramBytes") else "")),
             ("Board", e(s.get("board", ""))), ("Firmware", e(s.get("firmware", ""))), ("Kernel", e(s.get("kernel", "")))]
    body = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows if v)
    features = s.get("features", "")
    if features:
        body += f'<dt>Instruction sets</dt><dd><small class="mono">{e(features)}</small></dd>'
    return f'<section class="card"><h2>System</h2><dl>{body}</dl></section>'


def index_page(results: list[dict]) -> str:
    keys = ("id", "kind", "board", "status", "tags", "submitter", "createdAt", "device", "deviceKey", "sub", "chip", "manufacturer", "model",
            "cpu", "gpu", "os", "platform", "api", "apiName", "version", "single", "multi", "gpuScore", "triad", "copy",
            "scale", "add", "cachePeak", "latency", "latencyL1", "memMode", "photo", "thumb")
    data = json.dumps([{k: r[k] for k in keys} for r in results], ensure_ascii=False).replace("</", "<\\/")
    placeholders = json.dumps({"android": PHONE_SVG, "desktop": DESKTOP_SVG})
    body = f"""<h1>Benchmark results</h1>
<p class="sub">Every result was sent to the Insomniac bot and checked. <b>Verified</b>: official Android app with a
hardware-backed signature. <b>Checked</b>: desktops and older phones; engine proof and values correct.</p>
<nav class="tabs"><a href="#cpu" data-board="cpu">CPU</a><a href="#gpu" data-board="gpu">GPU</a><a href="#memory" data-board="memory">Memory</a><a href="#optimized" data-board="optimized">Optimized</a></nav>
<p id="board-note" class="sub"></p>
<div id="podium" class="podium"></div>
<div class="filters">
  <input id="q" type="search" placeholder="Search device, chip, CPU, GPU, submitter…">
  <div class="seg" id="kind" role="group" aria-label="Device type"><button type="button" data-kind="" class="active">Both</button><button type="button" data-kind="phone">Phone</button><button type="button" data-kind="computer">Computer</button></div>
  <select id="platform"><option value="">All platforms</option><option value="android">Android</option><option value="windows">Windows</option><option value="linux">Linux</option></select>
  <select id="status"><option value="">Verified + checked</option><option value="verified">Verified only</option><option value="checked">Checked only</option></select>
  <select id="api" class="gpu-only"><option value="">All APIs</option><option value="vulkan">Vulkan</option><option value="opengl">OpenGL / ES 3.1</option><option value="opengl3">OpenGL 3.3 / ES 3.0 (5 tests)</option></select>
  <select id="memmode" class="memory-only"><option value="">Multi- + single-core</option><option value="multi">Multi-core</option><option value="single">Single-core</option></select>
  <select id="tag"><option value="">All tags</option><option value="unlocked bootloader">Unlocked bootloader</option><option value="!unlocked bootloader">Locked bootloader</option></select>
  <label class="check"><input id="best" type="checkbox" checked> Best per device</label>
</div>
<div class="table-wrap"><table id="list" class="list"><thead></thead><tbody></tbody></table></div>
<p id="empty" class="sub" hidden>No results match.</p>
<script id="data" type="application/json">{data}</script>
<script id="placeholders" type="application/json">{placeholders}</script>
<script src="list.js?v={ASSET_VERSION}"></script>"""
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
    for asset in ("style.css", "list.js", "icon.svg", "potato.webp"):
        shutil.copy(SITE / asset, out / asset)
    if (ROOT / "devices").exists():
        shutil.copytree(ROOT / "devices", out / "devices", ignore=shutil.ignore_patterns("*.json"))
    results = load_results()
    for r in results:
        (out / "r" / f"{r['id']}.html").write_text(result_page(r), encoding="utf-8")
        shutil.copy(r["path"], out / "files" / f"{r['id']}.insomniac.json")
    (out / "index.html").write_text(index_page(results), encoding="utf-8")
    (out / ".nojekyll").write_text("")
    print(f"built {len(results)} results into {out}")


if __name__ == "__main__":
    main()
