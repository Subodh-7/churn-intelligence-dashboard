/* shared.js — utilities used across all pages */

const API = '';

// ── HTTP helpers ──────────────────────────────────────────────────────────────
async function apiGet(path) {
  const r = await fetch(API + path);
  if (!r.ok) throw new Error(`GET ${path} → ${r.status}`);
  return r.json();
}

async function apiPost(path, body) {
  const r = await fetch(API + path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body)
  });
  const data = await r.json();
  if (!r.ok) throw new Error(data.detail || `POST ${path} failed`);
  return data;
}

async function apiPatch(path, body) {
  const r = await fetch(API + path, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body)
  });
  const data = await r.json();
  if (!r.ok) throw new Error(data.detail || `PATCH ${path} failed`);
  return data;
}

// ── Toast ─────────────────────────────────────────────────────────────────────
function showToast(msg, type = 'success') {
  let t = document.getElementById('toast');
  if (!t) {
    t = document.createElement('div');
    t.id = 'toast';
    t.className = 'toast';
    document.body.appendChild(t);
  }
  const icon = type === 'success' ? '✓' : '✕';
  t.innerHTML = `<span>${icon}</span> ${msg}`;
  t.className = `toast ${type}`;
  t.classList.add('show');
  setTimeout(() => t.classList.remove('show'), 3000);
}

// ── Risk colour helpers ───────────────────────────────────────────────────────
function probColor(p) {
  const pct = p * 100;
  return pct >= 65 ? '#ef4444' : pct >= 49 ? '#f59e0b' : '#10b981';
}

function riskBadge(label) {
  return `<span class="risk-badge ${label}">${label.replace('_', ' ')}</span>`;
}

function statusBadge(s) {
  return `<span class="status-badge ${s}">${s}</span>`;
}

function priorityBadge(p) {
  return `<span class="priority-badge ${p}">${p}</span>`;
}

function probBar(p) {
  const pct = Math.round(p * 100);
  const col = probColor(p);
  return `
    <div class="prob-bar">
      <div class="prob-track">
        <div class="prob-fill" style="width:${pct}%;background:${col}"></div>
      </div>
      <div class="prob-val" style="color:${col}">${pct}%</div>
    </div>`;
}

function recencyLabel(d) {
  return d >= 999 ? '<span style="color:var(--muted)">Never</span>'
                  : `${d}d ago`;
}

function moneyFmt(v) {
  return '₹' + Number(v).toLocaleString('en-IN');
}

// ── Modal helpers ─────────────────────────────────────────────────────────────
function openModal(id) {
  document.getElementById(id).classList.add('open');
}

function closeModal(id) {
  document.getElementById(id).classList.remove('open');
}

// Close modal on overlay click
document.addEventListener('click', e => {
  if (e.target.classList.contains('modal-overlay')) {
    e.target.classList.remove('open');
  }
});

// ── Sidebar active state ──────────────────────────────────────────────────────
(function() {
  const path = window.location.pathname;
  document.querySelectorAll('.nav-item').forEach(el => {
    const href = el.getAttribute('href');
    if (href && (path === href || (href !== '/' && path.startsWith(href)))) {
      el.classList.add('active');
    }
  });
})();

// ── Sidebar HTML ──────────────────────────────────────────────────────────────
function renderSidebar() {
  return `
    <aside class="sidebar">
      <div class="logo">
        <div class="logo-text">Churn<br>Intelligence</div>
        <div class="logo-sub">D2C Retention Platform</div>
      </div>
      <nav class="nav">
        <a href="/"          class="nav-item"><span class="nav-icon">📊</span>Dashboard</a>
        <a href="/customers" class="nav-item"><span class="nav-icon">👥</span>Customers</a>
        <a href="/segments"  class="nav-item"><span class="nav-icon">🎯</span>Segments</a>
        <a href="/model"     class="nav-item"><span class="nav-icon">🤖</span>Model</a>
        <a href="/reports"   class="nav-item"><span class="nav-icon">📋</span>Reports</a>
      </nav>
      <div class="sidebar-footer">
        <div class="live-badge"><span class="live-dot"></span>LIVE</div>
        <div class="sf-text">LightGBM v1.0</div>
        <div class="sf-text">Snapshot: 2024-03-31</div>
      </div>
    </aside>`;
}
