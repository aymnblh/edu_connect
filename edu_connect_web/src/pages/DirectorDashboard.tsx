import { Suspense, lazy, useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { useLocation, useNavigate } from 'react-router-dom';
import {
  Activity,
  ArrowRight,
  BarChart3,
  BookOpen,
  Bus,
  Calculator,
  CalendarRange,
  FileBadge2,
  FileText,
  GraduationCap,
  Megaphone,
  MessageSquare,
  Plus,
  QrCode,
  ScrollText,
  Search,
  Sparkles,
  UserPlus,
  Users,
  Utensils,
  Wallet,
  type LucideIcon,
} from 'lucide-react';
import DirectorInsightsPanel from '../components/DirectorInsightsPanel';
import { StudentFileModal, TeacherHistoryModal } from '../components/DirectorRecordsPanels';
import HeaderDropdownMenu, { type HeaderDropdownItem } from '../components/HeaderDropdownMenu';
import QuickCommandPalette, { type QuickNavCommand } from '../components/QuickCommandPalette';
import ReferralCard from '../components/ReferralCard';
import SetupChecklist, { ParentCodesSheet } from '../components/SetupChecklist';
import { useConfirm } from '../components/confirmContextValue';
import DirectorOverviewTab from '../components/director/DirectorOverviewTab';
import type {
  DirectorTab,
  SchoolClass,
  StaffMember,
  Student,
  Toast,
  ToastType,
} from '../components/director/types';
import { useWorkspace } from '../contexts/useWorkspace';
import { api } from '../lib/api';
import { useSchoolBranding } from '../lib/branding';
import { copyTextToClipboard, getApiErrorMessage, todayInAlgiers } from '../lib/formatters';
import { useLocale } from '../lib/i18n';
import { readWorkspaceSessionItem } from '../lib/workspace';

const AnnouncementsPanel = lazy(() => import('../components/AnnouncementsPanel'));
const AuditLogPanel = lazy(() => import('../components/AuditLogPanel'));
const CanteenAdminPanel = lazy(() => import('../components/CanteenAdminPanel'));
const DirectMessagingPanel = lazy(() => import('../components/DirectMessagingPanel'));
const FeesPanel = lazy(() => import('../components/FeesPanel'));
const MonthlyReportPanel = lazy(() => import('../components/MonthlyReportPanel'));
const OfficialDocumentsAdminPanel = lazy(() => import('../components/OfficialDocumentsAdminPanel'));
const ReportCardsAdminPanel = lazy(() => import('../components/ReportCardsAdminPanel'));
const TransportAdminPanel = lazy(() => import('../components/TransportAdminPanel'));
const VacationsAdminPanel = lazy(() => import('../components/VacationsAdminPanel'));
const DirectorClassesTab = lazy(() => import('../components/director/DirectorClassesTab'));
const DirectorSchedulePanel = lazy(() => import('../components/schedule/DirectorSchedulePanel'));
const DirectorStudentsTab = lazy(() => import('../components/director/DirectorStudentsTab'));
const DirectorTeamTab = lazy(() => import('../components/director/DirectorTeamTab'));

let toastId = 0;

const tabMeta: Record<DirectorTab, { labelKey: string; icon: LucideIcon }> = {
  overview: { labelKey: 'director.tab.overview', icon: Activity },
  monthly: { labelKey: 'director.tab.monthly', icon: CalendarRange },
  students: { labelKey: 'director.tab.students', icon: Users },
  classes: { labelKey: 'director.tab.classes', icon: BookOpen },
  schedule: { labelKey: 'director.tab.schedule', icon: CalendarRange },
  fees: { labelKey: 'director.tab.fees', icon: Wallet },
  documents: { labelKey: 'director.tab.documents', icon: FileBadge2 },
  vacations: { labelKey: 'director.tab.vacations', icon: Calculator },
  canteen: { labelKey: 'nav.canteen', icon: Utensils },
  transport: { labelKey: 'nav.transport', icon: Bus },
  team: { labelKey: 'director.tab.team', icon: UserPlus },
  reports: { labelKey: 'director.tab.reports', icon: FileText },
  announcements: { labelKey: 'director.tab.announcements', icon: Megaphone },
  journal: { labelKey: 'director.tab.journal', icon: ScrollText },
  messages: { labelKey: 'director.tab.messages', icon: MessageSquare },
};

const emptyStudents: Student[] = [];
const emptyClasses: SchoolClass[] = [];
const emptyStaffMembers: StaffMember[] = [];

function readCurrentSchoolId(): string {
  const raw = readWorkspaceSessionItem('user');
  if (!raw) return '';
  try {
    const user = JSON.parse(raw) as { school_id?: unknown };
    return typeof user.school_id === 'string' ? user.school_id : '';
  } catch {
    return '';
  }
}

function readCurrentUserRole(): string {
  const activeRole = readWorkspaceSessionItem('active_workspace_role');
  if (activeRole) return activeRole;

  const raw = readWorkspaceSessionItem('user');
  if (!raw) return '';
  try {
    const user = JSON.parse(raw) as { role?: unknown };
    return typeof user.role === 'string' ? user.role : '';
  } catch {
    return '';
  }
}

function tabFromPath(pathname: string): DirectorTab {
  if (pathname.includes('/director/monthly-report')) return 'monthly';
  if (pathname.includes('/director/fees')) return 'fees';
  if (pathname.includes('/director/documents')) return 'documents';
  if (pathname.includes('/director/vacations')) return 'vacations';
  if (pathname.includes('/director/canteen')) return 'canteen';
  if (pathname.includes('/director/transport')) return 'transport';
  if (pathname.includes('/director/students')) return 'students';
  if (pathname.includes('/director/classes')) return 'classes';
  if (pathname.includes('/director/schedule')) return 'schedule';
  if (pathname.includes('/director/team')) return 'team';
  if (pathname.includes('/director/report-cards')) return 'reports';
  if (pathname.includes('/director/announcements')) return 'announcements';
  if (pathname.includes('/director/audit-log')) return 'journal';
  if (pathname.includes('/director/messages')) return 'messages';
  return 'overview';
}

export default function DirectorDashboard() {
  const { t } = useLocale();
  const { confirm } = useConfirm();
  const { activeRole } = useWorkspace();
  const navigate = useNavigate();
  const location = useLocation();
  const activeTab = tabFromPath(location.pathname);
  const schoolId = useMemo(() => readCurrentSchoolId(), []);
  const currentUserRole = activeRole ?? readCurrentUserRole();
  const schoolBranding = useSchoolBranding().data;

  const [toasts, setToasts] = useState<Toast[]>([]);
  const [overviewView, setOverviewView] = useState<'today' | 'insights'>('today');
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [fileStudentId, setFileStudentId] = useState<string | null>(null);
  const [codesSheetOpen, setCodesSheetOpen] = useState(false);
  const [historyTeacherId, setHistoryTeacherId] = useState<string | null>(null);

  const currentMonth = useMemo(() => todayInAlgiers().slice(0, 7), []);
  const preselectedStudentId = useMemo(
    () => new URLSearchParams(location.search).get('student'),
    [location.search],
  );

  useEffect(() => {
    const handleGlobalKeyDown = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        setPaletteOpen((open) => !open);
      }
    };
    window.addEventListener('keydown', handleGlobalKeyDown);
    return () => window.removeEventListener('keydown', handleGlobalKeyDown);
  }, []);

  const pendingDocsQuery = useQuery<Array<{ status: string }>>({
    queryKey: ['official-documents'],
    staleTime: 60_000,
    retry: false,
    queryFn: async () => (await api.get('/documents/')).data,
  });

  const pendingVacationsQuery = useQuery<{ totals?: { pending_sessions?: number } }>({
    queryKey: ['vacations-summary', currentMonth],
    staleTime: 60_000,
    retry: false,
    queryFn: async () => (await api.get('/vacations/summary', { params: { month: currentMonth } })).data,
  });

  const pendingDocumentsCount = useMemo(
    () => (pendingDocsQuery.data ?? []).filter((doc) => doc.status === 'requested').length,
    [pendingDocsQuery.data],
  );
  const pendingVacationsCount = pendingVacationsQuery.data?.totals?.pending_sessions ?? 0;

  const addToast = (message: string, type: ToastType = 'success') => {
    const id = ++toastId;
    setToasts((current) => [...current, { id, message, type }]);
    window.setTimeout(() => {
      setToasts((current) =>
        current.map((toast) => (toast.id === id ? { ...toast, exiting: true } : toast)),
      );
      window.setTimeout(() => {
        setToasts((current) => current.filter((toast) => toast.id !== id));
      }, 250);
    }, 3500);
  };

  const copyText = async (value: string, successMessage: string) => {
    const copied = await copyTextToClipboard(value);
    addToast(copied ? successMessage : t('director.toast.clipboardBlocked'), copied ? 'success' : 'error');
    return copied;
  };

  const studentsQuery = useQuery<Student[]>({
    queryKey: ['director-students'],
    enabled: activeTab === 'students' || activeTab === 'classes' || activeTab === 'documents',
    queryFn: async () => {
      const res = await api.get('/admin/students', { params: { include_archived: true } });
      return res.data;
    },
  });

  const classesQuery = useQuery<SchoolClass[]>({
    queryKey: ['director-classes'],
    enabled:
      activeTab === 'classes' ||
      activeTab === 'schedule' ||
      activeTab === 'vacations' ||
      activeTab === 'announcements' ||
      activeTab === 'reports' ||
      activeTab === 'messages',
    queryFn: async () => {
      const res = await api.get('/classes/');
      return res.data;
    },
  });

  const staffQuery = useQuery<StaffMember[]>({
    queryKey: ['director-staff'],
    enabled: activeTab === 'team' || activeTab === 'journal' || activeTab === 'vacations',
    queryFn: async () => {
      const res = await api.get('/admin/staff');
      return res.data;
    },
  });

  const signOutMutation = useMutation({
    mutationFn: async (userId: string) => api.post(`/admin/users/${userId}/sign-out`),
    onSuccess: () => addToast(t('director.toast.signedOut'), 'success'),
    onError: (error) => addToast(getApiErrorMessage(error), 'error'),
  });

  const signOutUser = (userId: string, name: string) => {
    void confirm({ message: t('director.signOutConfirm', { name }), danger: true }).then((ok) => {
      if (ok) signOutMutation.mutate(userId);
    });
  };

  const students = studentsQuery.data ?? emptyStudents;
  const classes = classesQuery.data ?? emptyClasses;
  const staffMembers = staffQuery.data ?? emptyStaffMembers;
  const activeStudents = useMemo(
    () => students.filter((student) => !student.archived_at),
    [students],
  );

  const ActiveIcon = tabMeta[activeTab].icon;

  const steeringItems: HeaderDropdownItem[] = [
    {
      id: 'overview',
      label: t('director.tab.overview'),
      icon: Activity,
      active: activeTab === 'overview',
      onSelect: () => navigate('/director'),
    },
    {
      id: 'monthly',
      label: t('director.tab.monthly'),
      icon: CalendarRange,
      active: activeTab === 'monthly',
      onSelect: () => navigate('/director/monthly-report'),
    },
    {
      id: 'journal',
      label: t('director.tab.journal'),
      icon: ScrollText,
      active: activeTab === 'journal',
      onSelect: () => navigate('/director/audit-log'),
    },
  ];

  const academicItems: HeaderDropdownItem[] = [
    {
      id: 'students',
      label: t('director.tab.students'),
      icon: Users,
      active: activeTab === 'students',
      onSelect: () => navigate('/director/students'),
    },
    {
      id: 'classes',
      label: t('director.tab.classes'),
      icon: BookOpen,
      active: activeTab === 'classes',
      onSelect: () => navigate('/director/classes'),
    },
    {
      id: 'schedule',
      label: t('director.tab.schedule'),
      icon: CalendarRange,
      active: activeTab === 'schedule',
      onSelect: () => navigate('/director/schedule'),
    },
    {
      id: 'reports',
      label: t('director.tab.reports'),
      icon: FileText,
      active: activeTab === 'reports',
      onSelect: () => navigate('/director/report-cards'),
    },
    {
      id: 'documents',
      label: t('director.tab.documents'),
      icon: FileBadge2,
      active: activeTab === 'documents',
      badge: pendingDocumentsCount || undefined,
      onSelect: () => navigate('/director/documents'),
    },
  ];

  const financeHrItems: HeaderDropdownItem[] = [
    {
      id: 'fees',
      label: t('director.tab.fees'),
      icon: Wallet,
      active: activeTab === 'fees',
      onSelect: () => navigate('/director/fees'),
    },
    {
      id: 'vacations',
      label: t('director.tab.vacations'),
      icon: Calculator,
      active: activeTab === 'vacations',
      badge: pendingVacationsCount || undefined,
      onSelect: () => navigate('/director/vacations'),
    },
    {
      id: 'team',
      label: t('director.tab.team'),
      icon: UserPlus,
      active: activeTab === 'team',
      onSelect: () => navigate('/director/team'),
    },
  ];

  const lifeItems: HeaderDropdownItem[] = [
    {
      id: 'announcements',
      label: t('director.tab.announcements'),
      icon: Megaphone,
      active: activeTab === 'announcements',
      onSelect: () => navigate('/director/announcements'),
    },
    {
      id: 'messages',
      label: t('director.tab.messages'),
      icon: MessageSquare,
      active: activeTab === 'messages',
      onSelect: () => navigate('/director/messages'),
    },
    {
      id: 'campus',
      label: t('nav.campusHub'),
      icon: Sparkles,
      active: false,
      onSelect: () => navigate('/campus'),
    },
    ...(schoolBranding?.modules?.canteen
      ? [
          {
            id: 'canteen',
            label: t('nav.canteen'),
            icon: Utensils,
            active: activeTab === 'canteen',
            onSelect: () => navigate('/director/canteen'),
          },
        ]
      : []),
    ...(schoolBranding?.modules?.transport
      ? [
          {
            id: 'transport',
            label: t('nav.transport'),
            icon: Bus,
            active: activeTab === 'transport',
            onSelect: () => navigate('/director/transport'),
          },
        ]
      : []),
  ];

  const quickActionItems: HeaderDropdownItem[] = [
    {
      id: 'qa-documents',
      label: t('header.quick.issueDocument'),
      icon: FileBadge2,
      badge: pendingDocumentsCount || undefined,
      onSelect: () => navigate('/director/documents'),
    },
    {
      id: 'qa-fees',
      label: t('header.quick.collectFees'),
      icon: Wallet,
      onSelect: () => navigate('/director/fees'),
    },
    {
      id: 'qa-vacations',
      label: t('header.quick.syncVacations'),
      icon: Calculator,
      badge: pendingVacationsCount || undefined,
      onSelect: () => navigate('/director/vacations'),
    },
    {
      id: 'qa-codes',
      label: t('header.quick.parentCodes'),
      icon: QrCode,
      onSelect: () => setCodesSheetOpen(true),
    },
    {
      id: 'qa-announcement',
      label: t('header.quick.newAnnouncement'),
      icon: Megaphone,
      onSelect: () => navigate('/director/announcements'),
    },
  ];

  const navGroups = currentUserRole === 'secretary'
    ? [
        { id: 'academics', label: t('nav.group.academics'), icon: GraduationCap, items: academicItems, badge: pendingDocumentsCount || undefined },
        { id: 'finance', label: t('nav.group.financeHr'), icon: Wallet, items: financeHrItems, badge: pendingVacationsCount || undefined },
        { id: 'life', label: t('nav.group.life'), icon: MessageSquare, items: lifeItems, badge: undefined },
        { id: 'steering', label: t('nav.group.steering'), icon: Activity, items: steeringItems, badge: undefined },
      ]
    : [
        { id: 'steering', label: t('nav.group.steering'), icon: Activity, items: steeringItems, badge: undefined },
        { id: 'academics', label: t('nav.group.academics'), icon: GraduationCap, items: academicItems, badge: pendingDocumentsCount || undefined },
        { id: 'finance', label: t('nav.group.financeHr'), icon: Wallet, items: financeHrItems, badge: pendingVacationsCount || undefined },
        { id: 'life', label: t('nav.group.life'), icon: MessageSquare, items: lifeItems, badge: undefined },
      ];

  const paletteNavCommands: QuickNavCommand[] = [
    ...navGroups.flatMap((group) =>
      group.items.map((item) => ({
        id: item.id,
        label: item.label,
        group: group.label,
        icon: item.icon ?? Activity,
        onSelect: item.onSelect,
      })),
    ),
    {
      id: 'codes-sheet',
      label: t('header.quick.parentCodes'),
      group: t('header.quick.label'),
      keywords: 'qr code parent link',
      icon: QrCode,
      onSelect: () => setCodesSheetOpen(true),
    },
  ];

  return (
    <div className="container dashboard-page director-page animate-fade-in">
      {toasts.length > 0 && (
        <div className="toast-container" aria-live="polite">
          {toasts.map((toast) => (
            <button
              type="button"
              key={toast.id}
              className={`toast toast-${toast.type} ${toast.exiting ? 'toast-exit' : ''}`}
              onClick={() => setToasts((current) => current.filter((item) => item.id !== toast.id))}
            >
              {toast.message}
            </button>
          ))}
        </div>
      )}

      <header className="compact-workspace-header no-print">
        <div className="compact-header-identity">
          <span className="compact-header-icon" aria-hidden="true">
            <ActiveIcon size={18} />
          </span>
          <div className="compact-header-titles">
            <h1>{t(tabMeta[activeTab].labelKey)}</h1>
            {schoolBranding?.name && <span className="compact-header-sub">{schoolBranding.name}</span>}
          </div>
        </div>

        <nav className="compact-header-dropdowns" aria-label={t('director.sectionsAria')}>
          <button
            type="button"
            className="header-search-trigger"
            onClick={() => setPaletteOpen(true)}
            aria-label={t('command.openAria')}
          >
            <Search size={14} aria-hidden="true" />
            <span>{t('command.triggerLabel')}</span>
            <kbd className="command-kbd">Ctrl K</kbd>
          </button>
          {navGroups.map((group) => {
            const activeItem = group.items.find((item) => item.active);
            return (
              <HeaderDropdownMenu
                key={group.id}
                label={group.label}
                icon={group.icon}
                items={group.items}
                active={Boolean(activeItem)}
                badge={group.badge}
              />
            );
          })}
          <HeaderDropdownMenu
            label={t('header.quick.label')}
            icon={Plus}
            items={quickActionItems}
            variant="primary"
            align="end"
          />
        </nav>
      </header>

      <Suspense fallback={<p className="dashboard-section-copy">{t('common.loading')}</p>}>
        {activeTab === 'overview' && (
          <div className="overview-mode-bar no-print" role="tablist" aria-label={t('director.tab.overview')}>
            <button
              type="button"
              role="tab"
              aria-selected={overviewView === 'today'}
              className={`overview-mode-pill ${overviewView === 'today' ? 'overview-mode-pill--active' : ''}`}
              onClick={() => setOverviewView('today')}
            >
              <Activity size={14} /> {t('director.overview.modeToday')}
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={overviewView === 'insights'}
              className={`overview-mode-pill ${overviewView === 'insights' ? 'overview-mode-pill--active' : ''}`}
              onClick={() => setOverviewView('insights')}
            >
              <BarChart3 size={14} /> {t('director.overview.modeInsights')}
            </button>
          </div>
        )}
        {activeTab === 'overview' && overviewView === 'today' && (pendingDocumentsCount > 0 || pendingVacationsCount > 0) && (
          <div className="today-inbox-strip no-print" aria-label={t('inbox.aria')}>
            {pendingDocumentsCount > 0 && (
              <button
                type="button"
                className="today-inbox-pill"
                onClick={() => navigate('/director/documents')}
              >
                <span className="today-inbox-icon">
                  <FileBadge2 size={16} />
                </span>
                <span className="today-inbox-text">
                  <strong>{t('inbox.pendingDocs', { count: pendingDocumentsCount })}</strong>
                  <span>{t('inbox.pendingDocsAction')}</span>
                </span>
                <ArrowRight size={15} className="today-inbox-arrow" aria-hidden="true" />
              </button>
            )}
            {pendingVacationsCount > 0 && (
              <button
                type="button"
                className="today-inbox-pill"
                onClick={() => navigate('/director/vacations')}
              >
                <span className="today-inbox-icon">
                  <Calculator size={16} />
                </span>
                <span className="today-inbox-text">
                  <strong>{t('inbox.pendingVacations', { count: pendingVacationsCount })}</strong>
                  <span>{t('inbox.pendingVacationsAction')}</span>
                </span>
                <ArrowRight size={15} className="today-inbox-arrow" aria-hidden="true" />
              </button>
            )}
          </div>
        )}
        {activeTab === 'overview' && overviewView === 'today' && <SetupChecklist />}
        {activeTab === 'overview' && overviewView === 'today' && <DirectorOverviewTab addToast={addToast} />}
        {activeTab === 'overview' && overviewView === 'insights' && <DirectorInsightsPanel />}
        {activeTab === 'monthly' && <MonthlyReportPanel />}
        {activeTab === 'fees' && <FeesPanel canChangeSettings={currentUserRole === 'principal'} />}
        {activeTab === 'documents' && (
          <OfficialDocumentsAdminPanel
            key={preselectedStudentId || 'default'}
            students={students}
            initialStudentId={preselectedStudentId}
            addToast={addToast}
          />
        )}
        {activeTab === 'vacations' && (
          <VacationsAdminPanel classes={classes} staffMembers={staffMembers} addToast={addToast} />
        )}
        {activeTab === 'canteen' && <CanteenAdminPanel canManageAdmin canEditSettings={currentUserRole === 'principal'} />}
        {activeTab === 'transport' && <TransportAdminPanel />}
        {activeTab === 'students' && (
          <DirectorStudentsTab
            students={students}
            activeStudents={activeStudents}
            isLoadingStudents={studentsQuery.isLoading}
            addToast={addToast}
            copyText={copyText}
            signOutUser={signOutUser}
            isSigningOut={signOutMutation.isPending}
            onOpenCodesSheet={() => setCodesSheetOpen(true)}
            onOpenStudentFile={setFileStudentId}
          />
        )}
        {activeTab === 'classes' && (
          <DirectorClassesTab
            schoolId={schoolId}
            classes={classes}
            isLoadingClasses={classesQuery.isLoading}
            activeStudents={activeStudents}
            canManageAcademicYears={currentUserRole === 'principal'}
            addToast={addToast}
          />
        )}
        {activeTab === 'schedule' && (
          <DirectorSchedulePanel classes={classes} addToast={addToast} />
        )}
        {activeTab === 'team' && (
          <>
            <DirectorTeamTab
              currentUserRole={currentUserRole}
              staffMembers={staffMembers}
              isLoadingStaff={staffQuery.isLoading}
              addToast={addToast}
              copyText={copyText}
              signOutUser={signOutUser}
              isSigningOut={signOutMutation.isPending}
              onOpenTeacherHistory={setHistoryTeacherId}
            />
            <ReferralCard />
          </>
        )}
        {activeTab === 'reports' && (
          <ReportCardsAdminPanel
            classes={classes.map((schoolClass) => ({ id: schoolClass.id, name: schoolClass.name }))}
          />
        )}
        {codesSheetOpen && <ParentCodesSheet onClose={() => setCodesSheetOpen(false)} />}
        {paletteOpen && (
          <QuickCommandPalette
            open={paletteOpen}
            onClose={() => setPaletteOpen(false)}
            navCommands={paletteNavCommands}
            onOpenStudentFile={(studentId) => setFileStudentId(studentId)}
            onIssueDocumentForStudent={(studentId) =>
              navigate(`/director/documents?student=${encodeURIComponent(studentId)}`)
            }
            onOpenTeacherHistory={(teacherId) => setHistoryTeacherId(teacherId)}
          />
        )}
        {fileStudentId && <StudentFileModal studentId={fileStudentId} onClose={() => setFileStudentId(null)} />}
        {historyTeacherId && <TeacherHistoryModal teacherId={historyTeacherId} onClose={() => setHistoryTeacherId(null)} />}
        {activeTab === 'journal' && (
          <AuditLogPanel people={staffMembers.map((member) => ({ id: member.id, full_name: member.full_name }))} />
        )}
        {activeTab === 'announcements' && (
          <AnnouncementsPanel
            scopeKey="director"
            canCreate
            allowWholeSchool
            classes={classes.map((schoolClass) => ({ id: schoolClass.id, name: schoolClass.name }))}
          />
        )}
        {activeTab === 'messages' && (
          <section className="glass-card dashboard-card-pad">
            <DirectMessagingPanel
              scopeKey="director"
              classes={classes.map((schoolClass) => ({ id: schoolClass.id, name: schoolClass.name }))}
            />
          </section>
        )}
      </Suspense>
    </div>
  );
}
