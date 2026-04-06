/**
 * video.js — Video Feed Panel
 * Phase 3, Subagent 3: MJPEG stream viewer with config management.
 */

// ---------------------------------------------------------------------------
// HTML Template
// ---------------------------------------------------------------------------

export function getVideoHTML() {
  return `
<div id="video-panel" style="
  background: #131313;
  border: 1px solid #262626;
  border-radius: 6px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  font-family: 'JetBrains Mono', 'Fira Mono', monospace;
">
  <!-- Header -->
  <div style="
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 8px 12px;
    border-bottom: 1px solid #262626;
    background: #1c1c1c;
    flex-shrink: 0;
  ">
    <div style="display:flex;align-items:center;gap:8px;">
      <span id="video-status-dot" style="
        width: 8px; height: 8px; border-radius: 50%;
        background: #3a3a3a;
        display: inline-block;
        transition: background 0.3s;
        flex-shrink: 0;
      "></span>
      <span style="color:#e2e2e2;font-size:11px;font-weight:600;letter-spacing:0.08em;">VIDEO FEED</span>
    </div>
    <span id="video-status-pill" style="
      font-size: 10px;
      font-weight: 700;
      letter-spacing: 0.1em;
      padding: 2px 8px;
      border-radius: 3px;
      background: #262626;
      color: #f59e0b;
    ">NO SIGNAL</span>
  </div>

  <!-- Video frame (16:9 aspect ratio) -->
  <div style="position:relative;width:100%;padding-bottom:56.25%;background:#000;flex-shrink:0;">

    <!-- MJPEG image -->
    <img
      id="video-feed-img"
      style="
        position: absolute;
        top: 0; left: 0;
        width: 100%; height: 100%;
        object-fit: contain;
        display: block;
      "
      alt="video feed"
    />

    <!-- Crosshair SVG overlay -->
    <svg id="video-crosshair" style="
      position: absolute;
      top: 0; left: 0;
      width: 100%; height: 100%;
      pointer-events: none;
      opacity: 0.55;
    " viewBox="0 0 100 100" preserveAspectRatio="none">
      <!-- Horizontal line with centre gap -->
      <line x1="0"  y1="50" x2="43"  y2="50" stroke="#b0bcc8" stroke-width="0.5" vector-effect="non-scaling-stroke"/>
      <line x1="57" y1="50" x2="100" y2="50" stroke="#b0bcc8" stroke-width="0.5" vector-effect="non-scaling-stroke"/>
      <!-- Vertical line with centre gap -->
      <line x1="50" y1="0"  x2="50" y2="43"  stroke="#b0bcc8" stroke-width="0.5" vector-effect="non-scaling-stroke"/>
      <line x1="50" y1="57" x2="50" y2="100" stroke="#b0bcc8" stroke-width="0.5" vector-effect="non-scaling-stroke"/>
      <!-- Centre dot -->
      <circle cx="50" cy="50" r="1" fill="none" stroke="#b0bcc8" stroke-width="0.6" vector-effect="non-scaling-stroke"/>
    </svg>

    <!-- NO SIGNAL overlay -->
    <div id="video-no-signal" style="
      position: absolute;
      top: 0; left: 0;
      width: 100%; height: 100%;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      background: rgba(0,0,0,0.85);
      pointer-events: none;
    ">
      <svg width="36" height="36" viewBox="0 0 24 24" fill="none" style="margin-bottom:8px;opacity:0.4;">
        <path d="M3 7L21 17M3 17L21 7" stroke="#3a3a3a" stroke-width="1.5" stroke-linecap="round"/>
        <rect x="2" y="5" width="20" height="14" rx="2" stroke="#3a3a3a" stroke-width="1.5"/>
      </svg>
      <span style="color:#6b7280;font-size:11px;font-weight:700;letter-spacing:0.18em;">NO SIGNAL</span>
    </div>
  </div>

  <!-- Source URL display -->
  <div id="video-source-display" style="
    padding: 6px 12px;
    font-size: 10px;
    color: #6b7280;
    background: #131313;
    border-top: 1px solid #262626;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    flex-shrink: 0;
  ">Source: —</div>

  <!-- Config row -->
  <div style="
    display: flex;
    gap: 6px;
    padding: 8px 12px;
    border-top: 1px solid #262626;
    background: #1c1c1c;
    flex-shrink: 0;
  ">
    <input
      id="video-url-input"
      type="text"
      placeholder="rtsp://… or http://…/mjpeg"
      style="
        flex: 1;
        background: #131313;
        border: 1px solid #262626;
        border-radius: 4px;
        color: #e2e2e2;
        font-size: 11px;
        font-family: inherit;
        padding: 5px 8px;
        outline: none;
        min-width: 0;
      "
    />
    <button
      id="video-apply-btn"
      style="
        background: #b0bcc8;
        border: none;
        border-radius: 4px;
        color: #0a0a0a;
        font-size: 11px;
        font-weight: 700;
        letter-spacing: 0.05em;
        padding: 5px 12px;
        cursor: pointer;
        white-space: nowrap;
        font-family: inherit;
        transition: opacity 0.15s;
      "
    >Apply</button>
  </div>
</div>
`;
}

// ---------------------------------------------------------------------------
// Initialise panel logic
// ---------------------------------------------------------------------------

export function initVideo(apiBase) {
  const img          = document.getElementById('video-feed-img');
  const noSignal     = document.getElementById('video-no-signal');
  const crosshair    = document.getElementById('video-crosshair');
  const statusDot    = document.getElementById('video-status-dot');
  const statusPill   = document.getElementById('video-status-pill');
  const sourceDisp   = document.getElementById('video-source-display');
  const urlInput     = document.getElementById('video-url-input');
  const applyBtn     = document.getElementById('video-apply-btn');

  if (!img || !applyBtn) return;

  const FEED_URL = `${apiBase}/video/feed`;

  // -------------------------------------------------------------------------
  // State helpers
  // -------------------------------------------------------------------------

  function setLive(live) {
    if (live) {
      statusDot.style.background  = '#4ade80';
      statusPill.style.background = '#052e16';
      statusPill.style.color      = '#4ade80';
      statusPill.textContent      = 'LIVE';
      noSignal.style.display      = 'none';
      crosshair.style.opacity     = '0.55';
    } else {
      statusDot.style.background  = '#3a3a3a';
      statusPill.style.background = '#1c1c1c';
      statusPill.style.color      = '#f59e0b';
      statusPill.textContent      = 'NO SIGNAL';
      noSignal.style.display      = 'flex';
      crosshair.style.opacity     = '0.2';
    }
  }

  // -------------------------------------------------------------------------
  // Image load / error handlers
  // -------------------------------------------------------------------------

  let _retryCount = 0;
  let _retryTimer = null;
  const MAX_RETRIES = 15;
  const BASE_DELAY  = 3000; // 3 s
  const MAX_DELAY   = 60000; // 60 s

  img.addEventListener('load', () => {
    setLive(true);
    _retryCount = 0; // reset on success
  });
  img.addEventListener('error', () => {
    setLive(false);
    if (_retryCount >= MAX_RETRIES) {
      console.warn('[video] Max retries reached — stopping auto-retry');
      return;
    }
    // Exponential backoff: 3s → 6s → 12s … capped at 60s
    const delay = Math.min(BASE_DELAY * Math.pow(2, _retryCount), MAX_DELAY);
    _retryCount++;
    clearTimeout(_retryTimer);
    _retryTimer = setTimeout(() => {
      img.src = FEED_URL + '?_t=' + Date.now();
    }, delay);
  });

  // -------------------------------------------------------------------------
  // Load current config from backend
  // -------------------------------------------------------------------------

  async function loadConfig() {
    try {
      const res  = await fetch(`${apiBase}/video/config`);
      const data = await res.json();
      const url  = data.url || '';
      urlInput.value = url;
      sourceDisp.textContent = 'Source: ' + (url || '—');
    } catch (_) {
      sourceDisp.textContent = 'Source: (unavailable)';
    }
  }

  // -------------------------------------------------------------------------
  // Apply button — POST new URL to backend then reload stream
  // -------------------------------------------------------------------------

  async function applyConfig() {
    const url = urlInput.value.trim();
    applyBtn.disabled = true;
    applyBtn.style.opacity = '0.5';
    try {
      const res  = await fetch(`${apiBase}/video/config`, {
        method:  'POST',
        headers: { 'Content-Type': 'application/json' },
        body:    JSON.stringify({ url }),
      });
      const data = await res.json();
      if (data.result === 'ok') {
        sourceDisp.textContent = 'Source: ' + (data.url || '—');
        // Force reload of the feed
        setLive(false);
        img.src = '';
        setTimeout(() => {
          img.src = FEED_URL + '?_t=' + Date.now();
        }, 300);
      }
    } catch (e) {
      console.error('[video] applyConfig error:', e);
    } finally {
      applyBtn.disabled = false;
      applyBtn.style.opacity = '1';
    }
  }

  applyBtn.addEventListener('click', applyConfig);

  urlInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') applyConfig();
  });

  // Focus styles for input
  urlInput.addEventListener('focus', () => {
    urlInput.style.borderColor = '#b0bcc8';
  });
  urlInput.addEventListener('blur', () => {
    urlInput.style.borderColor = '#262626';
  });

  // Hover style for button
  applyBtn.addEventListener('mouseenter', () => {
    applyBtn.style.opacity = '0.85';
  });
  applyBtn.addEventListener('mouseleave', () => {
    applyBtn.style.opacity = '1';
  });

  // -------------------------------------------------------------------------
  // Boot
  // -------------------------------------------------------------------------

  loadConfig();

  // Initially show no-signal; start attempting to load the feed
  setLive(false);
  img.src = FEED_URL + '?_t=' + Date.now();
}
