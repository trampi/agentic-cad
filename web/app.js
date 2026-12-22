import { CadViewer, buildBinaryStlFromMesh } from "./viewer.js";
import { DEFAULT_PYODIDE_VERSION } from "./runtime-config.js";

function getQueryParams() {
  const sp = new URLSearchParams(window.location.search);
  return {
    slug: sp.get("project"),
    pyodideVersion: sp.get("pyodide") || DEFAULT_PYODIDE_VERSION,
  };
}

let { slug: projectSlug, pyodideVersion } = getQueryParams();

const galleryView = document.getElementById("gallery-view");
const workspaceView = document.getElementById("workspace-view");

let viewer = null;
let projectManifest = null;
let currentParams = {};
let currentParts = [];
let hasUnsavedCustomParams = false;
let lastBuildFromWasm = false;
let galleryLoaded = false;
let toolbarWired = false;
let lightboxWired = false;
let activeViewToken = 0;

let lightboxPhotos = [];
let lightboxIndex = 0;
let lightboxReturnFocus = null;

let worker = null;
let kernelReady = false;
let kernelInitializing = false;
let kernelInitFailed = false;
let buildInFlight = false;
let pendingBuild = false;
let debounceTimer = null;
let reqCounter = 0;
const pendingRequests = new Map();

const MAX_DEBUG_LOGS = 250;
const bootTimeMs = performance.now();
const cadDebug = {
  logs: [],
  initAttempts: 0,
  buildCount: 0,
  kernelVersions: null,
  cacheStats: null,
  lastError: null,
  get kernelReady() {
    return kernelReady;
  },
  get kernelInitializing() {
    return kernelInitializing;
  },
  get kernelInitFailed() {
    return kernelInitFailed;
  },
  dump() {
    const lines = [
      `URL: ${window.location.href}`,
      `User-Agent: ${navigator.userAgent}`,
      `Project: ${projectManifest?.slug || "(gallery)"}`,
      `Pyodide: ${pyodideVersion}`,
      `Kernel state: ready=${kernelReady} initializing=${kernelInitializing} initFailed=${kernelInitFailed} initAttempts=${this.initAttempts} buildCount=${this.buildCount}`,
      `Kernel versions: ${this.kernelVersions ? JSON.stringify(this.kernelVersions) : "(not loaded)"}`,
      `Cache stats: ${this.cacheStats ? JSON.stringify(this.cacheStats) : "(none)"}`,
      `Current params: ${JSON.stringify(currentParams)}`,
    ];
    if (this.lastError) {
      lines.push(
        "",
        `--- Last Error (${this.lastError.phase || "unknown"}) ---`,
        this.lastError.message || "(no message)"
      );
      if (this.lastError.stack && this.lastError.stack !== this.lastError.message) {
        lines.push(this.lastError.stack);
      }
    }
    lines.push("", "--- Recent Diagnostic Log ---");
    for (const entry of this.logs.slice(-60)) {
      const extra = entry.data ? ` | ${JSON.stringify(entry.data)}` : "";
      lines.push(`[+${entry.elapsedS}s][${entry.source}:${entry.level}][${entry.phase}] ${entry.message}${extra}`);
    }
    return lines.join("\n");
  },
};

window.__cadDebug = cadDebug;

function recordLog(source, level, phase, message, data = null) {
  const elapsedS = ((performance.now() - bootTimeMs) / 1000).toFixed(2);
  const entry = {
    ts: Date.now(),
    elapsedS,
    source,
    level,
    phase: phase || "general",
    message: String(message || ""),
    data,
  };
  cadDebug.logs.push(entry);
  if (cadDebug.logs.length > MAX_DEBUG_LOGS) {
    cadDebug.logs.splice(0, cadDebug.logs.length - MAX_DEBUG_LOGS);
  }
  if (source === "ui") {
    const prefix = `[CAD UI][${entry.phase}]`;
    const fn = level === "error" ? console.error : level === "warn" ? console.warn : console.info;
    if (data !== null && data !== undefined) {
      fn(prefix, entry.message, data);
    } else {
      fn(prefix, entry.message);
    }
  }
}

function summarizeErrorMessage(rawMessage) {
  const lines = String(rawMessage || "Unknown CAD kernel error")
    .split(/\r?\n/)
    .map((l) => l.trim())
    .filter(Boolean);
  if (lines.length === 0) return "Unknown CAD kernel error";
  // Python tracebacks end with the actual ExceptionType: message on the final line
  if (lines.some((l) => l.startsWith("Traceback (most recent call last):"))) {
    return lines[lines.length - 1];
  }
  return lines[0];
}

function showErrorBanner({ title, phase, message, stack = null }) {
  const summary = summarizeErrorMessage(message);
  cadDebug.lastError = {
    title,
    phase: phase || "unknown",
    summary,
    message: String(message || summary),
    stack,
    slug: projectManifest?.slug || null,
    params: { ...currentParams },
    ts: Date.now(),
  };

  const banner = document.getElementById("error-banner");
  if (!banner) return;
  document.getElementById("error-banner-title").textContent = phase ? `${title} (${phase})` : title;
  document.getElementById("error-banner-summary").textContent = summary;
  document.getElementById("error-banner-trace").textContent = cadDebug.dump();
  banner.classList.remove("hidden");
}

function hideErrorBanner() {
  const banner = document.getElementById("error-banner");
  if (banner) banner.classList.add("hidden");
}

function isModifiedClick(event) {
  return event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0;
}

function renderFatalError(err) {
  console.error(err);
  document.body.innerHTML = `<div style="padding:32px;font-family:sans-serif;color:#f87171;">
    <h2>Failed to load CAD preview</h2>
    <pre>${escapeHtml(err?.stack || err?.message || String(err))}</pre>
    <p><a href="./" style="color:#38bdf8;">Back to project gallery</a></p>
  </div>`;
}

function navigateTo(slug) {
  const url = slug ? `?project=${encodeURIComponent(slug)}` : "./";
  window.history.pushState({ project: slug || null }, "", url);
  routeToCurrentLocation().catch(renderFatalError);
}

async function routeToCurrentLocation() {
  const q = getQueryParams();
  projectSlug = q.slug;
  pyodideVersion = q.pyodideVersion;
  if (projectSlug) {
    await initWorkspace(projectSlug);
  } else {
    await initGallery();
  }
}

function escapeHtml(str) {
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function assetUrl(relPath) {
  return `./${encodeURI(String(relPath || ""))}`;
}

// ====================================================================
// SHARED LIGHTBOX MODAL
// ====================================================================

function renderLightboxFrame() {
  const photo = lightboxPhotos[lightboxIndex];
  if (!photo) return;
  const img = document.getElementById("lightbox-img");
  const captionEl = document.getElementById("lightbox-caption");
  const counterEl = document.getElementById("lightbox-counter");
  const prevBtn = document.getElementById("lightbox-prev-btn");
  const nextBtn = document.getElementById("lightbox-next-btn");

  img.src = assetUrl(photo.url);
  img.alt = photo.caption || "Printed part photo";
  captionEl.textContent = photo.caption || "";
  captionEl.classList.toggle("hidden", !photo.caption);
  counterEl.textContent = `${lightboxIndex + 1} / ${lightboxPhotos.length}`;

  const hasMulti = lightboxPhotos.length > 1;
  prevBtn.classList.toggle("hidden", !hasMulti);
  nextBtn.classList.toggle("hidden", !hasMulti);
}

function openLightbox(photos, startIndex = 0) {
  if (!photos || photos.length === 0) return;
  wireLightboxOnce();
  lightboxReturnFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  lightboxPhotos = photos;
  lightboxIndex = ((startIndex % photos.length) + photos.length) % photos.length;
  renderLightboxFrame();
  document.getElementById("lightbox").classList.remove("hidden");
  document.getElementById("lightbox-close-btn").focus();
}

function closeLightbox() {
  const modal = document.getElementById("lightbox");
  if (!modal || modal.classList.contains("hidden")) return;
  modal.classList.add("hidden");
  document.getElementById("lightbox-img").removeAttribute("src");
  lightboxPhotos = [];
  if (lightboxReturnFocus && lightboxReturnFocus.isConnected) {
    lightboxReturnFocus.focus();
  }
  lightboxReturnFocus = null;
}

function stepLightbox(delta) {
  if (lightboxPhotos.length <= 1) return;
  lightboxIndex = (lightboxIndex + delta + lightboxPhotos.length) % lightboxPhotos.length;
  renderLightboxFrame();
}

function wireLightboxOnce() {
  if (lightboxWired) return;
  lightboxWired = true;

  document.querySelectorAll("[data-lightbox-close]").forEach((el) => {
    el.addEventListener("click", closeLightbox);
  });
  document.getElementById("lightbox-close-btn").addEventListener("click", closeLightbox);
  document.getElementById("lightbox-prev-btn").addEventListener("click", () => stepLightbox(-1));
  document.getElementById("lightbox-next-btn").addEventListener("click", () => stepLightbox(1));

  document.addEventListener("keydown", (event) => {
    const modal = document.getElementById("lightbox");
    if (!modal || modal.classList.contains("hidden")) return;
    if (event.key === "Escape") {
      event.preventDefault();
      closeLightbox();
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      stepLightbox(-1);
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      stepLightbox(1);
    }
  });
}

function triggerDownload(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// ====================================================================
// GALLERY VIEW
// ====================================================================

async function initGallery() {
  const viewToken = ++activeViewToken;
  if (debounceTimer) clearTimeout(debounceTimer);
  closeLightbox();
  pendingBuild = false;
  projectManifest = null;
  currentParts = [];
  hasUnsavedCustomParams = false;
  lastBuildFromWasm = false;

  if (viewer) {
    viewer.dispose();
    viewer = null;
  }

  document.title = "Parametric CAD Showcase — build123d";
  workspaceView.classList.add("hidden");
  galleryView.classList.remove("hidden");
  wireLightboxOnce();

  if (galleryLoaded) return;

  const resp = await fetch("./manifest.json");
  if (!resp.ok) throw new Error(`Failed to fetch manifest.json (${resp.status})`);
  const manifest = await resp.json();
  if (viewToken !== activeViewToken) return;

  document.getElementById("repo-title").textContent = manifest.repo_title || "Parametric CAD Showcase";
  document.getElementById("repo-subtitle").textContent = manifest.repo_subtitle || "";

  const grid = document.getElementById("project-grid");
  grid.innerHTML = "";

  for (const proj of manifest.projects || []) {
    const projUrl = `?project=${encodeURIComponent(proj.slug)}`;
    const card = document.createElement("article");
    card.className = "project-card";

    const handleNav = (event) => {
      if (isModifiedClick(event)) return;
      event.preventDefault();
      navigateTo(proj.slug);
    };

    const bbox = proj.bbox || {};
    const dimTag = bbox.size_x
      ? `${bbox.size_x} × ${bbox.size_y} × ${bbox.size_z} mm`
      : "Parametric";

    const photos = Array.isArray(proj.photos) ? proj.photos : [];
    const frames = [
      { type: "cad", src: proj.thumb, alt: proj.title },
      ...photos.map((p, idx) => ({
        type: "photo",
        src: p.thumb_url || p.url,
        alt: p.caption || `${proj.title} printed photo ${idx + 1}`,
      })),
    ];

    const thumbBox = document.createElement("div");
    thumbBox.className = "card-thumb";

    const thumbLink = document.createElement("a");
    thumbLink.className = "card-thumb-link";
    thumbLink.href = projUrl;
    thumbLink.addEventListener("click", handleNav);

    const thumbImg = document.createElement("img");
    thumbImg.src = assetUrl(frames[0].src);
    thumbImg.alt = frames[0].alt;
    thumbImg.loading = "lazy";
    thumbLink.appendChild(thumbImg);
    thumbBox.appendChild(thumbLink);

    if (photos.length > 0) {
      let frameIdx = 0;

      const modePill = document.createElement("button");
      modePill.type = "button";
      modePill.className = "thumb-mode-pill";

      const expandBtn = document.createElement("button");
      expandBtn.type = "button";
      expandBtn.className = "thumb-expand-btn hidden";
      expandBtn.textContent = "⤢";
      expandBtn.setAttribute("aria-label", "Open full photo");
      expandBtn.title = "Open full photo";

      const prevBtn = document.createElement("button");
      prevBtn.type = "button";
      prevBtn.className = "thumb-nav thumb-nav-prev";
      prevBtn.innerHTML = "&lsaquo;";
      prevBtn.setAttribute("aria-label", "Previous preview image");

      const nextBtn = document.createElement("button");
      nextBtn.type = "button";
      nextBtn.className = "thumb-nav thumb-nav-next";
      nextBtn.innerHTML = "&rsaquo;";
      nextBtn.setAttribute("aria-label", "Next preview image");

      const dotsWrap = document.createElement("div");
      dotsWrap.className = "thumb-dots";
      const dots = frames.map((fr, idx) => {
        const dot = document.createElement("button");
        dot.type = "button";
        dot.className = "thumb-dot";
        dot.setAttribute("aria-label", idx === 0 ? "Show CAD render" : `Show printed photo ${idx}`);
        dot.addEventListener("click", (e) => {
          e.preventDefault();
          e.stopPropagation();
          setFrame(idx);
        });
        dotsWrap.appendChild(dot);
        return dot;
      });

      const setFrame = (nextIdx) => {
        frameIdx = (nextIdx + frames.length) % frames.length;
        const active = frames[frameIdx];
        thumbImg.src = assetUrl(active.src);
        thumbImg.alt = active.alt;

        const isPhoto = active.type === "photo";
        modePill.textContent = isPhoto
          ? "CAD"
          : `Photos (${photos.length})`;
        modePill.setAttribute(
          "aria-label",
          isPhoto ? "Switch to CAD render" : "Switch to printed photos"
        );
        expandBtn.classList.toggle("hidden", !isPhoto);
        dots.forEach((d, idx) => d.classList.toggle("active", idx === frameIdx));
      };

      modePill.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        setFrame(frameIdx === 0 ? 1 : 0);
      });

      expandBtn.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        if (frameIdx > 0) openLightbox(photos, frameIdx - 1);
      });

      prevBtn.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        setFrame(frameIdx - 1);
      });

      nextBtn.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        setFrame(frameIdx + 1);
      });

      setFrame(0);
      thumbBox.append(modePill, expandBtn, prevBtn, nextBtn, dotsWrap);
    }

    const body = document.createElement("div");
    body.className = "card-body";
    body.innerHTML = `
      <h2><a class="card-title-link" href="${projUrl}">${escapeHtml(proj.title)}</a></h2>
      <p class="card-summary">${escapeHtml(proj.summary)}</p>
      <div class="card-meta">
        <span class="tag">${escapeHtml(dimTag)}</span>
        <span class="tag">${proj.volume_cm3} cm³</span>
        <span class="tag">${proj.param_count} sliders</span>
      </div>
      <a class="card-cta" href="${projUrl}">Open 3D Viewer &amp; Customizer &rarr;</a>
    `;
    body.querySelectorAll("a").forEach((link) => {
      link.addEventListener("click", handleNav);
    });
    body.addEventListener("click", (event) => {
      if (event.target.closest("a") || window.getSelection()?.toString()) return;
      handleNav(event);
    });

    card.append(thumbBox, body);
    grid.appendChild(card);
  }
  galleryLoaded = true;
}

// ====================================================================
// WORKSPACE VIEW (3D VIEWER + CUSTOMIZER)
// ====================================================================

function unpackBinaryMesh(arrayBuffer, partMetas) {
  let byteOffset = 0;
  return partMetas.map((meta) => {
    const posLen = meta.vertex_count * 3;
    const idxLen = meta.index_count;

    const positions = new Float32Array(arrayBuffer, byteOffset, posLen);
    byteOffset += posLen * 4;

    const indices = new Uint32Array(arrayBuffer, byteOffset, idxLen);
    byteOffset += idxLen * 4;

    return {
      name: meta.name,
      color: meta.color,
      opacity: meta.opacity,
      printable: meta.printable,
      assembly_offset: meta.assembly_offset,
      exploded_offset: meta.exploded_offset,
      positions,
      indices,
    };
  });
}

function setKernelStatus(stage, text, showOverlay = false) {
  const pill = document.getElementById("kernel-status");
  const statusText = document.getElementById("kernel-status-text");
  const overlay = document.getElementById("loading-overlay");
  const overlayText = document.getElementById("loading-overlay-text");

  pill.className = `status-pill status-${stage}`;
  statusText.textContent = text;
  overlayText.textContent = text;
  overlay.classList.toggle("hidden", !showOverlay);
}

function resetDeadWorker(statusMessage, rejectError = null, { markInitFailed = false } = {}) {
  kernelInitializing = false;
  buildInFlight = false;
  kernelReady = false;
  if (markInitFailed) {
    kernelInitFailed = true;
  } else {
    pendingBuild = false;
  }
  if (worker) {
    worker.terminate();
    worker = null;
  }
  if (rejectError) {
    for (const [, entry] of pendingRequests.entries()) {
      entry.reject(rejectError);
    }
    pendingRequests.clear();
  }
  setKernelStatus("err", statusMessage, false);
}

function ensureWorker() {
  if (worker) return worker;

  recordLog("ui", "info", "worker", "Spawning CAD Web Worker");
  worker = new Worker(new URL("./cad-worker.js", import.meta.url), { type: "module" });
  worker.onmessage = (event) => {
    const msg = event.data;
    if (msg.type === "log") {
      recordLog("worker", msg.level || "info", msg.phase || "worker", msg.message, msg.data);
      return;
    }

    if (msg.type === "status") {
      setKernelStatus(msg.stage, msg.detail, msg.stage === "busy");
      return;
    }

    if (msg.type === "inited") {
      kernelReady = true;
      kernelInitializing = false;
      kernelInitFailed = false;
      cadDebug.lastError = null;
      if (msg.versions) cadDebug.kernelVersions = msg.versions;
      if (msg.cacheStats) cadDebug.cacheStats = msg.cacheStats;
      hideErrorBanner();
      recordLog("ui", "info", "init", `Kernel ready for '${msg.slug}'`, {
        versions: msg.versions || null,
        cacheStats: msg.cacheStats || null,
      });
      document.getElementById("wasm-hint").classList.add("hidden");
      resolvePending(msg.reqId, msg);
      if (pendingBuild) {
        pendingBuild = false;
        dispatchWorkerBuild();
      }
      return;
    }

    if (msg.type === "built") {
      buildInFlight = false;
      cadDebug.buildCount++;
      cadDebug.lastError = null;
      if (msg.timings) cadDebug.lastTimings = msg.timings;
      if (msg.versions) cadDebug.kernelVersions = msg.versions;
      if (msg.cacheStats) cadDebug.cacheStats = msg.cacheStats;
      hideErrorBanner();
      resolvePending(msg.reqId, msg);
      if (projectManifest && (!msg.slug || msg.slug === projectManifest.slug)) {
        lastBuildFromWasm = true;
        currentParts = msg.parts;
        viewer?.setParts(msg.parts, { resetCamera: false });
        renderMetrics(msg.metrics);
        renderExportButtons(msg.parts);
      }
      if (pendingBuild && projectManifest) {
        pendingBuild = false;
        dispatchWorkerBuild();
      }
      return;
    }

    if (msg.type === "exported") {
      hideErrorBanner();
      resolvePending(msg.reqId, msg);
      return;
    }

    if (msg.type === "error") {
      const phase = msg.phase || (kernelReady ? "build" : "init");
      const err = new Error(msg.message);
      err.phase = phase;
      err.workerStack = msg.stack || null;

      const wasInit = !kernelReady;
      const isFatal = wasInit || Boolean(msg.fatal) || /fatally failed/i.test(msg.message || "");
      const title = wasInit ? "Kernel Initialization Failed" : "Geometry Rebuild Failed";
      const shortStatus = wasInit ? "Kernel Error — see sidebar" : "Build Error — see sidebar";

      recordLog("ui", "error", phase, `${title}: ${summarizeErrorMessage(msg.message)}`, {
        fatal: isFatal,
        fullMessage: msg.message,
        stack: msg.stack || null,
      });

      if (isFatal) {
        rejectPending(msg.reqId, err);
        resetDeadWorker(shortStatus, err, { markInitFailed: true });
        showErrorBanner({ title, phase, message: msg.message, stack: msg.stack });
        return;
      }

      kernelInitializing = false;
      buildInFlight = false;
      setKernelStatus("err", shortStatus, false);
      showErrorBanner({ title, phase, message: msg.message, stack: msg.stack });
      rejectPending(msg.reqId, err);
    }
  };

  worker.onerror = (err) => {
    const detail =
      err?.message ||
      (err?.filename ? `${err.filename}:${err.lineno || 0}` : "failed to load or parse cad-worker.js");
    recordLog("ui", "error", "worker:onerror", `CAD worker crashed: ${detail}`, {
      filename: err?.filename || null,
      lineno: err?.lineno || null,
      colno: err?.colno || null,
    });
    const crashErr = new Error(`Worker crashed: ${detail}`);
    resetDeadWorker("Worker crashed — see sidebar", crashErr, { markInitFailed: true });
    showErrorBanner({
      title: "CAD Worker Crashed",
      phase: "worker:onerror",
      message: `Worker crashed: ${detail}`,
    });
  };

  worker.onmessageerror = (err) => {
    recordLog("ui", "error", "worker:onmessageerror", "Worker message serialization failed", String(err));
    kernelInitializing = false;
    buildInFlight = false;
    setKernelStatus("err", "Worker message error — see sidebar", false);
    showErrorBanner({
      title: "Worker Serialization Error",
      phase: "worker:onmessageerror",
      message: "Failed to deserialize message from CAD Web Worker.",
    });
  };

  return worker;
}

function callWorker(payload) {
  const w = ensureWorker();
  const reqId = ++reqCounter;
  return new Promise((resolve, reject) => {
    pendingRequests.set(reqId, { resolve, reject });
    w.postMessage({ ...payload, reqId });
  });
}

function resolvePending(reqId, value) {
  const entry = pendingRequests.get(reqId);
  if (!entry) return;
  pendingRequests.delete(reqId);
  entry.resolve(value);
}

function rejectPending(reqId, err) {
  const entry = pendingRequests.get(reqId);
  if (!entry) return;
  pendingRequests.delete(reqId);
  entry.reject(err);
}

async function activateKernel({ manual = false } = {}) {
  if (!projectManifest) return;
  if (kernelReady || kernelInitializing) return;
  if (kernelInitFailed && !manual) {
    recordLog(
      "ui",
      "warn",
      "init",
      "Skipping automatic kernel reload after previous init failure; click Retry Kernel to re-attempt"
    );
    return;
  }

  kernelInitFailed = false;
  kernelInitializing = true;
  cadDebug.initAttempts++;
  hideErrorBanner();

  const modelUrl = new URL(`./${projectManifest.model_url}`, window.location.href).href;
  recordLog("ui", "info", "init", `Activating CAD kernel (attempt #${cadDebug.initAttempts})`, {
    slug: projectManifest.slug,
    manual,
    pyodideVersion,
  });

  await callWorker({
    type: "init",
    slug: projectManifest.slug,
    modelUrl,
    pyodideVersion,
    extraDeps: projectManifest.extra_deps || [],
  });
}

function retryKernelAndPendingBuild() {
  if (!projectManifest) return;
  if (hasUnsavedCustomParams) {
    pendingBuild = true;
  }
  if (kernelReady) {
    hideErrorBanner();
    dispatchWorkerBuild();
    return;
  }
  activateKernel({ manual: true }).catch((err) => {
    recordLog("ui", "warn", "init", `Manual kernel activation rejected: ${err?.message || err}`);
  });
}

function scheduleWorkerBuild() {
  hasUnsavedCustomParams = true;
  if (debounceTimer) clearTimeout(debounceTimer);
  debounceTimer = setTimeout(() => {
    if (!kernelReady) {
      pendingBuild = true;
      if (kernelInitFailed) {
        return;
      }
      activateKernel().catch((err) => {
        recordLog("ui", "warn", "init", `Auto kernel activation rejected: ${err?.message || err}`);
      });
      return;
    }
    if (buildInFlight) {
      pendingBuild = true;
      return;
    }
    dispatchWorkerBuild();
  }, 240);
}

function dispatchWorkerBuild() {
  if (!projectManifest) return;
  if (!kernelReady || buildInFlight) {
    pendingBuild = true;
    return;
  }
  buildInFlight = true;
  const modelUrl = new URL(`./${projectManifest.model_url}`, window.location.href).href;
  callWorker({
    type: "build",
    slug: projectManifest.slug,
    modelUrl,
    pyodideVersion,
    extraDeps: projectManifest.extra_deps || [],
    params: currentParams,
    tolerance: 0.2,
  }).catch((err) => {
    recordLog("ui", "warn", "build", `Build request rejected: ${err?.message || err}`);
  });
}

function renderControls(schema) {
  const container = document.getElementById("controls-container");
  container.innerHTML = "";

  const groups = new Map();
  for (const field of schema) {
    const grp = field.group || "Parameters";
    if (!groups.has(grp)) groups.set(grp, []);
    groups.get(grp).push(field);
  }

  for (const [groupName, fields] of groups.entries()) {
    const groupEl = document.createElement("div");
    groupEl.className = "control-group";

    const titleEl = document.createElement("div");
    titleEl.className = "group-title";
    titleEl.textContent = groupName;
    groupEl.appendChild(titleEl);

    for (const f of fields) {
      const rowEl = document.createElement("div");
      rowEl.className = "control-row";

      if (f.type === "boolean") {
        const label = document.createElement("label");
        label.className = "checkbox-row";
        label.innerHTML = `<span>${escapeHtml(f.label)}</span>`;
        const input = document.createElement("input");
        input.type = "checkbox";
        input.checked = Boolean(currentParams[f.key]);
        input.dataset.key = f.key;
        input.addEventListener("change", () => {
          currentParams[f.key] = input.checked;
          updateCliPreview();
          scheduleWorkerBuild();
        });
        label.appendChild(input);
        rowEl.appendChild(label);
      } else if (f.type === "select") {
        const label = document.createElement("div");
        label.className = "control-label";
        label.innerHTML = `<span>${escapeHtml(f.label)}</span>`;
        const select = document.createElement("select");
        select.dataset.key = f.key;
        for (const ch of f.choices || []) {
          const opt = document.createElement("option");
          opt.value = ch;
          opt.textContent = ch;
          if (currentParams[f.key] === ch) opt.selected = true;
          select.appendChild(opt);
        }
        select.addEventListener("change", () => {
          currentParams[f.key] = select.value;
          updateCliPreview();
          scheduleWorkerBuild();
        });
        rowEl.appendChild(label);
        rowEl.appendChild(select);
      } else {
        const unit = f.unit ? ` ${f.unit}` : "";
        const label = document.createElement("div");
        label.className = "control-label";
        label.innerHTML = `<span>${escapeHtml(f.label)}</span><span class="muted small">${escapeHtml(unit.trim())}</span>`;

        const line = document.createElement("div");
        line.className = "slider-line";

        const range = document.createElement("input");
        range.type = "range";
        range.min = f.min;
        range.max = f.max;
        range.step = f.step;
        range.value = currentParams[f.key];
        range.dataset.key = f.key;

        const num = document.createElement("input");
        num.type = "number";
        num.min = f.min;
        num.max = f.max;
        num.step = f.step;
        num.value = currentParams[f.key];
        num.dataset.key = f.key;

        const parseVal = (raw) =>
          f.type === "integer" ? parseInt(raw, 10) : parseFloat(raw);

        range.addEventListener("input", () => {
          const v = parseVal(range.value);
          if (Number.isNaN(v)) return;
          num.value = v;
          currentParams[f.key] = v;
          updateCliPreview();
          scheduleWorkerBuild();
        });

        num.addEventListener("change", () => {
          const v = parseVal(num.value);
          if (Number.isNaN(v)) return;
          range.value = v;
          currentParams[f.key] = v;
          updateCliPreview();
          scheduleWorkerBuild();
        });

        line.appendChild(range);
        line.appendChild(num);
        rowEl.appendChild(label);
        rowEl.appendChild(line);
      }

      groupEl.appendChild(rowEl);
    }

    container.appendChild(groupEl);
  }
}

function renderMetrics(metrics) {
  const container = document.getElementById("metrics-container");
  container.innerHTML = "";
  if (!metrics || metrics.length === 0) {
    container.innerHTML = `<div class="muted small">No printable metrics reported.</div>`;
    return;
  }

  for (const m of metrics) {
    const b = m.bbox || {};
    const volCm3 = (m.volume_mm3 || 0) / 1000.0;
    const estGrams = volCm3 * 1.24; // Typical PLA density reference

    const card = document.createElement("div");
    card.className = "metric-card";
    card.innerHTML = `
      <div class="metric-name">${escapeHtml(m.name)}</div>
      <div class="metric-grid">
        <div>Size X×Y×Z</div>
        <div>${b.size_x ?? "?"} × ${b.size_y ?? "?"} × ${b.size_z ?? "?"} mm</div>
        <div>Volume / ~PLA</div>
        <div>${volCm3.toFixed(1)} cm³ (~${estGrams.toFixed(0)} g)</div>
        <div>Print Bed (Z=0)</div>
        <div class="${m.bed_flat ? "badge-ok" : "badge-warn"}">${m.bed_flat ? "✔ Flat" : "⚠ Check Z_min"}</div>
        <div>Top Surface</div>
        <div class="${m.top_planar ? "badge-ok" : "badge-warn"}">${m.top_planar ? "✔ Planar" : "Tilted"}</div>
      </div>
    `;
    container.appendChild(card);
  }
}

function formatPartLabel(name) {
  return String(name || "")
    .split(/[_\s-]+/)
    .filter(Boolean)
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(" ");
}

function renderExportButtons(parts) {
  const container = document.getElementById("export-buttons");
  container.innerHTML = "";

  const printable = parts.filter((p) => p.printable);
  for (const p of printable) {
    const row = document.createElement("div");
    row.className = "export-row";

    const label = document.createElement("span");
    label.className = "export-row-label";
    const niceName = formatPartLabel(p.name);
    label.textContent = niceName;
    label.title = niceName;

    const btnGroup = document.createElement("div");
    btnGroup.className = "export-segmented";
    btnGroup.setAttribute("role", "group");
    btnGroup.setAttribute("aria-label", `Download ${niceName}`);

    const stlBtn = document.createElement("button");
    stlBtn.type = "button";
    stlBtn.className = "export-seg-btn";
    stlBtn.textContent = "STL";
    stlBtn.title = `Download ${p.name}.stl`;
    stlBtn.addEventListener("click", async () => {
      stlBtn.disabled = true;
      try {
        if (kernelReady && lastBuildFromWasm) {
          const res = await callWorker({ type: "export_stl", partName: p.name });
          triggerDownload(new Blob([res.bytes], { type: res.mime }), res.filename);
        } else {
          const blob = buildBinaryStlFromMesh(p.positions, p.indices);
          triggerDownload(blob, `${p.name}.stl`);
        }
      } catch (err) {
        recordLog("ui", "error", "export_stl", `STL export failed for ${p.name}: ${err?.message || err}`);
      } finally {
        stlBtn.disabled = false;
      }
    });

    const partStepBtn = document.createElement("button");
    partStepBtn.type = "button";
    partStepBtn.className = "export-seg-btn";
    partStepBtn.textContent = "STEP";
    partStepBtn.title = `Download ${p.name}.step`;
    partStepBtn.addEventListener("click", async () => {
      partStepBtn.disabled = true;
      try {
        const modelUrl = new URL(`./${projectManifest.model_url}`, window.location.href).href;
        const res = await callWorker({
          type: "export_step",
          slug: projectManifest.slug,
          partName: p.name,
          modelUrl,
          pyodideVersion,
          extraDeps: projectManifest.extra_deps || [],
          params: currentParams,
        });
        triggerDownload(new Blob([res.bytes], { type: res.mime }), res.filename);
      } catch (err) {
        recordLog("ui", "error", "export_step", `STEP export failed for ${p.name}: ${err?.message || err}`);
      } finally {
        partStepBtn.disabled = false;
      }
    });

    btnGroup.appendChild(stlBtn);
    btnGroup.appendChild(partStepBtn);
    row.appendChild(label);
    row.appendChild(btnGroup);
    row.addEventListener("mouseenter", () => viewer?.setHighlightedPart(p.name));
    row.addEventListener("mouseleave", () => viewer?.setHighlightedPart(null));
    row.addEventListener("focusin", () => viewer?.setHighlightedPart(p.name));
    row.addEventListener("focusout", (e) => {
      if (!row.contains(e.relatedTarget)) viewer?.setHighlightedPart(null);
    });
    container.appendChild(row);
  }

  const stepBtn = document.createElement("button");
  stepBtn.type = "button";
  stepBtn.className = "btn btn-primary export-assembly-btn";
  stepBtn.textContent = "Download Assembly (.step for Fusion)";
  stepBtn.addEventListener("click", async () => {
    stepBtn.disabled = true;
    try {
      const modelUrl = new URL(`./${projectManifest.model_url}`, window.location.href).href;
      const res = await callWorker({
        type: "export_step",
        slug: projectManifest.slug,
        modelUrl,
        pyodideVersion,
        extraDeps: projectManifest.extra_deps || [],
        params: currentParams,
      });
      triggerDownload(new Blob([res.bytes], { type: res.mime }), res.filename);
    } catch (err) {
      recordLog("ui", "error", "export_step", `STEP export failed: ${err?.message || err}`);
    } finally {
      stepBtn.disabled = false;
    }
  });
  container.appendChild(stepBtn);
}

function updateCliPreview() {
  const defaults = projectManifest.default_config || {};
  const flags = [];
  for (const f of projectManifest.schema || []) {
    if (f.cli && currentParams[f.key] !== defaults[f.key]) {
      flags.push(`${f.cli} ${currentParams[f.key]}`);
    }
  }
  const cmd = flags.length
    ? `cd projects/${projectManifest.slug} && ./generate.sh --fast ${flags.join(" ")}`
    : `cd projects/${projectManifest.slug} && ./generate.sh`;
  document.getElementById("cli-command").textContent = cmd;
}

function wireToolbarOnce() {
  if (toolbarWired) return;
  toolbarWired = true;

  document.getElementById("back-btn").addEventListener("click", (event) => {
    if (isModifiedClick(event)) return;
    event.preventDefault();
    navigateTo(null);
  });

  document.querySelectorAll("[data-cam]").forEach((btn) => {
    btn.addEventListener("click", () => viewer?.setCameraPreset(btn.dataset.cam));
  });

  const edgesBtn = document.getElementById("toggle-edges-btn");
  edgesBtn.addEventListener("click", () => {
    if (!viewer) return;
    const next = !viewer.showEdges;
    viewer.setShowEdges(next);
    edgesBtn.classList.toggle("active", next);
  });

  const xrayBtn = document.getElementById("toggle-xray-btn");
  xrayBtn.addEventListener("click", () => {
    if (!viewer) return;
    const next = !viewer.xray;
    viewer.setXRay(next);
    xrayBtn.classList.toggle("active", next);
  });

  const gridBtn = document.getElementById("toggle-grid-btn");
  gridBtn.addEventListener("click", () => {
    if (!viewer) return;
    const next = !viewer.showGrid;
    viewer.setShowGrid(next);
    gridBtn.classList.toggle("active", next);
  });

  const refBtn = document.getElementById("toggle-ref-btn");
  refBtn.addEventListener("click", () => {
    if (!viewer) return;
    const next = !viewer.showReference;
    viewer.setShowReference(next);
    refBtn.classList.toggle("active", next);
  });

  const expBtn = document.getElementById("toggle-exploded-btn");
  expBtn.addEventListener("click", () => {
    if (!viewer) return;
    const next = !viewer.exploded;
    viewer.setExploded(next);
    expBtn.classList.toggle("active", next);
  });

  document.getElementById("error-retry-btn").addEventListener("click", () => {
    retryKernelAndPendingBuild();
  });

  document.getElementById("error-dismiss-btn").addEventListener("click", () => {
    hideErrorBanner();
  });

  document.getElementById("error-copy-btn").addEventListener("click", async () => {
    const dumpText = cadDebug.dump();
    await navigator.clipboard?.writeText(dumpText);
    const btn = document.getElementById("error-copy-btn");
    btn.textContent = "Copied!";
    setTimeout(() => { btn.textContent = "Copy Diagnostics"; }, 1200);
  });

  document.getElementById("reset-params-btn").addEventListener("click", () => {
    if (!projectManifest) return;
    currentParams = { ...(projectManifest.default_config || {}) };
    renderControls(projectManifest.schema || []);
    updateCliPreview();
    if (kernelReady || hasUnsavedCustomParams) {
      scheduleWorkerBuild();
    }
  });

  document.getElementById("copy-cli-btn").addEventListener("click", async () => {
    const text = document.getElementById("cli-command").textContent;
    await navigator.clipboard?.writeText(text);
    const btn = document.getElementById("copy-cli-btn");
    btn.textContent = "Copied!";
    setTimeout(() => { btn.textContent = "Copy"; }, 1200);
  });
}

function renderPhotosPanel(photos) {
  const panel = document.getElementById("photos-panel");
  const countEl = document.getElementById("photos-count");
  const grid = document.getElementById("photos-grid");
  grid.innerHTML = "";

  if (!photos || photos.length === 0) {
    panel.classList.add("hidden");
    countEl.textContent = "";
    return;
  }

  panel.classList.remove("hidden");
  countEl.textContent = `(${photos.length})`;
  grid.classList.toggle("single", photos.length === 1);

  photos.forEach((photo, idx) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "photo-thumb-btn";
    btn.title = photo.caption || `Printed photo ${idx + 1}`;
    btn.setAttribute("aria-label", `Open photo ${idx + 1}: ${photo.caption || "Printed piece"}`);

    const img = document.createElement("img");
    img.src = assetUrl(photo.thumb_url || photo.url);
    img.alt = photo.caption || `Printed piece photo ${idx + 1}`;
    img.loading = "lazy";

    btn.appendChild(img);
    btn.addEventListener("click", () => openLightbox(photos, idx));
    grid.appendChild(btn);
  });
}

async function initWorkspace(slug) {
  const viewToken = ++activeViewToken;
  if (debounceTimer) clearTimeout(debounceTimer);
  closeLightbox();
  renderPhotosPanel([]);
  pendingBuild = false;
  hasUnsavedCustomParams = false;
  lastBuildFromWasm = false;
  hideErrorBanner();

  if (viewer) {
    viewer.dispose();
    viewer = null;
  }

  galleryView.classList.add("hidden");
  workspaceView.classList.remove("hidden");
  wireToolbarOnce();
  wireLightboxOnce();

  // Reset per-view toggle button states to match fresh CadViewer defaults
  document.getElementById("toggle-edges-btn").classList.add("active");
  document.getElementById("toggle-xray-btn").classList.remove("active");
  document.getElementById("toggle-grid-btn").classList.add("active");
  document.getElementById("toggle-ref-btn").classList.add("active");
  document.getElementById("toggle-exploded-btn").classList.remove("active");

  if (kernelReady) {
    setKernelStatus("ready", "Live CAD Ready (Cached in RAM)", false);
    document.getElementById("wasm-hint").classList.add("hidden");
  } else if (kernelInitializing) {
    setKernelStatus("busy", "Loading Live CAD Kernel…", false);
    document.getElementById("wasm-hint").classList.remove("hidden");
  } else if (kernelInitFailed) {
    setKernelStatus("err", "Kernel Error — click Retry", false);
    document.getElementById("wasm-hint").classList.remove("hidden");
  } else {
    setKernelStatus("idle", "Static Preview", false);
    document.getElementById("wasm-hint").classList.remove("hidden");
  }

  const manifestResp = await fetch(`./projects/${encodeURIComponent(slug)}/manifest.json`, { cache: "no-cache" });
  if (!manifestResp.ok) throw new Error(`Project '${slug}' not found (${manifestResp.status})`);
  const manifest = await manifestResp.json();
  if (viewToken !== activeViewToken) return;
  projectManifest = manifest;

  document.title = `${projectManifest.title} — build123d`;
  document.getElementById("project-title").textContent = projectManifest.title;
  document.getElementById("project-summary").textContent = projectManifest.summary;

  currentParams = { ...(projectManifest.default_config || {}) };

  const meshResp = await fetch(`./${projectManifest.mesh_url}`);
  if (!meshResp.ok) throw new Error(`Failed to load default mesh (${meshResp.status})`);
  const meshBuf = await meshResp.arrayBuffer();
  if (viewToken !== activeViewToken) return;
  currentParts = unpackBinaryMesh(meshBuf, projectManifest.parts || []);

  viewer = new CadViewer(document.getElementById("viewport-canvas-wrap"), {
    bedSize: loadBedSettings(),
  });
  viewer.setParts(currentParts, { resetCamera: true });

  // Show contextual viewport toggles only when relevant
  const hasReference = currentParts.some((p) => !p.printable);
  const hasExploded = currentParts.some((p) => {
    const a = p.assembly_offset || [0, 0, 0];
    const e = p.exploded_offset || a;
    return Math.hypot(a[0] - e[0], a[1] - e[1], a[2] - e[2]) > 0.1;
  });
  document.getElementById("toggle-ref-btn").classList.toggle("hidden", !hasReference);
  document.getElementById("toggle-exploded-btn").classList.toggle("hidden", !hasExploded);

  renderPhotosPanel(projectManifest.photos || []);
  renderControls(projectManifest.schema || []);
  renderMetrics(projectManifest.metrics || []);
  renderExportButtons(currentParts);
  updateCliPreview();
}

const BED_STORAGE_KEY = "cad_bed_settings_v1";
const DEFAULT_BED_SIZE = { x: 220, y: 220 };
const PRINTER_BED_PRESETS = [
  { id: "prusa-mk4s", label: "Prusa MK4S", x: 250, y: 210 },
  { id: "prusa-core-one", label: "Prusa CORE One", x: 250, y: 220 },
  { id: "prusa-core-one-indx", label: "Prusa CORE One (INDX)", x: 248, y: 205 },
  { id: "prusa-core-one-l-indx", label: "Prusa CORE One L+ (INDX)", x: 298, y: 275 },
  { id: "prusa-mini", label: "Prusa MINI+", x: 180, y: 180 },
  { id: "prusa-xl", label: "Prusa XL", x: 360, y: 360 },
  { id: "bambu-256", label: "Bambu Lab X1C / P1S / P1P / A1", x: 256, y: 256 },
  { id: "bambu-a1-mini", label: "Bambu Lab A1 mini", x: 180, y: 180 },
  { id: "ender-3", label: "Creality Ender 3 (V3 / S1)", x: 220, y: 220 },
  { id: "voron-300", label: "Voron 2.4 / Trident 300", x: 300, y: 300 },
  { id: "voron-350", label: "Voron 2.4 / Trident 350", x: 350, y: 350 },
];

let settingsWired = false;

function clampBedDim(v, fallback) {
  const n = Number(v);
  if (!Number.isFinite(n)) return fallback;
  return Math.max(50, Math.min(1000, Math.round(n)));
}

function loadBedSettings() {
  try {
    const raw = localStorage.getItem(BED_STORAGE_KEY);
    if (!raw) return { ...DEFAULT_BED_SIZE };
    const parsed = JSON.parse(raw);
    return {
      x: clampBedDim(parsed.x, DEFAULT_BED_SIZE.x),
      y: clampBedDim(parsed.y, DEFAULT_BED_SIZE.y),
    };
  } catch {
    return { ...DEFAULT_BED_SIZE };
  }
}

function saveBedSettings(x, y) {
  const bed = {
    x: clampBedDim(x, DEFAULT_BED_SIZE.x),
    y: clampBedDim(y, DEFAULT_BED_SIZE.y),
  };
  try {
    localStorage.setItem(BED_STORAGE_KEY, JSON.stringify(bed));
  } catch {
    // Ignore storage quota / privacy errors
  }
  if (viewer) {
    viewer.setBedSize(bed.x, bed.y);
  }
  return bed;
}

function findMatchingBedPreset(bed) {
  return PRINTER_BED_PRESETS.find((p) => p.x === bed.x && p.y === bed.y) || null;
}

function syncSettingsModalFields(bed) {
  const select = document.getElementById("bed-preset-select");
  const xInput = document.getElementById("bed-x-input");
  const yInput = document.getElementById("bed-y-input");
  const summary = document.getElementById("bed-size-summary");
  if (!select || !xInput || !yInput || !summary) return;

  xInput.value = String(bed.x);
  yInput.value = String(bed.y);
  const match = findMatchingBedPreset(bed);
  select.value = match ? match.id : "custom";
  summary.textContent = match
    ? `${match.label}: ${bed.x} × ${bed.y} mm bed outline shown in 3D view.`
    : `Custom: ${bed.x} × ${bed.y} mm bed outline shown in 3D view.`;
}

function wireSettingsOnce() {
  if (settingsWired) return;
  settingsWired = true;

  const modal = document.getElementById("settings-modal");
  const select = document.getElementById("bed-preset-select");
  const xInput = document.getElementById("bed-x-input");
  const yInput = document.getElementById("bed-y-input");
  const closeBtn = document.getElementById("settings-close-btn");
  const doneBtn = document.getElementById("settings-done-btn");
  const resetBtn = document.getElementById("settings-reset-btn");
  if (!modal || !select || !xInput || !yInput) return;

  for (const preset of PRINTER_BED_PRESETS) {
    const opt = document.createElement("option");
    opt.value = preset.id;
    opt.textContent = `${preset.label} (${preset.x} × ${preset.y} mm)`;
    select.appendChild(opt);
  }
  const customOpt = document.createElement("option");
  customOpt.value = "custom";
  customOpt.textContent = "Custom";
  select.appendChild(customOpt);

  const openModal = () => {
    syncSettingsModalFields(loadBedSettings());
    modal.classList.remove("hidden");
  };
  const closeModal = () => {
    modal.classList.add("hidden");
  };

  document.querySelectorAll(".open-settings-btn").forEach((btn) => {
    btn.addEventListener("click", openModal);
  });
  closeBtn?.addEventListener("click", closeModal);
  doneBtn?.addEventListener("click", closeModal);
  modal.addEventListener("click", (e) => {
    if (e.target === modal) closeModal();
  });
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !modal.classList.contains("hidden")) closeModal();
  });

  select.addEventListener("change", () => {
    const preset = PRINTER_BED_PRESETS.find((p) => p.id === select.value);
    if (!preset) return;
    const bed = saveBedSettings(preset.x, preset.y);
    syncSettingsModalFields(bed);
  });

  const onCustomDimChange = () => {
    const bed = saveBedSettings(xInput.value, yInput.value);
    syncSettingsModalFields(bed);
  };
  xInput.addEventListener("change", onCustomDimChange);
  yInput.addEventListener("change", onCustomDimChange);

  resetBtn?.addEventListener("click", () => {
    const bed = saveBedSettings(DEFAULT_BED_SIZE.x, DEFAULT_BED_SIZE.y);
    syncSettingsModalFields(bed);
  });
}

window.addEventListener("popstate", () => {
  routeToCurrentLocation().catch(renderFatalError);
});

// Entrypoint
wireSettingsOnce();
routeToCurrentLocation().catch(renderFatalError);
