/* ══════════════════════════════════════════════════════════════════════
   Auth Module — login page, token storage, role-based UI gating
   ══════════════════════════════════════════════════════════════════════ */

import { API_BASE } from './config.js';

/**
 * Check if user is authenticated and their session is valid.
 * Returns the stored token or null.
 */
export function getToken() {
  const token = localStorage.getItem('gcs_auth_token') || sessionStorage.getItem('gcs_auth_token');
  if (!token) return null;
  
  // Check expiry
  try {
    const payload = JSON.parse(atob(token.split('.')[1]));
    const now = Math.floor(Date.now() / 1000);
    if (payload.exp && payload.exp < now) {
      // Token expired — clear it
      localStorage.removeItem('gcs_auth_token');
      sessionStorage.removeItem('gcs_auth_token');
      return null;
    }
  } catch (_) {
    return null;
  }
  return token;
}

/**
 * Get the current user's role from token.
 * Returns role string or null if not authenticated.
 */
export function getUserRole() {
  const token = getToken();
  if (!token) return null;
  try {
    const payload = JSON.parse(atob(token.split('.')[1]));
    return payload.role || null;
  } catch (_) {
    return null;
  }
}

/**
 * Check if user has a specific role.
 */
export function hasRole(role) {
  return getUserRole() === role;
}

/**
 * Check if user has admin role.
 */
export function isAdmin() {
  return hasRole('admin');
}

/**
 * Logout — clear token and redirect to login.
 */
export function logout() {
  localStorage.removeItem('gcs_auth_token');
  sessionStorage.removeItem('gcs_auth_token');
  window.location.href = '/login';
}

/**
 * Show login modal/redirect.
 */
export function showLogin() {
  window.location.href = '/login';
}

/**
 * Initialize login page functionality.
 */
export function initLogin() {
  // If already authenticated, redirect to GCS
  if (getToken()) {
    window.location.href = '/gcs';
    return;
  }
  
  const form = document.getElementById('login-form');
  const usernameInput = document.getElementById('login-username');
  const passwordInput = document.getElementById('login-password');
  const roleSelect = document.getElementById('login-role');
  const errorEl = document.getElementById('login-error');
  
  if (!form) return;
  
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    
    const username = usernameInput?.value || '';
    const password = passwordInput?.value || '';
    const role = roleSelect?.value || 'pilot';
    const remember = document.getElementById('login-remember')?.checked;
    
    // Clear previous errors
    if (errorEl) errorEl.style.display = 'none';
    
    try {
      const response = await fetch(`${API_BASE}/auth/token`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password, role }),
      });
      
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        const msg = data.detail || 'Login failed. Check credentials.';
        if (errorEl) {
          errorEl.textContent = msg;
          errorEl.style.display = 'block';
        }
        return;
      }
      
      const data = await response.json();
      const token = data.access_token;
      const storage = remember ? localStorage : sessionStorage;
      storage.setItem('gcs_auth_token', token);
      
      window.location.href = '/gcs';
    } catch (err) {
      if (errorEl) {
        errorEl.textContent = `Connection error: ${err.message}`;
        errorEl.style.display = 'block';
      }
    }
  });
}

/**
 * Check auth and show login page if not authenticated.
 * Call this at the top of GCS app initialization.
 * Returns true if authenticated, false if redirecting to login.
 */
export function checkAuth() {
  const token = getToken();
  if (!token) {
    showLogin();
    return false;
  }
  return true;
}

/**
 * Show a toast notification.
 */
export function showToast(message, type = 'info', duration = 4000) {
  let container = document.getElementById('toast-container');
  if (!container) {
    container = document.createElement('div');
    container.id = 'toast-container';
    container.style.cssText = `
      position: fixed; top: 20px; right: 20px; z-index: 10000;
      display: flex; flex-direction: column; gap: 8px;
    `;
    document.body.appendChild(container);
  }
  
  const toast = document.createElement('div');
  const bgColor = {
    info: 'rgba(59, 130, 246, 0.9)',
    success: 'rgba(34, 197, 94, 0.9)',
    warning: 'rgba(245, 158, 11, 0.9)',
    error: 'rgba(239, 68, 68, 0.9)',
  }[type] || 'rgba(59, 130, 246, 0.9)';
  
  toast.style.cssText = `
    min-width: 280px; padding: 12px 16px; border-radius: 8px;
    color: white; font-family: 'Space Grotesk', sans-serif;
    font-size: 0.875rem; font-weight: 500;
    background: ${bgColor}; backdrop-filter: blur(4px);
    box-shadow: 0 4px 20px rgba(0, 0, 0, 0.3);
    transform: translateX(120%); transition: transform 0.3s ease;
  `;
  toast.textContent = message;
  container.appendChild(toast);
  
  setTimeout(() => {
    toast.style.transform = 'translateX(0)';
  }, 10);
  
  setTimeout(() => {
    toast.style.transform = 'translateX(120%)';
    setTimeout(() => container.removeChild(toast), 300);
  }, duration);
}