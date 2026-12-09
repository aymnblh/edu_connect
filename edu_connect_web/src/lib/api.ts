import axios, { type AxiosRequestConfig, type InternalAxiosRequestConfig } from 'axios';
import {
  clearWorkspaceStorage,
  getCurrentSessionPersistence,
  notifyWorkspaceSessionChanged,
  readWorkspaceSessionItem,
  removeWorkspaceSessionItem,
  setRememberDevicePreference,
  storeWorkspaceSessionItem,
} from './workspace';
import { DEMO_READ_ONLY_EVENT } from './demo';
import { clearImpersonationState, getImpersonationState } from './impersonation';
import { clearAppQueryCache } from './queryClient';

declare module 'axios' {
  export interface AxiosRequestConfig {
    _skipAuthRefresh?: boolean;
  }
}

const apiBaseURL = import.meta.env.VITE_API_BASE_URL?.trim();
const fallbackApiBaseURL = import.meta.env.DEV ? 'http://localhost:8000' : undefined;

if (import.meta.env.PROD && !apiBaseURL) {
  throw new Error('VITE_API_BASE_URL is required for production builds.');
}

export const api = axios.create({
  baseURL: apiBaseURL || fallbackApiBaseURL,
  withCredentials: true,
  timeout: 20_000,
});

type SessionRequestConfig = InternalAxiosRequestConfig & {
  _retry?: boolean;
  _skipAuthRefresh?: boolean;
  _slowTimerId?: ReturnType<typeof setTimeout>;
};

export const SESSION_EXPIRED_KEY = 'wasel_session_expired';
export const SESSION_EXPIRED_EVENT = 'wasel:session-expired';
export const PERMISSION_DENIED_KEY = 'wasel_permission_denied';
export const PERMISSION_DENIED_EVENT = 'wasel:permission-denied';
export const NETWORK_STATUS_EVENT = 'wasel:network-status';
export const SLOW_REQUEST_THRESHOLD_MS = 4_000;

let refreshPromise: Promise<string | null> | null = null;
const activeSlowRequests = new Set<SessionRequestConfig>();

function emitNetworkStatus(detail: { offline?: boolean; slow?: boolean }): void {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(new CustomEvent(NETWORK_STATUS_EVENT, { detail }));
}

function startSlowRequestTimer(config: SessionRequestConfig): void {
  if (typeof window === 'undefined') return;
  clearSlowRequestTimer(config);
  config._slowTimerId = setTimeout(() => {
    activeSlowRequests.add(config);
    emitNetworkStatus({ slow: true });
  }, SLOW_REQUEST_THRESHOLD_MS);
}

function clearSlowRequestTimer(config: SessionRequestConfig | undefined): void {
  if (!config) return;
  if (config._slowTimerId !== undefined) {
    clearTimeout(config._slowTimerId);
    config._slowTimerId = undefined;
  }
  if (activeSlowRequests.delete(config) && activeSlowRequests.size === 0) {
    emitNetworkStatus({ slow: false });
  }
}

export function markSessionExpired(): void {
  try {
    if (typeof sessionStorage !== 'undefined') {
      sessionStorage.setItem(SESSION_EXPIRED_KEY, '1');
    }
  } catch {
    // Ignore storage restriction errors.
  }
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
  }
}

export function consumeSessionExpired(): boolean {
  try {
    if (typeof sessionStorage === 'undefined') return false;
    const raw = sessionStorage.getItem(SESSION_EXPIRED_KEY);
    if (raw) {
      sessionStorage.removeItem(SESSION_EXPIRED_KEY);
      return true;
    }
  } catch {
    // Ignore storage restriction errors.
  }
  return false;
}

export function markPermissionDenied(message?: string): void {
  try {
    if (typeof sessionStorage !== 'undefined') {
      sessionStorage.setItem(PERMISSION_DENIED_KEY, message || '1');
    }
  } catch {
    // Ignore storage restriction errors.
  }
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent(PERMISSION_DENIED_EVENT, { detail: { message } }));
  }
}

export function consumePermissionDenied(): string | null {
  try {
    if (typeof sessionStorage === 'undefined') return null;
    const raw = sessionStorage.getItem(PERMISSION_DENIED_KEY);
    if (raw) {
      sessionStorage.removeItem(PERMISSION_DENIED_KEY);
      return raw === '1' ? '' : raw;
    }
  } catch {
    // Ignore storage restriction errors.
  }
  return null;
}

export function storeSessionTokens(
  accessToken: string,
  refreshToken: string,
  rememberDevice = getCurrentSessionPersistence(),
  persistPreference = true,
): void {
  setRememberDevicePreference(rememberDevice, persistPreference);
  storeWorkspaceSessionItem('access_token', accessToken, rememberDevice);
  if (rememberDevice) {
    removeWorkspaceSessionItem('refresh_token');
  } else {
    storeWorkspaceSessionItem('refresh_token', refreshToken, false);
  }
  notifyWorkspaceSessionChanged();
}

function isAuthRefreshPath(url: string | undefined): boolean {
  if (!url) return false;
  return (
    url.includes('/auth/login') ||
    url.includes('/auth/refresh') ||
    url.includes('/auth/change-password') ||
    url.includes('/auth/demo-login') ||
    url.includes('/auth/complete-staff-code') ||
    url.includes('/auth/complete-teacher-code') ||
    url.includes('/auth/register') ||
    url.includes('/public/')
  );
}

export async function refreshAccessToken(): Promise<string | null> {
  const refreshToken = readWorkspaceSessionItem('refresh_token');

  if (!refreshPromise) {
    refreshPromise = api
      .post(
        '/auth/refresh',
        refreshToken ? { refresh_token: refreshToken } : {},
        { _skipAuthRefresh: true } as AxiosRequestConfig,
      )
      .then((response) => {
        const accessToken = response.data?.access_token;
        const nextRefreshToken = response.data?.refresh_token;
        if (typeof accessToken !== 'string' || typeof nextRefreshToken !== 'string') {
          clearWorkspaceStorage();
          clearAppQueryCache();
          return null;
        }
        storeSessionTokens(accessToken, nextRefreshToken, getCurrentSessionPersistence());
        return accessToken;
      })
      .catch(() => {
        clearWorkspaceStorage();
        clearAppQueryCache();
        return null;
      })
      .finally(() => {
        refreshPromise = null;
      });
  }

  return refreshPromise;
}

export async function logoutSession(): Promise<void> {
  const refreshToken = readWorkspaceSessionItem('refresh_token');
  try {
    await api.post(
      '/auth/logout',
      refreshToken ? { refresh_token: refreshToken } : {},
      { _skipAuthRefresh: true } as AxiosRequestConfig,
    );
  } catch {
    // Local logout must still complete if the network is unavailable.
  }
  clearImpersonationState();
  clearWorkspaceStorage();
  clearAppQueryCache();
}

// Interceptor to attach tokens if needed
api.interceptors.request.use((config) => {
  startSlowRequestTimer(config as SessionRequestConfig);
  const token = readWorkspaceSessionItem('access_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  const activeRole = readWorkspaceSessionItem('active_workspace_role');
  if (activeRole) {
    config.headers['X-Workspace-Role'] = activeRole;
  }
  return config;
});

api.interceptors.response.use(
  (response) => {
    clearSlowRequestTimer(response.config as SessionRequestConfig);
    if (typeof navigator === 'undefined' || navigator.onLine !== false) {
      emitNetworkStatus({ offline: false });
    }
    return response;
  },
  async (error: unknown) => {
    if (!axios.isAxiosError(error)) {
      return Promise.reject(error);
    }

    const originalRequest = error.config as SessionRequestConfig | undefined;
    clearSlowRequestTimer(originalRequest);

    if (!error.response && error.code !== 'ERR_CANCELED') {
      if (error.code === 'ECONNABORTED') {
        emitNetworkStatus({ slow: true });
      } else if (typeof navigator !== 'undefined' && navigator.onLine === false) {
        emitNetworkStatus({ offline: true });
      }
    }

    if (error.response?.status === 403) {
      if (error.response.headers?.['x-demo-read-only']) {
        window.dispatchEvent(new Event(DEMO_READ_ONLY_EVENT));
      } else if (!isAuthRefreshPath(originalRequest?.url)) {
        const detail = error.response.data?.detail;
        const msg =
          typeof detail === 'string'
            ? detail
            : detail && typeof detail === 'object' && 'message' in detail && typeof detail.message === 'string'
              ? detail.message
              : undefined;
        markPermissionDenied(msg);
      }
    }

    if (
      error.response?.status !== 401 ||
      !originalRequest ||
      originalRequest._retry ||
      originalRequest._skipAuthRefresh ||
      isAuthRefreshPath(originalRequest.url)
    ) {
      return Promise.reject(error);
    }

    originalRequest._retry = true;
    if (getImpersonationState()) {
      clearImpersonationState();
      clearAppQueryCache();
      clearWorkspaceStorage();
      markSessionExpired();
      return Promise.reject(error);
    }
    const accessToken = await refreshAccessToken();
    if (!accessToken) {
      markSessionExpired();
      return Promise.reject(error);
    }

    originalRequest.headers.Authorization = `Bearer ${accessToken}`;
    return api(originalRequest);
  },
);
