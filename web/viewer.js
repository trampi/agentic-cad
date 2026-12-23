import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

function easeOutCubic(t) {
  return 1 - Math.pow(1 - t, 3);
}

function disposeGroupRecursive(group) {
  while (group.children.length > 0) {
    const child = group.children.pop();
    if (child.children && child.children.length > 0) {
      disposeGroupRecursive(child);
    }
    if (child.geometry) child.geometry.dispose();
    if (child.material) {
      if (Array.isArray(child.material)) {
        child.material.forEach((m) => {
          if (m.map) m.map.dispose();
          m.dispose();
        });
      } else {
        if (child.material.map) child.material.map.dispose();
        child.material.dispose();
      }
    }
  }
}

function toVec3(arr, fallback = [0, 0, 0]) {
  if (!Array.isArray(arr) || arr.length < 3) {
    return new THREE.Vector3(fallback[0], fallback[1], fallback[2]);
  }
  const x = Number(arr[0]);
  const y = Number(arr[1]);
  const z = Number(arr[2]);
  if (!Number.isFinite(x) || !Number.isFinite(y) || !Number.isFinite(z)) {
    return new THREE.Vector3(fallback[0], fallback[1], fallback[2]);
  }
  return new THREE.Vector3(x, y, z);
}

function orthoBasisFromNormal(normal) {
  const n = normal.clone();
  if (n.lengthSq() < 1e-9) n.set(0, 0, 1);
  n.normalize();
  const ref = Math.abs(n.z) < 0.9 ? new THREE.Vector3(0, 0, 1) : new THREE.Vector3(1, 0, 0);
  const u = new THREE.Vector3().crossVectors(ref, n).normalize();
  const v = new THREE.Vector3().crossVectors(n, u).normalize();
  return { n, u, v };
}

function createContactShadowTexture() {
  const size = 128;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  const grad = ctx.createRadialGradient(size / 2, size / 2, size * 0.06, size / 2, size / 2, size * 0.5);
  grad.addColorStop(0.0, "rgba(0, 0, 0, 0.38)");
  grad.addColorStop(0.55, "rgba(0, 0, 0, 0.16)");
  grad.addColorStop(1.0, "rgba(0, 0, 0, 0.0)");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, size, size);
  const tex = new THREE.CanvasTexture(canvas);
  tex.needsUpdate = true;
  return tex;
}

export class CadViewer {
  constructor(container, { bedSize = { x: 220, y: 220 }, studioTheme = "dark", labelLayer = null } = {}) {
    this.container = container;
    this.showEdges = true;
    this.xray = false;
    this.showGrid = true;
    this.showReference = true;
    this.showDimensions = false;
    this.exploded = false;
    this.studioTheme = studioTheme === "light" ? "light" : "dark";
    this.highlightedPart = null;
    this.bedSize = { x: bedSize.x, y: bedSize.y };
    this.partRecords = [];
    this.hasFramedOnce = false;
    this._disposed = false;
    this._rafId = 0;

    // Animations
    this._camAnim = null;
    this._explodeProgress = 0;
    this._explodeAnim = null;

    // Dimension overlays
    this._activeParamDim = null;
    this._activeParamDimAnchorKey = "";
    this._bboxDimLabels = [];
    this._hoverDimLabel = null;
    this._modelMaxDim = 60;
    this._lastBboxSig = "";

    this.scene = new THREE.Scene();

    const w = Math.max(1, container.clientWidth);
    const h = Math.max(1, container.clientHeight);
    this.camera = new THREE.PerspectiveCamera(42, w / h, 0.5, 5000);
    this.camera.up.set(0, 0, 1);
    this.camera.position.set(180, -200, 160);

    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.setSize(w, h);
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    container.appendChild(this.renderer.domElement);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.08;
    this.controls.addEventListener("start", () => {
      this._camAnim = null;
    });

    // HTML overlay layer for crisp projected dimension pills
    this.labelLayer = labelLayer || container.parentElement?.querySelector("#viewport-dim-labels") || null;
    if (!this.labelLayer) {
      this.labelLayer = document.createElement("div");
      this.labelLayer.className = "viewport-dim-labels";
      container.parentElement?.appendChild(this.labelLayer);
    }

    this._setupLights();
    this._setupGrid();
    this._setupContactShadow();

    this.modelGroup = new THREE.Group();
    this.scene.add(this.modelGroup);

    this.bboxDimGroup = new THREE.Group();
    this.bboxDimGroup.visible = false;
    this.scene.add(this.bboxDimGroup);

    this.hoverDimGroup = new THREE.Group();
    this.hoverDimGroup.visible = false;
    this.scene.add(this.hoverDimGroup);

    this._applyStudioLightsAndEdgeStyle();

    this._resizeObserver = new ResizeObserver(() => this._onResize());
    this._resizeObserver.observe(container);
    this._animate();
  }

  _setupLights() {
    this._hemiLight = new THREE.HemisphereLight(0xe2e8f0, 0x1e293b, 0.95);
    this.scene.add(this._hemiLight);

    const key = new THREE.DirectionalLight(0xffffff, 1.15);
    key.position.set(180, -220, 320);
    this.scene.add(key);

    const fill = new THREE.DirectionalLight(0x93c5fd, 0.45);
    fill.position.set(-220, 160, 140);
    this.scene.add(fill);

    const rim = new THREE.DirectionalLight(0xffffff, 0.35);
    rim.position.set(0, 260, -90);
    this.scene.add(rim);
  }

  _setupContactShadow() {
    const tex = createContactShadowTexture();
    const geo = new THREE.PlaneGeometry(1, 1);
    const mat = new THREE.MeshBasicMaterial({
      map: tex,
      transparent: true,
      opacity: 0.55,
      depthWrite: false,
    });
    this._shadowMesh = new THREE.Mesh(geo, mat);
    this._shadowMesh.position.set(0, 0, -0.06);
    this._shadowMesh.visible = false;
    this.scene.add(this._shadowMesh);
  }

  _updateContactShadow() {
    if (!this._shadowMesh) return;
    const box = this._computePrintableBox();
    if (box.isEmpty()) {
      this._shadowMesh.visible = false;
      return;
    }
    const center = new THREE.Vector3();
    const size = new THREE.Vector3();
    box.getCenter(center);
    box.getSize(size);
    const sx = Math.max(24, size.x * 1.45);
    const sy = Math.max(24, size.y * 1.45);
    this._shadowMesh.position.set(center.x, center.y, -0.06);
    this._shadowMesh.scale.set(sx, sy, 1);
    this._shadowMesh.visible = true;
  }

  _setupGrid() {
    this.gridGroup = new THREE.Group();
    this.scene.add(this.gridGroup);
    this._rebuildBedGrid();
  }

  _rebuildBedGrid() {
    disposeGroupRecursive(this.gridGroup);

    const isLight = this.studioTheme === "light";
    const bx = Math.max(50, Number(this.bedSize?.x) || 220);
    const by = Math.max(50, Number(this.bedSize?.y) || 220);
    const gridSpan = Math.ceil((Math.max(bx, by) + 100) / 20) * 20;
    const divisions = Math.max(10, Math.round(gridSpan / 10));

    const grid = new THREE.GridHelper(
      gridSpan,
      divisions,
      isLight ? 0x94a3b8 : 0x334155,
      isLight ? 0xcbd5e1 : 0x1e293b
    );
    grid.rotation.x = Math.PI / 2;
    grid.position.z = -0.05;
    this.gridGroup.add(grid);

    const hx = bx / 2;
    const hy = by / 2;
    const bedPts = [
      new THREE.Vector3(-hx, -hy, 0),
      new THREE.Vector3(hx, -hy, 0),
      new THREE.Vector3(hx, hy, 0),
      new THREE.Vector3(-hx, hy, 0),
    ];
    const bedGeo = new THREE.BufferGeometry().setFromPoints(bedPts);
    const bedMat = new THREE.LineBasicMaterial({
      color: isLight ? 0x0284c7 : 0x38bdf8,
      transparent: true,
      opacity: isLight ? 0.72 : 0.45,
    });
    this.gridGroup.add(new THREE.LineLoop(bedGeo, bedMat));

    const axes = new THREE.AxesHelper(35);
    this.gridGroup.add(axes);

    this.gridGroup.visible = this.showGrid;
  }

  _applyStudioLightsAndEdgeStyle() {
    const isLight = this.studioTheme === "light";
    if (this._hemiLight) {
      this._hemiLight.color.setHex(isLight ? 0xffffff : 0xe2e8f0);
      this._hemiLight.groundColor.setHex(isLight ? 0xcbd5e1 : 0x1e293b);
      this._hemiLight.intensity = isLight ? 1.15 : 0.95;
    }
    if (this._shadowMesh) {
      this._shadowMesh.material.opacity = isLight ? 0.36 : 0.58;
    }
    this._rebuildBedGrid();
    this._applyAppearance();
  }

  setStudioTheme(theme) {
    const next = theme === "light" ? "light" : "dark";
    if (this.studioTheme === next) return;
    this.studioTheme = next;
    this._applyStudioLightsAndEdgeStyle();
  }

  setBedSize(x, y) {
    const nx = Math.max(50, Math.min(1000, Number(x) || 220));
    const ny = Math.max(50, Math.min(1000, Number(y) || 220));
    this.bedSize = { x: nx, y: ny };
    this._rebuildBedGrid();
  }

  _onResize() {
    const w = Math.max(1, this.container.clientWidth);
    const h = Math.max(1, this.container.clientHeight);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(w, h);
  }

  _animate() {
    if (this._disposed) return;
    this._rafId = requestAnimationFrame(() => this._animate());
    const now = performance.now();

    if (this._camAnim) {
      const a = this._camAnim;
      const t = Math.min(1, (now - a.startTime) / a.duration);
      const e = easeOutCubic(t);
      this.camera.position.lerpVectors(a.fromPos, a.toPos, e);
      this.controls.target.lerpVectors(a.fromTarget, a.toTarget, e);
      this.camera.up.lerpVectors(a.fromUp, a.toUp, e).normalize();
      if (t >= 1) this._camAnim = null;
    }

    if (this._explodeAnim) {
      const a = this._explodeAnim;
      const t = Math.min(1, (now - a.startTime) / a.duration);
      const e = easeOutCubic(t);
      this._explodeProgress = a.from + (a.to - a.from) * e;
      this._applyExplodeOffsets();
      this._updateContactShadow();
      if (this.showDimensions) this._rebuildBboxDimensions();
      if (this._activeParamDim) this._positionHoverDimGroup();
      if (t >= 1) this._explodeAnim = null;
    }

    this.controls.update();
    this._projectLabels();
    this.renderer.render(this.scene, this.camera);
  }

  dispose() {
    this._disposed = true;
    if (this._rafId) cancelAnimationFrame(this._rafId);
    this._resizeObserver.disconnect();
    this._clearParts();
    disposeGroupRecursive(this.gridGroup);
    disposeGroupRecursive(this.bboxDimGroup);
    disposeGroupRecursive(this.hoverDimGroup);
    this._clearLabelElements();
    if (this._shadowMesh) {
      this._shadowMesh.geometry.dispose();
      this._shadowMesh.material.map?.dispose();
      this._shadowMesh.material.dispose();
    }
    this.controls.dispose();
    this.renderer.dispose();
    this.renderer.domElement.remove();
  }

  _clearParts() {
    for (const rec of this.partRecords) {
      this.modelGroup.remove(rec.group);
      rec.mesh.geometry.dispose();
      rec.mesh.material.dispose();
      if (rec.edges) {
        rec.edges.geometry.dispose();
        rec.edges.material.dispose();
      }
    }
    this.partRecords = [];
  }

  _computePrintableBox({ useLivePos = true } = {}) {
    const box = new THREE.Box3();
    for (const rec of this.partRecords) {
      if (!rec.meta.printable || !rec.group.visible) continue;
      if (useLivePos) {
        rec.group.updateMatrixWorld(true);
        box.expandByObject(rec.mesh);
      } else {
        box.expandByObject(rec.group);
      }
    }
    return box;
  }

  _computeVisibleBox() {
    const box = new THREE.Box3();
    for (const rec of this.partRecords) {
      if (!rec.group.visible) continue;
      rec.group.updateMatrixWorld(true);
      box.expandByObject(rec.mesh);
    }
    return box;
  }

  setParts(parts, { resetCamera = false } = {}) {
    this._clearParts();

    for (const p of parts) {
      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.BufferAttribute(p.positions, 3));
      geo.setIndex(new THREE.BufferAttribute(p.indices, 1));
      geo.computeVertexNormals();

      const color = new THREE.Color(p.color[0], p.color[1], p.color[2]);
      const isTransparent = p.opacity < 0.99;

      const mat = new THREE.MeshStandardMaterial({
        color,
        roughness: isTransparent ? 0.35 : 0.48,
        metalness: 0.08,
        transparent: isTransparent,
        opacity: p.opacity,
        depthWrite: !isTransparent,
        side: THREE.DoubleSide,
      });

      const mesh = new THREE.Mesh(geo, mat);
      const group = new THREE.Group();
      group.add(mesh);

      let edges = null;
      if (!isTransparent) {
        const edgeGeo = new THREE.EdgesGeometry(geo, 28);
        const edgeMat = new THREE.LineBasicMaterial({
          color: this.studioTheme === "light" ? 0x1e293b : 0x0f172a,
          transparent: true,
          opacity: this.studioTheme === "light" ? 0.35 : 0.45,
        });
        edges = new THREE.LineSegments(edgeGeo, edgeMat);
        edges.visible = this.showEdges;
        group.add(edges);
      }

      const asmOff = p.assembly_offset || [0, 0, 0];
      const expOff = p.exploded_offset || asmOff;
      if (!p.printable) {
        group.visible = this.showReference;
      }

      this.modelGroup.add(group);
      this.partRecords.push({
        meta: p,
        group,
        mesh,
        edges,
        asmOff,
        expOff,
        baseOpacity: p.opacity,
        baseTransparent: isTransparent,
      });
    }

    this._applyExplodeOffsets();

    const box = this._computeVisibleBox();
    if (!box.isEmpty()) {
      const sz = new THREE.Vector3();
      box.getSize(sz);
      this._modelMaxDim = Math.max(sz.x, sz.y, sz.z, 20);
    }

    this._updateContactShadow();
    this._applyAppearance();

    if (this.showDimensions) {
      this._lastBboxSig = "";
      this._rebuildBboxDimensions();
    }
    if (this._activeParamDim) {
      this._rebuildHoverDim();
    }

    if (resetCamera || !this.hasFramedOnce) {
      this.setCameraPreset("iso", { immediate: true });
      this.hasFramedOnce = true;
    }
  }

  _applyExplodeOffsets() {
    const t = this._explodeProgress;
    for (const rec of this.partRecords) {
      const x = rec.asmOff[0] + (rec.expOff[0] - rec.asmOff[0]) * t;
      const y = rec.asmOff[1] + (rec.expOff[1] - rec.asmOff[1]) * t;
      const z = rec.asmOff[2] + (rec.expOff[2] - rec.asmOff[2]) * t;
      rec.group.position.set(x, y, z);
    }
  }

  setShowEdges(enabled) {
    this.showEdges = enabled;
    for (const rec of this.partRecords) {
      if (rec.edges) rec.edges.visible = enabled;
    }
  }

  setXRay(enabled) {
    this.xray = enabled;
    this._applyAppearance();
  }

  setShowGrid(enabled) {
    this.showGrid = enabled;
    this.gridGroup.visible = enabled;
  }

  setShowReference(enabled) {
    this.showReference = enabled;
    for (const rec of this.partRecords) {
      if (!rec.meta.printable) rec.group.visible = enabled;
    }
  }

  setShowDimensions(enabled) {
    this.showDimensions = Boolean(enabled);
    this.bboxDimGroup.visible = this.showDimensions;
    if (this.showDimensions) {
      this._lastBboxSig = "";
      this._rebuildBboxDimensions();
    } else {
      disposeGroupRecursive(this.bboxDimGroup);
      for (const item of this._bboxDimLabels) item.el.remove();
      this._bboxDimLabels = [];
    }
  }

  setExploded(enabled, { immediate = false } = {}) {
    const next = Boolean(enabled);
    this.exploded = next;
    const target = next ? 1 : 0;
    if (immediate) {
      this._explodeAnim = null;
      this._explodeProgress = target;
      this._applyExplodeOffsets();
      this._updateContactShadow();
      if (this.showDimensions) this._rebuildBboxDimensions();
      if (this._activeParamDim) this._positionHoverDimGroup();
      return;
    }
    this._explodeAnim = {
      startTime: performance.now(),
      duration: 250,
      from: this._explodeProgress,
      to: target,
    };
  }

  setHighlightedPart(partName) {
    const next = partName || null;
    if (this.highlightedPart === next) return;
    this.highlightedPart = next;
    this._applyAppearance();
  }

  _applyAppearance() {
    const active = this.highlightedPart;
    const xray = this.xray;
    const isLight = this.studioTheme === "light";
    const defaultEdgeColor = isLight ? 0x1e293b : 0x0f172a;
    const defaultEdgeOpacity = isLight ? 0.35 : 0.45;
    for (const rec of this.partRecords) {
      const mat = rec.mesh.material;
      if (!active) {
        mat.emissive.setHex(0x000000);
        mat.emissiveIntensity = 0;
        if (xray) {
          mat.opacity = Math.min(rec.baseOpacity, 0.32);
          mat.transparent = true;
          mat.depthWrite = false;
        } else {
          mat.opacity = rec.baseOpacity;
          mat.transparent = rec.baseTransparent;
          mat.depthWrite = !rec.baseTransparent;
        }
        mat.needsUpdate = true;
        if (rec.edges) {
          rec.edges.material.color.setHex(defaultEdgeColor);
          rec.edges.material.opacity = xray ? 0.55 : defaultEdgeOpacity;
        }
      } else if (rec.meta.name === active) {
        mat.emissive.setHex(isLight ? 0x0284c7 : 0x38bdf8);
        mat.emissiveIntensity = 0.28;
        if (xray) {
          mat.opacity = Math.min(rec.baseOpacity, 0.50);
          mat.transparent = true;
          mat.depthWrite = false;
        } else {
          mat.opacity = rec.baseOpacity;
          mat.transparent = rec.baseTransparent;
          mat.depthWrite = !rec.baseTransparent;
        }
        mat.needsUpdate = true;
        if (rec.edges) {
          rec.edges.material.color.setHex(isLight ? 0x0369a1 : 0x7dd3fc);
          rec.edges.material.opacity = 0.85;
        }
      } else {
        mat.emissive.setHex(0x000000);
        mat.emissiveIntensity = 0;
        mat.opacity = Math.min(rec.baseOpacity, xray ? 0.16 : 0.28);
        mat.transparent = true;
        mat.depthWrite = false;
        mat.needsUpdate = true;
        if (rec.edges) {
          rec.edges.material.color.setHex(defaultEdgeColor);
          rec.edges.material.opacity = 0.12;
        }
      }
    }
  }

  setCameraPreset(preset, { immediate = false } = {}) {
    const box = this._computeVisibleBox();
    if (box.isEmpty()) {
      box.set(new THREE.Vector3(-50, -50, 0), new THREE.Vector3(50, 50, 50));
    }

    const center = new THREE.Vector3();
    const size = new THREE.Vector3();
    box.getCenter(center);
    box.getSize(size);

    const maxDim = Math.max(size.x, size.y, size.z, 30);
    const dist = maxDim * 1.95;

    const toPos = new THREE.Vector3();
    const toUp = new THREE.Vector3(0, 0, 1);

    if (preset === "top") {
      toUp.set(0, 1, 0);
      toPos.set(center.x, center.y, center.z + dist);
    } else if (preset === "front") {
      toPos.set(center.x, center.y - dist, center.z);
    } else if (preset === "side") {
      toPos.set(center.x + dist, center.y, center.z);
    } else if (preset === "fit") {
      const dir = this.camera.position.clone().sub(this.controls.target);
      if (dir.lengthSq() < 1e-6) dir.set(0.72, -0.88, 0.62);
      dir.normalize();
      toPos.copy(center).addScaledVector(dir, dist);
      toUp.copy(this.camera.up);
    } else {
      toPos.set(
        center.x + dist * 0.72,
        center.y - dist * 0.88,
        center.z + dist * 0.62
      );
    }

    if (immediate) {
      this._camAnim = null;
      this.controls.target.copy(center);
      this.camera.up.copy(toUp);
      this.camera.position.copy(toPos);
      this.camera.lookAt(center);
      this.controls.update();
      return;
    }

    this._camAnim = {
      startTime: performance.now(),
      duration: 260,
      fromPos: this.camera.position.clone(),
      toPos,
      fromTarget: this.controls.target.clone(),
      toTarget: center,
      fromUp: this.camera.up.clone().normalize(),
      toUp: toUp.normalize(),
    };
  }

  // ------------------------------------------------------------------
  // 3D Dimension Overlay Helpers (Overall BBox + Hover Parameter)
  // ------------------------------------------------------------------

  _arrowSize() {
    return Math.max(1.8, Math.min(7.0, this._modelMaxDim * 0.04));
  }

  _makeOverlayLineMat(colorHex, { dashed = false, opacity = 0.95 } = {}) {
    if (dashed) {
      return new THREE.LineDashedMaterial({
        color: colorHex,
        dashSize: Math.max(1.2, this._modelMaxDim * 0.025),
        gapSize: Math.max(0.8, this._modelMaxDim * 0.015),
        transparent: true,
        opacity,
        depthTest: false,
      });
    }
    return new THREE.LineBasicMaterial({
      color: colorHex,
      transparent: true,
      opacity,
      depthTest: false,
    });
  }

  _addSegment(group, a, b, colorHex, { opacity = 0.95, dashed = false } = {}) {
    const geo = new THREE.BufferGeometry().setFromPoints([a, b]);
    const mat = this._makeOverlayLineMat(colorHex, { dashed, opacity });
    const line = new THREE.Line(geo, mat);
    if (dashed) line.computeLineDistances();
    line.renderOrder = 999;
    group.add(line);
  }

  _addArrowCone(group, tip, dir, colorHex, size) {
    const d = dir.clone();
    if (d.lengthSq() < 1e-9) return;
    d.normalize();
    const coneLen = size;
    const coneRad = size * 0.34;
    const geo = new THREE.ConeGeometry(coneRad, coneLen, 10);
    const mat = new THREE.MeshBasicMaterial({
      color: colorHex,
      depthTest: false,
      transparent: true,
      opacity: 0.98,
    });
    const cone = new THREE.Mesh(geo, mat);
    cone.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), d);
    cone.position.copy(tip).addScaledVector(d, -coneLen * 0.5);
    cone.renderOrder = 999;
    group.add(cone);
  }

  _addAnchorDot(group, pt, colorHex, radius) {
    const geo = new THREE.SphereGeometry(radius, 12, 12);
    const mat = new THREE.MeshBasicMaterial({
      color: colorHex,
      depthTest: false,
      transparent: true,
      opacity: 0.98,
    });
    const sphere = new THREE.Mesh(geo, mat);
    sphere.position.copy(pt);
    sphere.renderOrder = 1000;
    group.add(sphere);
  }

  _clearLabelElements() {
    for (const item of this._bboxDimLabels) item.el.remove();
    this._bboxDimLabels = [];
    if (this._hoverDimLabel) {
      this._hoverDimLabel.el.remove();
      this._hoverDimLabel = null;
    }
  }

  _createLabelEl(text, cls) {
    const el = document.createElement("div");
    el.className = `dim-label ${cls}`;
    el.textContent = text;
    this.labelLayer?.appendChild(el);
    return el;
  }

  _rebuildBboxDimensions() {
    const box = this._computePrintableBox({ useLivePos: true });
    if (box.isEmpty()) {
      disposeGroupRecursive(this.bboxDimGroup);
      for (const item of this._bboxDimLabels) item.el.remove();
      this._bboxDimLabels = [];
      return;
    }
    const sig = `${box.min.x.toFixed(1)},${box.min.y.toFixed(1)},${box.min.z.toFixed(1)}|${box.max.x.toFixed(1)},${box.max.y.toFixed(1)},${box.max.z.toFixed(1)}|${this.studioTheme}`;
    if (sig === this._lastBboxSig && this._bboxDimLabels.length === 3) return;
    this._lastBboxSig = sig;

    disposeGroupRecursive(this.bboxDimGroup);
    for (const item of this._bboxDimLabels) item.el.remove();
    this._bboxDimLabels = [];

    const size = new THREE.Vector3();
    box.getSize(size);
    const pad = Math.max(6, this._modelMaxDim * 0.10);
    const arrow = this._arrowSize() * 0.85;
    const color = this.studioTheme === "light" ? 0x0284c7 : 0x7dd3fc;

    const specs = [
      {
        label: `X: ${size.x.toFixed(1)} mm`,
        p1: new THREE.Vector3(box.min.x, box.min.y, box.min.z),
        p2: new THREE.Vector3(box.max.x, box.min.y, box.min.z),
        off: new THREE.Vector3(0, -pad, 0),
      },
      {
        label: `Y: ${size.y.toFixed(1)} mm`,
        p1: new THREE.Vector3(box.max.x, box.min.y, box.min.z),
        p2: new THREE.Vector3(box.max.x, box.max.y, box.min.z),
        off: new THREE.Vector3(pad, 0, 0),
      },
      {
        label: `Z: ${size.z.toFixed(1)} mm`,
        p1: new THREE.Vector3(box.max.x, box.max.y, box.min.z),
        p2: new THREE.Vector3(box.max.x, box.max.y, box.max.z),
        off: new THREE.Vector3(pad * 0.85, pad * 0.85, 0),
      },
    ];

    for (const sp of specs) {
      const a = sp.p1.clone().add(sp.off);
      const b = sp.p2.clone().add(sp.off);
      const dir = b.clone().sub(a);
      const len = dir.length();
      if (len < 0.01) continue;
      dir.normalize();

      this._addSegment(this.bboxDimGroup, sp.p1, a, color, { opacity: 0.45 });
      this._addSegment(this.bboxDimGroup, sp.p2, b, color, { opacity: 0.45 });
      this._addSegment(this.bboxDimGroup, a, b, color, { opacity: 0.9 });
      this._addArrowCone(this.bboxDimGroup, a, dir.clone().negate(), color, Math.min(arrow, len * 0.3));
      this._addArrowCone(this.bboxDimGroup, b, dir, color, Math.min(arrow, len * 0.3));

      const mid = a.clone().add(b).multiplyScalar(0.5);
      const el = this._createLabelEl(sp.label, "dim-label-bbox");
      this._bboxDimLabels.push({ el, pos: mid });
    }
    this.bboxDimGroup.visible = true;
  }

  setActiveParamDimension(dimSpec) {
    this._activeParamDim = dimSpec || null;
    if (!this._activeParamDim) {
      disposeGroupRecursive(this.hoverDimGroup);
      this.hoverDimGroup.visible = false;
      if (this._hoverDimLabel) {
        this._hoverDimLabel.el.remove();
        this._hoverDimLabel = null;
      }
      return;
    }
    this._rebuildHoverDim();
  }

  _positionHoverDimGroup() {
    if (!this._activeParamDim) return;
    const rec = this.partRecords.find((r) => r.meta.name === this._activeParamDim.part);
    if (rec) {
      this.hoverDimGroup.position.copy(rec.group.position);
    } else {
      this.hoverDimGroup.position.set(0, 0, 0);
    }
  }

  _rebuildHoverDim() {
    disposeGroupRecursive(this.hoverDimGroup);
    if (this._hoverDimLabel) {
      this._hoverDimLabel.el.remove();
      this._hoverDimLabel = null;
    }

    const spec = this._activeParamDim;
    if (!spec) {
      this.hoverDimGroup.visible = false;
      return;
    }

    const color = this.studioTheme === "light" ? 0xd97706 : 0xfbbf24;
    const arrow = this._arrowSize();
    const dotR = Math.max(0.9, arrow * 0.32);
    const labelText = spec.valueText ? `${spec.label}: ${spec.valueText}` : (spec.label || "");
    let anchorLocal = new THREE.Vector3();

    const addPointCallout = (pt, offset) => {
      const off = offset && offset.lengthSq() > 0.01 ? offset : new THREE.Vector3(0, 0, arrow * 2.5);
      const end = pt.clone().add(off);
      this._addAnchorDot(this.hoverDimGroup, pt, color, dotR);
      this._addSegment(this.hoverDimGroup, pt, end, color, { opacity: 0.92 });
      anchorLocal.copy(end);
    };

    if (spec.type === "linear") {
      const p1 = toVec3(spec.p1);
      const p2 = toVec3(spec.p2);
      const off = toVec3(spec.offset, [0, 0, 8]);
      const spanVec = p2.clone().sub(p1);
      const span = spanVec.length();

      if (span <= 0.05) {
        addPointCallout(p1, off);
      } else {
        const dir = spanVec.clone().normalize();
        const a = p1.clone().add(off);
        const b = p2.clone().add(off);

        this._addSegment(this.hoverDimGroup, p1, a, color, { opacity: 0.6, dashed: true });
        this._addSegment(this.hoverDimGroup, p2, b, color, { opacity: 0.6, dashed: true });
        this._addAnchorDot(this.hoverDimGroup, p1, color, dotR * 0.72);
        this._addAnchorDot(this.hoverDimGroup, p2, color, dotR * 0.72);

        if (span < 8.0) {
          // External ISO-style inward-pointing leader arrows for tight tolerances/walls
          const ext = Math.max(arrow * 2.4, 7.5);
          const aExt = a.clone().addScaledVector(dir, -ext);
          const bExt = b.clone().addScaledVector(dir, ext);
          this._addSegment(this.hoverDimGroup, aExt, bExt, color, { opacity: 0.98 });
          this._addArrowCone(this.hoverDimGroup, a, dir, color, arrow * 0.9);
          this._addArrowCone(this.hoverDimGroup, b, dir.clone().negate(), color, arrow * 0.9);
          anchorLocal.copy(bExt).addScaledVector(off.lengthSq() > 1e-4 ? off.clone().normalize() : new THREE.Vector3(0, 0, 1), arrow * 1.1);
        } else {
          this._addSegment(this.hoverDimGroup, a, b, color, { opacity: 0.98 });
          const effArrow = Math.min(arrow, span * 0.28);
          this._addArrowCone(this.hoverDimGroup, a, dir.clone().negate(), color, effArrow);
          this._addArrowCone(this.hoverDimGroup, b, dir, color, effArrow);
          anchorLocal.copy(a).add(b).multiplyScalar(0.5);
        }
      }
    } else if (spec.type === "diameter") {
      const center = toVec3(spec.center);
      const radius = Number(spec.radius) || 0;
      const off = toVec3(spec.offset, [0, 0, 8]);
      if (radius <= 0.05) {
        addPointCallout(center, off);
      } else {
        const { u, v } = orthoBasisFromNormal(toVec3(spec.normal, [0, 0, 1]));
        const circlePts = [];
        const segs = 48;
        for (let i = 0; i <= segs; i++) {
          const th = (i / segs) * Math.PI * 2;
          circlePts.push(
            center.clone().addScaledVector(u, Math.cos(th) * radius).addScaledVector(v, Math.sin(th) * radius)
          );
        }
        const geo = new THREE.BufferGeometry().setFromPoints(circlePts);
        const loop = new THREE.Line(geo, this._makeOverlayLineMat(color, { opacity: 0.95 }));
        loop.renderOrder = 999;
        this.hoverDimGroup.add(loop);

        const diag = u.clone().multiplyScalar(0.7071).addScaledVector(v, 0.7071);
        const dA = center.clone().addScaledVector(diag, -radius);
        const dB = center.clone().addScaledVector(diag, radius);
        this._addSegment(this.hoverDimGroup, dA, dB, color, { opacity: 0.98 });
        const effArrow = Math.min(arrow, radius * 0.65);
        this._addArrowCone(this.hoverDimGroup, dA, diag.clone().negate(), color, effArrow);
        this._addArrowCone(this.hoverDimGroup, dB, diag, color, effArrow);

        const leaderEnd = center.clone().add(off);
        this._addSegment(this.hoverDimGroup, dB, leaderEnd, color, { opacity: 0.75, dashed: true });
        anchorLocal.copy(leaderEnd);
      }
    } else if (spec.type === "radius") {
      const center = toVec3(spec.center);
      const edge = toVec3(spec.edge);
      const off = toVec3(spec.offset, [6, 6, 4]);
      const radVec = edge.clone().sub(center);
      const r = radVec.length();
      if (r <= 0.05) {
        addPointCallout(center, off);
      } else {
        const n = toVec3(spec.normal, [0, 0, 1]).normalize();
        const u = radVec.clone().normalize();
        const v = new THREE.Vector3().crossVectors(n, u).normalize();
        const arcPts = [];
        const segs = 20;
        for (let i = 0; i <= segs; i++) {
          const th = (i / segs) * (Math.PI / 2);
          arcPts.push(center.clone().addScaledVector(u, Math.cos(th) * r).addScaledVector(v, Math.sin(th) * r));
        }
        const geo = new THREE.BufferGeometry().setFromPoints(arcPts);
        const arc = new THREE.Line(geo, this._makeOverlayLineMat(color, { opacity: 0.95 }));
        arc.renderOrder = 999;
        this.hoverDimGroup.add(arc);

        this._addAnchorDot(this.hoverDimGroup, center, color, dotR * 0.75);
        this._addSegment(this.hoverDimGroup, center, edge, color, { opacity: 0.98 });
        this._addArrowCone(this.hoverDimGroup, edge, u, color, Math.min(arrow, r * 0.75));
        const leaderEnd = edge.clone().add(off);
        this._addSegment(this.hoverDimGroup, edge, leaderEnd, color, { opacity: 0.75, dashed: true });
        anchorLocal.copy(leaderEnd);
      }
    } else if (spec.type === "angle") {
      const origin = toVec3(spec.origin);
      const axis = toVec3(spec.axis, [1, 0, 0]).normalize();
      const startVec = toVec3(spec.start_vec, [0, 0, 1]).normalize();
      const deg = Number(spec.angle_deg) || 0;
      if (Math.abs(deg) < 0.2) {
        addPointCallout(origin, new THREE.Vector3(0, 0, arrow * 3));
      } else {
        const arcR = Math.max(12, Math.min(34, this._modelMaxDim * 0.34));
        const radTotal = THREE.MathUtils.degToRad(deg);
        const qFull = new THREE.Quaternion().setFromAxisAngle(axis, radTotal);
        const endVec = startVec.clone().applyQuaternion(qFull).normalize();

        this._addAnchorDot(this.hoverDimGroup, origin, color, dotR * 0.8);
        this._addSegment(this.hoverDimGroup, origin, origin.clone().addScaledVector(startVec, arcR * 1.15), color, { opacity: 0.75, dashed: true });
        this._addSegment(this.hoverDimGroup, origin, origin.clone().addScaledVector(endVec, arcR * 1.15), color, { opacity: 0.98 });

        const arcPts = [];
        const segs = 28;
        for (let i = 0; i <= segs; i++) {
          const qi = new THREE.Quaternion().setFromAxisAngle(axis, radTotal * (i / segs));
          arcPts.push(origin.clone().addScaledVector(startVec.clone().applyQuaternion(qi), arcR));
        }
        const geo = new THREE.BufferGeometry().setFromPoints(arcPts);
        const arc = new THREE.Line(geo, this._makeOverlayLineMat(color, { opacity: 0.98 }));
        arc.renderOrder = 999;
        this.hoverDimGroup.add(arc);

        const qMid = new THREE.Quaternion().setFromAxisAngle(axis, radTotal * 0.5);
        const midDir = startVec.clone().applyQuaternion(qMid).normalize();
        anchorLocal.copy(origin).addScaledVector(midDir, arcR * 1.25);
      }
    } else {
      addPointCallout(toVec3(spec.p1), toVec3(spec.offset, [0, 0, 10]));
    }

    this._positionHoverDimGroup();
    this.hoverDimGroup.visible = true;
    const el = this._createLabelEl(labelText, "dim-label-hover");
    this._hoverDimLabel = { el, localPos: anchorLocal };
    this._projectLabels();
  }

  _projectPointToContainer(worldPt, width, height) {
    const p = worldPt.clone().project(this.camera);
    if (p.z < -1 || p.z > 1) return null;
    const x = (p.x * 0.5 + 0.5) * width;
    const y = (-p.y * 0.5 + 0.5) * height;
    if (!Number.isFinite(x) || !Number.isFinite(y)) return null;
    return { x, y };
  }

  _projectLabels() {
    if (!this.labelLayer) return;
    const w = this.container.clientWidth;
    const h = this.container.clientHeight;
    if (w <= 0 || h <= 0) return;

    if (this.showDimensions) {
      for (const item of this._bboxDimLabels) {
        const pt = this._projectPointToContainer(item.pos, w, h);
        if (!pt) {
          item.el.style.display = "none";
        } else {
          item.el.style.display = "";
          item.el.style.left = `${pt.x.toFixed(1)}px`;
          item.el.style.top = `${pt.y.toFixed(1)}px`;
        }
      }
    }

    if (this._hoverDimLabel) {
      const worldPos = this._hoverDimLabel.localPos.clone().add(this.hoverDimGroup.position);
      const pt = this._projectPointToContainer(worldPos, w, h);
      if (!pt) {
        this._hoverDimLabel.el.style.display = "none";
      } else {
        const padX = Math.max(48, Math.min(w - 48, pt.x));
        const padY = Math.max(22, Math.min(h - 22, pt.y));
        this._hoverDimLabel.el.style.display = "";
        this._hoverDimLabel.el.style.left = `${padX.toFixed(1)}px`;
        this._hoverDimLabel.el.style.top = `${padY.toFixed(1)}px`;
      }
    }
  }
}

/**
 * Serialize a tessellated part (positions + triangle indices) directly into a
 * binary STL Blob in the browser for instant zero-WASM default downloads.
 */
export function buildBinaryStlFromMesh(positions, indices) {
  const triCount = Math.floor(indices.length / 3);
  const buffer = new ArrayBuffer(84 + triCount * 50);
  const view = new DataView(buffer);

  // 80-byte header + triangle count
  const header = "Exported from build123d web preview";
  for (let i = 0; i < header.length; i++) {
    view.setUint8(i, header.charCodeAt(i));
  }
  view.setUint32(80, triCount, true);

  let offset = 84;
  for (let t = 0; t < triCount; t++) {
    const i0 = indices[t * 3] * 3;
    const i1 = indices[t * 3 + 1] * 3;
    const i2 = indices[t * 3 + 2] * 3;

    const ax = positions[i0], ay = positions[i0 + 1], az = positions[i0 + 2];
    const bx = positions[i1], by = positions[i1 + 1], bz = positions[i1 + 2];
    const cx = positions[i2], cy = positions[i2 + 1], cz = positions[i2 + 2];

    const ux = bx - ax, uy = by - ay, uz = bz - az;
    const vx = cx - ax, vy = cy - ay, vz = cz - az;
    let nx = uy * vz - uz * vy;
    let ny = uz * vx - ux * vz;
    let nz = ux * vy - uy * vx;
    const len = Math.hypot(nx, ny, nz);
    if (len > 1e-9) {
      nx /= len; ny /= len; nz /= len;
    }

    view.setFloat32(offset, nx, true); offset += 4;
    view.setFloat32(offset, ny, true); offset += 4;
    view.setFloat32(offset, nz, true); offset += 4;

    view.setFloat32(offset, ax, true); offset += 4;
    view.setFloat32(offset, ay, true); offset += 4;
    view.setFloat32(offset, az, true); offset += 4;

    view.setFloat32(offset, bx, true); offset += 4;
    view.setFloat32(offset, by, true); offset += 4;
    view.setFloat32(offset, bz, true); offset += 4;

    view.setFloat32(offset, cx, true); offset += 4;
    view.setFloat32(offset, cy, true); offset += 4;
    view.setFloat32(offset, cz, true); offset += 4;

    view.setUint16(offset, 0, true); offset += 2;
  }

  return new Blob([buffer], { type: "model/stl" });
}
