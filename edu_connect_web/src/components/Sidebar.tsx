import { useEffect, useRef, useState } from 'react';
import { NavLink, useLocation, useNavigate } from 'react-router-dom';
import {
  BookOpen,
  Bus,
  Calculator,
  CalendarRange,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  FileBadge2,
  FileText,
  Fingerprint,
  GraduationCap,
  HeartHandshake,
  HeartPulse,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Mail,
  Megaphone,
  MessageSquare,
  MonitorSmartphone,
  ScrollText,
  Settings2,
  ShieldCheck,
  Sparkles,
  UserPlus,
  Users,
  Utensils,
  Wallet,
  X,
  type LucideIcon,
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

type SidebarIconTone = 'teal' | 'indigo' | 'amber' | 'rose' | 'emerald' | 'violet';

interface SidebarLinkItem {
  to: string;
  label: string;
  icon: LucideIcon;
  tone?: SidebarIconTone;
}

interface SidebarGroup {
  id: string;
  label?: string;
  items: SidebarLinkItem[];
}

export default function Sidebar({ sidebarOpen, setSidebarOpen }: SidebarProps) {
  const [collapsed, setCollapsed] = useState(false);
  const [accountMenuOpen, setAccountMenuOpen] = useState(false);
  const [closedGroups, setClosedGroups] = useState<Record<string, boolean>>({});
  const [passwordModalOpen, setPasswordModalOpen] = useState(false);
  const [devicesModalOpen, setDevicesModalOpen] = useState(false);
  const [biometricModalOpen, setBiometricModalOpen] = useState(false);
  const accountMenuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const mobile = window.matchMedia('(max-width: 768px)');
    const expandOnMobile = () => {
      if (mobile.matches) setCollapsed(false);
    };
    expandOnMobile();
    mobile.addEventListener('change', expandOnMobile);
    return () => mobile.removeEventListener('change', expandOnMobile);
  }, []);

  useEffect(() => {
    if (!accountMenuOpen) return;
    const handlePointerDown = (event: PointerEvent) => {
      if (accountMenuRef.current && !accountMenuRef.current.contains(event.target as Node)) {
        setAccountMenuOpen(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setAccountMenuOpen(false);
    };
    document.addEventListener('pointerdown', handlePointerDown);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('pointerdown', handlePointerDown);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [accountMenuOpen]);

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
    setAccountMenuOpen(false);
    await logoutSession();
    navigate('/login');
  };

  const getGroups = (): SidebarGroup[] => {
    switch (activeRole) {
      case 'system_admin':
        return [
          {
            id: 'superadmin',
            items: [
              { to: '/superadmin', label: t('nav.schoolManagement'), icon: ShieldCheck, tone: 'teal' },
              { to: '/superadmin/users', label: t('nav.superAdminUsers'), icon: Users, tone: 'indigo' },
              { to: '/superadmin/broadcasts', label: t('nav.superAdminBroadcasts'), icon: Megaphone, tone: 'rose' },
              { to: '/superadmin/contacts', label: t('nav.superAdminContacts'), icon: Mail, tone: 'teal' },
              { to: '/campus', label: t('nav.campusHub'), icon: Sparkles, tone: 'violet' },
              { to: '/superadmin/audit', label: t('nav.auditLog'), icon: ScrollText, tone: 'amber' },
              { to: '/policies', label: t('nav.legal'), icon: FileText, tone: 'emerald' },
            ],
          },
        ];
      case 'principal':
      case 'secretary': {
        const steering: SidebarGroup = {
          id: 'steering',
          label: t('nav.group.steering'),
          items: [
            { to: '/director', label: t('nav.directorOverview'), icon: LayoutDashboard, tone: 'teal' },
            { to: '/director/monthly-report', label: t('nav.monthlyReport'), icon: CalendarRange, tone: 'indigo' },
            { to: '/director/audit-log', label: t('nav.auditLog'), icon: ScrollText, tone: 'amber' },
          ],
        };
        const academics: SidebarGroup = {
          id: 'academics',
          label: t('nav.group.academics'),
          items: [
            { to: '/director/students', label: t('nav.studentsParents'), icon: Users, tone: 'emerald' },
            { to: '/director/classes', label: t('nav.classesCourses'), icon: GraduationCap, tone: 'indigo' },
            { to: '/director/schedule', label: t('nav.schedule'), icon: CalendarRange, tone: 'violet' },
            { to: '/director/report-cards', label: t('nav.reportCards'), icon: FileText, tone: 'indigo' },
            { to: '/director/documents', label: t('nav.officialDocuments'), icon: FileBadge2, tone: 'teal' },
          ],
        };
        const financeHr: SidebarGroup = {
          id: 'finance',
          label: t('nav.group.financeHr'),
          items: [
            { to: '/director/fees', label: t('nav.fees'), icon: Wallet, tone: 'amber' },
            { to: '/director/vacations', label: t('nav.vacations'), icon: Calculator, tone: 'amber' },
            { to: '/director/team', label: t('nav.teamTeachers'), icon: UserPlus, tone: 'emerald' },
          ],
        };
        const life: SidebarGroup = {
          id: 'life',
          label: t('nav.group.life'),
          items: [
            { to: '/director/announcements', label: t('nav.announcements'), icon: Megaphone, tone: 'rose' },
            { to: '/director/messages', label: t('director.tab.messages'), icon: MessageSquare, tone: 'violet' },
            { to: '/campus', label: t('nav.campusHub'), icon: Sparkles, tone: 'violet' },
            ...(branding?.modules?.canteen ? [{ to: '/director/canteen', label: t('nav.canteen'), icon: Utensils, tone: 'amber' as const }] : []),
            ...(branding?.modules?.transport ? [{ to: '/director/transport', label: t('nav.transport'), icon: Bus, tone: 'emerald' as const }] : []),
          ],
        };
        const legal: SidebarGroup = {
          id: 'legal',
          items: [{ to: '/policies', label: t('nav.legal'), icon: FileText, tone: 'teal' }],
        };
        return activeRole === 'secretary'
          ? [academics, financeHr, life, steering, legal]
          : [steering, academics, financeHr, life, legal];
      }
      case 'teacher':
        return [
          {
            id: 'teacher',
            items: [
              { to: '/teacher/dashboard', label: t('nav.teacherClass'), icon: BookOpen, tone: 'indigo' },
              { to: '/campus', label: t('nav.campusHub'), icon: Sparkles, tone: 'violet' },
              { to: '/policies', label: t('nav.legal'), icon: FileText, tone: 'teal' },
            ],
          },
        ];
      case 'nurse':
        return [
          {
            id: 'nurse',
            items: [
              { to: '/infirmary', label: t('nav.infirmary'), icon: HeartPulse, tone: 'rose' },
              { to: '/policies', label: t('nav.legal'), icon: FileText, tone: 'teal' },
            ],
          },
        ];
      case 'canteen':
        return [
          {
            id: 'canteen',
            items: [
              { to: '/canteen', label: t('nav.canteen'), icon: Utensils, tone: 'amber' },
              { to: '/policies', label: t('nav.legal'), icon: FileText, tone: 'teal' },
            ],
          },
        ];
      case 'driver':
        return [
          {
            id: 'driver',
            items: [
              { to: '/transport/driver', label: t('nav.transport'), icon: Bus, tone: 'emerald' },
              { to: '/policies', label: t('nav.legal'), icon: FileText, tone: 'teal' },
            ],
          },
        ];
      case 'parent':
        return [
          {
            id: 'parent',
            items: [
              { to: '/parent/dashboard', label: t('nav.parentSpace'), icon: HeartHandshake, tone: 'rose' },
              { to: '/campus', label: t('nav.campusHub'), icon: Sparkles, tone: 'violet' },
              { to: '/policies', label: t('nav.legal'), icon: FileText, tone: 'teal' },
            ],
          },
        ];
      default:
        return [{ id: 'default', items: [{ to: '/policies', label: t('nav.legal'), icon: FileText }] }];
    }
  };

  const groups = getGroups();
  const userInitial = user?.name ? user.name.charAt(0).toUpperCase() : 'U';
  const currentPath = `${location.pathname}${location.search}${location.hash}`;

  const handleNavClick = () => {
    if (setSidebarOpen) setSidebarOpen(false);
  };

  const groupContainsActive = (group: SidebarGroup) =>
    group.items.some((item) =>
      item.to === '/director' || item.to === '/superadmin'
        ? location.pathname === item.to
        : location.pathname.startsWith(item.to),
    );

  const isGroupExpanded = (group: SidebarGroup) => {
    if (collapsed || !group.label) return true;
    if (groupContainsActive(group) && closedGroups[group.id] === undefined) return true;
    return !closedGroups[group.id];
  };

  const toggleGroup = (groupId: string, currentlyOpen: boolean) => {
    setClosedGroups((current) => ({ ...current, [groupId]: currentlyOpen }));
  };

  return (
    <aside id="app-sidebar" className={`premium-sidebar ${collapsed ? 'premium-sidebar-collapsed' : ''} ${sidebarOpen ? 'sidebar-open' : ''}`}>
      {/* Header / Brand */}
      <div className={`sidebar-header ${collapsed ? 'sidebar-header--collapsed' : 'sidebar-header--expanded'}`}>
        <div className="sidebar-brand">
          <div className="sidebar-brand-icon">
            <img src="/wasel-edu-mark.svg" alt="" aria-hidden="true" />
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

      {/* Grouped Navigation Links */}
      <nav aria-label={t('nav.main')} className="sidebar-links">
        {groups.map((group) => {
          const expanded = isGroupExpanded(group);
          return (
            <div key={group.id} className="sidebar-nav-group">
              {!collapsed && group.label && (
                <button
                  type="button"
                  className="sidebar-group-toggle"
                  aria-expanded={expanded}
                  onClick={() => toggleGroup(group.id, expanded)}
                >
                  <span>{group.label}</span>
                  <ChevronDown
                    size={13}
                    className={`sidebar-group-chevron ${expanded ? 'sidebar-group-chevron--open' : ''}`}
                    aria-hidden="true"
                  />
                </button>
              )}
              {expanded &&
                group.items.map((link) => {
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
                      <span className={`sidebar-link-icon-wrap ${link.tone ? `sidebar-link-icon-wrap--${link.tone}` : ''}`} aria-hidden="true">
                        <Icon size={17} className="sidebar-link-icon" />
                      </span>
                      {!collapsed && <span>{link.label}</span>}
                    </NavLink>
                  );
                })}
            </div>
          );
        })}
      </nav>

      {/* Streamlined User & Account Menu Footer */}
      <div className="sidebar-footer sidebar-footer-stack" ref={accountMenuRef}>
        {accountMenuOpen && !collapsed && (
          <div className="sidebar-account-popover" role="menu" aria-label={t('sidebar.accountMenu')}>
            <div className="sidebar-account-section">
              <span className="sidebar-section-label">{t('sidebar.activeRole')}</span>
              <WorkspaceSwitcher
                onNavigate={() => {
                  setAccountMenuOpen(false);
                  setSidebarOpen?.(false);
                }}
              />
              <LocaleSwitcher />
            </div>

            <div className="sidebar-account-actions">
              {!isDemo && (
                <button
                  type="button"
                  role="menuitem"
                  className="sidebar-account-item"
                  onClick={() => {
                    setAccountMenuOpen(false);
                    setBiometricModalOpen(true);
                  }}
                >
                  <Fingerprint size={15} /> {t('biometric.modalTitle')}
                </button>
              )}
              <button
                type="button"
                role="menuitem"
                className="sidebar-account-item"
                onClick={() => {
                  setAccountMenuOpen(false);
                  setDevicesModalOpen(true);
                }}
              >
                <MonitorSmartphone size={15} /> {t('devices.title')}
              </button>
              <button
                type="button"
                role="menuitem"
                className="sidebar-account-item"
                onClick={() => {
                  setAccountMenuOpen(false);
                  setPasswordModalOpen(true);
                }}
              >
                <KeyRound size={15} /> {t('password.changeTitle')}
              </button>
            </div>

            <InstallAppButton
              variant="sidebar"
              collapsed={false}
              onAfterClick={() => {
                setAccountMenuOpen(false);
                handleNavClick();
              }}
            />
          </div>
        )}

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
          {!collapsed && (
            <button
              type="button"
              onClick={() => setAccountMenuOpen((open) => !open)}
              className={`logout-btn ${accountMenuOpen ? 'logout-btn--active' : ''}`}
              title={t('sidebar.accountMenu')}
              aria-label={t('sidebar.accountMenu')}
              aria-haspopup="menu"
              aria-expanded={accountMenuOpen}
            >
              <Settings2 size={16} />
            </button>
          )}
          <button
            type="button"
            onClick={handleLogout}
            className="logout-btn"
            title={t('sidebar.logout')}
            aria-label={t('sidebar.logout')}
          >
            <LogOut size={16} />
          </button>
        </div>
      </div>
      {passwordModalOpen && <ChangePasswordModal onClose={() => setPasswordModalOpen(false)} />}
      {devicesModalOpen && <DevicesModal onClose={() => setDevicesModalOpen(false)} />}
      {biometricModalOpen && <BiometricLockModal onClose={() => setBiometricModalOpen(false)} />}
    </aside>
  );
}
