/* ═══════════════════════════════════════════════════════════════════════
   Telemetry Store — multi-vehicle aware observable state container
   ═══════════════════════════════════════════════════════════════════════ */

import { API_BASE } from './config.js';

class TelemetryStore {
  constructor() {
    /** Raw payload from the WebSocket (includes _vehicles, _vehicle_states etc.) */
    this.raw = {};

    /** Full telemetry state per vehicle: { sysid: {...} } */
    this.vehicleStates = {};

    /** Vehicle summary info: { sysid: { mode, armed, lat, lon, ... } } */
    this.vehicles = {};

    /** Currently operator-selected vehicle sysid (null = none selected) */
    this.selectedVehicle = null;

    /** Link / scan metadata */
    this.linked = false;
    this.scanStatus = '';
    this.autoMode = true;

    this._listeners = new Set();
    this._selectionListeners = new Set();
  }

  /** Replace state from WebSocket frame and notify all subscribers */
  update(newState) {
    this.raw = newState;
    this.linked = !!newState._link;
    this.scanStatus = newState._scan || '';
    this.autoMode = !!newState._auto;
    this.vehicles = newState._vehicles || {};
    this.vehicleStates = newState._vehicle_states || {};

    // NO auto-select — operator must explicitly pick a vehicle.
    // Clear selection only if the selected vehicle has disappeared.
    if (this.selectedVehicle !== null && !this.vehicles[String(this.selectedVehicle)]) {
      this.selectedVehicle = null;
      this._notifySelection();
    }

    for (const fn of this._listeners) {
      try { fn(this.raw); }
      catch (e) { console.error('[store] listener error:', e); }
    }
  }

  /** Get the full telemetry state for the currently selected vehicle */
  getSelectedState() {
    if (this.selectedVehicle === null) return null;
    return this.vehicleStates[String(this.selectedVehicle)] || null;
  }

  /** Get summary info for the currently selected vehicle */
  getSelectedSummary() {
    if (this.selectedVehicle === null) return null;
    return this.vehicles[String(this.selectedVehicle)] || null;
  }

  /** Select a vehicle by sysid — triggers instant UI update + notifies backend for command routing */
  selectVehicle(sysid) {
    const sid = sysid != null ? Number(sysid) : null;
    if (sid === this.selectedVehicle) return;
    this.selectedVehicle = sid;
    this._notifySelection();
    // Re-notify general listeners to trigger full re-render
    for (const fn of this._listeners) {
      try { fn(this.raw); }
      catch (e) { console.error('[store] listener error:', e); }
    }
    // Notify backend so commands route to the selected vehicle
    if (sid != null) {
      fetch(`${API_BASE}/vehicles/${sid}/select`, { method: 'POST' }).catch(() => {});
    }
  }

  /** Subscribe to state changes. Returns an unsubscribe function. */
  subscribe(fn) {
    this._listeners.add(fn);
    return () => this._listeners.delete(fn);
  }

  /** Subscribe to vehicle selection changes. */
  onSelectionChange(fn) {
    this._selectionListeners.add(fn);
    return () => this._selectionListeners.delete(fn);
  }

  _notifySelection() {
    for (const fn of this._selectionListeners) {
      try { fn(this.selectedVehicle); }
      catch (e) { console.error('[store] selection listener error:', e); }
    }
  }

  /** Get a top-level key from the selected vehicle's state (returns {} if missing) */
  get(key) {
    const state = this.getSelectedState();
    if (!state) return {};
    return state[key] || {};
  }
}

export const store = new TelemetryStore();
