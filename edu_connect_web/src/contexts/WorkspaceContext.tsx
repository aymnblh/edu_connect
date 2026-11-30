import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api, markSessionExpired, refreshAccessToken } from '../lib/api';
import { clearAppQueryCache } from '../lib/queryClient';
import {
  clearWorkspaceStorage,
  decodeJwtPayload,
  getInitialActiveRole,
  hasRememberedSessionHint,
  readWorkspaceSessionItem,
  routeForRole,
  storeWorkspaceSessionItem,
  workspaceSessionChangeEvent,
  workspaceRolesFromSession,
} from '../lib/workspace';
import { WorkspaceContext, type WorkspaceContextValue } from './workspaceContextValue';
import type { WorkspaceRole } from '../lib/workspace';

function readStoredUser(): unknown {
  const raw = readWorkspaceSessionItem('user');
  if (!raw) {
    return null;
  }
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

function readWorkspaceSnapshot() {
  const token = readWorkspaceSessionItem('access_token');
  const user = readStoredUser();
  const roles = workspaceRolesFromSession(user, token);
  const savedRole = readWorkspaceSessionItem('active_workspace_role');
  const activeRole = getInitialActiveRole(roles, savedRole);
  const claims = decodeJwtPayload(token);
  const userObj = user && typeof user === 'object' ? (user as { id?: unknown }) : {};
  const userId = String(userObj.id || claims?.sub || '');
  return {
    token,
    userId,
    roles,
    activeRole,
  };
}

export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  const [snapshot, setSnapshot] = useState(readWorkspaceSnapshot);
  const [isRestoring, setIsRestoring] = useState(
    () => !readWorkspaceSessionItem('access_token') && hasRememberedSessionHint(),
  );
  const prevUserIdRef = useRef(snapshot.userId);

  useEffect(() => {
    if (prevUserIdRef.current !== snapshot.userId) {
      prevUserIdRef.current = snapshot.userId;
      clearAppQueryCache();
    }
  }, [snapshot.userId]);

  useEffect(() => {
    const savedRole = readWorkspaceSessionItem('active_workspace_role');
    if (snapshot.activeRole && savedRole !== snapshot.activeRole) {
      storeWorkspaceSessionItem('active_workspace_role', snapshot.activeRole);
    }
  }, [snapshot.activeRole]);

  const refreshWorkspace = useCallback(() => {
    setSnapshot(readWorkspaceSnapshot());
  }, []);

  useEffect(() => {
    if (!isRestoring) {
      return;
    }
    let cancelled = false;
    (async () => {
      const token = await refreshAccessToken();
      if (!token) {
        if (!cancelled) {
          clearWorkspaceStorage();
          markSessionExpired();
          setSnapshot(readWorkspaceSnapshot());
          setIsRestoring(false);
        }
        return;
      }
      if (!readStoredUser()) {
        try {
          const profileRes = await api.get('/users/me');
          storeWorkspaceSessionItem('user', JSON.stringify(profileRes.data), true);
        } catch {
          // Proceed with token claims; subsequent queries will re-validate.
        }
      }
      if (!cancelled) {
        setSnapshot(readWorkspaceSnapshot());
        setIsRestoring(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [isRestoring]);

  useEffect(() => {
    const refresh = () => setSnapshot(readWorkspaceSnapshot());
    window.addEventListener('storage', refresh);
    window.addEventListener(workspaceSessionChangeEvent, refresh);
    return () => {
      window.removeEventListener('storage', refresh);
      window.removeEventListener(workspaceSessionChangeEvent, refresh);
    };
  }, []);

  const selectRole = useCallback(
    (role: WorkspaceRole) => {
      if (!snapshot.roles.includes(role)) {
        throw new Error('Workspace role is not available for this user.');
      }
      storeWorkspaceSessionItem('active_workspace_role', role);
      clearAppQueryCache();
      setSnapshot((current) => ({ ...current, activeRole: role }));
      return routeForRole(role);
    },
    [snapshot.roles],
  );

  const value = useMemo<WorkspaceContextValue>(
    () => ({
      roles: snapshot.roles,
      activeRole: snapshot.activeRole,
      hasMultipleRoles: snapshot.roles.length > 1,
      isAuthenticated: Boolean(snapshot.token),
      isRestoring,
      refreshWorkspace,
      selectRole,
      routeForActiveRole: () => routeForRole(snapshot.activeRole),
    }),
    [isRestoring, refreshWorkspace, selectRole, snapshot.activeRole, snapshot.roles, snapshot.token],
  );

  return <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>;
}
