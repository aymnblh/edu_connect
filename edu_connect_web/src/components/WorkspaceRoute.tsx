import { useEffect } from 'react';
import { Navigate } from 'react-router-dom';
import RoleSelectorModal from './RoleSelectorModal';
import { useWorkspace } from '../contexts/useWorkspace';
import { markPermissionDenied } from '../lib/api';
import { routeForRole, type WorkspaceRole } from '../lib/workspace';

function PermissionRedirect({ to }: { to: string }) {
  useEffect(() => {
    markPermissionDenied();
  }, []);
  return <Navigate to={to} replace />;
}

export default function WorkspaceRoute({
  role,
  children,
}: {
  role: WorkspaceRole | WorkspaceRole[];
  children: React.ReactNode;
}) {
  const { activeRole, hasMultipleRoles, isAuthenticated, isRestoring, roles, routeForActiveRole } = useWorkspace();
  const allowedRoles = Array.isArray(role) ? role : [role];

  if (isRestoring) {
    return null;
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }

  if (!allowedRoles.some((allowedRole) => roles.includes(allowedRole))) {
    return <PermissionRedirect to={routeForActiveRole()} />;
  }

  if (hasMultipleRoles && !activeRole) {
    return <RoleSelectorModal />;
  }

  if (!activeRole) {
    return <Navigate to="/workspace/select" replace />;
  }

  if (!allowedRoles.includes(activeRole)) {
    return <PermissionRedirect to={routeForRole(activeRole)} />;
  }

  return <>{children}</>;
}
