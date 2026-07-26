/* ═══════════════════════════════════════════════════════════════════════
   CesiumJS Map — 3D globe with live UAV entity tracking
   ═══════════════════════════════════════════════════════════════════════ */

import { CESIUM_ION_TOKEN, MAP, MAP_STYLES } from './config.js';
import { store } from './store.js';

/* --- module state ----------------------------------------------------- */
let _activeStyle = 'satellite';   // 'satellite' | 'dark'
let viewer        = null;
let uavEntity     = null;
let homeEntity    = null;
let trailEntity   = null;
let headingEntity = null;
let vpsEntity     = null;

let currentPosition = null;          // Cesium.Cartesian3
let trailPositions  = [];            // Array<Cartesian3>
let lastHeading     = 0;
let isFollowing     = false;      // starts free — only follows after explicit selection
let hasReceivedFix  = false;

/* --- navigation mode -------------------------------------------------- */
// 'free'      — default Cesium globe navigation (pan / zoom / tilt)
// 'turntable' — orbit around a fixed pivot point (3D-viewport style)
// 'heli'      — FPV: camera IS AT the vehicle, facing its heading
let _navMode         = 'free';
let _ttPivot         = null;   // Cartesian3 pivot for turntable mode
let _ttClickHandler  = null;   // ScreenSpaceEventHandler for pivot re-picking

/* --- multi-vehicle state ---------------------------------------------- */
const _otherEntities = new Map();    // sysid → Cesium.Entity
let _activeSysid     = null;         // which sysid is shown in the primary entity

/* --- right-click context menu state ----------------------------------- */
let _ctxMenuEl = null;               // floating context menu DOM element
let _ctxCallbacks = {                // registered by app.js after all modules init
  guidedGoto:  null,                 // fn(lat, lon, alt)
  addWaypoint: null,                 // fn(lat, lon, alt)
  setRally:    null,                 // fn(lat, lon, alt)
};
let _lastRightClickPos = null;       // {lat, lon, alt}

const _VEHICLE_COLORS = [
  '#00e5ff', '#ffeb3b', '#76ff03', '#ff9100', '#e040fb',
  '#ff1744', '#00bcd4', '#ffc107', '#8bc34a', '#ff5722',
];

function _vehicleColor(sysid) {
  return _VEHICLE_COLORS[(sysid - 1) % _VEHICLE_COLORS.length];
}

/** Return CSS color for a given sysid (used by panels for chip dots). */
export function getVehicleColor(sysid) { return _vehicleColor(sysid); }

/* ═══════ INITIALISE ════════════════════════════════════════════════ */

export async function initMap(containerId) {
  /* global Cesium */
  Cesium.Ion.defaultAccessToken = CESIUM_ION_TOKEN;

  const needsToken = !CESIUM_ION_TOKEN || CESIUM_ION_TOKEN === 'YOUR_CESIUM_ION_ACCESS_TOKEN';

  /* --- create viewer ------------------------------------------------- */
  const viewerOpts = {
    animation:            false,
    baseLayerPicker:      false,
    fullscreenButton:     false,
    geocoder:             false,
    homeButton:           false,
    infoBox:              false,
    sceneModePicker:      false,
    selectionIndicator:   false,
    timeline:             false,
    navigationHelpButton: false,
    scene3DOnly:          true,
    requestRenderMode:    false,
    contextOptions: { webgl: { alpha: false, antialias: true } },
  };

  viewer = new Cesium.Viewer(containerId, viewerOpts);

  /* --- globe & atmosphere ------------------------------------------- */
  viewer.scene.globe.baseColor      = Cesium.Color.fromCssColorString('#0b1a2b');
  viewer.scene.backgroundColor      = Cesium.Color.fromCssColorString('#080b12');
  viewer.scene.globe.showGroundAtmosphere = true;
  viewer.scene.skyAtmosphere.show   = true;
  viewer.scene.fog.enabled          = true;
  viewer.scene.fog.density          = 1.5e-4;

  // Remove default Bing layer — we manage imagery ourselves
  viewer.imageryLayers.removeAll();

  _applyStyle(viewer, 'satellite');

  // Terrain
  try {
    if (Cesium.Terrain && Cesium.Terrain.fromWorldTerrain) {
      viewer.scene.setTerrain(Cesium.Terrain.fromWorldTerrain());
    } else if (Cesium.createWorldTerrain) {
      viewer.terrainProvider = Cesium.createWorldTerrain();
    }
  } catch (e) {
    console.warn('[map] terrain load failed:', e.message);
  }

  /* --- UAV entity (hidden until operator selects a vehicle) ---------- */
  uavEntity = viewer.entities.add({
    name: 'UAV-1',
    show: false,
    position: new Cesium.CallbackProperty(() => currentPosition, false),
    point: {
      pixelSize:  14,
      color:      Cesium.Color.CYAN,
      outlineColor: Cesium.Color.WHITE,
      outlineWidth: 2,
      disableDepthTestDistance: Number.POSITIVE_INFINITY,
    },
    label: {
      text:         'UAV-1',
      font:         '11px monospace',
      style:        Cesium.LabelStyle.FILL_AND_OUTLINE,
      outlineWidth: 2,
      verticalOrigin: Cesium.VerticalOrigin.BOTTOM,
      pixelOffset:    new Cesium.Cartesian2(0, -16),
      fillColor:      Cesium.Color.CYAN,
      outlineColor:   Cesium.Color.BLACK,
      disableDepthTestDistance: Number.POSITIVE_INFINITY,
      showBackground:    true,
      backgroundColor:   Cesium.Color.fromCssColorString('#080b12').withAlpha(0.7),
      backgroundPadding: new Cesium.Cartesian2(6, 3),
    },
  });

  /* --- flight trail (hidden until selection) ------------------------- */
  trailEntity = viewer.entities.add({
    show: false,
    polyline: {
      positions: new Cesium.CallbackProperty(() => trailPositions, false),
      width: 2,
      material: new Cesium.PolylineGlowMaterialProperty({
        glowPower: 0.15,
        color: Cesium.Color.CYAN.withAlpha(0.6),
      }),
    },
  });

  /* --- heading arrow (hidden until selection) ------------------------ */
  headingEntity = viewer.entities.add({
    show: false,
    polyline: {
      positions: new Cesium.CallbackProperty(() => {
        if (!currentPosition) return [];
        return _headingLine(currentPosition, lastHeading, MAP.HEADING_ARROW_LENGTH);
      }, false),
      width: 3,
      material: Cesium.Color.YELLOW.withAlpha(0.8),
    },
  });

  /* --- home marker (hidden until we receive home position) ----------- */
  homeEntity = viewer.entities.add({
    name: 'HOME',
    show: false,
    point: {
      pixelSize: 10,
      color: Cesium.Color.LIME,
      outlineColor: Cesium.Color.WHITE,
      outlineWidth: 2,
      disableDepthTestDistance: Number.POSITIVE_INFINITY,
    },
    label: {
      text:          'H',
      font:          'bold 10px monospace',
      style:         Cesium.LabelStyle.FILL_AND_OUTLINE,
      outlineWidth:  2,
      verticalOrigin: Cesium.VerticalOrigin.BOTTOM,
      pixelOffset:    new Cesium.Cartesian2(0, -12),
      fillColor:      Cesium.Color.LIME,
      outlineColor:   Cesium.Color.BLACK,
      disableDepthTestDistance: Number.POSITIVE_INFINITY,
      showBackground:    true,
      backgroundColor:   Cesium.Color.fromCssColorString('#080b12').withAlpha(0.7),
      backgroundPadding: new Cesium.Cartesian2(4, 2),
    },
  });

  /* --- default camera position (overview) ---------------------------- */
  viewer.camera.setView({
    destination: Cesium.Cartesian3.fromDegrees(0, 20, 20_000_000),
  });

  /* --- click-to-select vehicle on map -------------------------------- */
  const handler = new Cesium.ScreenSpaceEventHandler(viewer.scene.canvas);
  handler.setInputAction((click) => {
    const picked = viewer.scene.pick(click.position);
    if (Cesium.defined(picked) && picked.id && picked.id.name) {
      const match = picked.id.name.match(/^UAV-(\d+)/);
      if (match) {
        const sid = parseInt(match[1], 10);
        if (sid === store.selectedVehicle) {
          // Clicking the already-selected vehicle deselects it
          store.selectVehicle(null);
        } else {
          store.selectVehicle(sid);
          // Zoom to entity position (without locking follow)
          const pos =
            (picked.id.position && picked.id.position.getValue(Cesium.JulianDate.now()))
            || currentPosition;
          if (pos) {
            const carto = Cesium.Cartographic.fromCartesian(pos);
            zoomToVehicle(
              Cesium.Math.toDegrees(carto.latitude),
              Cesium.Math.toDegrees(carto.longitude),
              carto.height,
            );
          }
        }
      }
    }
  }, Cesium.ScreenSpaceEventType.LEFT_CLICK);

  /* --- right-click context menu -------------------------------------- */
  _ctxMenuEl = _createContextMenu();
  document.body.appendChild(_ctxMenuEl);

  const rcHandler = new Cesium.ScreenSpaceEventHandler(viewer.scene.canvas);
  rcHandler.setInputAction((click) => {
    // Try terrain-aware pick first, then ellipsoid fallback
    const ray = viewer.camera.getPickRay(click.position);
    let pos = null;
    try { pos = viewer.scene.globe.pick(ray, viewer.scene); } catch (_) {}
    if (!pos) pos = viewer.camera.pickEllipsoid(click.position);
    if (!pos) { _hideContextMenu(); return; }

    const carto = Cesium.Cartographic.fromCartesian(pos);
    const lat   = Cesium.Math.toDegrees(carto.latitude);
    const lon   = Cesium.Math.toDegrees(carto.longitude);
    const alt   = carto.height > 0 ? carto.height : 0;
    _lastRightClickPos = { lat, lon, alt };
    _showContextMenu(click.position, lat, lon, alt);
  }, Cesium.ScreenSpaceEventType.RIGHT_CLICK);

  // Hide context menu on any left-click or Escape
  viewer.scene.canvas.addEventListener('mousedown', (e) => {
    if (e.button !== 2) _hideContextMenu();
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') _hideContextMenu();
  });

  /* --- show warning if no token -------------------------------------- */
  if (needsToken) {
    _showTokenBanner(containerId);
  }

  return viewer;
}

/* ═══════ LIVE UPDATES ════════════════════════════════════════════════ */

export function updateUAV(lat, lon, alt, heading) {
  if (!viewer || lat == null || (lat === 0 && lon === 0)) return;

  currentPosition = Cesium.Cartesian3.fromDegrees(lon, lat, alt || 0);
  lastHeading = heading || 0;

  // Trail — add point only if it moved enough
  const shouldAdd = trailPositions.length === 0 ||
    Cesium.Cartesian3.distance(trailPositions[trailPositions.length - 1], currentPosition) > MAP.TRAIL_MIN_DISTANCE;

  if (shouldAdd) {
    trailPositions.push(Cesium.Cartesian3.clone(currentPosition));
    if (trailPositions.length > MAP.TRAIL_MAX_POINTS) trailPositions.shift();
  }

  // Camera follow (only when operator explicitly enables it via the Follow button)
  if (isFollowing && currentPosition) {
    viewer.camera.lookAt(
      currentPosition,
      new Cesium.HeadingPitchRange(
        Cesium.Math.toRadians(heading || 0),
        Cesium.Math.toRadians(MAP.DEFAULT_CAMERA_PITCH),
        MAP.DEFAULT_CAMERA_RANGE,
      ),
    );
  }

  // Heli (FPV) mode — place camera AT the vehicle, facing its heading
  if (_navMode === 'heli' && currentPosition) {
    viewer.camera.setView({
      destination: currentPosition,
      orientation: {
        heading: Cesium.Math.toRadians(heading || 0),
        pitch:   Cesium.Math.toRadians(-5),   // slight nose-down look
        roll:    0,
      },
    });
  }
}

export function updateHome(lat, lon, alt) {
  if (!viewer || lat == null) return;
  homeEntity.position = Cesium.Cartesian3.fromDegrees(lon, lat, alt || 0);
  homeEntity.show = true;
}

export function updateVPS(lat, lon, alt, heading) {
  if (!viewer || lat == null || (lat === 0 && lon === 0)) return;

  const pos = Cesium.Cartesian3.fromDegrees(lon, lat, alt || 0);

  if (!vpsEntity) {
    vpsEntity = viewer.entities.add({
      name: 'VPS',
      position: pos,
      cylinder: {
        length: 20.0,
        topRadius: 5.0,
        bottomRadius: 5.0,
        material: Cesium.Color.DODGERBLUE.withAlpha(0.6),
        outline: true,
        outlineColor: Cesium.Color.WHITE,
      },
      label: {
        text: 'VPS',
        font: 'bold 12px monospace',
        style: Cesium.LabelStyle.FILL_AND_OUTLINE,
        outlineWidth: 2,
        verticalOrigin: Cesium.VerticalOrigin.BOTTOM,
        pixelOffset: new Cesium.Cartesian2(0, -25),
        fillColor: Cesium.Color.DODGERBLUE,
        outlineColor: Cesium.Color.BLACK,
        disableDepthTestDistance: Number.POSITIVE_INFINITY,
        showBackground: true,
        backgroundColor: Cesium.Color.fromCssColorString('#080b12').withAlpha(0.7),
        backgroundPadding: new Cesium.Cartesian2(4, 2),
      }
    });
  } else {
    vpsEntity.position = pos;
  }
}

/* ═══════ MULTI-VEHICLE MARKERS ══════════════════════════════════════ */

/**
 * Update ALL vehicle markers on the map as equal dots.
 * When an operator selects a vehicle (activeSysid != null), that vehicle
 * is promoted to the primary entity with trail + heading arrow.
 * When nothing is selected, all vehicles are simple dots and the primary
 * entity is hidden.
 * @param {Object} vehicles  — keyed by string sysid
 * @param {number|null} activeSysid — operator-selected vehicle (null = none)
 */
export function updateAllVehicles(vehicles, activeSysid) {
  if (!viewer || !vehicles) return;

  const prevActive = _activeSysid;
  _activeSysid = activeSysid;

  // --- hide / show primary entity group based on selection ---------
  const hasSelection = activeSysid != null;
  if (uavEntity)     uavEntity.show     = hasSelection;
  if (trailEntity)   trailEntity.show   = hasSelection;
  if (headingEntity) headingEntity.show  = hasSelection;
  if (homeEntity && !hasSelection) homeEntity.show = false;

  // If selection changed, reset trail for the new vehicle
  if (activeSysid !== prevActive) {
    trailPositions.length = 0;
    currentPosition = null;
  }

  const currentSysids = new Set();

  for (const [sidStr, v] of Object.entries(vehicles)) {
    const sid = parseInt(sidStr, 10);
    currentSysids.add(sid);

    // Selected vehicle — hand off position to the primary entity via updateUAV
    if (sid === activeSysid) {
      if (uavEntity && uavEntity.label) {
        const color = Cesium.Color.fromCssColorString(_vehicleColor(sid));
        uavEntity.label.text     = `UAV-${sid}`;
        uavEntity.label.fillColor = color;
        uavEntity.point.color    = color;
      }
      // Remove its simple-dot entity if it had one
      if (_otherEntities.has(sid)) {
        viewer.entities.remove(_otherEntities.get(sid));
        _otherEntities.delete(sid);
      }
      continue;
    }

    // Every other vehicle (or ALL vehicles when nothing is selected)
    if (v.lat == null || (v.lat === 0 && v.lon === 0)) continue;

    const color = Cesium.Color.fromCssColorString(_vehicleColor(sid));
    const pos   = Cesium.Cartesian3.fromDegrees(v.lon, v.lat, v.alt || 0);

    let entity = _otherEntities.get(sid);
    if (!entity) {
      entity = viewer.entities.add({
        name: `UAV-${sid}`,
        position: pos,
        point: {
          pixelSize: 11,
          color: color,
          outlineColor: Cesium.Color.WHITE,
          outlineWidth: 1.5,
          disableDepthTestDistance: Number.POSITIVE_INFINITY,
        },
        label: {
          text: `UAV-${sid}`,
          font: '10px monospace',
          style: Cesium.LabelStyle.FILL_AND_OUTLINE,
          outlineWidth: 2,
          verticalOrigin: Cesium.VerticalOrigin.BOTTOM,
          pixelOffset: new Cesium.Cartesian2(0, -14),
          fillColor: color,
          outlineColor: Cesium.Color.BLACK,
          disableDepthTestDistance: Number.POSITIVE_INFINITY,
          showBackground: true,
          backgroundColor: Cesium.Color.fromCssColorString('#080b12').withAlpha(0.7),
          backgroundPadding: new Cesium.Cartesian2(5, 2),
        },
      });
      _otherEntities.set(sid, entity);
    } else {
      entity.position = pos;
    }

    // Update label with mode
    const modeText = v.mode ? ` [${v.mode}]` : '';
    entity.label.text = `UAV-${sid}${modeText}`;
  }

  // Remove entities for disappeared vehicles
  for (const [sid, entity] of _otherEntities) {
    if (!currentSysids.has(sid)) {
      viewer.entities.remove(entity);
      _otherEntities.delete(sid);
    }
  }
}

/* ═══════ MAP STYLE TOGGLE ═══════════════════════════════════════════ */

export function setMapStyle(style) {
  if (!viewer || style === _activeStyle) return;
  _activeStyle = style;
  _applyStyle(viewer, style);
}

export function toggleMapStyle() {
  const next = _activeStyle === 'satellite' ? 'dark' : 'satellite';
  setMapStyle(next);
  return next;
}

export function getMapStyle() { return _activeStyle; }

function _applyStyle(v, style) {
  v.imageryLayers.removeAll();

  if (style === 'satellite') {
    // ESRI World Imagery — high-res satellite, free, no token
    v.imageryLayers.addImageryProvider(
      new Cesium.UrlTemplateImageryProvider({
        url: MAP_STYLES.satellite,
        credit: '© Esri, Maxar, Earthstar Geographics, GIS Community',
      })
    );
    // Subtle boundary + label overlay so countries/cities are readable
    const labels = v.imageryLayers.addImageryProvider(
      new Cesium.UrlTemplateImageryProvider({
        url: MAP_STYLES.labels,
        credit: '© Esri',
      })
    );
    labels.alpha = 0.55;
  } else {
    // CartoDB Dark Matter — clean, readable dark vector map
    v.imageryLayers.addImageryProvider(
      new Cesium.UrlTemplateImageryProvider({
        url: MAP_STYLES.dark,
        credit: '© CARTO, © OpenStreetMap contributors',
      })
    );
  }
}

/* ═══════ NAVIGATION MODES + CAMERA CONTROLS ════════════════════════ */

/**
 * Switch the map navigation/camera mode.
 * @param {'free'|'turntable'|'heli'} mode
 */
export function setNavMode(mode) {
  if (!viewer) return;
  const prev = _navMode;
  _navMode   = mode;

  const ctrl = viewer.scene.screenSpaceCameraController;

  // Tear down turntable pivot-click handler if switching away
  if (_ttClickHandler && mode !== 'turntable') {
    _ttClickHandler.destroy();
    _ttClickHandler = null;
  }

  if (mode === 'free') {
    // Release any lookAt lock and restore full globe navigation
    isFollowing = false;
    if (prev !== 'free') viewer.camera.lookAtTransform(Cesium.Matrix4.IDENTITY);
    ctrl.enableRotate    = true;
    ctrl.enableTranslate = true;
    ctrl.enableZoom      = true;
    ctrl.enableTilt      = true;
    ctrl.enableLook      = false;

  } else if (mode === 'turntable') {
    // Orbit around a fixed pivot; disable lateral panning
    isFollowing = false;
    ctrl.enableRotate    = true;
    ctrl.enableTranslate = false;   // no panning — orbit only
    ctrl.enableZoom      = true;
    ctrl.enableTilt      = true;
    ctrl.enableLook      = false;

    // Initial pivot: selected vehicle position OR current camera ground point
    _ttPivot = _pickTurntablePivot();
    const camCarto = Cesium.Cartographic.fromCartesian(viewer.camera.position);
    viewer.camera.lookAt(
      _ttPivot,
      new Cesium.HeadingPitchRange(
        viewer.camera.heading,
        viewer.camera.pitch,
        camCarto.height,
      ),
    );

    // Left-click on the globe re-sets the pivot
    _ttClickHandler = new Cesium.ScreenSpaceEventHandler(viewer.scene.canvas);
    _ttClickHandler.setInputAction((click) => {
      // Only reposition pivot if we didn't hit an entity
      const picked = viewer.scene.pick(click.position);
      if (Cesium.defined(picked) && picked.id) return;   // let entity click through
      const pos = viewer.camera.pickEllipsoid(click.position);
      if (!pos) return;
      _ttPivot = pos;
      const curCarto = Cesium.Cartographic.fromCartesian(viewer.camera.position);
      viewer.camera.lookAt(
        _ttPivot,
        new Cesium.HeadingPitchRange(
          viewer.camera.heading,
          viewer.camera.pitch,
          curCarto.height,
        ),
      );
    }, Cesium.ScreenSpaceEventType.LEFT_CLICK);

  } else if (mode === 'heli') {
    // FPV from vehicle — disable most controller input while in this mode
    isFollowing = false;
    if (prev !== 'heli') viewer.camera.lookAtTransform(Cesium.Matrix4.IDENTITY);
    ctrl.enableRotate    = false;
    ctrl.enableTranslate = false;
    ctrl.enableZoom      = false;
    ctrl.enableTilt      = false;
    ctrl.enableLook      = true;   // allow mouse-look around
  }
}

export function getNavMode() { return _navMode; }

/** Internal: pick the best pivot for turntable init */
function _pickTurntablePivot() {
  if (currentPosition) return currentPosition;
  const center = new Cesium.Cartesian2(
    viewer.canvas.clientWidth  / 2,
    viewer.canvas.clientHeight / 2,
  );
  return viewer.camera.pickEllipsoid(center)
    || Cesium.Cartesian3.fromDegrees(0, 20, 0);
}

export function setFollowing(val) {
  isFollowing = val;
  if (!val && viewer) {
    viewer.camera.lookAtTransform(Cesium.Matrix4.IDENTITY);
  }
}

export function toggleFollowing() {
  setFollowing(!isFollowing);
  return isFollowing;
}

export function isFollowingCamera() { return isFollowing; }

export function flyToUAV() {
  if (!currentPosition) return;
  isFollowing = true;
}

/** Fly camera to a specific vehicle's coordinates */
export function flyToVehicle(lat, lon, alt) {
  if (!viewer || lat == null) return;
  isFollowing = true;
  _flyToPosition(lat, lon, alt);
}

/**
 * Fly the camera to a vehicle once without locking camera-follow.
 * The user can still pan/zoom freely afterwards.
 */
export function zoomToVehicle(lat, lon, alt) {
  if (!viewer || lat == null) return;
  viewer.camera.flyTo({
    destination: Cesium.Cartesian3.fromDegrees(lon, lat, (alt || 100) + MAP.DEFAULT_CAMERA_RANGE),
    orientation: {
      heading: 0,
      pitch: Cesium.Math.toRadians(MAP.DEFAULT_CAMERA_PITCH),
      roll: 0,
    },
    duration: 1.5,
  });
}

export function clearTrail() {
  trailPositions.length = 0;
}

/** Zoom the camera in by stepping closer (reduces altitude by 40%) */
export function zoomIn() {
  if (!viewer) return;
  const cam = viewer.camera;
  cam.zoomIn(cam.positionCartographic.height * 0.4);
}

/** Zoom the camera out (increases altitude by 60%) */
export function zoomOut() {
  if (!viewer) return;
  const cam = viewer.camera;
  cam.zoomOut(cam.positionCartographic.height * 0.6);
}

/** Fly camera to a high overview of Earth */
export function resetCameraHome() {
  if (!viewer) return;
  isFollowing = false;
  viewer.camera.lookAtTransform(Cesium.Matrix4.IDENTITY);
  viewer.camera.flyTo({
    destination: Cesium.Cartesian3.fromDegrees(0, 20, 20_000_000),
    duration: 2.0,
  });
}

/** Return current camera heading in degrees (0-360) for compass display */
export function getCameraHeading() {
  if (!viewer) return 0;
  return Cesium.Math.toDegrees(viewer.camera.heading + Math.PI * 2) % 360;
}

export function getViewer() { return viewer; }

/* ═══════ INTERNAL HELPERS ═══════════════════════════════════════════ */

function _headingLine(origin, hdgDeg, length) {
  const carto  = Cesium.Cartographic.fromCartesian(origin);
  const lat    = Cesium.Math.toDegrees(carto.latitude);
  const lon    = Cesium.Math.toDegrees(carto.longitude);
  const alt    = carto.height;
  const hdgRad = Cesium.Math.toRadians(hdgDeg);

  const dLat = (length / 111320) * Math.cos(hdgRad);
  const dLon = (length / (111320 * Math.cos(Cesium.Math.toRadians(lat)))) * Math.sin(hdgRad);

  return [origin, Cesium.Cartesian3.fromDegrees(lon + dLon, lat + dLat, alt)];
}

function _flyToPosition(lat, lon, alt) {
  viewer.camera.flyTo({
    destination: Cesium.Cartesian3.fromDegrees(lon, lat, (alt || 100) + MAP.DEFAULT_CAMERA_RANGE),
    orientation: {
      heading: 0,
      pitch: Cesium.Math.toRadians(MAP.DEFAULT_CAMERA_PITCH),
      roll: 0,
    },
    duration: 2.0,
    complete: () => { isFollowing = true; },
  });
}

function _showTokenBanner(containerId) {
  const el = document.getElementById(containerId);
  if (!el) return;
  const banner = document.createElement('div');
  banner.className = 'token-banner';
  banner.innerHTML = `
    <h3>&#9888; Cesium Ion Token Required</h3>
    <p>
      Open <code>static/js/config.js</code> and set your free<br>
      Cesium Ion access token to enable the 3D map.<br><br>
      Get one at <a href="https://ion.cesium.com/signup" target="_blank"
      style="color:var(--accent)">ion.cesium.com/signup</a>
    </p>`;
  el.appendChild(banner);
}

/* ═══════ CONTEXT MENU HELPERS ══════════════════════════════════════ */

function _createContextMenu() {
  const menu = document.createElement('div');
  menu.id = 'map-context-menu';
  menu.className = 'map-ctx-menu';
  menu.style.display = 'none';
  menu.innerHTML = `
    <div class="map-ctx-header" id="ctx-coords"></div>
    <div style="display:flex;align-items:center;gap:4px;padding:4px 8px 3px;
                background:rgba(255,255,255,0.03);border-bottom:1px solid rgba(255,255,255,0.06);">
      <span style="font-size:9px;color:var(--t-lo);white-space:nowrap;">Alt AGL (m)</span>
      <input id="ctx-alt-input" type="number" min="1" max="9999" step="1" value="30"
             style="flex:1;min-width:0;padding:2px 4px;font-size:10px;font-family:var(--font-mono);
                    border-radius:3px;border:1px solid rgba(255,255,255,0.12);
                    background:#131313;color:var(--t-hi);text-align:right;
                    outline:none;-webkit-appearance:textfield;appearance:textfield;
                    color-scheme:dark;"/>
    </div>
    <div class="map-ctx-divider"></div>
    <button class="map-ctx-item" id="ctx-fly-here">
      <span class="map-ctx-icon">↗</span> Fly Here
    </button>
    <button class="map-ctx-item" id="ctx-add-waypoint">
      <span class="map-ctx-icon">✚</span> Add to Mission
    </button>
    <button class="map-ctx-item" id="ctx-set-rally">
      <span class="map-ctx-icon">★</span> Set Rally Point
    </button>
  `;

  /* Prevent Cesium from stealing keyboard while typing in the alt box */
  const altInput = menu.querySelector('#ctx-alt-input');
  altInput.addEventListener('keydown', e => e.stopPropagation());
  altInput.addEventListener('click',   e => e.stopPropagation());

  /** Helper: read the current alt from the context menu input, clamped 1–9999 */
  function _ctxAlt() {
    const v = parseFloat(altInput.value);
    return isNaN(v) ? 30 : Math.max(1, Math.min(9999, v));
  }

  menu.querySelector('#ctx-fly-here').addEventListener('click', () => {
    const p = _lastRightClickPos;
    if (p && _ctxCallbacks.guidedGoto) {
      const alt = _ctxAlt();
      _ctxCallbacks.guidedGoto(p.lat, p.lon, alt);
    }
    _hideContextMenu();
  });

  menu.querySelector('#ctx-add-waypoint').addEventListener('click', () => {
    const p = _lastRightClickPos;
    if (p && _ctxCallbacks.addWaypoint) _ctxCallbacks.addWaypoint(p.lat, p.lon, _ctxAlt());
    _hideContextMenu();
  });

  menu.querySelector('#ctx-set-rally').addEventListener('click', () => {
    const p = _lastRightClickPos;
    if (p && _ctxCallbacks.setRally) _ctxCallbacks.setRally(p.lat, p.lon, _ctxAlt());
    _hideContextMenu();
  });

  return menu;
}

function _showContextMenu(screenPos, lat, lon, alt) {
  if (!_ctxMenuEl) return;
  const canvas = viewer.scene.canvas;
  const rect   = canvas.getBoundingClientRect();
  let left = rect.left + screenPos.x;
  let top  = rect.top  + screenPos.y;

  // Keep menu on screen
  const menuW = 190, menuH = 145;
  if (left + menuW > window.innerWidth)  left = left - menuW;
  if (top  + menuH > window.innerHeight) top  = top  - menuH;

  _ctxMenuEl.style.left    = `${left}px`;
  _ctxMenuEl.style.top     = `${top}px`;
  _ctxMenuEl.style.display = 'block';

  const coordEl = document.getElementById('ctx-coords');
  if (coordEl) coordEl.textContent = `${lat.toFixed(5)}°, ${lon.toFixed(5)}°`;

  /* Pre-fill alt from the guided-goto panel input if available */
  const ctxAltInput = document.getElementById('ctx-alt-input');
  if (ctxAltInput) {
    const panelAlt = parseFloat(document.getElementById('guided-alt')?.value);
    ctxAltInput.value = isNaN(panelAlt) ? 30 : Math.max(1, panelAlt);
  }
}

function _hideContextMenu() {
  if (_ctxMenuEl) _ctxMenuEl.style.display = 'none';
}

/**
 * Register callbacks for right-click context menu actions.
 * Call this from app.js after all modules are initialised.
 * @param {{ guidedGoto, addWaypoint, setRally }} callbacks
 */
export function registerMapContextCallbacks(callbacks) {
  Object.assign(_ctxCallbacks, callbacks);
}
