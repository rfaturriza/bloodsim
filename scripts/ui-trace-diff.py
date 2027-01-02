#!/usr/bin/env python3
"""Differential UI Trace Replay Harness (`.simrec` vs. BloodSim & Android Emulator).

Replays the exact same `.simrec` UI event trace across:
  1. Two independent BloodSim runs (deterministic self-consistency oracle — always runs in CI)
  2. Optional live Android Emulator / device via `adb` + `uiautomator dump` (`--emulator <serial>`)

Compares normalized semantic UI nodes (`text`, `test_tag`/`resource-id`, `clickable`)
and reports behavioral drift as structured JSON (`--report-json`). Fails closed (exit 1)
when drift is detected.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
import zipfile


def parse_simrec_events(simrec_bytes: bytes) -> tuple[dict, list[dict]]:
    with zipfile.ZipFile(io.BytesIO(simrec_bytes), "r") as zf:
        hdr = json.loads(zf.read("header.json").decode("utf-8"))
        events = []
        for line in zf.read("events.jsonl").decode("utf-8").splitlines():
            line = line.strip()
            if line:
                events.append(json.loads(line))
    return hdr, events


def normalize_bloodsim_nodes(ui_tree: dict) -> list[dict]:
    out = []
    for n in ui_tree.get("nodes", []):
        txt = (n.get("text") or "").strip()
        tag = (n.get("test_tag") or "").strip()
        role = (n.get("role") or "").strip().lower()
        if not txt and not tag:
            continue
        out.append({
            "text": txt,
            "tag": tag,
            "role": role,
            "clickable": bool(n.get("clickable") or role in ("button", "input")),
        })
    return out


def normalize_uiautomator_xml(xml_text: str) -> list[dict]:
    # Strip any adb uiautomator prefix/suffix outside the XML root
    start = xml_text.find("<hierarchy")
    end = xml_text.rfind("</hierarchy>")
    if start < 0 or end < 0:
        return []
    root = ET.fromstring(xml_text[start : end + len("</hierarchy>")])
    out = []
    for el in root.iter("node"):
        txt = (el.attrib.get("text") or "").strip()
        desc = (el.attrib.get("content-desc") or "").strip()
        rid = (el.attrib.get("resource-id") or "").strip()
        cls = (el.attrib.get("class") or "").strip().lower()
        clickable = el.attrib.get("clickable", "false").lower() == "true"
        tag = rid.split("/")[-1] if "/" in rid else rid
        label = txt or desc
        if not label and not tag:
            continue
        role = "button" if "button" in cls else ("input" if "edittext" in cls else "text")
        out.append({
            "text": label,
            "tag": tag,
            "role": role,
            "clickable": clickable,
        })
    return out


def diff_normalized_trees(bloodsim_nodes: list[dict], oracle_nodes: list[dict]) -> dict:
    bs_texts = {n["text"] for n in bloodsim_nodes if n["text"]}
    or_texts = {n["text"] for n in oracle_nodes if n["text"]}
    matched = sorted(bs_texts & or_texts)
    missing_in_bloodsim = sorted(or_texts - bs_texts)
    extra_in_bloodsim = sorted(bs_texts - or_texts)
    return {
        "bloodsim_node_count": len(bloodsim_nodes),
        "oracle_node_count": len(oracle_nodes),
        "matched_texts": matched,
        "missing_in_bloodsim": missing_in_bloodsim,
        "extra_in_bloodsim": extra_in_bloodsim,
        "drift_detected": bool(missing_in_bloodsim or extra_in_bloodsim),
    }


def run_bloodsim_replay(bloodsim: str, simrec_path: str, apk: str) -> tuple[int, int]:
    cmd = [bloodsim, "replay", simrec_path]
    if apk:
        cmd.extend(["--apk", apk])
    else:
        cmd.append("--demo")
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    combined = (res.stdout or "") + "\n" + (res.stderr or "")
    m_ev = re.search(r"events=(\d+)", combined)
    m_dig = re.search(r"digest=(\d+)", combined)
    if not m_ev or not m_dig:
        # Fallback: parse any integers from JSON or plain replay summary
        raise RuntimeError(f"Unexpected bloodsim replay output: {combined.strip()}")
    return int(m_ev.group(1)), int(m_dig.group(1))


MCP_META = {
    "io.modelcontextprotocol/protocolVersion": "2026-07-28",
    "io.modelcontextprotocol/clientCapabilities": {},
}


def capture_demo_simrec(bloodsim: str, out_path: str, apk: str) -> tuple[bytes, dict]:
    """Drive a deterministic MCP session (tap + ui_tree + recording_export) and return (.simrec bytes, ui_tree)."""
    cmd = [bloodsim, "run"]
    if apk:
        cmd.append(apk)
    else:
        cmd.append("--demo")
    cmd.extend(["--headless", "--mcp"])

    posix_out = out_path.replace("\\", "/")
    reqs = [
        {"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": {"_meta": MCP_META}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "tap", "arguments": {"x": 180, "y": 220}, "_meta": MCP_META}},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "ui_tree", "arguments": {}, "_meta": MCP_META}},
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "recording_export", "arguments": {"path": posix_out}, "_meta": MCP_META}},
    ]
    stdin_data = "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in reqs)
    res = subprocess.run(cmd, input=stdin_data, capture_output=True, text=True, check=True)
    ui_tree = {}
    export_ok = False
    for line in res.stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        msg = json.loads(line)
        if "error" in msg:
            raise RuntimeError(f"MCP error on id={msg.get('id')}: {msg['error']}")
        if msg.get("id") == 3:
            content = msg.get("result", {}).get("content", [])
            if content and isinstance(content[0], dict) and content[0].get("text"):
                try:
                    ui_tree = json.loads(content[0]["text"])
                except json.JSONDecodeError:
                    pass
        elif msg.get("id") == 4 and "result" in msg:
            export_ok = True
    if not export_ok or not os.path.isfile(out_path):
        raise RuntimeError(f"recording_export did not produce {out_path}; stdout={res.stdout!r} stderr={res.stderr!r}")
    with open(out_path, "rb") as f:
        return f.read(), ui_tree


def replay_on_emulator(serial: str, events: list[dict]) -> list[dict]:
    adb = ["adb", "-s", serial]
    for ev in events:
        tool = ev.get("tool", "")
        ev_args = ev.get("args") or {}
        if tool == "tap" and "x" in ev_args and "y" in ev_args:
            subprocess.run(adb + ["shell", "input", "tap", str(ev_args["x"]), str(ev_args["y"])], check=True)
        elif tool == "swipe" and all(k in ev_args for k in ("x0", "y0", "x1", "y1")):
            dur = str(ev_args.get("duration_ms", 160))
            subprocess.run(
                adb + ["shell", "input", "swipe", str(ev_args["x0"]), str(ev_args["y0"]), str(ev_args["x1"]), str(ev_args["y1"]), dur],
                check=True,
            )
        elif tool == "type_text" and ev_args.get("text"):
            safe = str(ev_args["text"]).replace(" ", "%s")
            subprocess.run(adb + ["shell", "input", "text", safe], check=True)
        elif tool == "press_key" and ev_args.get("key"):
            key_map = {"BACK": "4", "HOME": "3", "ENTER": "66", "BACKSPACE": "67"}
            kc = key_map.get(str(ev_args["key"]).upper(), "4")
            subprocess.run(adb + ["shell", "input", "keyevent", kc], check=True)
        time.sleep(0.2)

    dump = subprocess.run(
        adb + ["exec-out", "uiautomator", "dump", "/dev/tty"],
        capture_output=True,
        text=True,
        check=True,
    )
    return normalize_uiautomator_xml(dump.stdout)


def run_self_test() -> int:
    sample_bs = {
        "nodes": [
            {"text": "Hello, Rizky!", "test_tag": "greeting_text", "role": "text", "clickable": False},
            {"text": "Count: 2", "test_tag": "counter_text", "role": "text", "clickable": False},
            {"text": "Increment", "test_tag": "btn_increment", "role": "button", "clickable": True},
        ]
    }
    sample_xml = (
        '<hierarchy rotation="0">'
        '<node text="Hello, Rizky!" resource-id="com.demo:id/greeting_text" class="android.widget.TextView" clickable="false"/>'
        '<node text="Count: 2" resource-id="com.demo:id/counter_text" class="android.widget.TextView" clickable="false"/>'
        '<node text="Increment" resource-id="com.demo:id/btn_increment" class="android.widget.Button" clickable="true"/>'
        "</hierarchy>"
    )
    d_ok = diff_normalized_trees(normalize_bloodsim_nodes(sample_bs), normalize_uiautomator_xml(sample_xml))
    assert not d_ok["drift_detected"], f"Expected 0 drift: {d_ok}"
    assert len(d_ok["matched_texts"]) == 3

    drift_xml = sample_xml.replace("Count: 2", "Count: 3")
    d_bad = diff_normalized_trees(normalize_bloodsim_nodes(sample_bs), normalize_uiautomator_xml(drift_xml))
    assert d_bad["drift_detected"], "Expected drift to be caught"
    assert "Count: 3" in d_bad["missing_in_bloodsim"]
    assert "Count: 2" in d_bad["extra_in_bloodsim"]
    print("OK ui-trace-diff --self-test: xml normalization + zero-drift + drift-detection verified")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Differential .simrec UI Trace Replay Harness")
    ap.add_argument("--bloodsim", default="", help="Path to bloodsim binary")
    ap.add_argument("--simrec", default="", help="Existing .simrec archive to replay (otherwise captures fresh demo trace)")
    ap.add_argument("--apk", default="", help="Optional APK path (defaults to --demo)")
    ap.add_argument("--emulator", default="", help="Optional adb device/emulator serial for live Android differential diff")
    ap.add_argument("--report-json", default="", help="Optional path to write JSON diff report")
    ap.add_argument("--self-test", action="store_true", help="Run built-in unit self-test for XML parser & diff engine")
    args = ap.parse_args()

    if args.self_test:
        return run_self_test()
    if not args.bloodsim:
        print("error: --bloodsim is required unless --self-test is set", file=sys.stderr)
        return 2

    with tempfile.TemporaryDirectory(prefix="bloodsim-trace-diff-", ignore_cleanup_errors=True) as tmpdir:
        simrec_path = args.simrec
        ui_tree: dict = {}
        if not simrec_path:
            simrec_path = os.path.join(tmpdir, "trace.simrec")
            raw_bytes, ui_tree = capture_demo_simrec(args.bloodsim, simrec_path, args.apk)
        else:
            with open(simrec_path, "rb") as f:
                raw_bytes = f.read()

        hdr, events = parse_simrec_events(raw_bytes)

        # Deterministic two-run replay oracle in BloodSim
        ev1, dig1 = run_bloodsim_replay(args.bloodsim, simrec_path, args.apk)
        ev2, dig2 = run_bloodsim_replay(args.bloodsim, simrec_path, args.apk)
        deterministic = (ev1 == ev2) and (dig1 == dig2)

        report: dict = {
            "format": hdr.get("format"),
            "trace_events": len(events),
            "replay_run1": {"events": ev1, "digest": dig1},
            "replay_run2": {"events": ev2, "digest": dig2},
            "deterministic_replay": deterministic,
            "emulator_serial": args.emulator or None,
            "emulator_diff": None,
            "drift_detected": not deterministic,
        }

        if args.emulator:
            emu_nodes = replay_on_emulator(args.emulator, events)
            bs_nodes = normalize_bloodsim_nodes(ui_tree)
            diff = diff_normalized_trees(bs_nodes, emu_nodes)
            report["emulator_diff"] = diff
            if diff["drift_detected"]:
                report["drift_detected"] = True

        if args.report_json:
            with open(args.report_json, "w", encoding="utf-8") as rf:
                json.dump(report, rf, indent=2)

        if report["drift_detected"]:
            print("DRIFT DETECTED:", json.dumps(report), file=sys.stderr)
            return 1

        print(
            f"OK ui-trace-diff: events={ev1} digest={dig1} deterministic={deterministic} "
            f"emulator={'yes' if args.emulator else 'skipped(no --emulator)'}"
        )
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
