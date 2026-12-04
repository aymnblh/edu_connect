import { useEffect, useState } from 'react';
import { NavLink, useLocation, useNavigate } from 'react-router-dom';
import { 
  ChevronLeft, 
  ChevronRight, 
  LayoutDashboard, 
  ShieldCheck, 
  FileText, 
  LogOut, 
  KeyRound,
  MonitorSmartphone,
  Fingerprint,
  ScrollText,
  BookOpen,
  HeartHandshake,
  Users,
  GraduationCap,
  UserPlus,
  Megaphone,
  CalendarRange,
  HeartPulse,
  Bus,
  Utensils,
  Wallet,
  Sparkles,
  X
} from 'lucide-react';
import { useWorkspace } from '../contexts/useWorkspace';
import { logoutSession } from '../lib/api';
import { useSchoolBranding } from '../lib/branding';
import { useLocale } from '../lib/i18n';
import { decodeJwtPayload, readWorkspaceSessionItem } from '../lib/workspace';
import BiometricLockModal from './BiometricLockModal';
import ChangePasswordModal from './ChangePasswordModal';
import DevicesModal from './DevicesModal';
import InstallAppButton from './InstallAppButton';
import LocaleSwitcher from './LocaleSwitcher';
import WorkspaceSwitcher from './WorkspaceSwitcher';

interface SidebarProps {
  sidebarOpen?: boolean;
  setSidebarOpen?: (open: boolean) => void;
}

export default function Sidebar({ sidebarOpen, setSidebarOpen }: SidebarProps) {
  const [collapsed, setCollapsed] = useState(false);
  const [passwordModalOpen, setPasswordModalOpen] = useState(false);
  const [devicesModalOpen, setDevicesModalOpen] = useState(false);
  const [biometricModalOpen, setBiometricModalOpen] = useState(false);

  useEffect(() => {
    const mobile = window.matchMedia('(max-width: 768px)');
    const expandOnMobile = () => {
      if (mobile.matches) setCollapsed(false);
    };
    expandOnMobile();
    mobile.addEventListener('change', expandOnMobile);
    return () => mobile.removeEventListener('change', expandOnMobile);
  }, []);

  const navigate = useNavigate();
  const location = useLocation();
  const { activeRole } = useWorkspace();
  const { t } = useLocale();
  const branding = useSchoolBranding(activeRole === 'principal' || activeRole === 'secretary').data;
  const user = (() => {
    const raw = readWorkspaceSessionItem('user');
    if (!raw) return null;
    try {
      return JSON.parse(raw) as { name?: string; is_demo?: boolean } | null;
    } catch {
      return null;
    }
  })();
  const isDemo = Boolean(user?.is_demo || decodeJwtPayload(readWorkspaceSessionItem('access_token'))?.demo);

  const handleLogout = async () => {
    await logoutSession();
    navigate('/login');
  };

  const getLinks = () => {
    switch (activeRole) {
      case 'system_admin':
        return [
          { to: '/superadmin', label: t('nav.schoolManagement'), icon: ShieldCheck },
          { to: '/superadmin/users', label: t('nav.superAdminUsers'), icon: Users },
          { to: '/superadmin/broadcasts', label: t('nav.superAdminBroadcasts'), icon: Megaphone },
          { to: '/campus', label: t('nav.campusHub'), icon: Sparkles },
          { to: '/superadmin/audit', label: t('nav.auditLog'), icon: ScrollText },
          { to: '/policies', label: t('nav.legal'), icon: FileText },
        ];
      case 'principal':
      case 'secretary': {
        const items = [
          { to: '/director', label: t('nav.directorOverview'), icon: LayoutDashboard },
          { to: '/director/monthly-report', label: t('nav.monthlyReport'), icon: CalendarRange },
          { to: '/director/students', label: t('nav.studentsParents'), icon: Users },
          { to: '/director/classes', label: t('nav.classesCourses'), icon: GraduationCap },
          { to: '/director/schedule', label: t('nav.schedule'), icon: CalendarRange },
          { to: '/director/fees', label: t('nav.fees'), icon: Wallet },
          ...(branding?.modules?.canteen ? [{ to: '/director/canteen', label: t('nav.canteen'), icon: Utensils }] : []),
          ...(branding?.modules?.transport ? [{ to: '/director/transport', label: t('nav.transport'), icon: Bus }] : []),
          { to: '/director/team', label: t('nav.teamTeachers'), icon: UserPlus },
          { to: '/director/report-cards', label: t('nav.reportCards'), icon: FileText },
          { to: '/director/announcements', label: t('nav.announcements'), icon: Megaphone },
          { to: '/campus', label: t('nav.campusHub'), icon: Sparkles },
          { to: '/director/audit-log', label: t('nav.auditLog'), icon: ScrollText },
          { to: '/policies', label: t('nav.legal'), icon: FileText },
        ];
        return items;
      }
      case 'teacher':
        return [
          { to: '/teacher/dashboard', label: t('nav.teacherClass'), icon: BookOpen },
          { to: '/campus', label: t('nav.campusHub'), icon: Sparkles },
          { to: '/policies', label: t('nav.legal'), icon: FileText },
        ];
      case 'nurse':
        return [
          { to: '/infirmary', label: t('nav.infirmary'), icon: HeartPulse },
          { to: '/policies', label: t('nav.legal'), icon: FileText },
        ];
      case 'canteen':
        return [
          { to: '/canteen', label: t('nav.canteen'), icon: Utensils },
          { to: '/policies', label: t('nav.legal'), icon: FileText },
        ];
      case 'driver':
        return [
          { to: '/transport/driver', label: t('nav.transport'), icon: Bus },
          { to: '/policies', label: t('nav.legal'), icon: FileText },
        ];
      case 'parent':
        return [
          { to: '/parent/dashboard', label: t('nav.parentSpace'), icon: HeartHandshake },
          { to: '/campus', label: t('nav.campusHub'), icon: Sparkles },
          { to: '/policies', label: t('nav.legal'), icon: FileText },
        ];
      default:
        return [{ to: '/policies', label: t('nav.legal'), icon: FileText }];
    }
  };

  const links = getLinks();
  const userInitial = user?.name ? user.name.charAt(0).toUpperCase() : 'U';
  const currentPath = `${location.pathname}${location.search}${location.hash}`;

  const handleNavClick = () => {
    if (setSidebarOpen) setSidebarOpen(false);
  };

  return (
    <aside id="app-sidebar" className={`premium-sidebar ${collapsed ? 'premium-sidebar-collapsed' : ''} ${sidebarOpen ? 'sidebar-open' : ''}`}>
      {/* Header / Brand */}
      <div className={`sidebar-header ${collapsed ? 'sidebar-header--collapsed' : 'sidebar-header--expanded'}`}>
        <div className="sidebar-brand">
          <div className="sidebar-brand-icon">
            <img src="/wasel-edu-logo.png" alt="" aria-hidden="true" />
          </div>
          {!collapsed && (
            <span className="sidebar-brand-text">
              {t('common.appName')}
            </span>
          )}
        </div>
        <button
          type="button"
          className="sidebar-close-btn"
          data-sidebar-close
          onClick={() => setSidebarOpen?.(false)}
          aria-label={t('layout.closeMenu')}
        >
          <X size={19} />
        </button>
        {!collapsed && (
          <button 
            type="button"
            onClick={() => setCollapsed(true)}
            className="sidebar-toggle-btn"
            aria-label={t('sidebar.collapse')}
            aria-expanded="true"
          >
            <ChevronLeft size={18} />
          </button>
        )}
        {collapsed && (
          <button 
            type="button"
            onClick={() => setCollapsed(false)}
            className="sidebar-expand-btn"
            aria-label={t('sidebar.expand')}
            aria-expanded="false"
          >
            <ChevronRight size={14} />
          </button>
        )}
      </div>

      {/* Navigation Links */}
      <nav aria-label={t('nav.main')} className="sidebar-links">
        {links.map((link) => {
          const Icon = link.icon;
          return (
            <NavLink
              key={link.to}
              to={link.to}
              end={link.to === '/superadmin' || link.to === '/director'}
              state={link.to === '/policies' ? { from: currentPath } : undefined}
              className={({ isActive }) => `sidebar-link ${isActive ? 'sidebar-link-active' : ''}`}
              title={collapsed ? link.label : undefined}
              onClick={handleNavClick}
            >
              <Icon size={20} className="sidebar-link-icon" />
              {!collapsed && <span>{link.label}</span>}
            </NavLink>
          );
        })}
      </nav>

      {/* Workspace Switcher Component & User Section */}
      <div className="sidebar-footer sidebar-footer-stack">
        {/* Switcher */}
        {!collapsed && (
          <div className="sidebar-workspace-block">
            <span className="sidebar-section-label">
              {t('sidebar.activeRole')}
            </span>
            <WorkspaceSwitcher onNavigate={() => setSidebarOpen?.(false)} />
            <LocaleSwitcher />
          </div>
        )}

        <InstallAppButton variant="sidebar" collapsed={collapsed} onAfterClick={handleNavClick} />

        {/* User Card */}
        <div className={`sidebar-user-card ${collapsed ? 'sidebar-user-card--collapsed' : ''}`}>
          <div className="sidebar-user-main">
            <div className="sidebar-user-avatar">
              {userInitial}
            </div>
            {!collapsed && (
              <div className="sidebar-user-meta">
                <div className="sidebar-user-name">
                  {user?.name || t('sidebar.userFallback')}
                </div>
                <div className="sidebar-user-role">
                  {activeRole ? t(`role.${activeRole}`) : ''}
                </div>
              </div>
            )}
          </div>
          {!collapsed && !isDemo && (
            <button
              type="button"
              onClick={() => setBiometricModalOpen(true)}
              className="logout-btn"
              title={t('biometric.modalTitle')}
              aria-label={t('biometric.modalTitle')}
            >
              <Fingerprint size={16} />
            </button>
          )}
          {!collapsed && (
            <button
              type="button"
              onClick={() => setDevicesModalOpen(true)}
              className="logout-btn"
              title={t('devices.title')}
              aria-label={t('devices.title')}
            >
              <MonitorSmartphone size={16} />
            </button>
          )}
          {!collapsed && (
            <button
              type="button"
              onClick={() => setPasswordModalOpen(true)}
              className="logout-btn"
              title={t('password.changeTitle')}
              aria-label={t('password.changeTitle')}
            >
              <KeyRound size={16} />
            </button>
          )}
          {!collapsed && (
            <button
              type="button"
              onClick={handleLogout}
              className="logout-btn"
              title={t('sidebar.logout')}
              aria-label={t('sidebar.logout')}
            >
              <LogOut size={16} />
            </button>
          )}
          {collapsed && (
            <button
              type="button"
              onClick={handleLogout}
              className="logout-btn"
              title={t('sidebar.logout')}
              aria-label={t('sidebar.logout')}
            >
              <LogOut size={16} />
            </button>
          )}
        </div>
      </div>
      {passwordModalOpen && <ChangePasswordModal onClose={() => setPasswordModalOpen(false)} />}
      {devicesModalOpen && <DevicesModal onClose={() => setDevicesModalOpen(false)} />}
      {biometricModalOpen && <BiometricLockModal onClose={() => setBiometricModalOpen(false)} />}
    </aside>
  );
}
