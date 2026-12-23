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
let currentMetrics = [];
let currentDimensions = {};
let activeTab = "customize";
let activeHoverKey = null;
let activeFocusKey = null;
let draggingSliderKey = null;

let hasUnsavedCustomParams = false;
let lastBuildFromWasm = false;
let galleryLoaded = false;
let galleryProjects = [];
let galleryWired = false;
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

// Settings & Theme constants
const BED_STORAGE_KEY = "cad_bed_settings_v1";
const PRINT_STORAGE_KEY = "cad_print_settings_v1";
const STUDIO_STORAGE_KEY = "cad_studio_theme_v1";

const DEFAULT_BED_SIZE = { x: 220, y: 220 };
const DEFAULT_PRINT_SETTINGS = { material: "pla", spoolPriceEur: 20 };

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

const MATERIAL_PRESETS = [
  { id: "pla", label: "PLA", density: 1.24 },
  { id: "petg", label: "PETG", density: 1.27 },
  { id: "asa", label: "ASA / ABS", density: 1.07 },
];

// 1.75 mm filament cross-section area in mm^2
const FILAMENT_AREA_MM2 = Math.PI * (1.75 / 2) * (1.75 / 2);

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
// PRINT ESTIMATOR (15% RECTILINEAR INFILL, 2 PERIMETERS, 0.2 MM LAYERS)
// ====================================================================

function loadPrintSettings() {
  try {
    const raw = localStorage.getItem(PRINT_STORAGE_KEY);
    if (!raw) return { ...DEFAULT_PRINT_SETTINGS };
    const parsed = JSON.parse(raw);
    const mat = MATERIAL_PRESETS.find((m) => m.id === parsed.material) ? parsed.material : DEFAULT_PRINT_SETTINGS.material;
    const price = Number(parsed.spoolPriceEur);
    return {
      material: mat,
      spoolPriceEur: Number.isFinite(price) && price >= 5 && price <= 200 ? price : DEFAULT_PRINT_SETTINGS.spoolPriceEur,
    };
  } catch {
    return { ...DEFAULT_PRINT_SETTINGS };
  }
}

function savePrintSettings(material, spoolPriceEur) {
  const mat = MATERIAL_PRESETS.find((m) => m.id === material) ? material : DEFAULT_PRINT_SETTINGS.material;
  const priceNum = Number(spoolPriceEur);
  const next = {
    material: mat,
    spoolPriceEur: Number.isFinite(priceNum) ? Math.max(5, Math.min(200, priceNum)) : DEFAULT_PRINT_SETTINGS.spoolPriceEur,
  };
  try {
    localStorage.setItem(PRINT_STORAGE_KEY, JSON.stringify(next));
  } catch {
    // Ignore storage errors
  }
  return next;
}

function getActiveMaterial(settings = loadPrintSettings()) {
  return MATERIAL_PRESETS.find((m) => m.id === settings.material) || MATERIAL_PRESETS[0];
}

function estimatePartPrint(m, settings = loadPrintSettings()) {
  const mat = getActiveMaterial(settings);
  const vol = Math.max(0, Number(m?.volume_mm3) || 0);
  const b = m?.bbox || {};
  const dx = Math.max(0, Number(b.size_x) || 0);
  const dy = Math.max(0, Number(b.size_y) || 0);
  const dz = Math.max(0, Number(b.size_z) || 0);
  let area = Number(m?.area_mm2) || 0;
  if (area <= 0) {
    area = 2 * (dx * dy + dy * dz + dx * dz);
  }
  const vShell = Math.min(vol, 0.85 * area * 0.84);
  const vInfill = 0.15 * Math.max(0, vol - vShell);
  const vExtruded = vShell + vInfill;
  const grams = (vExtruded / 1000) * mat.density;
  const meters = (vExtruded / FILAMENT_AREA_MM2) / 1000;
  const seconds = (vShell / 5.5) + (vInfill / 9.0) + (dz / 0.2) * 0.45;
  const costEur = (grams / 1000) * settings.spoolPriceEur;
  return {
    volCm3: vol / 1000,
    grams,
    meters,
    seconds,
    minutes: Math.max(1, Math.round(seconds / 60)),
    costEur,
  };
}

function estimateJobPrint(metricsList, settings = loadPrintSettings()) {
  let totalGrams = 0;
  let totalMeters = 0;
  let totalSeconds = 0;
  let totalCostEur = 0;
  let hasVolume = false;
  for (const m of metricsList || []) {
    if ((Number(m?.volume_mm3) || 0) <= 0) continue;
    hasVolume = true;
    const p = estimatePartPrint(m, settings);
    totalGrams += p.grams;
    totalMeters += p.meters;
    totalSeconds += p.seconds;
    totalCostEur += p.costEur;
  }
  const totalMinutes = hasVolume ? Math.round((totalSeconds + 240) / 60) : 0;
  return {
    grams: totalGrams,
    meters: totalMeters,
    minutes: totalMinutes,
    costEur: totalCostEur,
    material: getActiveMaterial(settings),
  };
}

function formatGrams(g) {
  if (!Number.isFinite(g) || g <= 0) return "0 g";
  return g < 10 ? `${g.toFixed(1)} g` : `${Math.round(g)} g`;
}

function formatDuration(mins) {
  const m = Math.max(0, Math.round(mins || 0));
  if (m < 60) return `${m}m`;
  const h = Math.floor(m / 60);
  const rem = m % 60;
  return rem === 0 ? `${h}h` : `${h}h ${String(rem).padStart(2, "0")}m`;
}

// ====================================================================
// STUDIO THEME
// ====================================================================

function loadStudioTheme() {
  try {
    return localStorage.getItem(STUDIO_STORAGE_KEY) === "light" ? "light" : "dark";
  } catch {
    return "dark";
  }
}

function applyStudioTheme(theme) {
  const next = theme === "light" ? "light" : "dark";
  try {
    localStorage.setItem(STUDIO_STORAGE_KEY, next);
  } catch {
    // Ignore storage errors
  }
  const pane = document.getElementById("viewport-pane");
  const sunIcon = document.getElementById("studio-icon-sun");
  const moonIcon = document.getElementById("studio-icon-moon");
  const btn = document.getElementById("toggle-studio-btn");
  pane?.classList.toggle("studio-light", next === "light");
  sunIcon?.classList.toggle("hidden", next === "light");
  moonIcon?.classList.toggle("hidden", next !== "light");
  btn?.classList.toggle("active", next === "light");
  viewer?.setStudioTheme(next);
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
// GALLERY VIEW (SEARCH + SORT, DEFAULT NEWEST FIRST)
// ====================================================================

function sortGalleryList(list, sortMode) {
  const copy = [...list];
  copy.sort((a, b) => {
    if (sortMode === "date-asc") {
      const c = String(a.created_at || "").localeCompare(String(b.created_at || ""));
      return c !== 0 ? c : a.slug.localeCompare(b.slug);
    }
    if (sortMode === "title-asc") {
      return String(a.title || "").localeCompare(String(b.title || ""));
    }
    if (sortMode === "print-asc") {
      const ga = Number(a.est_grams ?? a.volume_cm3 ?? 0);
      const gb = Number(b.est_grams ?? b.volume_cm3 ?? 0);
      return ga !== gb ? ga - gb : a.slug.localeCompare(b.slug);
    }
    if (sortMode === "params-desc") {
      const pa = Number(a.param_count || 0);
      const pb = Number(b.param_count || 0);
      return pb !== pa ? pb - pa : a.slug.localeCompare(b.slug);
    }
    // Default: date-desc (newest first)
    const c = String(b.created_at || "").localeCompare(String(a.created_at || ""));
    return c !== 0 ? c : b.slug.localeCompare(a.slug);
  });
  return copy;
}

function renderGalleryCards() {
  const grid = document.getElementById("project-grid");
  const countEl = document.getElementById("gallery-count");
  const emptyEl = document.getElementById("gallery-empty");
  const searchInput = document.getElementById("gallery-search");
  const clearBtn = document.getElementById("gallery-search-clear");
  const sortSelect = document.getElementById("gallery-sort");

  const query = String(searchInput?.value || "").trim().toLowerCase();
  const sortMode = sortSelect?.value || "date-desc";
  clearBtn?.classList.toggle("hidden", query.length === 0);

  const filtered = galleryProjects.filter((proj) => {
    if (!query) return true;
    return (
      String(proj.title || "").toLowerCase().includes(query) ||
      String(proj.summary || "").toLowerCase().includes(query) ||
      String(proj.slug || "").toLowerCase().includes(query)
    );
  });

  const sorted = sortGalleryList(filtered, sortMode);
  const printSettings = loadPrintSettings();
  const mat = getActiveMaterial(printSettings);
  const densityScale = mat.density / 1.24;

  grid.innerHTML = "";
  if (countEl) {
    countEl.textContent = query
      ? `${sorted.length} of ${galleryProjects.length} projects`
      : `${sorted.length} project${sorted.length === 1 ? "" : "s"}`;
  }
  emptyEl?.classList.toggle("hidden", sorted.length > 0);

  for (const proj of sorted) {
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

    const estGrams = Number(proj.est_grams || 0) * densityScale;
    const estMinutes = Number(proj.est_minutes || 0);
    const estTag = estGrams > 0
      ? `~${formatGrams(estGrams)} · ~${formatDuration(estMinutes)}`
      : `${proj.volume_cm3} cm³`;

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
        modePill.textContent = isPhoto ? "CAD" : `Photos (${photos.length})`;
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
    const dateHtml = proj.created_at
      ? `<span class="card-date">${escapeHtml(proj.created_at)}</span>`
      : "";
    body.innerHTML = `
      <div class="card-title-row">
        <h2><a class="card-title-link" href="${projUrl}">${escapeHtml(proj.title)}</a></h2>
        ${dateHtml}
      </div>
      <p class="card-summary">${escapeHtml(proj.summary)}</p>
      <div class="card-meta">
        <span class="tag tag-accent">${escapeHtml(estTag)}</span>
        <span class="tag">${escapeHtml(dimTag)}</span>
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
}

function wireGalleryOnce() {
  if (galleryWired) return;
  galleryWired = true;

  const searchInput = document.getElementById("gallery-search");
  const clearBtn = document.getElementById("gallery-search-clear");
  const emptyClearBtn = document.getElementById("gallery-empty-clear");
  const sortSelect = document.getElementById("gallery-sort");

  searchInput?.addEventListener("input", () => renderGalleryCards());
  clearBtn?.addEventListener("click", () => {
    if (searchInput) searchInput.value = "";
    renderGalleryCards();
    searchInput?.focus();
  });
  emptyClearBtn?.addEventListener("click", () => {
    if (searchInput) searchInput.value = "";
    renderGalleryCards();
    searchInput?.focus();
  });
  sortSelect?.addEventListener("change", () => renderGalleryCards());
}

async function initGallery() {
  const viewToken = ++activeViewToken;
  if (debounceTimer) clearTimeout(debounceTimer);
  closeLightbox();
  closeShortcutsPopover();
  pendingBuild = false;
  projectManifest = null;
  currentParts = [];
  currentMetrics = [];
  currentDimensions = {};
  activeHoverKey = null;
  activeFocusKey = null;
  draggingSliderKey = null;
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
  wireGalleryOnce();

  if (galleryLoaded) {
    renderGalleryCards();
    return;
  }

  const resp = await fetch("./manifest.json");
  if (!resp.ok) throw new Error(`Failed to fetch manifest.json (${resp.status})`);
  const manifest = await resp.json();
  if (viewToken !== activeViewToken) return;

  document.getElementById("repo-title").textContent = manifest.repo_title || "Parametric CAD Showcase";
  document.getElementById("repo-subtitle").textContent = manifest.repo_subtitle || "";

  galleryProjects = Array.isArray(manifest.projects) ? manifest.projects : [];
  galleryLoaded = true;
  renderGalleryCards();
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
        currentMetrics = msg.metrics || [];
        if (msg.dimensions && typeof msg.dimensions === "object") {
          currentDimensions = msg.dimensions;
        }
        viewer?.setParts(msg.parts, { resetCamera: false });
        renderMetrics(currentMetrics);
        renderExportButtons(msg.parts);
        syncActiveParamDimension();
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

// ====================================================================
// PARAMETER DIRTY STATE, INDIVIDUAL RESET & HOVER 3D DIMENSIONS
// ====================================================================

function isParamModified(key) {
  const defaults = projectManifest?.default_config || {};
  const cur = currentParams[key];
  const def = defaults[key];
  if (typeof cur === "number" && typeof def === "number") {
    return Math.abs(cur - def) > 1e-9;
  }
  return cur !== def;
}

function updateDirtyIndicators() {
  const schema = projectManifest?.schema || [];
  let modifiedCount = 0;
  for (const f of schema) {
    const mod = isParamModified(f.key);
    if (mod) modifiedCount++;
    const row = document.querySelector(`.control-row[data-param-key="${CSS.escape(f.key)}"]`);
    if (row) row.classList.toggle("is-modified", mod);
  }
  const badge = document.getElementById("customize-dirty-badge");
  if (badge) {
    badge.textContent = String(modifiedCount);
    badge.classList.toggle("hidden", modifiedCount === 0);
  }
}

function formatParamValueText(field, val) {
  const unit = field.unit ? field.unit.trim() : "";
  const formatted =
    typeof val === "number"
      ? (field.type === "integer" ? String(Math.round(val)) : String(Number(val.toFixed(3))))
      : String(val);
  if (!unit) return formatted;
  return unit === "°" ? `${formatted}°` : `${formatted} ${unit}`;
}

function syncActiveParamDimension() {
  if (!viewer) return;
  const key = draggingSliderKey || activeHoverKey || activeFocusKey;
  if (!key) {
    viewer.setActiveParamDimension(null);
    return;
  }
  const dim = currentDimensions?.[key];
  const field = (projectManifest?.schema || []).find((f) => f.key === key);
  if (!dim || !field) {
    viewer.setActiveParamDimension(null);
    return;
  }
  viewer.setActiveParamDimension({
    ...dim,
    label: field.label,
    valueText: formatParamValueText(field, currentParams[key]),
  });
}

function resetSingleParam(field, controlRefs) {
  const defaults = projectManifest?.default_config || {};
  if (!(field.key in defaults)) return;
  const defVal = defaults[field.key];
  currentParams[field.key] = defVal;
  if (controlRefs.checkbox) controlRefs.checkbox.checked = Boolean(defVal);
  if (controlRefs.select) controlRefs.select.value = String(defVal);
  if (controlRefs.range) controlRefs.range.value = String(defVal);
  if (controlRefs.num) controlRefs.num.value = String(defVal);
  updateDirtyIndicators();
  updateCliPreview();
  syncActiveParamDimension();
  if (kernelReady || hasUnsavedCustomParams) {
    scheduleWorkerBuild();
  }
}

function renderControls(schema) {
  const container = document.getElementById("controls-container");
  container.innerHTML = "";
  const defaults = projectManifest?.default_config || {};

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
      rowEl.dataset.paramKey = f.key;
      const controlRefs = {};

      const makeResetBtn = () => {
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "param-reset-btn";
        btn.textContent = "↺";
        btn.title = `Reset to default (${formatParamValueText(f, defaults[f.key])})`;
        btn.setAttribute("aria-label", `Reset ${f.label} to default`);
        btn.addEventListener("click", (e) => {
          e.stopPropagation();
          resetSingleParam(f, controlRefs);
        });
        return btn;
      };

      if (f.type === "boolean") {
        const label = document.createElement("label");
        label.className = "checkbox-row";

        const left = document.createElement("span");
        left.className = "control-label-left";
        const dot = document.createElement("span");
        dot.className = "dirty-dot";
        const nameSpan = document.createElement("span");
        nameSpan.textContent = f.label;
        left.append(dot, nameSpan);

        const right = document.createElement("span");
        right.className = "control-label-right";
        const resetBtn = makeResetBtn();
        const input = document.createElement("input");
        input.type = "checkbox";
        input.checked = Boolean(currentParams[f.key]);
        input.dataset.key = f.key;
        controlRefs.checkbox = input;
        input.addEventListener("change", () => {
          currentParams[f.key] = input.checked;
          updateDirtyIndicators();
          updateCliPreview();
          scheduleWorkerBuild();
        });
        right.append(resetBtn, input);
        label.append(left, right);
        rowEl.appendChild(label);
      } else if (f.type === "select") {
        const label = document.createElement("div");
        label.className = "control-label";
        const left = document.createElement("span");
        left.className = "control-label-left";
        const dot = document.createElement("span");
        dot.className = "dirty-dot";
        const nameSpan = document.createElement("span");
        nameSpan.textContent = f.label;
        left.append(dot, nameSpan);
        const right = document.createElement("span");
        right.className = "control-label-right";
        right.appendChild(makeResetBtn());
        label.append(left, right);

        const select = document.createElement("select");
        select.dataset.key = f.key;
        controlRefs.select = select;
        for (const ch of f.choices || []) {
          const opt = document.createElement("option");
          opt.value = ch;
          opt.textContent = ch;
          if (currentParams[f.key] === ch) opt.selected = true;
          select.appendChild(opt);
        }
        select.addEventListener("change", () => {
          currentParams[f.key] = select.value;
          updateDirtyIndicators();
          updateCliPreview();
          scheduleWorkerBuild();
        });
        rowEl.append(label, select);
      } else {
        const unit = f.unit ? f.unit.trim() : "";
        const label = document.createElement("div");
        label.className = "control-label";

        const left = document.createElement("span");
        left.className = "control-label-left";
        const dot = document.createElement("span");
        dot.className = "dirty-dot";
        const nameSpan = document.createElement("span");
        nameSpan.textContent = f.label;
        left.append(dot, nameSpan);

        const right = document.createElement("span");
        right.className = "control-label-right";
        if (unit) {
          const unitSpan = document.createElement("span");
          unitSpan.className = "muted small";
          unitSpan.textContent = unit;
          right.appendChild(unitSpan);
        }
        right.appendChild(makeResetBtn());
        label.append(left, right);

        const line = document.createElement("div");
        line.className = "slider-line";

        const range = document.createElement("input");
        range.type = "range";
        range.min = f.min;
        range.max = f.max;
        range.step = f.step;
        range.value = currentParams[f.key];
        range.dataset.key = f.key;
        range.title = "Double-click to reset to default";
        controlRefs.range = range;

        const num = document.createElement("input");
        num.type = "number";
        num.min = f.min;
        num.max = f.max;
        num.step = f.step;
        num.value = currentParams[f.key];
        num.dataset.key = f.key;
        controlRefs.num = num;

        const parseVal = (raw) =>
          f.type === "integer" ? parseInt(raw, 10) : parseFloat(raw);

        range.addEventListener("pointerdown", () => {
          draggingSliderKey = f.key;
          syncActiveParamDimension();
        });
        range.addEventListener("input", () => {
          const v = parseVal(range.value);
          if (Number.isNaN(v)) return;
          num.value = v;
          currentParams[f.key] = v;
          updateDirtyIndicators();
          updateCliPreview();
          syncActiveParamDimension();
          scheduleWorkerBuild();
        });
        range.addEventListener("dblclick", () => {
          resetSingleParam(f, controlRefs);
        });

        num.addEventListener("change", () => {
          const v = parseVal(num.value);
          if (Number.isNaN(v)) return;
          range.value = v;
          currentParams[f.key] = v;
          updateDirtyIndicators();
          updateCliPreview();
          syncActiveParamDimension();
          scheduleWorkerBuild();
        });

        line.append(range, num);
        rowEl.append(label, line);
      }

      // Hover / focus wiring for single-occurrence 3D dimension callout
      rowEl.addEventListener("mouseenter", () => {
        activeHoverKey = f.key;
        syncActiveParamDimension();
      });
      rowEl.addEventListener("mouseleave", () => {
        if (activeHoverKey === f.key) activeHoverKey = null;
        syncActiveParamDimension();
      });
      rowEl.addEventListener("focusin", () => {
        activeFocusKey = f.key;
        syncActiveParamDimension();
      });
      rowEl.addEventListener("focusout", (e) => {
        if (!rowEl.contains(e.relatedTarget) && activeFocusKey === f.key) {
          activeFocusKey = null;
          syncActiveParamDimension();
        }
      });

      groupEl.appendChild(rowEl);
    }

    container.appendChild(groupEl);
  }

  updateDirtyIndicators();
}

// ====================================================================
// METRICS, PRINT ESTIMATE, RECIPE & INFO CARDS
// ====================================================================

function renderMetrics(metrics) {
  const settings = loadPrintSettings();
  const job = estimateJobPrint(metrics, settings);
  const summaryText = job.minutes > 0
    ? `~${formatGrams(job.grams)} · ~${formatDuration(job.minutes)}`
    : "";

  const footerSum = document.getElementById("footer-estimate-summary");
  if (footerSum) footerSum.textContent = summaryText;
  const sheetSum = document.getElementById("sheet-estimate-summary");
  if (sheetSum) sheetSum.textContent = summaryText ? `${summaryText} (${job.material.label})` : "Controls";

  // Print Estimate Summary Card
  const estCard = document.getElementById("print-estimate-card");
  if (estCard) {
    estCard.innerHTML = `
      <div class="panel-header">
        <h2>Print Estimate</h2>
        <button id="estimate-material-btn" class="material-pill-btn" type="button" title="Change material & spool price">
          ${escapeHtml(job.material.label)} · €${settings.spoolPriceEur}/kg
        </button>
      </div>
      <div class="estimate-stats">
        <div class="estimate-stat">
          <div class="estimate-stat-value">~${escapeHtml(formatGrams(job.grams))}</div>
          <div class="estimate-stat-label">${job.meters.toFixed(1)} m (1.75 mm)</div>
        </div>
        <div class="estimate-stat">
          <div class="estimate-stat-value">~${escapeHtml(formatDuration(job.minutes))}</div>
          <div class="estimate-stat-label">Est. time</div>
        </div>
        <div class="estimate-stat">
          <div class="estimate-stat-value">~€${job.costEur.toFixed(2)}</div>
          <div class="estimate-stat-label">Est. cost</div>
        </div>
      </div>
      <p class="estimate-note">Assumes 15% rectilinear infill · 2 perimeters · 0.2 mm layers.</p>
    `;
    estCard.querySelector("#estimate-material-btn")?.addEventListener("click", openSettingsModal);
  }

  // Per-part Geometry & Printability Cards
  const container = document.getElementById("metrics-container");
  container.innerHTML = "";
  if (!metrics || metrics.length === 0) {
    container.innerHTML = `<div class="muted small">No printable metrics reported.</div>`;
    return;
  }

  for (const m of metrics) {
    const b = m.bbox || {};
    const est = estimatePartPrint(m, settings);

    const card = document.createElement("div");
    card.className = "metric-card";
    card.innerHTML = `
      <div class="metric-name">${escapeHtml(m.name)}</div>
      <div class="metric-grid">
        <div>Size X×Y×Z</div>
        <div>${b.size_x ?? "?"} × ${b.size_y ?? "?"} × ${b.size_z ?? "?"} mm</div>
        <div>~${escapeHtml(job.material.label)} / Time</div>
        <div>~${escapeHtml(formatGrams(est.grams))} · ~${escapeHtml(formatDuration(est.minutes))}</div>
        <div>Solid Volume</div>
        <div>${est.volCm3.toFixed(1)} cm³</div>
        <div>Print Bed (Z=0)</div>
        <div class="${m.bed_flat ? "badge-ok" : "badge-warn"}">${m.bed_flat ? "✔ Flat" : "⚠ Check Z_min"}</div>
        <div>Top Surface</div>
        <div class="${m.top_planar ? "badge-ok" : "badge-warn"}">${m.top_planar ? "✔ Planar" : "Tilted"}</div>
      </div>
    `;
    container.appendChild(card);
  }
}

function renderPrintRecipe(recipe) {
  const card = document.getElementById("print-recipe-card");
  if (!card) return;
  if (!recipe || typeof recipe !== "object") {
    card.classList.add("hidden");
    return;
  }
  card.classList.remove("hidden");

  const rows = [];
  if (recipe.supports) rows.push(["Supports", escapeHtml(recipe.supports)]);
  if (recipe.orientation) rows.push(["Orientation", escapeHtml(recipe.orientation)]);
  if (recipe.material) rows.push(["Material", escapeHtml(recipe.material)]);
  if (recipe.layer_height) rows.push(["Layer Height", escapeHtml(recipe.layer_height)]);
  if (recipe.infill_walls) rows.push(["Infill / Walls", escapeHtml(recipe.infill_walls)]);
  if (recipe.clearance) rows.push(["Key Clearance", escapeHtml(recipe.clearance)]);

  const hwList = Array.isArray(recipe.hardware) ? recipe.hardware : [];
  const hwHtml = hwList.length
    ? `<div class="hardware-chips">${hwList.map((h) => `<span class="tag">${escapeHtml(h)}</span>`).join("")}</div>`
    : `<span class="tag">None (print-only)</span>`;
  rows.push(["Hardware", hwHtml]);

  card.innerHTML = `
    <div class="panel-header">
      <h2>Print &amp; Hardware Recipe</h2>
    </div>
    <div class="recipe-list">
      ${rows.map(([k, v]) => `<div class="recipe-row"><div class="recipe-key">${escapeHtml(k)}</div><div class="recipe-val">${v}</div></div>`).join("")}
    </div>
  `;
}

function renderProjectInfoCard(manifest) {
  const card = document.getElementById("project-info-card");
  if (!card || !manifest) return;
  const printableCount = (manifest.parts || []).filter((p) => p.printable).length;
  const tags = [];
  if (manifest.created_at) tags.push(`<span class="tag">Created ${escapeHtml(manifest.created_at)}</span>`);
  tags.push(`<span class="tag">${printableCount} printable part${printableCount === 1 ? "" : "s"}</span>`);
  tags.push(`<span class="tag">${(manifest.schema || []).length} controls</span>`);

  const specLinkHtml = manifest.has_spec
    ? `<a class="btn btn-sm" href="${assetUrl(`projects/${encodeURIComponent(manifest.slug)}/SPEC.md`)}" target="_blank" rel="noopener">View SPEC.md &nearr;</a>`
    : "";

  card.innerHTML = `
    <div class="panel-header">
      <h2>Project Overview</h2>
    </div>
    <div class="info-meta-row">${tags.join("")}</div>
    <p class="info-summary">${escapeHtml(manifest.summary || "")}</p>
    ${specLinkHtml}
  `;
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

// ====================================================================
// TABS, SHORTCUTS POPOVER & MOBILE BOTTOM SHEET
// ====================================================================

function setActiveTab(tabName) {
  activeTab = tabName;
  document.querySelectorAll(".sidebar-tab").forEach((btn) => {
    const isAct = btn.dataset.tab === tabName;
    btn.classList.toggle("active", isAct);
    btn.setAttribute("aria-selected", String(isAct));
  });
  document.getElementById("tab-customize")?.classList.toggle("hidden", tabName !== "customize");
  document.getElementById("tab-metrics")?.classList.toggle("hidden", tabName !== "metrics");
  document.getElementById("tab-info")?.classList.toggle("hidden", tabName !== "info");
  const scroller = document.querySelector(".sidebar-scroll");
  if (scroller) scroller.scrollTop = 0;
}

function toggleShortcutsPopover(forceState = null) {
  const pop = document.getElementById("shortcuts-popover");
  const btn = document.getElementById("shortcuts-btn");
  if (!pop || !btn) return;
  const open = forceState === null ? pop.classList.contains("hidden") : Boolean(forceState);
  pop.classList.toggle("hidden", !open);
  btn.setAttribute("aria-expanded", String(open));
}

function closeShortcutsPopover() {
  toggleShortcutsPopover(false);
}

function setSheetState(state) {
  const sidebar = document.getElementById("workspace-sidebar");
  const toggleBtn = document.getElementById("sheet-toggle-btn");
  if (!sidebar) return;
  sidebar.classList.remove("sheet-peek", "sheet-half", "sheet-full");
  sidebar.classList.add(`sheet-${state}`);
  if (toggleBtn) {
    toggleBtn.textContent = state === "full" ? "Collapse" : (state === "peek" ? "Show" : "Expand");
  }
}

function wireMobileSheet() {
  const bar = document.getElementById("sheet-handle-bar");
  const sidebar = document.getElementById("workspace-sidebar");
  if (!bar || !sidebar) return;

  const states = ["peek", "half", "full"];
  let dragStartY = null;
  let dragStartIdx = 1;
  let didDrag = false;

  const currentIdx = () => {
    if (sidebar.classList.contains("sheet-peek")) return 0;
    if (sidebar.classList.contains("sheet-full")) return 2;
    return 1;
  };

  bar.addEventListener("pointerdown", (e) => {
    if (e.target.closest("#sheet-toggle-btn")) return;
    dragStartY = e.clientY;
    dragStartIdx = currentIdx();
    didDrag = false;
    bar.setPointerCapture?.(e.pointerId);
  });

  bar.addEventListener("pointermove", (e) => {
    if (dragStartY === null) return;
    const dy = dragStartY - e.clientY;
    if (Math.abs(dy) > 28) didDrag = true;
  });

  const finishDrag = (e) => {
    if (dragStartY === null) return;
    const dy = dragStartY - e.clientY;
    dragStartY = null;
    if (dy > 45) {
      setSheetState(states[Math.min(2, dragStartIdx + 1)]);
    } else if (dy < -45) {
      setSheetState(states[Math.max(0, dragStartIdx - 1)]);
    } else if (!didDrag) {
      // Tap cycles peek -> half -> full -> half
      const idx = currentIdx();
      setSheetState(idx === 0 ? "half" : (idx === 1 ? "full" : "peek"));
    }
  };

  bar.addEventListener("pointerup", finishDrag);
  bar.addEventListener("pointercancel", () => { dragStartY = null; });

  document.getElementById("sheet-toggle-btn")?.addEventListener("click", (e) => {
    e.stopPropagation();
    const idx = currentIdx();
    setSheetState(idx === 2 ? "half" : (idx === 0 ? "half" : "full"));
  });
}

function wireToolbarOnce() {
  if (toolbarWired) return;
  toolbarWired = true;

  // Clear slider dragging flag anywhere pointer is released
  window.addEventListener("pointerup", () => {
    if (draggingSliderKey) {
      draggingSliderKey = null;
      syncActiveParamDimension();
    }
  });
  window.addEventListener("pointercancel", () => {
    if (draggingSliderKey) {
      draggingSliderKey = null;
      syncActiveParamDimension();
    }
  });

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

  const dimsBtn = document.getElementById("toggle-dims-btn");
  dimsBtn.addEventListener("click", () => {
    if (!viewer) return;
    const next = !viewer.showDimensions;
    viewer.setShowDimensions(next);
    dimsBtn.classList.toggle("active", next);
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

  document.getElementById("toggle-studio-btn").addEventListener("click", () => {
    applyStudioTheme(loadStudioTheme() === "light" ? "dark" : "light");
  });

  document.getElementById("shortcuts-btn").addEventListener("click", (e) => {
    e.stopPropagation();
    toggleShortcutsPopover();
  });
  document.getElementById("shortcuts-close-btn").addEventListener("click", closeShortcutsPopover);
  document.addEventListener("click", (e) => {
    const pop = document.getElementById("shortcuts-popover");
    const btn = document.getElementById("shortcuts-btn");
    if (pop && !pop.classList.contains("hidden") && !pop.contains(e.target) && !btn?.contains(e.target)) {
      closeShortcutsPopover();
    }
  });

  document.querySelectorAll(".sidebar-tab").forEach((btn) => {
    btn.addEventListener("click", () => setActiveTab(btn.dataset.tab));
  });

  wireMobileSheet();

  // Workspace keyboard shortcuts
  window.addEventListener("keydown", (e) => {
    if (workspaceView.classList.contains("hidden") || !viewer) return;
    const lightboxOpen = !document.getElementById("lightbox")?.classList.contains("hidden");
    const settingsOpen = !document.getElementById("settings-modal")?.classList.contains("hidden");
    if (lightboxOpen || settingsOpen) return;

    if (e.key === "Escape") {
      closeShortcutsPopover();
      return;
    }

    const tag = (e.target?.tagName || "").toLowerCase();
    if (tag === "input" || tag === "textarea" || tag === "select" || e.target?.isContentEditable) return;
    if (e.metaKey || e.ctrlKey || e.altKey) return;

    const k = e.key.toLowerCase();
    if (e.key === "1") viewer.setCameraPreset("iso");
    else if (e.key === "2") viewer.setCameraPreset("top");
    else if (e.key === "3") viewer.setCameraPreset("front");
    else if (e.key === "4") viewer.setCameraPreset("side");
    else if (k === "f") viewer.setCameraPreset("fit");
    else if (k === "x") xrayBtn.click();
    else if (k === "g") gridBtn.click();
    else if (k === "d") dimsBtn.click();
    else if (k === "r" && !refBtn.classList.contains("hidden")) refBtn.click();
    else if (k === "e" && !expBtn.classList.contains("hidden")) expBtn.click();
    else if (k === "l") applyStudioTheme(loadStudioTheme() === "light" ? "dark" : "light");
    else if (e.key === "?") {
      e.preventDefault();
      toggleShortcutsPopover();
    }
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
    syncActiveParamDimension();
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
  const badgeEl = document.getElementById("info-photos-badge");
  const grid = document.getElementById("photos-grid");
  grid.innerHTML = "";

  const total = photos ? photos.length : 0;
  if (badgeEl) {
    badgeEl.textContent = String(total);
    badgeEl.classList.toggle("hidden", total === 0);
  }

  if (total === 0) {
    panel.classList.add("hidden");
    countEl.textContent = "";
    return;
  }

  panel.classList.remove("hidden");
  countEl.textContent = `(${total})`;
  grid.classList.toggle("single", total === 1);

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
  closeShortcutsPopover();
  renderPhotosPanel([]);
  pendingBuild = false;
  activeHoverKey = null;
  activeFocusKey = null;
  draggingSliderKey = null;
  currentDimensions = {};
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
  setActiveTab("customize");
  setSheetState("half");

  // Reset per-view toggle button states to match fresh CadViewer defaults
  document.getElementById("toggle-edges-btn").classList.add("active");
  document.getElementById("toggle-xray-btn").classList.remove("active");
  document.getElementById("toggle-grid-btn").classList.add("active");
  document.getElementById("toggle-dims-btn").classList.remove("active");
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
  currentMetrics = projectManifest.metrics || [];
  currentDimensions = projectManifest.param_dimensions || {};

  const meshResp = await fetch(`./${projectManifest.mesh_url}`);
  if (!meshResp.ok) throw new Error(`Failed to load default mesh (${meshResp.status})`);
  const meshBuf = await meshResp.arrayBuffer();
  if (viewToken !== activeViewToken) return;
  currentParts = unpackBinaryMesh(meshBuf, projectManifest.parts || []);

  const studioTheme = loadStudioTheme();
  viewer = new CadViewer(document.getElementById("viewport-canvas-wrap"), {
    bedSize: loadBedSettings(),
    studioTheme,
    labelLayer: document.getElementById("viewport-dim-labels"),
  });
  applyStudioTheme(studioTheme);
  viewer.setParts(currentParts, { resetCamera: true });

  const hasReference = currentParts.some((p) => !p.printable);
  const hasExploded = currentParts.some((p) => {
    const a = p.assembly_offset || [0, 0, 0];
    const e = p.exploded_offset || a;
    return Math.hypot(a[0] - e[0], a[1] - e[1], a[2] - e[2]) > 0.1;
  });
  document.getElementById("toggle-ref-btn").classList.toggle("hidden", !hasReference);
  document.getElementById("toggle-exploded-btn").classList.toggle("hidden", !hasExploded);

  renderPhotosPanel(projectManifest.photos || []);
  renderProjectInfoCard(projectManifest);
  renderPrintRecipe(projectManifest.print_recipe || null);
  renderControls(projectManifest.schema || []);
  renderMetrics(currentMetrics);
  renderExportButtons(currentParts);
  updateCliPreview();
}

// ====================================================================
// SETTINGS MODAL (BED SIZE + FILAMENT ESTIMATE)
// ====================================================================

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

function syncSettingsModalFields(bed, printSettings = loadPrintSettings()) {
  const select = document.getElementById("bed-preset-select");
  const xInput = document.getElementById("bed-x-input");
  const yInput = document.getElementById("bed-y-input");
  const summary = document.getElementById("bed-size-summary");
  const matSelect = document.getElementById("material-preset-select");
  const priceInput = document.getElementById("spool-price-input");
  if (!select || !xInput || !yInput || !summary) return;

  xInput.value = String(bed.x);
  yInput.value = String(bed.y);
  const match = findMatchingBedPreset(bed);
  select.value = match ? match.id : "custom";
  summary.textContent = match
    ? `${match.label}: ${bed.x} × ${bed.y} mm bed outline shown in 3D view.`
    : `Custom: ${bed.x} × ${bed.y} mm bed outline shown in 3D view.`;

  if (matSelect) matSelect.value = printSettings.material;
  if (priceInput) priceInput.value = String(printSettings.spoolPriceEur);
}

function openSettingsModal() {
  const modal = document.getElementById("settings-modal");
  if (!modal) return;
  syncSettingsModalFields(loadBedSettings(), loadPrintSettings());
  modal.classList.remove("hidden");
}

function refreshEstimatesAfterSettingsChange() {
  if (projectManifest && currentMetrics) {
    renderMetrics(currentMetrics);
  }
  if (galleryLoaded) {
    renderGalleryCards();
  }
}

function wireSettingsOnce() {
  if (settingsWired) return;
  settingsWired = true;

  const modal = document.getElementById("settings-modal");
  const select = document.getElementById("bed-preset-select");
  const xInput = document.getElementById("bed-x-input");
  const yInput = document.getElementById("bed-y-input");
  const matSelect = document.getElementById("material-preset-select");
  const priceInput = document.getElementById("spool-price-input");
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

  if (matSelect) {
    for (const mat of MATERIAL_PRESETS) {
      const opt = document.createElement("option");
      opt.value = mat.id;
      opt.textContent = `${mat.label} (${mat.density} g/cm³)`;
      matSelect.appendChild(opt);
    }
  }

  const closeModal = () => {
    modal.classList.add("hidden");
  };

  document.querySelectorAll(".open-settings-btn").forEach((btn) => {
    btn.addEventListener("click", openSettingsModal);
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

  const onPrintSettingChange = () => {
    savePrintSettings(matSelect?.value || DEFAULT_PRINT_SETTINGS.material, priceInput?.value ?? DEFAULT_PRINT_SETTINGS.spoolPriceEur);
    refreshEstimatesAfterSettingsChange();
  };
  matSelect?.addEventListener("change", onPrintSettingChange);
  priceInput?.addEventListener("change", onPrintSettingChange);

  resetBtn?.addEventListener("click", () => {
    const bed = saveBedSettings(DEFAULT_BED_SIZE.x, DEFAULT_BED_SIZE.y);
    const ps = savePrintSettings(DEFAULT_PRINT_SETTINGS.material, DEFAULT_PRINT_SETTINGS.spoolPriceEur);
    syncSettingsModalFields(bed, ps);
    refreshEstimatesAfterSettingsChange();
  });
}

window.addEventListener("popstate", () => {
  routeToCurrentLocation().catch(renderFatalError);
});

// Entrypoint
wireSettingsOnce();
routeToCurrentLocation().catch(renderFatalError);
