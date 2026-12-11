import { Suspense, lazy } from 'react';
import type { ReactNode } from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { QueryClientProvider } from '@tanstack/react-query';
import WorkspaceRoute from './components/WorkspaceRoute';
import { WorkspaceProvider } from './contexts/WorkspaceContext';
import { useWorkspace } from './contexts/useWorkspace';
import AuthenticatedLayout from './components/AuthenticatedLayout';
import ErrorBoundary from './components/ErrorBoundary';
import { ConfirmProvider } from './components/ConfirmDialog';
import { queryClient } from './lib/queryClient';
import { useLocale } from './lib/i18n';

const Login = lazy(() => import('./pages/Login'));
const Landing = lazy(() => import('./pages/Landing'));
const RegisterSchool = lazy(() => import('./pages/RegisterSchool'));
const ActivateAccount = lazy(() => import('./pages/ActivateAccount'));
const SuperAdminDashboard = lazy(() => import('./pages/SuperAdminDashboard'));
const DirectorDashboard = lazy(() => import('./pages/DirectorDashboard'));
const LegalPolicies = lazy(() => import('./pages/LegalPolicies'));
const WorkspaceSelect = lazy(() => import('./pages/WorkspaceSelect'));
const TeacherDashboard = lazy(() => import('./pages/TeacherDashboard'));
const ParentDashboard = lazy(() => import('./pages/ParentDashboard'));
const NurseDashboard = lazy(() => import('./pages/NurseDashboard'));
const CanteenDashboard = lazy(() => import('./pages/CanteenDashboard'));
const DriverDashboard = lazy(() => import('./pages/DriverDashboard'));
const VerifyReportCard = lazy(() => import('./pages/VerifyReportCard'));
const VerifyOfficialDocument = lazy(() => import('./pages/VerifyOfficialDocument'));
const CampusHub = lazy(() => import('./pages/CampusHub'));

function PageLoader() {
  const { t } = useLocale();

  return (
    <div className="flex-center app-loader">
      {t('common.loading')}
    </div>
  );
}

function PageTransition({ children }: { children: ReactNode }) {
  return (
    <div className="page-enter page-enter-active">
      {children}
    </div>
  );
}

function RootRedirect() {
  const { isAuthenticated, isRestoring, routeForActiveRole } = useWorkspace();
  if (isRestoring) {
    return <PageLoader />;
  }
  return <Navigate to={isAuthenticated ? routeForActiveRole() : '/login'} replace />;
}

function App() {
  return (
    <ErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <WorkspaceProvider>
          <ConfirmProvider>
            <Router>
              <Suspense fallback={<PageLoader />}>
                <Routes>
                  {/* Public Auth Portal */}
                  <Route path="/" element={<RootRedirect />} />
                  <Route path="/accueil" element={<PageTransition><Landing /></PageTransition>} />
              <Route path="/decouvrir" element={<Navigate to="/accueil" replace />} />
              <Route path="/login" element={<PageTransition><Login /></PageTransition>} />
              <Route path="/register-school" element={<PageTransition><RegisterSchool /></PageTransition>} />
              <Route path="/activate" element={<PageTransition><ActivateAccount /></PageTransition>} />
              <Route path="/policies" element={<PageTransition><LegalPolicies /></PageTransition>} />
              <Route path="/pricing" element={<Navigate to="/accueil" replace />} />
              <Route path="/verify/:code" element={<PageTransition><VerifyReportCard /></PageTransition>} />
              <Route path="/verify-document/:code" element={<PageTransition><VerifyOfficialDocument /></PageTransition>} />
              <Route path="/workspace/select" element={<PageTransition><WorkspaceSelect /></PageTransition>} />
              
              {/* Authenticated Workspace Scopes wrapped with Sidebar Layout */}
              <Route element={<AuthenticatedLayout />}>
                <Route path="/superadmin" element={<PageTransition><WorkspaceRoute role="system_admin"><SuperAdminDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/superadmin/users" element={<PageTransition><WorkspaceRoute role="system_admin"><SuperAdminDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/superadmin/broadcasts" element={<PageTransition><WorkspaceRoute role="system_admin"><SuperAdminDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/superadmin/contacts" element={<PageTransition><WorkspaceRoute role="system_admin"><SuperAdminDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/superadmin/audit" element={<PageTransition><WorkspaceRoute role="system_admin"><SuperAdminDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/director" element={<PageTransition><WorkspaceRoute role={['principal', 'secretary']}><DirectorDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/director/monthly-report" element={<PageTransition><WorkspaceRoute role={['principal', 'secretary']}><DirectorDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/director/fees" element={<PageTransition><WorkspaceRoute role={['principal', 'secretary']}><DirectorDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/director/documents" element={<PageTransition><WorkspaceRoute role={['principal', 'secretary']}><DirectorDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/director/vacations" element={<PageTransition><WorkspaceRoute role={['principal', 'secretary']}><DirectorDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/director/students" element={<PageTransition><WorkspaceRoute role={['principal', 'secretary']}><DirectorDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/director/classes" element={<PageTransition><WorkspaceRoute role={['principal', 'secretary']}><DirectorDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/director/schedule" element={<PageTransition><WorkspaceRoute role={['principal', 'secretary']}><DirectorDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/director/team" element={<PageTransition><WorkspaceRoute role={['principal', 'secretary']}><DirectorDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/director/report-cards" element={<PageTransition><WorkspaceRoute role={['principal', 'secretary']}><DirectorDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/director/audit-log" element={<PageTransition><WorkspaceRoute role={['principal', 'secretary']}><DirectorDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/director/announcements" element={<PageTransition><WorkspaceRoute role={['principal', 'secretary']}><DirectorDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/director/messages" element={<PageTransition><WorkspaceRoute role={['principal', 'secretary']}><DirectorDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/director/canteen" element={<PageTransition><WorkspaceRoute role={['principal', 'secretary']}><DirectorDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/director/transport" element={<PageTransition><WorkspaceRoute role={['principal', 'secretary']}><DirectorDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/teacher/dashboard" element={<PageTransition><WorkspaceRoute role="teacher"><TeacherDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/infirmary" element={<PageTransition><WorkspaceRoute role="nurse"><NurseDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/canteen" element={<PageTransition><WorkspaceRoute role="canteen"><CanteenDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/transport/driver" element={<PageTransition><WorkspaceRoute role="driver"><DriverDashboard /></WorkspaceRoute></PageTransition>} />
                <Route path="/parent/dashboard" element={<PageTransition><WorkspaceRoute role="parent"><ParentDashboard /></WorkspaceRoute></PageTransition>} />
              </Route>

              {/* Dedicated full-page Wasel Campus Hub */}
              <Route
                path="/campus"
                element={
                  <PageTransition>
                    <WorkspaceRoute role={['system_admin', 'principal', 'secretary', 'teacher', 'parent']}>
                      <CampusHub />
                    </WorkspaceRoute>
                  </PageTransition>
                }
              />

              {/* Fallback */}
              <Route path="*" element={<Navigate to="/login" replace />} />
            </Routes>
          </Suspense>
        </Router>
      </ConfirmProvider>
    </WorkspaceProvider>
  </QueryClientProvider>
</ErrorBoundary>
  );
}

export default App;
