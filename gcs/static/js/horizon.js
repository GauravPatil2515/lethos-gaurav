/* ═══════════════════════════════════════════════════════════════════════
   Artificial Horizon — canvas-based attitude indicator
   ═══════════════════════════════════════════════════════════════════════ */

let canvas, ctx;
let R;   // radius
const DEG = Math.PI / 180;

export function initHorizon(canvasId) {
  canvas = document.getElementById(canvasId);
  if (!canvas) return;
  ctx = canvas.getContext('2d');
  R = canvas.width / 2;
  draw(0, 0, 0);
}

export function draw(rollDeg, pitchDeg, yawDeg) {
  if (!canvas || !ctx) return;
  const W = canvas.width, H = canvas.height;
  const cx = W / 2, cy = H / 2;
  ctx.clearRect(0, 0, W, H);

  const roll  = rollDeg  * DEG;
  const pxPerDeg = R / 30;

  ctx.save();

  // Clip to circle
  ctx.beginPath();
  ctx.arc(cx, cy, R, 0, Math.PI * 2);
  ctx.clip();

  // Rotate for roll
  ctx.translate(cx, cy);
  ctx.rotate(roll);

  const pitchOff = pitchDeg * pxPerDeg;

  // Sky
  ctx.fillStyle = '#0f2b52';
  ctx.fillRect(-W, -H + pitchOff, W * 2, H * 2);

  // Ground
  ctx.fillStyle = '#4a2810';
  ctx.fillRect(-W, pitchOff, W * 2, H * 2);

  // Horizon line
  ctx.strokeStyle = '#d0d7e1'; ctx.lineWidth = 2;
  ctx.beginPath(); ctx.moveTo(-W, pitchOff); ctx.lineTo(W, pitchOff); ctx.stroke();

  // Pitch ladder
  ctx.strokeStyle = 'rgba(208,215,225,0.6)';
  ctx.fillStyle   = 'rgba(208,215,225,0.6)';
  ctx.font = '9px monospace'; ctx.textAlign = 'right'; ctx.lineWidth = 1;
  for (let deg = -30; deg <= 30; deg += 5) {
    if (deg === 0) continue;
    const y = pitchOff - deg * pxPerDeg;
    const len = deg % 10 === 0 ? 26 : 12;
    ctx.beginPath(); ctx.moveTo(-len, y); ctx.lineTo(len, y); ctx.stroke();
    if (deg % 10 === 0) ctx.fillText(Math.abs(deg), -len - 3, y + 3);
  }

  ctx.restore();

  // Circle border
  ctx.beginPath();
  ctx.arc(cx, cy, R, 0, Math.PI * 2);
  ctx.strokeStyle = '#1a2332'; ctx.lineWidth = 3; ctx.stroke();

  // Aircraft symbol
  ctx.strokeStyle = '#f0c20c'; ctx.lineWidth = 2.5; ctx.lineCap = 'round';
  ctx.beginPath(); ctx.moveTo(cx - 44, cy); ctx.lineTo(cx - 16, cy); ctx.stroke();
  ctx.beginPath(); ctx.moveTo(cx + 16, cy); ctx.lineTo(cx + 44, cy); ctx.stroke();
  ctx.beginPath(); ctx.arc(cx, cy, 3.5, 0, Math.PI * 2);
  ctx.fillStyle = '#f0c20c'; ctx.fill();

  // Roll indicator
  ctx.save();
  ctx.translate(cx, cy);
  ctx.strokeStyle = 'rgba(208,215,225,0.4)'; ctx.lineWidth = 1;
  ctx.beginPath(); ctx.arc(0, 0, R - 7, -Math.PI * 0.75, -Math.PI * 0.25); ctx.stroke();
  ctx.rotate(-roll);
  ctx.translate(0, -(R - 7));
  ctx.beginPath(); ctx.moveTo(0, -5); ctx.lineTo(4, 3); ctx.lineTo(-4, 3); ctx.closePath();
  ctx.fillStyle = '#f0c20c'; ctx.fill();
  ctx.restore();

  // Heading tape
  const tapeY = cy + R - 16;
  ctx.save();
  ctx.beginPath(); ctx.rect(cx - R, tapeY - 9, R * 2, 16); ctx.clip();
  ctx.fillStyle = 'rgba(0,0,0,0.55)';
  ctx.fillRect(cx - R, tapeY - 9, R * 2, 16);
  ctx.fillStyle = '#d0d7e1'; ctx.font = '9px monospace'; ctx.textAlign = 'center';
  const hdg = ((yawDeg % 360) + 360) % 360;
  for (let d = -60; d <= 60; d += 10) {
    const deg = ((hdg + d) % 360 + 360) % 360;
    ctx.fillText(Math.round(deg), cx + d * (R / 60), tapeY + 3);
  }
  ctx.strokeStyle = '#f0c20c'; ctx.lineWidth = 2;
  ctx.beginPath(); ctx.moveTo(cx, tapeY - 9); ctx.lineTo(cx, tapeY + 7); ctx.stroke();
  ctx.restore();
}
