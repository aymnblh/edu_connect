import { useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
import { useQuery } from '@tanstack/react-query';
import {
  Award,
  Bus,
  Calendar,
  CalendarCheck,
  CalendarClock,
  ClipboardList,
  FileBadge2,
  FileText,
  FolderOpen,
  HeartHandshake,
  HeartPulse,
  LayoutDashboard,
  Megaphone,
  MessageSquare,
  NotebookText,
  Plus,
  RefreshCw,
  Users,
  Utensils,
  Wallet,
  X,
  type LucideIcon,
} from 'lucide-react';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import AnnouncementsPanel from '../components/AnnouncementsPanel';
import DashboardActionGrid from '../components/DashboardActionGrid';
import HeaderDropdownMenu from '../components/HeaderDropdownMenu';
import ParentReportCardsPanel from '../components/ParentReportCardsPanel';
import { ParentMeetingsPanel } from '../components/MeetingsPanel';
import HealthRecordForm from '../components/HealthRecordForm';
import ParentFeesPanel from '../components/ParentFeesPanel';
import ParentDocumentsPanel from '../components/ParentDocumentsPanel';
import { ParentCanteenPanel, ParentTransportPanel } from '../components/ParentServicesPanel';
import DirectMessagingPanel from '../components/DirectMessagingPanel';
import WeeklyTimetableGrid from '../components/schedule/WeeklyTimetableGrid';
import { resolveSlotPalette } from '../components/schedule/schedulePalette';
import type { ScheduleSlot, SemesterSummary } from '../components/schedule/types';
import { api } from '../lib/api';
import { useSchoolBranding } from '../lib/branding';
import { formatShortDate, todayInAlgiers } from '../lib/formatters';
import { useLocale, type Locale } from '../lib/i18n';

interface Student {
  id: string;
  full_name: string;
  student_id?: string | null;
}

interface SchoolClass {
  id: string;
  name: string;
  subject?: string | null;
  members?: Student[];
}

interface Grade {
  id: string;
  class_id: string;
  student_id: string;
  student_name: string;
  course_id?: string | null;
  subject: string;
  score: number;
  max_score: number;
  coefficient?: number;
  normalized_score?: number;
  date: string;
  comment?: string | null;
}

interface Attendance {
  id: string;
  class_id: string;
  student_id: string;
  student_name: string;
  status: 'present' | 'absent' | 'late';
  date: string;
  note?: string | null;
  is_justified: boolean;
  justification_text?: string | null;
}

type HomeworkKind = 'homework' | 'assignment' | 'exam';

interface Homework {
  id: string;
  class_id: string;
  kind?: HomeworkKind | string;
  subject: string;
  lesson_content?: string | null;
  homework_content: string;
  due_date: string;
  created_at: string;
}

interface ScheduleExam {
  id: string;
  class_id: string;
  course_id?: string | null;
  course_name: string;
  exam_date: string;
  start_time: string;
  end_time: string;
  room?: string | null;
  description?: string | null;
  created_at: string;
}

interface ChildContext {
  student: Student;
  classId: string | null;
  className: string;
}

type ParentTab = 'overview' | 'grades' | 'homework' | 'exams' | 'schedule' | 'attendance' | 'reports' | 'documents' | 'meetings' | 'health' | 'fees' | 'canteen' | 'transport' | 'announcements' | 'message';
type ParentSection = 'overview' | 'schoolwork' | 'attendance' | 'finance' | 'services' | 'communication';
type SchoolworkFilter = 'upcoming' | 'past' | 'all';

const parentSectionOrder: ParentSection[] = ['overview', 'schoolwork', 'attendance', 'finance', 'services', 'communication'];
const parentTabsBySection: Record<ParentSection, ParentTab[]> = {
  overview: ['overview'],
  schoolwork: ['grades', 'homework', 'exams'],
  attendance: ['attendance', 'schedule', 'health'],
  finance: ['reports', 'documents', 'fees'],
  services: ['canteen', 'transport'],
  communication: ['message', 'announcements', 'meetings'],
};
const parentTabSections = Object.fromEntries(
  Object.entries(parentTabsBySection).flatMap(([section, tabs]) =>
    tabs.map((tab) => [tab, section as ParentSection]),
  ),
) as Record<ParentTab, ParentSection>;

function localeToIntl(locale: Locale) {
  if (locale === 'ar') return 'ar-DZ';
  if (locale === 'en') return 'en-US';
  return 'fr-DZ';
}

function formatDate(value: string, locale: Locale): string {
  const plainDateMatch = value.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  const parsed = plainDateMatch
    ? new Date(Number(plainDateMatch[1]), Number(plainDateMatch[2]) - 1, Number(plainDateMatch[3]))
    : new Date(value);
  if (Number.isNaN(parsed.getTime())) return value;
  return new Intl.DateTimeFormat(localeToIntl(locale), { day: '2-digit', month: 'short' }).format(parsed);
}

function formatClock(value: string, locale: Locale): string {
  const [hours, minutes] = value.split(':').map(Number);
  if (!Number.isFinite(hours) || !Number.isFinite(minutes)) return value;
  const parsed = new Date();
  parsed.setHours(hours, minutes, 0, 0);
  return new Intl.DateTimeFormat(localeToIntl(locale), { hour: '2-digit', minute: '2-digit' }).format(parsed);
}

function gradeOnTwenty(grade: Grade): number {
  if (typeof grade.normalized_score === 'number') return grade.normalized_score;
  if (!grade.max_score) return grade.score;
  return (grade.score / grade.max_score) * 20;
}

function gradeCoefficient(grade: Grade): number {
  return grade.coefficient && grade.coefficient > 0 ? grade.coefficient : 1;
}

function weightedAverage(grades: Grade[]): number | null {
  if (grades.length === 0) return null;
  const modules = new Map<string, { coefficient: number; scores: number[] }>();
  for (const grade of grades) {
    const key = grade.course_id || grade.subject.trim().toLowerCase() || grade.id;
    const current = modules.get(key) ?? { coefficient: gradeCoefficient(grade), scores: [] };
    current.coefficient = gradeCoefficient(grade);
    current.scores.push(gradeOnTwenty(grade));
    modules.set(key, current);
  }

  let weightedTotal = 0;
  let coefficientTotal = 0;
  for (const module of modules.values()) {
    if (module.scores.length === 0) continue;
    const moduleAverage = module.scores.reduce((total, score) => total + score, 0) / module.scores.length;
    weightedTotal += moduleAverage * module.coefficient;
    coefficientTotal += module.coefficient;
  }

  return coefficientTotal > 0 ? weightedTotal / coefficientTotal : null;
}

function normalizeHomeworkKind(value: string | undefined | null): HomeworkKind {
  return value === 'assignment' || value === 'exam' ? value : 'homework';
}

export default function ParentDashboard() {
  const { t, locale } = useLocale();
  const branding = useSchoolBranding().data;
  const enabledServices: ParentTab[] = [
    ...(branding?.modules?.canteen ? (['canteen'] as ParentTab[]) : []),
    ...(branding?.modules?.transport ? (['transport'] as ParentTab[]) : []),
  ];
  const [activeChildId, setActiveChildId] = useState<string | null>(null);
  const [activeSubTab, setActiveSubTab] = useState<ParentTab>('overview');
  const [homeworkFilter, setHomeworkFilter] = useState<SchoolworkFilter>('upcoming');
  const [examFilter, setExamFilter] = useState<SchoolworkFilter>('upcoming');
  const [selectedScheduleSlot, setSelectedScheduleSlot] = useState<{
    slot: ScheduleSlot;
    contextDateIso?: string;
  } | null>(null);

  const childrenQuery = useQuery<Student[]>({
    queryKey: ['parent', 'children'],
    queryFn: async () => {
      const response = await api.get('/users/students/me');
      return response.data;
    },
  });

  const classesQuery = useQuery<SchoolClass[]>({
    queryKey: ['parent', 'classes'],
    queryFn: async () => {
      const response = await api.get('/classes/');
      return response.data;
    },
  });

  const childContexts = useMemo<ChildContext[]>(() => {
    const classes = classesQuery.data ?? [];
    return (childrenQuery.data ?? []).map((student) => {
      const schoolClass = classes.find((candidate) =>
        candidate.members?.some((member) => member.id === student.id),
      );
      return {
        student,
        classId: schoolClass?.id ?? null,
        className: schoolClass?.name ?? t('parent.unassignedClass'),
      };
    });
  }, [childrenQuery.data, classesQuery.data, t]);

  const activeChild = childContexts.find((child) => child.student.id === activeChildId) ?? childContexts[0];

  const gradesQuery = useQuery<Grade[]>({
    queryKey: ['parent', 'grades', activeChild?.classId, activeChild?.student.id],
    enabled: Boolean(activeChild?.classId && activeChild?.student.id) && (activeSubTab === 'overview' || activeSubTab === 'grades'),
    queryFn: async () => {
      const response = await api.get(`/classes/${activeChild?.classId}/grades/student/${activeChild?.student.id}`);
      return response.data;
    },
  });

  const attendanceQuery = useQuery<Attendance[]>({
    queryKey: ['parent', 'attendance', activeChild?.classId, activeChild?.student.id],
    enabled: Boolean(activeChild?.classId && activeChild?.student.id) && (activeSubTab === 'overview' || activeSubTab === 'attendance'),
    queryFn: async () => {
      const response = await api.get(`/classes/${activeChild?.classId}/attendance/student/${activeChild?.student.id}`);
      return response.data;
    },
  });

  const homeworkQuery = useQuery<Homework[]>({
    queryKey: ['parent', 'homework', activeChild?.classId],
    enabled: Boolean(activeChild?.classId) && (activeSubTab === 'overview' || activeSubTab === 'homework'),
    queryFn: async () => {
      const response = await api.get(`/classes/${activeChild?.classId}/homework/`);
      return response.data;
    },
  });

  const examsQuery = useQuery<ScheduleExam[]>({
    queryKey: ['parent', 'schedule-exams', activeChild?.classId],
    enabled: Boolean(activeChild?.classId) && (activeSubTab === 'overview' || activeSubTab === 'exams'),
    queryFn: async () => {
      const response = await api.get(`/schedule/class/${activeChild?.classId}/exams`);
      return response.data;
    },
  });

  const semestersQuery = useQuery<SemesterSummary[]>({
    queryKey: ['parent', 'semesters'],
    enabled: activeSubTab === 'schedule',
    retry: false,
    queryFn: async () => {
      const response = await api.get('/admin/semesters');
      return response.data;
    },
  });
  const activeSemester = useMemo(
    () => semestersQuery.data?.find((sem) => sem.is_active) ?? semestersQuery.data?.[0] ?? null,
    [semestersQuery.data],
  );

  const scheduleSlotsQuery = useQuery<ScheduleSlot[]>({
    queryKey: ['parent', 'schedule-slots', activeChild?.classId, activeSemester?.id ?? 'all'],
    enabled: Boolean(activeChild?.classId) && activeSubTab === 'schedule',
    queryFn: async () => {
      const response = await api.get(`/schedule/class/${activeChild?.classId}`, {
        params: activeSemester?.id ? { semester_id: activeSemester.id } : undefined,
      });
      return response.data;
    },
  });

  const grades = gradesQuery.data ?? [];
  const attendance = attendanceQuery.data ?? [];
  const homework = homeworkQuery.data ?? [];
  const exams = examsQuery.data ?? [];
  const average = weightedAverage(grades);
  const todayIso = todayInAlgiers();
  const upcomingHomework = homework
    .filter((item) => item.due_date.slice(0, 10) >= todayIso)
    .slice()
    .sort((a, b) => a.due_date.localeCompare(b.due_date));
  const pastHomework = homework
    .filter((item) => item.due_date.slice(0, 10) < todayIso)
    .slice()
    .sort((a, b) => b.due_date.localeCompare(a.due_date));
  const visibleHomework = homeworkFilter === 'upcoming'
    ? upcomingHomework
    : homeworkFilter === 'past'
      ? pastHomework
      : [...upcomingHomework, ...pastHomework];
  const upcomingExams = exams
    .filter((item) => item.exam_date >= todayIso)
    .slice()
    .sort((a, b) => a.exam_date.localeCompare(b.exam_date) || a.start_time.localeCompare(b.start_time));
  const pastExams = exams
    .filter((item) => item.exam_date < todayIso)
    .slice()
    .sort((a, b) => b.exam_date.localeCompare(a.exam_date) || b.start_time.localeCompare(a.start_time));
  const visibleExams = examFilter === 'upcoming'
    ? upcomingExams
    : examFilter === 'past'
      ? pastExams
      : [...upcomingExams, ...pastExams];
  const upcomingExamsCount = upcomingExams.length;
  const attendanceIssueCount = attendance.filter((item) => item.status !== 'present').length;
  const recentGrades = grades.slice(0, 3);
  const activeSection = parentTabSections[activeSubTab];
  const sectionLabels: Record<ParentSection, string> = {
    overview: t('parent.nav.overview'),
    schoolwork: t('parent.nav.schoolwork'),
    attendance: t('parent.nav.attendance'),
    finance: t('parent.nav.finance'),
    services: t('parent.nav.services'),
    communication: t('parent.nav.communication'),
  };
  const tabLabels: Record<ParentTab, string> = {
    overview: t('parent.nav.overview'),
    grades: t('parent.tabGrades'),
    homework: t('parent.tabHomework'),
    exams: t('parent.scheduleExamsTab'),
    schedule: t('parent.tabSchedule'),
    attendance: t('parent.tabAttendance'),
    reports: t('reportCards.tab'),
    documents: t('docs.tab.parent'),
    meetings: t('meetings.tab'),
    health: t('health.tab'),
    fees: t('fees.tab'),
    canteen: t('nav.canteen'),
    transport: t('nav.transport'),
    announcements: t('announcements.tab'),
    message: t('parent.tabMessage'),
  };
  const tabIcons: Record<ParentTab, LucideIcon> = {
    overview: LayoutDashboard,
    grades: NotebookText,
    homework: ClipboardList,
    exams: CalendarClock,
    schedule: Calendar,
    attendance: CalendarCheck,
    reports: FileText,
    documents: FileBadge2,
    meetings: CalendarClock,
    health: HeartPulse,
    fees: Wallet,
    canteen: Utensils,
    transport: Bus,
    announcements: Megaphone,
    message: MessageSquare,
  };
  const sectionIcons: Record<ParentSection, LucideIcon> = {
    overview: LayoutDashboard,
    schoolwork: NotebookText,
    attendance: CalendarCheck,
    finance: FolderOpen,
    services: Bus,
    communication: MessageSquare,
  };

  const sortedSlots = useMemo(() => {
    return [...(scheduleSlotsQuery.data ?? [])].sort((a, b) => {
      if (a.day_of_week !== b.day_of_week) return a.day_of_week - b.day_of_week;
      return a.start_time.localeCompare(b.start_time);
    });
  }, [scheduleSlotsQuery.data]);

  const chartData = grades
    .slice()
    .reverse()
    .map((grade) => ({
      subject: grade.subject,
      score: Number(gradeOnTwenty(grade).toFixed(1)),
    }));

  const selectChild = (child: ChildContext) => {
    setActiveChildId(child.student.id);
  };

  const getStatusBadge = (status: Attendance['status']) => {
    switch (status) {
      case 'present':
        return <span className="badge badge-success">{t('parent.present')}</span>;
      case 'absent':
        return <span className="badge badge-danger">{t('parent.absent')}</span>;
      case 'late':
        return <span className="badge badge-warning">{t('parent.late')}</span>;
    }
  };

  const isLoading = childrenQuery.isLoading || classesQuery.isLoading;
  const loadError =
    childrenQuery.error ||
    classesQuery.error ||
    (activeSubTab === 'overview'
      ? gradesQuery.error || homeworkQuery.error || examsQuery.error || attendanceQuery.error
      : null) ||
    (activeSubTab === 'grades' ? gradesQuery.error : null) ||
    (activeSubTab === 'homework' ? homeworkQuery.error : null) ||
    (activeSubTab === 'exams' ? examsQuery.error : null) ||
    (activeSubTab === 'schedule' ? scheduleSlotsQuery.error : null) ||
    (activeSubTab === 'attendance' ? attendanceQuery.error : null);

  return (
    <div className="container dashboard-page parent-page animate-fade-in">
      <header className="compact-workspace-header no-print">
        <div className="compact-header-identity">
          <span className="compact-header-icon" aria-hidden="true">
            <HeartHandshake size={18} />
          </span>
          <div className="compact-header-titles">
            <h1>{t('parent.title')}</h1>
            {activeChild && (
              <span className="compact-header-sub">
                {activeChild.student.full_name} · {activeChild.className}
                {average !== null ? ` · ${average.toFixed(1)}/20` : ''}
              </span>
            )}
          </div>
        </div>

        {activeChild && (
          <div className="compact-header-dropdowns">
            {childContexts.length > 1 && (
              <HeaderDropdownMenu
                label={activeChild.student.full_name}
                icon={Users}
                active
                items={childContexts.map((child) => ({
                  id: child.student.id,
                  label: child.student.full_name,
                  description: child.className,
                  active: child.student.id === activeChild.student.id,
                  onSelect: () => selectChild(child),
                }))}
              />
            )}
            <HeaderDropdownMenu
              label={t('header.quick.label')}
              icon={Plus}
              variant="primary"
              align="end"
              items={[
                {
                  id: 'pqa-docs',
                  label: t('docs.parent.requestTitle'),
                  icon: FileBadge2,
                  active: activeSubTab === 'documents',
                  onSelect: () => setActiveSubTab('documents'),
                },
                {
                  id: 'pqa-reports',
                  label: t('reportCards.tab'),
                  icon: FileText,
                  active: activeSubTab === 'reports',
                  onSelect: () => setActiveSubTab('reports'),
                },
                {
                  id: 'pqa-fees',
                  label: t('fees.tab'),
                  icon: Wallet,
                  active: activeSubTab === 'fees',
                  onSelect: () => setActiveSubTab('fees'),
                },
                {
                  id: 'pqa-schedule',
                  label: t('parent.tabSchedule'),
                  icon: Calendar,
                  active: activeSubTab === 'schedule',
                  onSelect: () => setActiveSubTab('schedule'),
                },
                {
                  id: 'pqa-message',
                  label: t('parent.tabMessage'),
                  icon: MessageSquare,
                  active: activeSubTab === 'message',
                  onSelect: () => setActiveSubTab('message'),
                },
              ]}
            />
          </div>
        )}
      </header>

      {loadError && (
        <div className="login-error" role="alert">
          {t('auth.connectionError')}
          <button
            className="btn btn-secondary btn-compact"
            type="button"
            onClick={() => {
              void childrenQuery.refetch();
              void classesQuery.refetch();
              void gradesQuery.refetch();
              void homeworkQuery.refetch();
              void examsQuery.refetch();
              void attendanceQuery.refetch();
            }}
          >
            <RefreshCw size={14} /> {t('common.reload')}
          </button>
        </div>
      )}

      {isLoading && <p className="empty-list-copy">{t('common.loading')}</p>}

      {!isLoading && childContexts.length === 0 && (
        <div className="glass-card dashboard-card-pad">
          <p className="empty-list-copy">{t('parent.emptyChildren')}</p>
        </div>
      )}

      {!isLoading && activeChild && (
        <>
          <div className="glass-card dashboard-card-pad">
            <div className="parent-primary-nav" role="tablist" aria-label={t('parent.tabsAria')}>
              {parentSectionOrder
                .filter((section) => section !== 'services' || enabledServices.length > 0)
                .map((section) => {
                  const Icon = sectionIcons[section];
                  const isActive = activeSection === section;
                  const firstTab = section === 'services' ? enabledServices[0] : parentTabsBySection[section][0];
                  return (
                    <button
                      key={section}
                      type="button"
                      className={`parent-section-button ${isActive ? 'parent-section-button--active' : ''}`}
                      onClick={() => setActiveSubTab(firstTab)}
                      role="tab"
                      aria-selected={isActive}
                    >
                      <Icon size={17} aria-hidden="true" />
                      <span>{sectionLabels[section]}</span>
                    </button>
                  );
                })}
            </div>

            {activeSection !== 'overview' && (
              <div className="tab-bar parent-secondary-tabs" role="tablist" aria-label={t('parent.subtabsAria')}>
                {(activeSection === 'services' ? enabledServices : parentTabsBySection[activeSection]).map((tab) => {
                  const Icon = tabIcons[tab];
                  const isActive = activeSubTab === tab;
                  return (
                    <button
                      key={tab}
                      type="button"
                      className={`tab-button ${isActive ? 'tab-button--active' : ''}`}
                      onClick={() => setActiveSubTab(tab)}
                      role="tab"
                      aria-selected={isActive}
                    >
                      <Icon size={14} aria-hidden="true" /> {tabLabels[tab]}
                    </button>
                  );
                })}
              </div>
            )}

            {!activeChild.classId && !['message', 'announcements', 'reports', 'documents', 'meetings', 'health', 'fees', 'canteen', 'transport'].includes(activeSubTab) && (
              <p className="empty-list-copy">{t('parent.unassignedChildClass')}</p>
            )}

            {activeChild.classId && activeSubTab === 'overview' && (
              <div className="animate-fade-in parent-overview" role="tabpanel">
                <DashboardActionGrid
                  title={t('parent.overview.title', { student: activeChild.student.full_name.split(' ')[0] })}
                  copy={t('parent.overview.copy')}
                  items={[
                    {
                      id: 'grades',
                      label: t('parent.overview.average'),
                      value: average === null ? '—' : `${average.toFixed(1)}/20`,
                      detail: t('parent.overview.gradesDetail'),
                      icon: NotebookText,
                      onClick: () => setActiveSubTab('grades'),
                      tone: 'indigo',
                    },
                    {
                      id: 'homework',
                      label: t('parent.overview.homework'),
                      value: upcomingHomework.length,
                      detail: upcomingHomework[0]
                        ? t('parent.overview.nextDue', { date: formatDate(upcomingHomework[0].due_date, locale) })
                        : t('parent.overview.noUpcomingHomework'),
                      icon: ClipboardList,
                      onClick: () => setActiveSubTab('homework'),
                      tone: upcomingHomework.length > 0 ? 'warning' : 'success',
                    },
                    {
                      id: 'attendance',
                      label: t('parent.overview.attendance'),
                      value: attendanceIssueCount,
                      detail: attendanceIssueCount > 0
                        ? t('parent.overview.attendanceDetail', { count: attendanceIssueCount })
                        : t('parent.overview.attendanceClear'),
                      icon: CalendarCheck,
                      onClick: () => setActiveSubTab('attendance'),
                      tone: attendanceIssueCount > 0 ? 'danger' : 'success',
                    },
                    {
                      id: 'exams',
                      label: t('parent.overview.exams'),
                      value: upcomingExamsCount,
                      detail: upcomingExams[0]
                        ? t('parent.overview.nextExam', { date: formatDate(upcomingExams[0].exam_date, locale) })
                        : t('parent.overview.noUpcomingExams'),
                      icon: Calendar,
                      onClick: () => setActiveSubTab('exams'),
                      tone: 'primary',
                    },
                  ]}
                />

                <div className="parent-overview-columns">
                  <section className="parent-overview-section" aria-labelledby="parent-next-homework">
                    <div className="parent-overview-section-heading">
                      <h3 id="parent-next-homework">{t('parent.overview.nextTitle')}</h3>
                      <button type="button" className="btn btn-secondary btn-compact" onClick={() => setActiveSubTab('homework')}>
                        {t('parent.overview.viewAll')}
                      </button>
                    </div>
                    {homeworkQuery.isLoading && <p className="empty-list-copy">{t('common.loading')}</p>}
                    {!homeworkQuery.isLoading && upcomingHomework.length === 0 && (
                      <p className="empty-list-copy">{t('parent.overview.emptyHomework')}</p>
                    )}
                    <div className="parent-overview-list">
                      {upcomingHomework.slice(0, 3).map((item) => (
                        <article key={item.id} className="parent-overview-record">
                          <div className="parent-overview-record-meta">
                            <span>{item.subject}</span>
                            <time dateTime={item.due_date}>{formatDate(item.due_date, locale)}</time>
                          </div>
                          <p>{item.homework_content}</p>
                        </article>
                      ))}
                    </div>
                  </section>

                  <section className="parent-overview-section" aria-labelledby="parent-latest-grades">
                    <div className="parent-overview-section-heading">
                      <h3 id="parent-latest-grades">{t('parent.overview.latestTitle')}</h3>
                      <button type="button" className="btn btn-secondary btn-compact" onClick={() => setActiveSubTab('grades')}>
                        {t('parent.overview.viewAll')}
                      </button>
                    </div>
                    {gradesQuery.isLoading && <p className="empty-list-copy">{t('common.loading')}</p>}
                    {!gradesQuery.isLoading && recentGrades.length === 0 && (
                      <p className="empty-list-copy">{t('parent.overview.emptyGrades')}</p>
                    )}
                    <div className="parent-overview-list">
                      {recentGrades.map((grade) => (
                        <div key={grade.id} className="parent-overview-record parent-overview-grade">
                          <div>
                            <strong>{grade.subject}</strong>
                            <span>{formatDate(grade.date, locale)}</span>
                          </div>
                          <strong className="parent-overview-grade-value">{gradeOnTwenty(grade).toFixed(1)}/20</strong>
                        </div>
                      ))}
                    </div>
                  </section>
                </div>
              </div>
            )}

            {activeChild.classId && activeSubTab === 'grades' && (
              <div className="animate-fade-in dashboard-split dashboard-split--grades" role="tabpanel">
                <div>
                  <div className="dashboard-toolbar">
                    <h3 className="dashboard-section-title dashboard-section-title--plain">{t('parent.chartTitle')}</h3>
                    <span className="dashboard-section-copy">
                      {t('parent.latestEvaluations', { student: activeChild.student.full_name.split(' ')[0] })}
                    </span>
                  </div>
                  <div className="chart-panel" aria-label={t('parent.progressChartAria', { student: activeChild.student.full_name })}>
                    {chartData.length === 0 ? (
                      <p className="empty-list-copy">{t('parent.emptyApprovedGrades')}</p>
                    ) : (
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={chartData}>
                          <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" vertical={false} />
                          <XAxis dataKey="subject" stroke="var(--text-muted)" fontSize={11} tickLine={false} axisLine={false} />
                          <YAxis domain={[0, 20]} stroke="var(--text-muted)" fontSize={11} tickLine={false} axisLine={false} />
                          <Tooltip contentStyle={{ background: 'var(--surface-color)', borderColor: 'var(--surface-border)', color: 'var(--text-primary)' }} />
                          <Line
                            type="monotone"
                            dataKey="score"
                            stroke="var(--primary)"
                            strokeWidth={3}
                            dot={{ r: 5, fill: '#ffffff', stroke: '#0d9488', strokeWidth: 2.5 }}
                            activeDot={{ r: 7, fill: '#f97316', stroke: '#ffffff', strokeWidth: 2 }}
                          />
                        </LineChart>
                      </ResponsiveContainer>
                    )}
                  </div>
                </div>

                <div>
                  <h3 className="dashboard-section-title">{t('parent.detailedGrades')}</h3>
                  <div className="dashboard-list">
                    {grades.length === 0 && <p className="empty-list-copy">{t('parent.emptyGrades')}</p>}
                    {grades.map((grade) => {
                      const score = gradeOnTwenty(grade);
                      return (
                        <div key={grade.id} className="student-list-item">
                          <div>
                            <span className="grade-subject">{grade.subject}</span>
                            <div className="grade-date">{t('parent.publishedOn', { date: formatDate(grade.date, locale) })}</div>
                          </div>
                          <div className="grade-score-row">
                            <span className="grade-score">{score.toFixed(1)}/20</span>
                            {score >= 14 && <Award size={16} color="var(--success)" />}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>
            )}

            {activeChild.classId && activeSubTab === 'homework' && (
              <div className="animate-fade-in" role="tabpanel">
                <div className="dashboard-toolbar">
                  <div>
                    <h3 className="dashboard-section-title dashboard-section-title--plain">{t('parent.homeworkTitle')}</h3>
                    <p className="dashboard-section-copy">
                      {t('parent.homeworkCopy', { className: activeChild.className })}
                    </p>
                  </div>
                  <span className="badge badge-success">
                    {t('parent.homeworkCount', { count: visibleHomework.length })}
                  </span>
                </div>

                <div className="parent-schoolwork-filter" role="group" aria-label={t('parent.schoolworkFilter.label')}>
                  {(['upcoming', 'past', 'all'] as SchoolworkFilter[]).map((filter) => {
                    const count = filter === 'upcoming' ? upcomingHomework.length : filter === 'past' ? pastHomework.length : homework.length;
                    return (
                      <button
                        key={filter}
                        type="button"
                        className={homeworkFilter === filter ? 'parent-schoolwork-filter-option--active' : ''}
                        aria-pressed={homeworkFilter === filter}
                        onClick={() => setHomeworkFilter(filter)}
                      >
                        {t(`parent.schoolworkFilter.${filter}`, { count })}
                      </button>
                    );
                  })}
                </div>

                <div className="dashboard-list homework-parent-list">
                  {homeworkQuery.isLoading && <p className="empty-list-copy">{t('common.loading')}</p>}
                  {!homeworkQuery.isLoading && visibleHomework.length === 0 && (
                    <div className="parent-schoolwork-empty">
                      <ClipboardList size={24} />
                      <p>
                        {homeworkFilter === 'upcoming'
                          ? t('parent.emptyUpcomingHomework')
                          : homeworkFilter === 'past'
                            ? t('parent.emptyPastHomework')
                            : t('parent.emptyHomework')}
                      </p>
                    </div>
                  )}
                  {visibleHomework.map((item) => {
                    const kind = normalizeHomeworkKind(item.kind);
                    return (
                      <article key={item.id} className="homework-announcement-card homework-announcement-card--parent">
                        <div className="homework-announcement-header">
                          <span className="badge badge-compact badge-success">{t(`parent.homeworkKind.${kind}`)}</span>
                          <span className="homework-due-date">
                            {t('parent.homeworkDueOn', { date: formatDate(item.due_date, locale) })}
                          </span>
                        </div>
                        <h4>{item.subject}</h4>
                        <p>{item.homework_content}</p>
                        {item.lesson_content && (
                          <div className="homework-preparation-note">
                            {t('parent.homeworkPreparation')}: {item.lesson_content}
                          </div>
                        )}
                      </article>
                    );
                  })}
                </div>
              </div>
            )}

            {activeChild.classId && activeSubTab === 'exams' && (
              <div className="animate-fade-in" role="tabpanel">
                <div className="dashboard-toolbar">
                  <div>
                    <h3 className="dashboard-section-title dashboard-section-title--plain">{t('parent.scheduleExamsTab')}</h3>
                    <p className="dashboard-section-copy">
                      {t('parent.examsCopy', { className: activeChild.className })}
                    </p>
                  </div>
                  <span className="badge badge-success">
                    {t('parent.examCount', { count: visibleExams.length })}
                  </span>
                </div>

                <div className="parent-schoolwork-filter" role="group" aria-label={t('parent.schoolworkFilter.label')}>
                  {(['upcoming', 'past', 'all'] as SchoolworkFilter[]).map((filter) => {
                    const count = filter === 'upcoming' ? upcomingExams.length : filter === 'past' ? pastExams.length : exams.length;
                    return (
                      <button
                        key={filter}
                        type="button"
                        className={examFilter === filter ? 'parent-schoolwork-filter-option--active' : ''}
                        aria-pressed={examFilter === filter}
                        onClick={() => setExamFilter(filter)}
                      >
                        {t(`parent.schoolworkFilter.${filter}`, { count })}
                      </button>
                    );
                  })}
                </div>

                <div className="dashboard-list homework-parent-list">
                  {examsQuery.isLoading && <p className="empty-list-copy">{t('common.loading')}</p>}
                  {!examsQuery.isLoading && visibleExams.length === 0 && (
                    <div className="parent-schoolwork-empty">
                      <CalendarClock size={24} />
                      <p>
                        {examFilter === 'upcoming'
                          ? t('parent.emptyUpcomingExams')
                          : examFilter === 'past'
                            ? t('parent.emptyPastExams')
                            : t('parent.emptyScheduleExams')}
                      </p>
                    </div>
                  )}
                  {visibleExams.map((exam) => (
                    <article key={exam.id} className="homework-announcement-card homework-announcement-card--parent exam-schedule-card">
                      <div className="homework-announcement-header">
                        <span className="badge badge-compact badge-success">{formatDate(exam.exam_date, locale)}</span>
                        <span className="homework-due-date">
                          {formatClock(exam.start_time, locale)} - {formatClock(exam.end_time, locale)}
                        </span>
                      </div>
                      <h4>{exam.course_name}</h4>
                      <p>{t('parent.scheduleExamFor', { className: activeChild.className })}</p>
                      {exam.room && (
                        <div className="homework-preparation-note">
                          {t('parent.scheduleRoom')}: {exam.room}
                        </div>
                      )}
                      {exam.description && (
                        <div className="homework-preparation-note">
                          {t('parent.scheduleInstructions')}: {exam.description}
                        </div>
                      )}
                    </article>
                  ))}
                </div>
              </div>
            )}

            {activeChild.classId && activeSubTab === 'schedule' && (
              <div className="animate-fade-in" role="tabpanel">
                <div className="dashboard-toolbar">
                  <div>
                    <h3 className="dashboard-section-title dashboard-section-title--plain">{t('parent.scheduleTitle')}</h3>
                    <p className="dashboard-section-copy">
                      {t('parent.scheduleCopy', { className: activeChild.className })}
                    </p>
                  </div>
                  <span className="badge badge-primary">
                    {t('parent.scheduleSlotsCount', { count: sortedSlots.length })}
                  </span>
                </div>

                <div>
                  {scheduleSlotsQuery.isLoading && <p className="empty-list-copy">{t('common.loading')}</p>}
                  {!scheduleSlotsQuery.isLoading && (
                    <WeeklyTimetableGrid
                      slots={sortedSlots}
                      mode="parent"
                      activeSemester={activeSemester}
                      showTeacherName
                      onSlotClick={(slot, contextDateIso) =>
                        setSelectedScheduleSlot({ slot, contextDateIso })
                      }
                    />
                  )}
                </div>

                {selectedScheduleSlot &&
                  createPortal(
                    <div
                      className="workspace-modal-backdrop"
                      onClick={(event) => {
                        if (event.target === event.currentTarget) setSelectedScheduleSlot(null);
                      }}
                      onKeyDown={(event) => {
                        if (event.key === 'Escape') setSelectedScheduleSlot(null);
                      }}
                    >
                      <div className="workspace-modal timetable-modal" role="dialog" aria-modal="true">
                        {(() => {
                          const { slot, contextDateIso } = selectedScheduleSlot;
                          const palette = resolveSlotPalette(slot.course_name, slot.color);
                          const cancellation = contextDateIso
                            ? slot.cancellations?.find((c) => c.cancelled_date === contextDateIso)
                            : undefined;
                          const dayLabel =
                            slot.day_of_week >= 0 && slot.day_of_week <= 6
                              ? t(`calendar.weekday.${slot.day_of_week}`)
                              : slot.day_name;
                          return (
                            <>
                              <div className="timetable-modal-header">
                                <div className="timetable-modal-title-row">
                                  <span
                                    className="timetable-color-dot"
                                    style={{ backgroundColor: palette.accent }}
                                  />
                                  <div>
                                    <h2>{slot.course_name}</h2>
                                    <p className="timetable-modal-subtitle">
                                      {dayLabel} · {formatClock(slot.start_time, locale)} –{' '}
                                      {formatClock(slot.end_time, locale)}
                                    </p>
                                  </div>
                                </div>
                                <button
                                  type="button"
                                  className="btn btn-secondary btn-compact"
                                  onClick={() => setSelectedScheduleSlot(null)}
                                  aria-label={t('common.close')}
                                >
                                  <X size={16} />
                                </button>
                              </div>

                              <div className="timetable-detail-rows">
                                <div className="timetable-detail-row">
                                  <span>{t('parent.scheduleTeacher')}</span>
                                  <strong>{slot.teacher_name || '-'}</strong>
                                </div>
                                <div className="timetable-detail-row">
                                  <span>{t('parent.scheduleRoomCol')}</span>
                                  <strong>{slot.room || '-'}</strong>
                                </div>
                                {cancellation && (
                                  <div className="timetable-detail-alert">
                                    <strong>
                                      {t('schedule.absentOn', {
                                        date: formatShortDate(cancellation.cancelled_date, locale),
                                        time: `${formatClock(slot.start_time, locale)}–${formatClock(slot.end_time, locale)}`,
                                      })}
                                    </strong>
                                    {cancellation.reason && <p>{cancellation.reason}</p>}
                                    {cancellation.replacement_date && (
                                      <p>
                                        {t('schedule.replacedOn', {
                                          date: formatShortDate(cancellation.replacement_date, locale),
                                          time: `${formatClock(cancellation.replacement_start_time || slot.start_time, locale)}–${formatClock(cancellation.replacement_end_time || slot.end_time, locale)}`,
                                        })}
                                        {cancellation.replacement_room
                                          ? ` · ${cancellation.replacement_room}`
                                          : ''}
                                      </p>
                                    )}
                                  </div>
                                )}
                              </div>
                            </>
                          );
                        })()}
                      </div>
                    </div>,
                    document.body,
                  )}
              </div>
            )}

            {activeChild.classId && activeSubTab === 'attendance' && (
              <div className="animate-fade-in" role="tabpanel">
                <div className="metric-grid metric-grid--three">
                  <div className="metric-item metric-item--success">
                    <div className="metric-label metric-label-strong">{t('parent.daysPresence')}</div>
                    <div className="metric-value metric-value--success">
                      {attendance.filter((item) => item.status === 'present').length}
                    </div>
                  </div>
                  <div className="metric-item metric-item--danger">
                    <div className="metric-label metric-label-strong">{t('parent.absences')}</div>
                    <div className="metric-value metric-value--danger">
                      {attendance.filter((item) => item.status === 'absent').length}
                    </div>
                  </div>
                  <div className="metric-item metric-item--warning">
                    <div className="metric-label metric-label-strong">{t('parent.lateness')}</div>
                    <div className="metric-value metric-value--warning">
                      {attendance.filter((item) => item.status === 'late').length}
                    </div>
                  </div>
                </div>

                <h3 className="dashboard-section-title">{t('parent.eventsHistory')}</h3>
                <div className="premium-table-wrapper">
                  <table className="premium-table">
                    <thead>
                      <tr>
                        <th>{t('parent.date')}</th>
                        <th>{t('parent.statusPresence')}</th>
                        <th>{t('parent.detailsJustification')}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {attendance.length === 0 && (
                        <tr>
                          <td colSpan={3} className="table-cell-muted-italic">{t('parent.noEvent')}</td>
                        </tr>
                      )}
                      {attendance.map((item) => (
                        <tr key={item.id}>
                          <td className="table-cell-strong">{formatDate(item.date, locale)}</td>
                          <td>{getStatusBadge(item.status)}</td>
                          <td className={item.justification_text || item.note ? undefined : 'table-cell-muted-italic'}>
                            {item.justification_text || item.note || t('parent.noEvent')}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {activeSubTab === 'message' && <DirectMessagingPanel scopeKey="parent" />}
            {activeSubTab === 'reports' && <ParentReportCardsPanel studentId={activeChild.student.id} />}
            {activeSubTab === 'documents' && <ParentDocumentsPanel key={`docs-${activeChild.student.id}`} studentId={activeChild.student.id} />}
            {activeSubTab === 'meetings' && <ParentMeetingsPanel studentId={activeChild.student.id} />}
            {activeSubTab === 'health' && (
              <div className="animate-fade-in" role="tabpanel">
                <HealthRecordForm key={activeChild.student.id} studentId={activeChild.student.id} mode="parent" />
              </div>
            )}
            {activeSubTab === 'fees' && <ParentFeesPanel key={activeChild.student.id} studentId={activeChild.student.id} />}
            {activeSubTab === 'canteen' && <ParentCanteenPanel key={`canteen-${activeChild.student.id}`} studentId={activeChild.student.id} />}
            {activeSubTab === 'transport' && <ParentTransportPanel key={`transport-${activeChild.student.id}`} studentId={activeChild.student.id} />}
            {activeSubTab === 'announcements' && (
              <AnnouncementsPanel
                scopeKey="parent"
                canCreate={false}
                allowWholeSchool={false}
                classes={childContexts
                  .filter((child) => child.classId)
                  .map((child) => ({ id: child.classId as string, name: child.className }))}
              />
            )}
          </div>
        </>
      )}
    </div>
  );
}
