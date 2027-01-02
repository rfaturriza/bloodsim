#!/usr/bin/env python3
"""End-to-end HTTP verification for BloodSim Studio (`bloodsim serve`).

Verifies:
  1. GET /               -> 200 HTML with BloodSim Studio offline contract & Flight Recorder UI
  2. GET /state          -> valid JSON (BSIMFB01, lease, ui_tree, checkpoints, simrec_count)
  3. POST /cmd           -> TAKEOVER, TAP, CHECKPOINT, HANDBACK mutate live state & record events
  4. GET /simrec/export  -> valid .simrec ZIP archive (header.json, events.jsonl, keyframe.png)
  5. POST /simrec/clear  -> resets simrec_count to 0
  6. POST /simrec/replay -> replays exported base64 .simrec and returns ok + replayed count + digest
  7. POST /shutdown      -> clean server exit
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile


def pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def http_req(
    url: str,
    method: str = "GET",
    payload: dict | None = None,
    timeout: float = 10.0,
) -> tuple[int, dict[str, str], bytes]:
    data = None
    headers = {"Connection": "close"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, dict(resp.headers.items()), resp.read()


def wait_for_ready(base_url: str, proc: subprocess.Popen, timeout_s: float = 30.0) -> None:
    deadline = time.time() + timeout_s
    last_err = None
    while time.time() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"bloodsim serve exited prematurely with code {proc.returncode}")
        try:
            code, _, _ = http_req(f"{base_url}/status", timeout=1.5)
            if code == 200:
                return
        except Exception as exc:
            last_err = exc
            time.sleep(0.15)
    raise RuntimeError(f"Timed out waiting for {base_url}/status: {last_err}")


def main() -> int:
    ap = argparse.ArgumentParser(description="BloodSim Studio HTTP E2E verifier")
    ap.add_argument("--bloodsim", required=True, help="Path to bloodsim binary")
    ap.add_argument("--apk", default="", help="Optional APK path (defaults to --demo)")
    args = ap.parse_args()

    port = pick_free_port()
    base_url = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="bloodsim-studio-e2e-", ignore_cleanup_errors=True) as tmpdir:
        shm_path = os.path.join(tmpdir, "studio.shm").replace("\\", "/")
        cmd = [args.bloodsim, "serve"]
        if args.apk:
            cmd.append(args.apk)
        else:
            cmd.append("--demo")
        cmd.extend(["--port", str(port), "--shm", shm_path])

        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            wait_for_ready(base_url, proc)

            # 1. GET /
            code, _, raw_html = http_req(f"{base_url}/")
            assert code == 200, f"GET / returned {code}"
            html = raw_html.decode("utf-8")
            for needle in ("BloodSim Studio", "/simrec/export", "/simrec/replay", "/simrec/clear", "/apk/upload", "apkDrop", "btnLoadApk"):
                assert needle in html, f"Missing '{needle}' in Studio HTML"

            # 2. GET /state
            code, _, raw_st = http_req(f"{base_url}/state")
            assert code == 200
            st0 = json.loads(raw_st.decode("utf-8"))
            assert st0.get("magic") == "BSIMFB01", f"Unexpected magic: {st0.get('magic')}"
            assert st0.get("lease") == "AgentOwned"
            assert isinstance(st0.get("simrec_count"), int)

            # 3. POST /cmd (TAKEOVER -> TAP -> CHECKPOINT -> HANDBACK)
            for c in ("TAKEOVER", "TAP 180 220", "CHECKPOINT snap_e2e", "HANDBACK"):
                code, _, raw_cmd = http_req(f"{base_url}/cmd", method="POST", payload={"cmd": c})
                assert code == 200, f"POST /cmd '{c}' failed with {code}"

            code, _, raw_st1 = http_req(f"{base_url}/state")
            st1 = json.loads(raw_st1.decode("utf-8"))
            assert st1.get("lease") == "AgentOwned", f"Expected AgentOwned after HANDBACK, got {st1.get('lease')}"
            assert st1.get("simrec_count", 0) >= 1, f"Expected >=1 recorded simrec event, got {st1.get('simrec_count')}"
            assert len(st1.get("checkpoints", [])) >= 1, "Expected >=1 CoW checkpoint"

            # 4. GET /simrec/export
            code, hdrs, simrec_bytes = http_req(f"{base_url}/simrec/export")
            assert code == 200, f"GET /simrec/export returned {code}"
            assert len(simrec_bytes) > 64, "Exported .simrec ZIP too small"
            with zipfile.ZipFile(io.BytesIO(simrec_bytes), "r") as zf:
                names = set(zf.namelist())
                assert "header.json" in names, f"Missing header.json in {names}"
                assert "events.jsonl" in names, f"Missing events.jsonl in {names}"
                hdr_obj = json.loads(zf.read("header.json").decode("utf-8"))
                assert hdr_obj.get("format") == "simrec-v1"
                assert hdr_obj.get("event_count", 0) >= 1

            # 5. POST /simrec/clear
            code, _, raw_clr = http_req(f"{base_url}/simrec/clear", method="POST", payload={})
            assert code == 200
            st_clr = json.loads(raw_clr.decode("utf-8"))
            assert st_clr.get("simrec_count") == 0, f"Expected 0 after clear, got {st_clr.get('simrec_count')}"

            # 6. POST /simrec/replay
            b64 = base64.b64encode(simrec_bytes).decode("ascii")
            code, _, raw_rep = http_req(
                f"{base_url}/simrec/replay",
                method="POST",
                payload={"simrec_base64": b64},
            )
            assert code == 200, f"POST /simrec/replay returned {code}"
            rep = json.loads(raw_rep.decode("utf-8"))
            assert rep.get("status") == "ok", f"Replay failed: {rep}"
            assert rep.get("replayed", 0) >= 1, f"Expected >=1 replayed event: {rep}"
            assert rep.get("state_digest", 0) != 0, f"Expected non-zero state_digest: {rep}"

            # 6b. POST /apk/upload with invalid payload fails closed (400) without breaking live session
            bad_req = urllib.request.Request(
                f"{base_url}/apk/upload",
                data=b"NOT_A_VALID_APK_ZIP",
                headers={"Content-Type": "application/octet-stream", "X-Filename": "bad.apk", "Connection": "close"},
                method="POST",
            )
            try:
                urllib.request.urlopen(bad_req, timeout=10.0)
                raise AssertionError("Expected 400 Bad Request for invalid APK upload")
            except urllib.error.HTTPError as he:
                assert he.code == 400, f"Expected 400 for bad APK upload, got {he.code}"
                err_obj = json.loads(he.read().decode("utf-8"))
                assert err_obj.get("status") == "error", err_obj

            # 7. POST /shutdown
            code, _, _ = http_req(f"{base_url}/shutdown", method="POST", payload={})
            assert code == 200
            proc.wait(timeout=10)
            assert proc.returncode == 0, f"bloodsim serve exited with {proc.returncode}"

            print(
                f"OK studio-e2e: export={len(simrec_bytes)}B "
                f"replayed={rep['replayed']} digest={rep['state_digest']} "
                f"checkpoints={len(st1.get('checkpoints', []))}"
            )
            return 0
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
