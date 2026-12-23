#!/usr/bin/env python3
"""
Automated verification for the Parametric CAD Web Customizer (`_site/`).

Runs two verification stages:
1. Local Worker Bootstrap Contract Check (fast, offline):
   Extracts `BOOTSTRAP_PYTHON` from `web/cad-worker.js`, verifies asset hashes in
   `_site/`, loads every project's bundled `model.py`, and verifies that adjusting
   slider parameters rebuilds valid tessellated meshes and updated metrics.
2. Headless Browser E2E Slider UI Test (Playwright + Chromium):
   Serves `_site/` over local HTTP, navigates from the gallery into a project,
   adjusts sliders in the live DOM, verifies Pyodide + `OCP.wasm` + `build123d`
   initializes once without retry loops, asserts 3D geometry metrics update,
   simulates rapid warm-kernel slider drags, and verifies `CacheStorage` reloads.
"""

from __future__ import annotations

import argparse
import contextlib
import functools
import http.server
import json
import lzma
import re
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Dict, Generator, List


ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_WORKER_PATH = ROOT_DIR / "web" / "cad-worker.js"


class _QuietHTTPRequestHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:
        pass


@contextlib.contextmanager
def serve_site_in_background(site_dir: Path) -> Generator[str, None, None]:
    handler = functools.partial(_QuietHTTPRequestHandler, directory=str(site_dir))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3.0)


def extract_bootstrap_python(worker_js_path: Path) -> str:
    source = worker_js_path.read_text(encoding="utf-8")
    match = re.search(r"const BOOTSTRAP_PYTHON = `(.*?)`;", source, re.DOTALL)
    if not match:
        raise RuntimeError(f"Could not locate BOOTSTRAP_PYTHON in {worker_js_path}")
    code = match.group(1)
    if "\\x00" in code or "\\0" in code or "\x00" in code:
        raise AssertionError(
            f"BOOTSTRAP_PYTHON in {worker_js_path} contains a JS NUL escape (\\x00/\\0), "
            "which evaluates to a literal null byte in a JS template literal."
        )
    return code


def pick_perturbed_numeric_value(field_schema: Dict[str, Any]) -> float | int:
    default = field_schema["default"]
    step = field_schema.get("step", 1 if field_schema["type"] == "integer" else 0.5)
    min_v = field_schema["min"]
    max_v = field_schema["max"]

    # Step by 2 increments when possible so metric/volume changes are unmistakable
    delta = step * 2 if (default + step * 2) <= max_v else step
    candidate = default + delta
    if candidate > max_v:
        candidate = default - (step * 2 if (default - step * 2) >= min_v else step)
    if field_schema["type"] == "integer":
        return int(round(candidate))
    return round(float(candidate), 4)


def verify_dependency_alignment(site_dir: Path, site_manifest: Dict[str, Any]) -> None:
    """Ensure local env, requirements.txt, web/cad-worker.js, and _site/ share identical pins."""
    sys.path.insert(0, str(ROOT_DIR / "scripts"))
    import build_site
    import importlib.metadata

    expected = build_site.load_pinned_runtime_deps()
    expected["pyodide"] = build_site.load_default_pyodide_version()
    manifest_deps = site_manifest.get("runtime_deps")
    if manifest_deps != expected:
        raise AssertionError(
            f"_site/manifest.json runtime_deps drift:\n  expected: {expected}\n  found:    {manifest_deps}"
        )

    for js_path in (ROOT_DIR / "web" / "app.js", WEB_WORKER_PATH, site_dir / "app.js", site_dir / "cad-worker.js"):
        js_src = js_path.read_text(encoding="utf-8")
        if "./runtime-config.js" not in js_src:
            raise AssertionError(f"Expected {js_path} to import DEFAULT_PYODIDE_VERSION from ./runtime-config.js")
        if re.search(r'"v\d+\.\d+\.\d+"', js_src):
            raise AssertionError(f"Hardcoded Pyodide version literal found in {js_path}; use web/runtime-config.js instead")

    print(f"  ✓ Pyodide default single-sourced via web/runtime-config.js ({expected['pyodide']})")

    for worker_path in (WEB_WORKER_PATH, site_dir / "cad-worker.js"):
        src = worker_path.read_text(encoding="utf-8")
        expected_consts = {
            "BUILD123D_SPEC": expected["build123d"],
            "NANOCCT_SPEC": expected["nanocct"],
            "ANYTREE_SPEC": expected["anytree"],
            "TYPING_EXTENSIONS_SPEC": expected["typing_extensions"],
        }
        for const_name, want_val in expected_consts.items():
            m = re.search(rf"^const {const_name} = (.+);$", src, re.MULTILINE)
            if not m:
                raise AssertionError(f"Missing '{const_name}' in {worker_path}")
            got_val = json.loads(m.group(1))
            if got_val != want_val:
                raise AssertionError(
                    f"{worker_path} {const_name} drift:\n  expected: {want_val!r}\n  found:    {got_val!r}"
                )

    wasm_wheels = site_manifest.get("wasm_wheels") or {}
    if wasm_wheels:
        site_worker_src = (site_dir / "cad-worker.js").read_text(encoding="utf-8")
        for const_name, key, max_bytes in (
            ("NANOCCT_CORE_WHEEL_URL", "core_wheel", 11 * 1024 * 1024),
            ("NANOCCT_STEP_WHEEL_URL", "step_wheel", 7 * 1024 * 1024),
            ("PURE_PY_BUNDLE_URL", "pure_py_bundle", 1 * 1024 * 1024),
        ):
            want_url = wasm_wheels.get(key, "")
            if not want_url:
                raise AssertionError(f"Missing wasm_wheels[{key!r}] in _site/manifest.json")
            m = re.search(rf"^const {const_name} = (.+);$", site_worker_src, re.MULTILINE)
            if not m or json.loads(m.group(1)) != want_url:
                raise AssertionError(
                    f"_site/cad-worker.js {const_name} mismatch: expected {want_url!r}"
                )
            rel_path = want_url.split("?", 1)[0].lstrip("./")
            wheel_file = site_dir / rel_path
            if not wheel_file.is_file() or wheel_file.stat().st_size == 0:
                raise AssertionError(f"Missing emitted trimmed archive: {wheel_file}")
            size = wheel_file.stat().st_size
            if size >= max_bytes:
                raise AssertionError(
                    f"Emitted archive {wheel_file.name} exceeds size budget: "
                    f"{size / 1048576:.2f} MB >= {max_bytes / 1048576:.2f} MB"
                )
        print(f"  ✓ Trimmed WASM archives emitted & stamped ({wasm_wheels})")

    for key, dist_name in (
        ("build123d", "build123d"),
        ("nanocct", "nanocct"),
        ("anytree", "anytree"),
        ("typing_extensions", "typing_extensions"),
    ):
        spec = expected[key]
        if "==" in spec:
            want_ver = spec.split("==", 1)[1].strip()
            got_ver = importlib.metadata.version(dist_name)
            if got_ver != want_ver:
                raise AssertionError(
                    f"Local package '{dist_name}' version mismatch: expected {want_ver}, got {got_ver}. "
                    "Run: pip install -r requirements.txt"
                )
    print(f"  ✓ Dependency pins aligned across requirements.txt, web/, _site/, and local Python ({expected['build123d']})")


def verify_worker_bootstrap_all_projects(site_dir: Path) -> None:
    print("== Stage 1: Verifying worker Python bootstrap & slider rebuilds across all projects ==")
    if not site_dir.is_dir():
        raise FileNotFoundError(
            f"Built site directory '{site_dir}' not found. Run `python3 scripts/build_site.py --out {site_dir}` first."
        )

    index_html = (site_dir / "index.html").read_text(encoding="utf-8")
    app_js = (site_dir / "app.js").read_text(encoding="utf-8")
    if "?v=" not in index_html or "cad-worker.js?v=" not in app_js:
        raise AssertionError("Expected content-hash ?v= cache-busting query strings in _site/index.html and _site/app.js")

    site_manifest = json.loads((site_dir / "manifest.json").read_text(encoding="utf-8"))
    verify_dependency_alignment(site_dir, site_manifest)
    projects = site_manifest.get("projects") or []
    if not projects:
        raise AssertionError("No projects listed in _site/manifest.json")

    bootstrap_code = extract_bootstrap_python(WEB_WORKER_PATH)
    ns: Dict[str, Any] = {}
    exec(bootstrap_code, ns)
    assert ns["decompress_xz_bytes"](lzma.compress(b"ok")) == b"ok", "decompress_xz_bytes round-trip failed"
    pure_py_url = (site_manifest.get("wasm_wheels") or {}).get("pure_py_bundle", "")
    if pure_py_url:
        pure_py_path = site_dir / pure_py_url.split("?", 1)[0].lstrip("./")
        with tempfile.TemporaryDirectory() as tmp_dir:
            ns["install_pure_py_tar_xz"](pure_py_path.read_bytes(), tmp_dir)
            tmp_path = Path(tmp_dir)
            for rel_check in (
                "build123d/__init__.py",
                "anytree/__init__.py",
                "typing_extensions.py",
            ):
                if not (tmp_path / rel_check).is_file():
                    raise AssertionError(f"pure_py_deps.tar.xz missing expected file: {rel_check}")
        print(f"  ✓ Verified decompress_xz_bytes & {pure_py_path.name} ({pure_py_path.stat().st_size / 1024:.0f} KB)")
    ns["install_stubs"]([])
    ns["install_wasm_geometry_guards"]()
    versions = json.loads(ns["collect_runtime_versions"]())
    print(f"  • Local runtime versions: {versions}")

    for card in projects:
        slug = card["slug"]
        proj_dir = site_dir / "projects" / slug
        proj_manifest = json.loads((proj_dir / "manifest.json").read_text(encoding="utf-8"))
        model_source = (proj_dir / "model.py").read_text(encoding="utf-8")

        ns["install_stubs"](proj_manifest.get("extra_deps") or [])
        ns["load_project_source"](model_source)

        base_res = ns["build_model_payload"]("{}")
        base_parts = base_res["parts"]
        if not base_parts:
            raise AssertionError(f"{slug}: build_model_payload returned 0 parts")
        for part in base_parts:
            if len(part["pos_bytes"]) == 0 or len(part["pos_bytes"]) % 12 != 0:
                raise AssertionError(f"{slug}/{part['name']}: invalid vertex buffer length {len(part['pos_bytes'])}")
            if len(part["idx_bytes"]) == 0 or len(part["idx_bytes"]) % 12 != 0:
                raise AssertionError(f"{slug}/{part['name']}: invalid index buffer length {len(part['idx_bytes'])}")

        numeric_fields = [
            f for f in (proj_manifest.get("schema") or []) if f.get("type") in ("number", "integer")
        ]
        if not numeric_fields:
            print(f"  ✓ {slug}: default build verified (no numeric sliders)")
            continue

        target_field = numeric_fields[0]
        new_val = pick_perturbed_numeric_value(target_field)
        perturbed_res = ns["build_model_payload"](json.dumps({target_field["key"]: new_val}))

        base_sig = (
            base_res["metrics_json"],
            [len(p["pos_bytes"]) for p in base_parts],
            [p["pos_bytes"] for p in base_parts],
        )
        pert_sig = (
            perturbed_res["metrics_json"],
            [len(p["pos_bytes"]) for p in perturbed_res["parts"]],
            [p["pos_bytes"] for p in perturbed_res["parts"]],
        )
        if base_sig == pert_sig:
            raise AssertionError(
                f"{slug}: adjusting '{target_field['key']}' from {target_field['default']} to {new_val} "
                "did not change mesh geometry or metrics"
            )

        # Verify NumPy binary STL export works for the first printable part
        printable = next((p for p in perturbed_res["parts"] if p["printable"]), None)
        if printable is not None:
            stl_bytes = ns["export_part_stl_bytes"](printable["name"])
            if len(stl_bytes) < 84 or (len(stl_bytes) - 84) % 50 != 0:
                raise AssertionError(f"{slug}/{printable['name']}: invalid binary STL length {len(stl_bytes)}")

        print(
            f"  ✓ {slug}: slider '{target_field['key']}' ({target_field['default']} -> {new_val}) "
            f"rebuilt {len(perturbed_res['parts'])} part(s) cleanly"
        )


def _wait_for_wasm_build(page: Any, target_build_count: int, timeout_s: float) -> Dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        state = page.evaluate(
            """() => {
                const dbg = window.__cadDebug || {};
                const banner = document.getElementById("error-banner");
                const pill = document.getElementById("kernel-status");
                return {
                    buildCount: dbg.buildCount || 0,
                    initAttempts: dbg.initAttempts || 0,
                    kernelReady: Boolean(dbg.kernelReady),
                    kernelInitFailed: Boolean(dbg.kernelInitFailed),
                    lastError: dbg.lastError || null,
                    bannerVisible: Boolean(banner && !banner.classList.contains("hidden")),
                    statusClass: pill ? pill.className : "",
                    statusText: document.getElementById("kernel-status-text")?.textContent || "",
                    versions: dbg.kernelVersions || null,
                    cacheStats: dbg.cacheStats || null,
                };
            }"""
        )
        if state["lastError"] or state["bannerVisible"] or state["kernelInitFailed"]:
            dump = page.evaluate("() => window.__cadDebug ? window.__cadDebug.dump() : '(no __cadDebug)'")
            raise AssertionError(f"UI reported CAD kernel/build error:\n{dump}")

        if state["buildCount"] >= target_build_count and "status-ready" in state["statusClass"]:
            return state

        page.wait_for_timeout(350)

    dump = page.evaluate("() => window.__cadDebug ? window.__cadDebug.dump() : '(no __cadDebug)'")
    raise TimeoutError(
        f"Timed out after {timeout_s:.0f}s waiting for WASM buildCount >= {target_build_count}.\n{dump}"
    )


def _adjust_slider_in_dom(page: Any, key: str, value: float | int) -> None:
    page.evaluate(
        """({ key, value }) => {
            const slider = document.querySelector(`#controls-container input[type="range"][data-key="${key}"]`);
            if (!slider) throw new Error(`Slider not found for key=${key}`);
            slider.value = String(value);
            slider.dispatchEvent(new Event("input", { bubbles: true }));
            slider.dispatchEvent(new Event("change", { bubbles: true }));
        }""",
        {"key": key, "value": value},
    )


def verify_browser_ui_sliders(site_dir: Path, project_slug: str, timeout_s: float) -> None:
    print(f"\n== Stage 2: Running Headless Chromium Playwright E2E Slider Test (project='{project_slug}') ==")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "Playwright is required for browser UI testing. Install with:\n"
            "  pip install -r requirements-ci.txt && python -m playwright install --with-deps chromium"
        ) from exc

    proj_manifest_path = site_dir / "projects" / project_slug / "manifest.json"
    if not proj_manifest_path.is_file():
        raise FileNotFoundError(f"Project manifest not found: {proj_manifest_path}")
    proj_manifest = json.loads(proj_manifest_path.read_text(encoding="utf-8"))
    numeric_fields = [
        f for f in (proj_manifest.get("schema") or []) if f.get("type") in ("number", "integer")
    ]
    if not numeric_fields:
        raise AssertionError(f"Project '{project_slug}' has no numeric sliders to test")

    first_field = numeric_fields[0]
    second_field = numeric_fields[min(1, len(numeric_fields) - 1)]

    console_lines: List[str] = []
    page_errors: List[str] = []
    requested_urls: List[str] = []

    with serve_site_in_background(site_dir) as base_url, sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=True,
            args=[
                "--use-angle=swiftshader",
                "--enable-webgl",
                "--ignore-gpu-blocklist",
            ],
        )
        context = browser.new_context(viewport={"width": 1360, "height": 900})
        page = context.new_page()

        page.on("console", lambda msg: console_lines.append(f"[{msg.type}] {msg.text}"))
        page.on("pageerror", lambda err: page_errors.append(str(err)))
        page.on("request", lambda req: requested_urls.append(req.url))

        try:
            # 1. Gallery load & navigation into project workspace
            print(f"  • Opening gallery at {base_url}/ ...")
            page.goto(f"{base_url}/", wait_until="networkidle", timeout=30_000)
            page.wait_for_selector(".project-card", timeout=15_000)

            target_selector = f'a.card-cta[href*="project={project_slug}"]'
            page.click(target_selector)
            page.wait_for_selector("#viewport-canvas-wrap canvas", timeout=15_000)
            page.wait_for_selector("#metrics-container .metric-card", timeout=15_000)
            page.wait_for_selector('#controls-container input[type="range"]', timeout=15_000)

            if page_errors:
                raise AssertionError(f"Uncaught page errors during workspace load: {page_errors}")

            initial_metrics = page.inner_text("#metrics-container")
            initial_cli = page.inner_text("#cli-command")

            # 2. Cold WASM kernel activation triggered by adjusting first slider
            val_1 = pick_perturbed_numeric_value(first_field)
            print(
                f"  • Adjusting slider '{first_field['key']}' ({first_field['default']} -> {val_1}) "
                "and awaiting cold Pyodide + OCP.wasm + build123d rebuild..."
            )
            _adjust_slider_in_dom(page, first_field["key"], val_1)

            if first_field.get("cli"):
                updated_cli = page.inner_text("#cli-command")
                if first_field["cli"] not in updated_cli or updated_cli == initial_cli:
                    raise AssertionError(
                        f"CLI preview did not update after slider input: '{updated_cli}'"
                    )

            state_1 = _wait_for_wasm_build(page, target_build_count=1, timeout_s=timeout_s)
            after_metrics_1 = page.inner_text("#metrics-container")

            init_core_logs = sum("[CAD Worker][init:core-pkgs] Loaded " in line for line in console_lines)
            if state_1["initAttempts"] != 1 or init_core_logs > 1:
                raise AssertionError(
                    f"Expected exactly 1 kernel initialization, saw initAttempts={state_1['initAttempts']}, "
                    f"initCoreLogs={init_core_logs}"
                )
            if after_metrics_1 == initial_metrics:
                raise AssertionError(
                    f"Metrics UI did not change after rebuilding '{first_field['key']}'={val_1}:\n{after_metrics_1}"
                )
            print(
                f"  ✓ Cold WASM build succeeded (versions={state_1['versions']}, status='{state_1['statusText']}')"
            )

            # 3. Warm in-RAM rapid slider drag simulation
            val_2 = pick_perturbed_numeric_value(second_field)
            mid_val = (
                int(round((second_field["default"] + val_2) / 2))
                if second_field["type"] == "integer"
                else round((second_field["default"] + val_2) / 2.0, 4)
            )
            print(
                f"  • Simulating rapid slider drag on '{second_field['key']}' "
                f"({second_field['default']} -> {mid_val} -> {val_2})..."
            )
            _adjust_slider_in_dom(page, second_field["key"], mid_val)
            page.wait_for_timeout(50)
            _adjust_slider_in_dom(page, second_field["key"], val_2)

            t_warm0 = time.monotonic()
            state_2 = _wait_for_wasm_build(
                page, target_build_count=state_1["buildCount"] + 1, timeout_s=30.0
            )
            warm_s = time.monotonic() - t_warm0
            if state_2["initAttempts"] != 1:
                raise AssertionError(
                    f"Warm slider rebuild unexpectedly re-initialized kernel (initAttempts={state_2['initAttempts']})"
                )
            print(f"  ✓ Warm in-RAM slider rebuild completed in {warm_s:.2f}s ({state_2['statusText']})")

            # 3b. Verify live WASM binary STL export (NumPy encoder, no _TKDESTL)
            print("  • Clicking STL export button to verify NumPy binary STL download...")
            with page.expect_download(timeout=30_000) as stl_dl_info:
                page.locator("#export-buttons button.export-seg-btn", has_text="STL").first.click()
            stl_dl = stl_dl_info.value
            stl_path = stl_dl.path()
            stl_size = Path(stl_path).stat().st_size if stl_path else 0
            if not stl_dl.suggested_filename.endswith(".stl") or stl_size < 84 or (stl_size - 84) % 50 != 0:
                raise AssertionError(
                    f"Invalid STL download: filename={stl_dl.suggested_filename!r}, size={stl_size}"
                )
            print(f"  ✓ Live WASM STL export succeeded ({stl_dl.suggested_filename}, {stl_size:,} bytes)")

            # 3c. Verify lazy STEP addon load + exact B-Rep STEP export
            print("  • Clicking STEP export button to verify lazy nanocct_step load & STEP download...")
            with page.expect_download(timeout=int(timeout_s * 1000)) as step_dl_info:
                page.locator("#export-buttons button.export-seg-btn", has_text="STEP").first.click()
            step_dl = step_dl_info.value
            step_path = step_dl.path()
            step_bytes = Path(step_path).read_bytes() if step_path else b""
            if not step_dl.suggested_filename.endswith(".step") or b"ISO-10303-21;" not in step_bytes[:200]:
                raise AssertionError(
                    f"Invalid STEP download: filename={step_dl.suggested_filename!r}, size={len(step_bytes)}"
                )
            print(f"  ✓ Lazy STEP addon & export succeeded ({step_dl.suggested_filename}, {len(step_bytes):,} bytes)")

            # 4. Reload page in same browser context to verify CacheStorage reload path
            console_lines.clear()
            print("  • Reloading page to verify persistent CacheStorage WASM boot + slider rebuild...")
            page.reload(wait_until="networkidle", timeout=30_000)
            page.wait_for_selector('#controls-container input[type="range"]', timeout=15_000)

            _adjust_slider_in_dom(page, first_field["key"], val_1)
            state_reload = _wait_for_wasm_build(page, target_build_count=1, timeout_s=timeout_s)
            cache_hits = (state_reload.get("cacheStats") or {}).get("hits", 0)
            if cache_hits <= 0:
                raise AssertionError(
                    f"Expected CacheStorage hits > 0 on reloaded page, got cacheStats={state_reload.get('cacheStats')}"
                )
            if page_errors:
                raise AssertionError(f"Uncaught page errors during test: {page_errors}")

            pypi_reqs = [
                u for u in requested_urls if "pypi.org" in u or "pythonhosted.org" in u
            ]
            if pypi_reqs:
                raise AssertionError(f"Unexpected runtime PyPI request(s): {pypi_reqs}")

            print(
                f"  ✓ Cached reload build succeeded (cache hits={cache_hits}, status='{state_reload['statusText']}', 0 PyPI requests)"
            )
        except Exception:
            print("\n--- Browser Console Log Tail ---", file=sys.stderr)
            for line in console_lines[-50:]:
                print(f"  {line}", file=sys.stderr)
            if page_errors:
                print("\n--- Page Errors ---", file=sys.stderr)
                for err in page_errors:
                    print(f"  {err}", file=sys.stderr)
            raise
        finally:
            context.close()
            browser.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Verify Parametric CAD web customizer worker contract and Playwright slider UI."
    )
    parser.add_argument("--site-dir", default="_site", help="Built static site directory (default: _site)")
    parser.add_argument("--project", default="hose_hook", help="Project slug for Playwright UI test (default: hose_hook)")
    parser.add_argument(
        "--timeout",
        type=float,
        default=150.0,
        help="Timeout in seconds for cold Pyodide + OCP.wasm initialization (default: 150)",
    )
    parser.add_argument(
        "--skip-browser",
        action="store_true",
        help="Only run local Python worker bootstrap & all-project slider contract checks",
    )
    args = parser.parse_args()

    site_dir = Path(args.site_dir)
    if not site_dir.is_absolute():
        site_dir = ROOT_DIR / site_dir

    verify_worker_bootstrap_all_projects(site_dir)
    if not args.skip_browser:
        verify_browser_ui_sliders(site_dir, project_slug=args.project, timeout_s=args.timeout)

    print("\n✔ All web customizer slider checks passed!")


if __name__ == "__main__":
    main()
