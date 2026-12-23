import { DEFAULT_PYODIDE_VERSION } from "./runtime-config.js";

let pyodide = null;
let initialized = false;
let currentProjectSlug = null;
let initPromise = null;
let taskQueue = Promise.resolve();
let currentPhase = "idle";
let kernelMeta = null;
let fatalErrorOccurred = false;
let stepAddonLoaded = false;

const WASM_CACHE_PREFIX = "agentic-cad-wasm-";
const WASM_CACHE_SCHEMA = "v6";

// Pinned defaults matching root requirements.txt (stamped automatically into
// _site/cad-worker.js by scripts/build_site.py).
const BUILD123D_SPEC = "build123d==0.15.0";
const NANOCCT_SPEC = "nanocct==8.0.2.2";
const NANOCCT_CORE_WHEEL_URL = "";
const NANOCCT_STEP_WHEEL_URL = "";
const PURE_PY_BUNDLE_URL = "";
const ANYTREE_SPEC = "anytree==2.13.0";
const TYPING_EXTENSIONS_SPEC = "typing_extensions==4.16.0";
const inMemoryWheels = new Map();
const BLOCKED_AUTO_INSTALL_PACKAGES = new Set([
  "OCP",
  "cadquery_ocp",
  "cadquery_ocp_novtk",
  "vtk",
  "vtkmodules",
]);

const TRUSTED_WHEEL_HOSTS = new Set([
  "cdn.jsdelivr.net",
  "files.pythonhosted.org",
  "yeicor.github.io",
  "github.com",
  "objects.githubusercontent.com",
  "release-assets.githubusercontent.com",
]);

const INDEX_CACHE_PREFIXES = [
  "https://pypi.org/pypi/",
  "https://pypi.org/simple/",
  "https://yeicor.github.io/OCP.wasm/",
];

let activeCacheName = `${WASM_CACHE_PREFIX}default-${WASM_CACHE_SCHEMA}`;
let wasmCachePromise = null;
let lastEvictedFor = null;
const cacheStats = {
  available: typeof self.caches !== "undefined",
  hits: 0,
  misses: 0,
  cachedBytes: 0,
  netBytes: 0,
};

function workerLog(level, phase, message, data = null) {
  const prefix = `[CAD Worker][${phase}]`;
  const consoleFn =
    level === "error"
      ? console.error
      : level === "warn"
        ? console.warn
        : console.info;
  if (data !== null && data !== undefined) {
    consoleFn(prefix, message, data);
  } else {
    consoleFn(prefix, message);
  }
  try {
    self.postMessage({
      type: "log",
      level,
      phase,
      message,
      data,
      ts: Date.now(),
    });
  } catch (_) {
    // Ignore structured-clone failures on non-serializable log metadata
    self.postMessage({
      type: "log",
      level,
      phase,
      message,
      data: data ? String(data) : null,
      ts: Date.now(),
    });
  }
}

function setPhase(phase) {
  currentPhase = phase;
}

function resetCacheStats() {
  cacheStats.hits = 0;
  cacheStats.misses = 0;
  cacheStats.cachedBytes = 0;
  cacheStats.netBytes = 0;
}

function setActiveCacheVersion(pyodideVersion) {
  const nextName = `${WASM_CACHE_PREFIX}${pyodideVersion}-${WASM_CACHE_SCHEMA}`;
  if (nextName !== activeCacheName) {
    activeCacheName = nextName;
    wasmCachePromise = null;
  }
}

async function evictStaleCacheBuckets(keepName, force = false) {
  if (typeof self.caches === "undefined" || (!force && lastEvictedFor === keepName)) return;
  lastEvictedFor = keepName;
  try {
    const names = await self.caches.keys();
    const stale = names.filter((name) => name.startsWith(WASM_CACHE_PREFIX) && name !== keepName);
    if (stale.length > 0) {
      workerLog("info", "cache", `Evicting ${stale.length} stale WASM cache bucket(s)`, stale);
    }
    await Promise.all(stale.map((name) => self.caches.delete(name)));
  } catch (err) {
    workerLog("warn", "cache", "Failed to enumerate CacheStorage buckets", String(err));
  }
}

function openWasmCache() {
  if (typeof self.caches === "undefined") return Promise.resolve(null);
  if (!wasmCachePromise) {
    wasmCachePromise = (async () => {
      try {
        const cache = await self.caches.open(activeCacheName);
        await evictStaleCacheBuckets(activeCacheName);
        return cache;
      } catch (err) {
        workerLog("warn", "cache", `CacheStorage unavailable (${activeCacheName})`, String(err));
        return null;
      }
    })();
  }
  return wasmCachePromise;
}

function resolveRequestUrl(resource) {
  if (typeof resource === "string") return resource;
  if (typeof URL !== "undefined" && resource instanceof URL) return resource.href;
  return resource?.url || resource?.href || "";
}

function isWheelPathname(pathname) {
  const lower = pathname.toLowerCase();
  return lower.endsWith(".whl") || lower.endsWith(".whl.xz") || lower.endsWith(".tar.xz");
}

function classifyCachePolicy(reqUrl) {
  let parsed;
  try {
    parsed = new URL(reqUrl);
  } catch (_) {
    return "bypass";
  }

  // Versioned Python wheels and Pyodide distribution assets are immutable:
  // always serve them cache-first (including self-hosted trimmed wheels in ./wheels/).
  if (
    reqUrl.startsWith("https://cdn.jsdelivr.net/pyodide/") ||
    reqUrl.startsWith("https://files.pythonhosted.org/") ||
    (parsed.origin === self.location.origin && isWheelPathname(parsed.pathname)) ||
    (TRUSTED_WHEEL_HOSTS.has(parsed.hostname) && isWheelPathname(parsed.pathname))
  ) {
    return "immutable";
  }

  if (INDEX_CACHE_PREFIXES.some((p) => reqUrl.startsWith(p))) {
    return "index";
  }

  return "bypass";
}

function wheelPackageStem(urlStr) {
  try {
    const pathname = new URL(urlStr).pathname;
    const fname = pathname.slice(pathname.lastIndexOf("/") + 1);
    const m = /^([A-Za-z0-9_.]+)-\d/.exec(fname);
    if (m) return `${m[1]}-`;
    if (fname.toLowerCase().endsWith(".tar.xz")) return fname;
    return null;
  } catch (_) {
    return null;
  }
}

async function pruneOlderWheelVersions(cache, currentWheelUrl) {
  const stem = wheelPackageStem(currentWheelUrl);
  if (!stem) return;
  try {
    const keys = await cache.keys();
    await Promise.all(
      keys
        .filter((req) => {
          if (req.url === currentWheelUrl) return false;
          try {
            const p = new URL(req.url).pathname;
            if (!isWheelPathname(p)) return false;
            const fname = p.slice(p.lastIndexOf("/") + 1);
            return fname === stem || fname.startsWith(stem);
          } catch (_) {
            return false;
          }
        })
        .map((req) => cache.delete(req))
    );
  } catch (_) {
    // Non-fatal
  }
}

async function evictCachedWheelsMatching(substring) {
  const cache = await openWasmCache();
  if (!cache) return 0;
  let removed = 0;
  try {
    const keys = await cache.keys();
    for (const req of keys) {
      if (!substring || req.url.includes(substring)) {
        try {
          if (isWheelPathname(new URL(req.url).pathname)) {
            await cache.delete(req);
            removed++;
          }
        } catch (_) {
          // Ignore malformed URL
        }
      }
    }
  } catch (err) {
    workerLog("warn", "cache", "Failed while evicting cached wheels", String(err));
  }
  return removed;
}

async function putCacheWithQuotaRetry(cache, cacheUrl, response) {
  const isWheel = (() => {
    try {
      return isWheelPathname(new URL(cacheUrl).pathname);
    } catch (_) {
      return cacheUrl.endsWith(".whl");
    }
  })();

  try {
    await cache.put(cacheUrl, response.clone());
    if (isWheel) {
      await pruneOlderWheelVersions(cache, cacheUrl);
    }
    return true;
  } catch (err) {
    if (err?.name === "QuotaExceededError") {
      workerLog("warn", "cache", `CacheStorage quota exceeded storing ${cacheUrl}; pruning stale entries`);
      try {
        await evictStaleCacheBuckets(activeCacheName, true);
        await pruneOlderWheelVersions(cache, cacheUrl);
        if (!response.bodyUsed) {
          await cache.put(cacheUrl, response.clone());
          return true;
        }
      } catch (retryErr) {
        workerLog("warn", "cache", "CacheStorage still over quota after pruning", String(retryErr));
      }
    } else {
      workerLog("warn", "cache", `CacheStorage put failed for ${cacheUrl}`, String(err));
    }
    return false;
  }
}

function installGlobalFetchCache() {
  if (typeof self.fetch !== "function") return;
  const rawFetch = self.fetch.bind(self);

  self.fetch = async function cachedFetch(resource, init) {
    const reqUrl = resolveRequestUrl(resource);
    const method = (
      init?.method ||
      (typeof resource !== "string" && !(resource instanceof URL) && resource?.method) ||
      "GET"
    ).toUpperCase();
    const hasRange = Boolean(
      (init?.headers && new Headers(init.headers).has("Range")) ||
      (typeof resource !== "string" && !(resource instanceof URL) && resource?.headers?.has("Range"))
    );

    if (reqUrl && method === "GET" && !hasRange && inMemoryWheels.has(reqUrl)) {
      const bytes = inMemoryWheels.get(reqUrl);
      inMemoryWheels.delete(reqUrl);
      return new Response(bytes, {
        status: 200,
        headers: {
          "content-type": "application/octet-stream",
          "content-length": String(bytes.byteLength),
        },
      });
    }

    if (typeof self.caches === "undefined" || !reqUrl || method !== "GET" || hasRange) {
      return rawFetch(resource, init);
    }

    const policy = classifyCachePolicy(reqUrl);
    if (policy === "bypass") {
      return rawFetch(resource, init);
    }

    const cache = await openWasmCache();
    if (!cache) {
      return rawFetch(resource, init);
    }

    if (policy === "index") {
      // Network-first for package index metadata; fall back to CacheStorage if offline.
      try {
        const fresh = await rawFetch(resource, init);
        if (fresh.status === 200 && fresh.type !== "opaque") {
          await putCacheWithQuotaRetry(cache, reqUrl, fresh);
        }
        return fresh;
      } catch (err) {
        workerLog("warn", "fetch", `Network index fetch failed for ${reqUrl}; checking offline cache`, String(err));
        try {
          const fallback = await cache.match(reqUrl, { ignoreVary: true });
          if (fallback) return fallback;
        } catch (_) {
          // Ignore cache fallback read error
        }
        throw err;
      }
    }

    // policy === "immutable": Cache-first
    try {
      const cached = await cache.match(reqUrl, { ignoreVary: true });
      if (cached && cached.status === 200) {
        cacheStats.hits++;
        cacheStats.cachedBytes += Number(cached.headers.get("content-length") || 0);
        return cached;
      }
    } catch (err) {
      workerLog("warn", "cache", `CacheStorage read failed for ${reqUrl}`, String(err));
    }

    const response = await rawFetch(resource, init);
    if (!response.ok) {
      workerLog("warn", "fetch", `HTTP ${response.status} fetching ${reqUrl}`);
    }
    cacheStats.misses++;
    cacheStats.netBytes += Number(response.headers.get("content-length") || 0);
    if (response.status === 200 && response.type !== "opaque") {
      await putCacheWithQuotaRetry(cache, reqUrl, response);
    }
    return response;
  };
}

installGlobalFetchCache();

async function hasCachedKernelWheel() {
  const cache = await openWasmCache();
  if (!cache) return false;
  try {
    const keys = await cache.keys();
    return keys.some((req) => {
      try {
        const p = new URL(req.url).pathname;
        return req.url.includes("nanocct") && isWheelPathname(p);
      } catch (_) {
        return req.url.includes("nanocct") && (req.url.endsWith(".whl") || req.url.endsWith(".whl.xz"));
      }
    });
  } catch (_) {
    return false;
  }
}

function formatCacheReadyDetail() {
  if (!cacheStats.available) {
    return "Live CAD Kernel Ready (Cache API disabled on insecure URL)";
  }
  const cachedMb = (cacheStats.cachedBytes / (1024 * 1024)).toFixed(1);
  const netMb = (cacheStats.netBytes / (1024 * 1024)).toFixed(1);
  if (cacheStats.hits > 0 && cacheStats.misses === 0) {
    return `Live CAD Kernel Ready (from Cache · ${cachedMb} MB)`;
  }
  if (cacheStats.hits > 0) {
    return `Live CAD Kernel Ready (${cacheStats.hits} cached · ${netMb} MB net)`;
  }
  return `Live CAD Kernel Ready (cached ${netMb} MB for reloads)`;
}

function emitStatus(stage, detail) {
  self.postMessage({ type: "status", stage, detail });
}

const BOOTSTRAP_PYTHON = `
import array
import copy
import importlib
import importlib.abc
import importlib.metadata
import importlib.util
import json
import sys
import tempfile
import time
import types
from dataclasses import fields, is_dataclass
from pathlib import Path

_LAST_PARTS = []
_LAST_CFG = None

DEFAULT_STUB_ROOTS = {
    "scipy", "sklearn", "IPython", "lib3mf", "PIL", "requests",
    "bd_materials", "threejs_materials", "ezdxf", "fontTools",
    "svgpathtools", "ocpsvg", "ocp_gordon", "trianglesolver",
    "webcolors", "sympy",
}

class _StubType(type):
    def __getattr__(cls, k):
        return _StubType(f"{cls.__name__}.{k}", (), {})
    def __call__(cls, *a, **kw):
        return _StubObj(cls.__name__)
    def __or__(cls, other):
        return cls
    def __ror__(cls, other):
        return cls

class _StubObj:
    def __init__(self, name=""):
        self._name = name
    def __getattr__(self, k):
        return _StubObj(f"{self._name}.{k}")
    def __call__(self, *a, **kw):
        return _StubObj(self._name)
    def __iter__(self):
        return iter(())
    def __bool__(self):
        return False
    def __or__(self, other):
        return self
    def __ror__(self, other):
        return self

class _StubModule(types.ModuleType):
    __path__ = []
    def __getattr__(self, k):
        if k in ("__spec__", "__loader__", "__file__", "__all__"):
            raise AttributeError(k)
        return _StubType(f"{self.__name__}.{k}", (), {"__getattr__": lambda s, x: _StubObj(x)})

class _StubFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def __init__(self, roots):
        self.roots = set(roots)
    def find_spec(self, fullname, path, target=None):
        if fullname.split(".")[0] in self.roots:
            return importlib.util.spec_from_loader(fullname, self, is_package=True)
        return None
    def create_module(self, spec):
        m = _StubModule(spec.name)
        m.__path__ = []
        return m
    def exec_module(self, module):
        pass

class _NanocctMissingFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Fallback stub finder placed AFTER PathFinder for stripped nanocct subpackages.

    Leaves nanocct._TK* unstubbed so NCollection's try/except ImportError skips
    missing toolkits cleanly, while stubbing stripped OCCT package shims (e.g.
    IGES, V3d, STEP before lazy load) so build123d imports cleanly.
    """
    def find_spec(self, fullname, path, target=None):
        parts = fullname.split(".")
        if len(parts) >= 2 and parts[0] == "nanocct":
            sub = parts[1]
            if not sub.startswith("_TK") and sub != "NCollection":
                return importlib.util.spec_from_loader(fullname, self, is_package=True)
        return None
    def create_module(self, spec):
        m = _StubModule(spec.name)
        m.__path__ = []
        return m
    def exec_module(self, module):
        pass

def _js_buf_to_bytes(buf):
    if isinstance(buf, (bytes, bytearray, memoryview)):
        return bytes(buf)
    if hasattr(buf, "to_bytes"):
        return buf.to_bytes()
    if hasattr(buf, "to_py"):
        return bytes(buf.to_py())
    return bytes(buf)

def decompress_xz_bytes(xz_buf):
    import lzma
    return lzma.decompress(_js_buf_to_bytes(xz_buf))

def install_pure_py_tar_xz(tar_xz_buf, target_dir=None):
    import io
    import lzma
    import sysconfig
    import tarfile

    raw = lzma.decompress(_js_buf_to_bytes(tar_xz_buf))
    dest = Path(target_dir) if target_dir else Path(sysconfig.get_path("purelib"))
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as tf:
        try:
            tf.extractall(path=dest, filter="data")
        except TypeError:
            tf.extractall(path=dest)
    if target_dir is None:
        sys.modules.pop("typing_extensions", None)
        importlib.invalidate_caches()

def install_stubs(extra_deps):
    roots = DEFAULT_STUB_ROOTS - set(extra_deps or [])
    sys.meta_path[:] = [
        f for f in sys.meta_path if not isinstance(f, (_StubFinder, _NanocctMissingFinder))
    ]
    sys.meta_path.insert(0, _StubFinder(roots))
    sys.meta_path.append(_NanocctMissingFinder())

def prepare_after_step_addon():
    """Clear stubbed nanocct/exporters3d modules after lazy-loading the STEP addon wheel."""
    for mod_name in list(sys.modules):
        mod = sys.modules.get(mod_name)
        if mod_name.startswith("nanocct.") and isinstance(mod, _StubModule):
            del sys.modules[mod_name]
    importlib.invalidate_caches()
    if "nanocct.NCollection" in sys.modules:
        importlib.reload(sys.modules["nanocct.NCollection"])
    if "build123d.exporters3d" in sys.modules:
        del sys.modules["build123d.exporters3d"]
    import build123d
    import build123d.exporters3d as _exp3d
    build123d.export_step = _exp3d.export_step

def install_wasm_geometry_guards():
    import build123d
    orig_intersect_axis = getattr(build123d.Plane, "_intersect_axis", None)
    if callable(orig_intersect_axis) and not getattr(build123d.Plane, "_wasm_guarded", False):
        def _safe_intersect_axis(self, axis):
            res = orig_intersect_axis(self, axis)
            if isinstance(res, (build123d.Vector, build123d.Axis)):
                return res
            if self.contains(axis):
                return axis
            denom = self.z_dir.dot(axis.direction)
            if abs(denom) <= 1e-12:
                return None
            t = (self.origin - axis.position).dot(self.z_dir) / denom
            return axis.position + axis.direction * t

        build123d.Plane._intersect_axis = _safe_intersect_axis
        build123d.Plane._wasm_guarded = True

    # Self-test 2D rounded sketch + B-Rep extrusion before declaring kernel ready
    with build123d.BuildPart() as _smoke_bp:
        with build123d.BuildSketch():
            build123d.RectangleRounded(20.0, 10.0, 2.0)
        build123d.extrude(amount=2.0)
    if _smoke_bp.part is None or _smoke_bp.part.volume <= 0:
        raise RuntimeError("build123d WASM self-test failed: extruded volume <= 0")

def collect_runtime_versions():
    versions = {"python": sys.version.split()[0]}
    for dist_name in (
        "build123d",
        "nanocct",
        "numpy",
        "anytree",
        "typing_extensions",
    ):
        try:
            versions[dist_name] = importlib.metadata.version(dist_name)
        except Exception:
            pass
    return json.dumps(versions)

def load_project_source(source_text):
    proj_dir = Path(tempfile.gettempdir()) / "cad_project"
    proj_dir.mkdir(parents=True, exist_ok=True)
    (proj_dir / "model.py").write_text(source_text, encoding="utf-8")
    if str(proj_dir) not in sys.path:
        sys.path.insert(0, str(proj_dir))
    if "model" in sys.modules:
        del sys.modules["model"]
    import model

def _coerce_cfg(cfg_cls, params):
    if not is_dataclass(cfg_cls):
        return cfg_cls()
    kwargs = {}
    for f in fields(cfg_cls):
        if f.name not in params:
            continue
        val = params[f.name]
        if isinstance(f.default, bool):
            kwargs[f.name] = bool(val)
        elif isinstance(f.default, int):
            kwargs[f.name] = int(round(float(val)))
        elif isinstance(f.default, float):
            kwargs[f.name] = float(val)
        else:
            kwargs[f.name] = val
    return cfg_cls(**kwargs)

def _fast_tessellate(shape, tolerance=0.2, angular_tolerance=0.3):
    """Mesh and pack a build123d Shape directly into float32/uint32 arrays.

    Uses nanocct's zero-copy NumPy buffer views on Poly_Triangulation to avoid
    per-vertex and per-triangle Python loops across the Pyodide/WASM boundary.
    Returns (pos_bytes, idx_bytes, vert_count, tri_count, mesh_ms, pack_ms).
    """
    import numpy as np
    from nanocct.BRep import BRep_Tool
    from nanocct.BRepMesh import BRepMesh_IncrementalMesh
    from nanocct.BRepTools import BRepTools
    from nanocct.TopAbs import TopAbs_REVERSED
    from nanocct.TopLoc import TopLoc_Location

    tol = float(tolerance)
    ang_tol = float(angular_tolerance)
    wrapped = shape.wrapped

    t_mesh0 = time.perf_counter()
    if not BRepTools.Triangulation_s(wrapped, tol):
        BRepMesh_IncrementalMesh(wrapped, tol, True, ang_tol, False)
    mesh_ms = (time.perf_counter() - t_mesh0) * 1000.0

    t_pack0 = time.perf_counter()
    pos_chunks = []
    idx_chunks = []
    offset = 0
    loc = TopLoc_Location()

    for face in shape.faces():
        fw = face.wrapped
        if fw is None:
            continue
        poly = BRep_Tool.Triangulation_s(fw, loc)
        if poly is None:
            continue
        nb_nodes = poly.NbNodes()
        nb_tris = poly.NbTriangles()
        if nb_nodes <= 0 or nb_tris <= 0:
            continue

        nodes = np.asarray(poly.InternalNodes(), dtype=np.float64)
        if not loc.IsIdentity():
            trsf = loc.Transformation()
            mat = np.array([
                [trsf.Value(1, 1), trsf.Value(1, 2), trsf.Value(1, 3)],
                [trsf.Value(2, 1), trsf.Value(2, 2), trsf.Value(2, 3)],
                [trsf.Value(3, 1), trsf.Value(3, 2), trsf.Value(3, 3)],
            ], dtype=np.float64)
            tvec = np.array([trsf.Value(1, 4), trsf.Value(2, 4), trsf.Value(3, 4)], dtype=np.float64)
            nodes = nodes @ mat.T + tvec
        pos_chunks.append(np.ascontiguousarray(nodes, dtype=np.float32))

        tris = np.asarray(poly.InternalTriangles(), dtype=np.int64)
        if fw.Orientation() == TopAbs_REVERSED:
            tris = tris[:, (0, 2, 1)]
        idx_chunks.append(np.ascontiguousarray(tris + (offset - 1), dtype=np.uint32))
        offset += nb_nodes

    if not pos_chunks:
        pack_ms = (time.perf_counter() - t_pack0) * 1000.0
        return b"", b"", 0, 0, mesh_ms, pack_ms

    pos_arr = pos_chunks[0] if len(pos_chunks) == 1 else np.concatenate(pos_chunks, axis=0)
    idx_arr = idx_chunks[0] if len(idx_chunks) == 1 else np.concatenate(idx_chunks, axis=0)
    pos_bytes = pos_arr.tobytes()
    idx_bytes = idx_arr.tobytes()
    pack_ms = (time.perf_counter() - t_pack0) * 1000.0
    return pos_bytes, idx_bytes, offset, int(idx_arr.shape[0]), mesh_ms, pack_ms

def build_model_payload(params_json, tolerance=0.2, angular_tolerance=0.3):
    global _LAST_PARTS, _LAST_CFG
    import model
    t_total0 = time.perf_counter()
    params = json.loads(params_json)
    cfg = _coerce_cfg(model.Config, params)
    _LAST_CFG = cfg

    t_build0 = time.perf_counter()
    if hasattr(model, "build_web_parts"):
        parts = model.build_web_parts(cfg)
    else:
        parts = []
        for attr in dir(model):
            if attr.startswith("create_") and callable(getattr(model, attr)):
                try:
                    shape = getattr(model, attr)(cfg)
                except TypeError:
                    continue
                if hasattr(shape, "tessellate"):
                    parts.append({
                        "name": attr.removeprefix("create_"),
                        "shape": shape,
                        "color": (0.25, 0.45, 0.75),
                        "opacity": 1.0,
                        "printable": True,
                        "assembly_offset": (0.0, 0.0, 0.0),
                        "exploded_offset": (0.0, 0.0, 0.0),
                    })
    build_ms = (time.perf_counter() - t_build0) * 1000.0

    _LAST_PARTS = parts
    part_outputs = []
    metrics = []
    part_timings = []
    tessellate_total_ms = 0.0
    pack_total_ms = 0.0
    metrics_total_ms = 0.0

    for item in parts:
        shape = item["shape"]
        preview_shape = item.get("assembly_shape", shape)

        try:
            pos_bytes, idx_bytes, n_verts, n_tris, tess_ms, pack_ms = _fast_tessellate(
                preview_shape, float(tolerance), float(angular_tolerance)
            )
        except Exception:
            t_tess0 = time.perf_counter()
            verts, tris = preview_shape.tessellate(float(tolerance), float(angular_tolerance))
            tess_ms = (time.perf_counter() - t_tess0) * 1000.0
            t_pack0 = time.perf_counter()
            pos_arr = array.array("f", [c for v in verts for c in (float(v.X), float(v.Y), float(v.Z))])
            idx_arr = array.array("I", [i for t in tris for i in (int(t[0]), int(t[1]), int(t[2]))])
            pos_bytes = bytes(memoryview(pos_arr).cast("B"))
            idx_bytes = bytes(memoryview(idx_arr).cast("B"))
            n_verts = len(verts)
            n_tris = len(tris)
            pack_ms = (time.perf_counter() - t_pack0) * 1000.0

        tessellate_total_ms += tess_ms
        pack_total_ms += pack_ms

        part_outputs.append({
            "name": item["name"],
            "color": [float(c) for c in item.get("color", (0.25, 0.45, 0.75))],
            "opacity": float(item.get("opacity", 1.0)),
            "printable": bool(item.get("printable", True)),
            "assembly_offset": [float(x) for x in item.get("assembly_offset", (0.0, 0.0, 0.0))],
            "exploded_offset": [float(x) for x in item.get("exploded_offset", item.get("assembly_offset", (0.0, 0.0, 0.0)))],
            "pos_bytes": pos_bytes,
            "idx_bytes": idx_bytes,
        })

        p_metrics_ms = 0.0
        if item.get("printable", True) and hasattr(model, "analyze_part_geometry"):
            t_met0 = time.perf_counter()
            m = model.analyze_part_geometry(item["name"], shape)
            m.setdefault("area_mm2", round(float(shape.area), 1))
            metrics.append(m)
            p_metrics_ms = (time.perf_counter() - t_met0) * 1000.0
            metrics_total_ms += p_metrics_ms

        part_timings.append({
            "name": item["name"],
            "verts": n_verts,
            "tris": n_tris,
            "tessellate_ms": round(tess_ms, 1),
            "pack_ms": round(pack_ms, 1),
            "metrics_ms": round(p_metrics_ms, 1),
        })

    total_py_ms = (time.perf_counter() - t_total0) * 1000.0
    timings = {
        "build_ms": round(build_ms, 1),
        "tessellate_ms": round(tessellate_total_ms, 1),
        "pack_ms": round(pack_total_ms, 1),
        "metrics_ms": round(metrics_total_ms, 1),
        "total_py_ms": round(total_py_ms, 1),
        "parts": part_timings,
    }

    dimensions = {}
    if hasattr(model, "build_web_dimensions"):
        try:
            dimensions = model.build_web_dimensions(cfg) or {}
        except Exception:
            dimensions = {}

    return {
        "parts": part_outputs,
        "metrics_json": json.dumps(metrics),
        "dimensions_json": json.dumps(dimensions),
        "timings_json": json.dumps(timings),
    }

def _shape_to_binary_stl(shape, tolerance=0.05, angular_tolerance=0.1):
    """Encode a build123d Shape as a standard binary STL using NumPy (no _TKDESTL needed)."""
    import struct
    import numpy as np

    pos_bytes, idx_bytes, n_verts, n_tris, _, _ = _fast_tessellate(
        shape, float(tolerance), float(angular_tolerance)
    )
    header = b"Binary STL exported by build123d web customizer".ljust(80, bytes(1))
    if n_tris <= 0:
        return header + struct.pack("<I", 0)

    verts = np.frombuffer(pos_bytes, dtype="<f4").reshape(-1, 3)
    tris = np.frombuffer(idx_bytes, dtype="<u4").reshape(-1, 3)
    v0 = verts[tris[:, 0]]
    v1 = verts[tris[:, 1]]
    v2 = verts[tris[:, 2]]
    normals = np.cross(v1 - v0, v2 - v0)
    lengths = np.linalg.norm(normals, axis=1, keepdims=True)
    normals = np.divide(normals, lengths, out=np.zeros_like(normals), where=lengths > 1e-12)

    stl_dtype = np.dtype([
        ("normal", "<f4", (3,)),
        ("v0", "<f4", (3,)),
        ("v1", "<f4", (3,)),
        ("v2", "<f4", (3,)),
        ("attr", "<u2"),
    ])
    records = np.empty(n_tris, dtype=stl_dtype)
    records["normal"] = normals
    records["v0"] = v0
    records["v1"] = v1
    records["v2"] = v2
    records["attr"] = 0
    return header + struct.pack("<I", n_tris) + records.tobytes()

def export_part_stl_bytes(part_name):
    target = next((p for p in _LAST_PARTS if p["name"] == part_name), None)
    if target is None:
        raise KeyError(f"Part not found: {part_name}")
    return _shape_to_binary_stl(target["shape"], tolerance=0.05, angular_tolerance=0.1)

def export_part_step_bytes(part_name):
    import build123d
    target = next((p for p in _LAST_PARTS if p["name"] == part_name), None)
    if target is None:
        raise KeyError(f"Part not found: {part_name}")
    s = copy.copy(target["shape"])
    s.label = target["name"]
    with tempfile.NamedTemporaryFile(suffix=".step") as f:
        build123d.export_step(s, f.name)
        return Path(f.name).read_bytes()

def export_assembly_step_bytes():
    import build123d
    solids = []
    for p in _LAST_PARTS:
        off = p.get("assembly_offset", (0.0, 0.0, 0.0))
        s = copy.copy(p.get("assembly_shape", p["shape"]))
        if any(abs(v) > 1e-6 for v in off):
            s = s.move(build123d.Location(tuple(off)))
        s.label = p["name"]
        solids.append(s)
    compound = solids[0] if len(solids) == 1 else build123d.Compound(solids, label="WebAssembly")
    with tempfile.NamedTemporaryFile(suffix=".step") as f:
        build123d.export_step(compound, f.name)
        return Path(f.name).read_bytes()
`;

function resetKernelState() {
  pyodide = null;
  initialized = false;
  currentProjectSlug = null;
  initPromise = null;
  kernelMeta = null;
  fatalErrorOccurred = false;
  stepAddonLoaded = false;
}

function isFatalPyodideError(err) {
  // Any failure while the kernel is not yet initialized leaves a partially-loaded
  // Pyodide/Emscripten WASM instance in this worker; always mark fatal so the main
  // thread terminates the dirty worker instead of leaking WASM heaps on retry.
  if (!initialized || fatalErrorOccurred) return true;
  if (typeof WebAssembly !== "undefined" && err instanceof WebAssembly.RuntimeError) return true;
  if (err?.name === "ExitStatus") return true;
  const text = err?.message || String(err || "");
  return /fatally failed|already fatally failed|Aborted\(|memory access out of bounds|out of memory|unreachable/i.test(text);
}

function isCorruptArchiveError(err) {
  const text = `${err?.message || ""}\n${err?.stack || ""}`;
  return /BadZipFile|not a zip file|EOFError|truncated|zlib\.error|LZMAError|ReadError|TarError|corrupt/i.test(text);
}

function prefetchArchiveBytes(href) {
  if (!href) return null;
  return fetch(href)
    .then(async (resp) => {
      if (!resp.ok) {
        throw new Error(`Failed to fetch ${href} (${resp.status})`);
      }
      return new Uint8Array(await resp.arrayBuffer());
    })
    .catch((err) => ({ __prefetchErr: err }));
}

async function unwrapPrefetchedBytes(href, prefetchedPromise = null) {
  if (prefetchedPromise) {
    const res = await prefetchedPromise;
    if (res && res.__prefetchErr) throw res.__prefetchErr;
    return res;
  }
  const resp = await fetch(href);
  if (!resp.ok) {
    throw new Error(`Failed to fetch ${href} (${resp.status})`);
  }
  return new Uint8Array(await resp.arrayBuffer());
}

async function ensureLzmaLoaded() {
  const hasLzma = pyodide.runPython(`
try:
    import lzma as _lzma_probe
    _lzma_ok = True
except ImportError:
    _lzma_ok = False
_lzma_ok
`);
  if (!hasLzma) {
    await pyodide.loadPackage("lzma");
  }
}

async function installWheelArchive(archiveHref, prefetchedPromise = null) {
  let rawBytes = await unwrapPrefetchedBytes(archiveHref, prefetchedPromise);
  const parsed = new URL(archiveHref, self.location.href);
  let whlBytes;
  let virtualWhlHref;

  if (parsed.pathname.toLowerCase().endsWith(".whl.xz")) {
    await ensureLzmaLoaded();
    const decompFn = pyodide.globals.get("decompress_xz_bytes");
    try {
      whlBytes = takeAlignedBytes(decompFn(rawBytes));
    } finally {
      decompFn.destroy();
    }
    rawBytes = null;
    virtualWhlHref = `${parsed.origin}${parsed.pathname.slice(0, -3)}`;
  } else {
    whlBytes = rawBytes;
    rawBytes = null;
    virtualWhlHref = `${parsed.origin}${parsed.pathname}`;
  }

  inMemoryWheels.set(virtualWhlHref, whlBytes);
  try {
    await pyodide.loadPackage(virtualWhlHref);
    return `local:${archiveHref}`;
  } catch (loadErr) {
    inMemoryWheels.delete(virtualWhlHref);
    workerLog(
      "warn",
      currentPhase,
      `pyodide.loadPackage rejected ${virtualWhlHref} (${loadErr?.message || loadErr}); retrying via micropip`
    );
    await pyodide.loadPackage("micropip");
    inMemoryWheels.set(virtualWhlHref, whlBytes);
    await pyodide.runPythonAsync(`
import micropip
await micropip.install(${JSON.stringify(virtualWhlHref)}, deps=False)
`);
    return `local-micropip:${archiveHref}`;
  } finally {
    inMemoryWheels.delete(virtualWhlHref);
  }
}

async function ensureKernel(pyodideVersion = DEFAULT_PYODIDE_VERSION, extraDeps = []) {
  // Note: Pyodide's `_api.fatal_error` is a handler function (always truthy on
  // healthy runtimes), not a boolean flag — never test it for truthiness.
  if (initialized && pyodide && !fatalErrorOccurred) return;
  if (fatalErrorOccurred) {
    resetKernelState();
  }
  if (initPromise) return initPromise;

  initPromise = (async () => {
    const tStart = performance.now();
    try {
      setPhase("init:cache");
      setActiveCacheVersion(pyodideVersion);
      resetCacheStats();
      await openWasmCache();

      const coreWheelHref = NANOCCT_CORE_WHEEL_URL
        ? new URL(NANOCCT_CORE_WHEEL_URL, self.location.href).href
        : "";
      const purePyHref = PURE_PY_BUNDLE_URL
        ? new URL(PURE_PY_BUNDLE_URL, self.location.href).href
        : "";
      const corePrefetch = prefetchArchiveBytes(coreWheelHref);
      const purePrefetch = prefetchArchiveBytes(purePyHref);

      const cachedKernel = await hasCachedKernelWheel();
      const baseUrl = `https://cdn.jsdelivr.net/pyodide/${pyodideVersion}/full/`;
      workerLog("info", "init:pyodide", `Starting Pyodide ${pyodideVersion} (cachedKernel=${cachedKernel})`, {
        baseUrl,
        cacheBucket: activeCacheName,
        cacheAvailable: cacheStats.available,
      });

      setPhase("init:pyodide");
      emitStatus(
        "busy",
        cachedKernel
          ? `Loading cached Pyodide (${pyodideVersion})…`
          : `Loading Pyodide (${pyodideVersion})…`
      );

      const tPy0 = performance.now();
      const mod = await import(`${baseUrl}pyodide.mjs`);
      pyodide = await mod.loadPyodide({ indexURL: baseUrl });
      workerLog("info", "init:pyodide", `Pyodide runtime loaded in ${Math.round(performance.now() - tPy0)} ms`);

      setPhase("init:core-pkgs");
      const lockPkgs = pyodide.lockfile?.packages || pyodide._api?.lockfile_packages || null;
      const corePkgs = ["numpy"];
      if (lockPkgs && lockPkgs.lzma) {
        corePkgs.push("lzma");
      }
      if (!coreWheelHref || !purePyHref || extraDeps.length > 0) {
        corePkgs.push("micropip");
      }
      emitStatus("busy", `Loading ${corePkgs.join(", ")}…`);
      const tPkg0 = performance.now();
      await pyodide.loadPackage(corePkgs);
      workerLog("info", "init:core-pkgs", `Loaded ${corePkgs.join(", ")} in ${Math.round(performance.now() - tPkg0)} ms`);

      setPhase("init:bootstrap");
      pyodide.runPython(BOOTSTRAP_PYTHON);
      const installStubsFn = pyodide.globals.get("install_stubs");
      installStubsFn(extraDeps);
      installStubsFn.destroy();

      setPhase("init:nanocct-build123d");
      emitStatus(
        "busy",
        cachedKernel
          ? "Loading cached nanocct & build123d…"
          : coreWheelHref
            ? "Downloading trimmed nanocct & build123d (~9 MB, cached once)…"
            : "Downloading nanocct & build123d (~29 MB, cached once)…"
      );

      const blockedList = Array.from(BLOCKED_AUTO_INSTALL_PACKAGES);
      const tKernel0 = performance.now();
      let kernelSource = "";
      const attempts = [];

      if (coreWheelHref) {
        try {
          kernelSource = await installWheelArchive(coreWheelHref, corePrefetch);
        } catch (err) {
          attempts.push(`local ${coreWheelHref}: ${err?.message || err}`);
          workerLog(
            "warn",
            "init:nanocct-build123d",
            `Local trimmed wheel failed (${err?.message || err}); falling back to PyPI ${NANOCCT_SPEC}`
          );
        }
      }

      if (!kernelSource) {
        await pyodide.loadPackage("micropip");
        try {
          await pyodide.runPythonAsync(`
import micropip
await micropip.install(${JSON.stringify(NANOCCT_SPEC)}, deps=False)
`);
          kernelSource = `pypi:${NANOCCT_SPEC}`;
        } catch (exc) {
          attempts.push(`pypi ${NANOCCT_SPEC}: ${exc?.message || exc}`);
          const tags = pyodide.runPython(`
try:
    from packaging.tags import sys_tags
    _tags = ", ".join(str(t) for t in list(sys_tags())[:6])
except Exception:
    _tags = "unknown"
_tags
`);
          throw new Error(
            "Unable to install a compatible WebAssembly nanocct wheel for this Pyodide runtime " +
              `[${tags}]. Attempts: ${attempts.join(" | ")}`
          );
        }
      }

      let remainingPurePkgs = [];
      if (purePyHref) {
        try {
          await ensureLzmaLoaded();
          const pureBytes = await unwrapPrefetchedBytes(purePyHref, purePrefetch);
          const installPureFn = pyodide.globals.get("install_pure_py_tar_xz");
          try {
            installPureFn(pureBytes);
          } finally {
            installPureFn.destroy();
          }
          remainingPurePkgs = [...extraDeps];
        } catch (err) {
          workerLog(
            "warn",
            "init:nanocct-build123d",
            `Local pure-Python bundle failed (${err?.message || err}); falling back to micropip`
          );
          remainingPurePkgs = [BUILD123D_SPEC, ANYTREE_SPEC, ...extraDeps];
        }
      } else {
        remainingPurePkgs = [BUILD123D_SPEC, ANYTREE_SPEC, ...extraDeps];
      }

      if (remainingPurePkgs.length > 0) {
        await pyodide.loadPackage("micropip");
        await pyodide.runPythonAsync(`
import micropip
await micropip.install(${JSON.stringify(remainingPurePkgs)}, deps=False)
`);
      }

      // Ensure typing_extensions matches the pinned requirement (Pyodide may pre-bundle an older copy)
      const needTe = pyodide.runPython(`
import importlib.metadata
_te_spec = ${JSON.stringify(TYPING_EXTENSIONS_SPEC)}
_need_te = False
try:
    import typing_extensions as _te
    _need_te = not hasattr(_te, "sentinel")
    if not _need_te and "==" in _te_spec:
        _want_te = _te_spec.split("==", 1)[1].strip()
        try:
            _need_te = importlib.metadata.version("typing_extensions") != _want_te
        except Exception:
            pass
except ImportError:
    _need_te = True
_need_te
`);
      if (needTe) {
        await pyodide.loadPackage("micropip");
        await pyodide.runPythonAsync(`
import importlib, sys, micropip
_te_spec = ${JSON.stringify(TYPING_EXTENSIONS_SPEC)}
try:
    await micropip.install(_te_spec, deps=False, reinstall=True)
except TypeError:
    await micropip.install(_te_spec, deps=False)
sys.modules.pop("typing_extensions", None)
importlib.invalidate_caches()
`);
      }

      pyodide.runPython(`
import importlib, typing_extensions as _te
importlib.invalidate_caches()
if not hasattr(_te, "sentinel"):
    raise RuntimeError(${JSON.stringify(TYPING_EXTENSIONS_SPEC)} + f" required (loaded from {getattr(_te, '__file__', '?')})")
`);

      // Verify import and auto-install only small pure-Python helper modules (never a second C++ kernel)
      for (let attempt = 0; attempt < 6; attempt++) {
        const missing = pyodide.runPython(`
_blocked = set(${JSON.stringify(blockedList)})
_missing = ""
try:
    import build123d
except ModuleNotFoundError as exc:
    _mod = (exc.name or "").split(".")[0]
    if not _mod or _mod in _blocked:
        raise RuntimeError(
            f"build123d failed to import required module '{_mod or exc.name}'. "
            "Kernel source was '" + ${JSON.stringify(kernelSource)} + "'. Refusing to load conflicting native package."
        ) from exc
    _missing = _mod
_missing
`);
        if (!missing) break;
        await pyodide.loadPackage("micropip");
        await pyodide.runPythonAsync(`
import importlib, micropip
await micropip.install(${JSON.stringify(missing)}, deps=False)
importlib.invalidate_caches()
`);
      }

      workerLog(
        "info",
        "init:nanocct-build123d",
        `Installed nanocct & build123d (${kernelSource}) in ${Math.round(performance.now() - tKernel0)} ms`,
        { ...cacheStats }
      );

      setPhase("init:selftest");
      const guardFn = pyodide.globals.get("install_wasm_geometry_guards");
      guardFn();
      guardFn.destroy();

      const verFn = pyodide.globals.get("collect_runtime_versions");
      const versionsJson = takeJsValue(verFn());
      verFn.destroy();
      kernelMeta = JSON.parse(versionsJson);

      initialized = true;
      setPhase("ready");
      workerLog(
        "info",
        "init:ready",
        `CAD kernel initialized in ${Math.round(performance.now() - tStart)} ms`,
        { versions: kernelMeta, cache: { ...cacheStats } }
      );
    } catch (err) {
      if (isCorruptArchiveError(err)) {
        const evicted = await evictCachedWheelsMatching("");
        workerLog(
          "warn",
          "cache",
          `Detected corrupt wheel archive during ${currentPhase}; evicted ${evicted} cached wheel(s) for clean retry`
        );
      }
      workerLog("error", currentPhase, `Kernel initialization failed: ${err?.message || err}`, {
        stack: err?.stack || null,
        cache: { ...cacheStats },
      });
      resetKernelState();
      throw err;
    } finally {
      initPromise = null;
    }
  })();

  return initPromise;
}

async function ensureStepAddon() {
  if (stepAddonLoaded || !NANOCCT_STEP_WHEEL_URL) return;
  const hasStepAlready = pyodide.runPython(`
try:
    import nanocct._TKDESTEP
    _has_step = True
except ImportError:
    _has_step = False
_has_step
`);
  if (hasStepAlready) {
    stepAddonLoaded = true;
    return;
  }

  const stepWheelHref = new URL(NANOCCT_STEP_WHEEL_URL, self.location.href).href;
  setPhase("init:nanocct-step");
  emitStatus("busy", "Loading STEP exporter (~5.4 MB, cached once)…");
  const t0 = performance.now();
  await installWheelArchive(stepWheelHref);
  pyodide.runPython("prepare_after_step_addon()");
  stepAddonLoaded = true;
  workerLog(
    "info",
    "init:nanocct-step",
    `Installed lazy STEP addon in ${Math.round(performance.now() - t0)} ms`,
    { url: stepWheelHref, ...cacheStats }
  );
}

async function loadProject(slug, modelUrl, pyodideVersion, extraDeps) {
  await ensureKernel(pyodideVersion, extraDeps);
  if (currentProjectSlug === slug) return;

  setPhase(`load-model:${slug}`);
  emitStatus("busy", `Loading ${slug}/model.py…`);
  workerLog("info", `load-model:${slug}`, `Fetching ${modelUrl}`);
  const resp = await fetch(modelUrl);
  if (!resp.ok) throw new Error(`Failed to fetch ${modelUrl} (${resp.status})`);
  const sourceText = await resp.text();
  const loadFn = pyodide.globals.get("load_project_source");
  try {
    loadFn(sourceText);
  } finally {
    loadFn.destroy();
  }
  currentProjectSlug = slug;
  workerLog("info", `load-model:${slug}`, `Loaded ${slug}/model.py (${sourceText.length} chars)`);
}

function takeJsValue(pyVal) {
  if (pyVal && typeof pyVal.toJs === "function") {
    const jsVal = pyVal.toJs({ create_pyproxies: false });
    pyVal.destroy();
    return jsVal;
  }
  return pyVal;
}

function takeAlignedBytes(pyVal) {
  const raw = takeJsValue(pyVal);
  // Always copy into a standalone Uint8Array so byteOffset is 0 (4-byte aligned),
  // Uint8ClampedArray becomes Uint8Array, and transferring its buffer never detaches WASM memory.
  return new Uint8Array(raw);
}

async function handleMessage(msg) {
  try {
    if (msg.type === "init") {
      await loadProject(msg.slug, msg.modelUrl, msg.pyodideVersion, msg.extraDeps || []);
      setPhase("ready");
      emitStatus("ready", formatCacheReadyDetail());
      self.postMessage({
        type: "inited",
        reqId: msg.reqId,
        slug: msg.slug,
        versions: kernelMeta,
        cacheStats: { ...cacheStats },
      });
      return;
    }

    if (msg.type === "build") {
      await loadProject(msg.slug, msg.modelUrl, msg.pyodideVersion, msg.extraDeps || []);
      setPhase(`build:${msg.slug}`);
      emitStatus("busy", "Rebuilding B-Rep geometry…");

      const t0 = performance.now();
      const buildFn = pyodide.globals.get("build_model_payload");
      let pyResult;
      try {
        pyResult = buildFn(JSON.stringify(msg.params), msg.tolerance ?? 0.2);
      } finally {
        buildFn.destroy();
      }

      const pyParts = pyResult.get("parts");
      const metricsJson = takeJsValue(pyResult.get("metrics_json"));
      const dimensionsJson = takeJsValue(pyResult.get("dimensions_json"));
      const timingsJson = takeJsValue(pyResult.get("timings_json"));
      const timings = timingsJson ? JSON.parse(timingsJson) : null;
      const dimensions = dimensionsJson ? JSON.parse(dimensionsJson) : null;

      const tMarshal0 = performance.now();
      const jsParts = [];
      const transferables = [];

      const count = pyParts.length;
      for (let i = 0; i < count; i++) {
        const item = pyParts.get(i);
        const posU8 = takeAlignedBytes(item.get("pos_bytes"));
        const idxU8 = takeAlignedBytes(item.get("idx_bytes"));

        const positions = new Float32Array(posU8.buffer, 0, posU8.byteLength / 4);
        const indices = new Uint32Array(idxU8.buffer, 0, idxU8.byteLength / 4);

        jsParts.push({
          name: takeJsValue(item.get("name")),
          color: takeJsValue(item.get("color")),
          opacity: takeJsValue(item.get("opacity")),
          printable: takeJsValue(item.get("printable")),
          assembly_offset: takeJsValue(item.get("assembly_offset")),
          exploded_offset: takeJsValue(item.get("exploded_offset")),
          positions,
          indices,
        });

        item.destroy();

        transferables.push(positions.buffer, indices.buffer);
      }

      pyParts.destroy();
      pyResult.destroy();

      const jsMarshalMs = Math.round((performance.now() - tMarshal0) * 10) / 10;
      if (timings) {
        timings.js_marshal_ms = jsMarshalMs;
      }

      const elapsedMs = Math.round(performance.now() - t0);
      setPhase("ready");
      emitStatus("ready", `Live CAD Ready (${elapsedMs} ms)`);
      const summary = timings
        ? `Rebuilt ${jsParts.length} part(s) in ${elapsedMs} ms (build=${timings.build_ms} ms, tess=${timings.tessellate_ms} ms, pack=${timings.pack_ms} ms, metrics=${timings.metrics_ms} ms, js=${jsMarshalMs} ms)`
        : `Rebuilt ${jsParts.length} part(s) in ${elapsedMs} ms`;
      workerLog("info", `build:${msg.slug}`, summary, timings);

      self.postMessage(
        {
          type: "built",
          reqId: msg.reqId,
          slug: msg.slug,
          parts: jsParts,
          metrics: JSON.parse(metricsJson),
          dimensions,
          timings,
          elapsedMs,
          versions: kernelMeta,
          cacheStats: { ...cacheStats },
        },
        transferables
      );
      return;
    }

    if (msg.type === "export_stl") {
      if (!initialized || !pyodide) {
        throw new Error("CAD kernel is not initialized");
      }
      setPhase(`export-stl:${msg.partName}`);
      emitStatus("busy", `Exporting ${msg.partName}.stl…`);
      const fn = pyodide.globals.get("export_part_stl_bytes");
      let u8;
      try {
        u8 = takeAlignedBytes(fn(msg.partName));
      } finally {
        fn.destroy();
      }
      setPhase("ready");
      emitStatus("ready", "Live CAD Ready");
      self.postMessage(
        { type: "exported", reqId: msg.reqId, filename: `${msg.partName}.stl`, bytes: u8, mime: "model/stl" },
        [u8.buffer]
      );
      return;
    }

    if (msg.type === "export_step") {
      await loadProject(msg.slug, msg.modelUrl, msg.pyodideVersion, msg.extraDeps || []);
      await ensureStepAddon();
      const targetPart = msg.partName || null;
      setPhase(targetPart ? `export-step:${msg.slug}:${targetPart}` : `export-step:${msg.slug}`);
      emitStatus("busy", targetPart ? `Exporting ${targetPart}.step…` : "Exporting exact B-Rep STEP…");
      const buildFn = pyodide.globals.get("build_model_payload");
      let pyRes;
      try {
        pyRes = buildFn(JSON.stringify(msg.params), 0.5);
      } finally {
        buildFn.destroy();
      }
      pyRes.destroy();

      const fn = pyodide.globals.get(targetPart ? "export_part_step_bytes" : "export_assembly_step_bytes");
      let u8;
      try {
        u8 = takeAlignedBytes(targetPart ? fn(targetPart) : fn());
      } finally {
        fn.destroy();
      }
      setPhase("ready");
      emitStatus("ready", "Live CAD Ready");
      const filename = targetPart ? `${targetPart}.step` : `${msg.slug}.step`;
      self.postMessage(
        { type: "exported", reqId: msg.reqId, filename, bytes: u8, mime: "application/step" },
        [u8.buffer]
      );
    }
  } catch (err) {
    const failedPhase = currentPhase;
    const fatal = isFatalPyodideError(err);
    const message = err?.message || String(err);
    const stack = err?.stack || null;

    workerLog("error", failedPhase, `Worker task '${msg?.type}' failed (fatal=${fatal}): ${message}`, {
      reqId: msg?.reqId,
      slug: msg?.slug || currentProjectSlug,
      fatal,
      versions: kernelMeta,
      stack,
    });

    if (fatal) {
      resetKernelState();
    }
    setPhase("error");
    emitStatus("err", "Kernel Error");
    self.postMessage({
      type: "error",
      reqId: msg.reqId,
      phase: failedPhase,
      message,
      stack,
      versions: kernelMeta,
      fatal,
    });
  }
}

self.onmessage = (event) => {
  const msg = event.data;
  taskQueue = taskQueue.then(() => handleMessage(msg), () => handleMessage(msg));
};
