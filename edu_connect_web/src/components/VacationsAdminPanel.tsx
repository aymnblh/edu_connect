import { useMemo, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Banknote,
  Calculator,
  Check,
  CheckCheck,
  CheckCircle2,
  Clock,
  Download,
  FileSpreadsheet,
  Loader2,
  Plus,
  Printer,
  RefreshCw,
  Settings2,
  ShieldCheck,
  Trash2,
  XCircle,
} from 'lucide-react';
import { api } from '../lib/api';
import { getApiErrorMessage, todayInAlgiers } from '../lib/formatters';
import { useLocale } from '../lib/i18n';
import { formatDA } from '../lib/money';
import { Modal } from './DirectorRecordsPanels';
import { useConfirm } from './confirmContextValue';
import type { AddToastFn, SchoolClass, StaffMember } from './director/types';

type SessionType = 'CM' | 'TD' | 'TP' | 'exam' | 'makeup';
type SubTab = 'summary' | 'sessions' | 'rates';

interface TeacherSummaryRow {
  teacher_id: string;
  teacher_name: string;
  teacher_email: string;
  contract_type: 'vacataire' | 'permanent';
  hourly_rate_dzd: number;
  cm_rate_dzd: number | null;
  td_rate_dzd: number | null;
  tp_rate_dzd: number | null;
  bank_rib: string | null;
  profile_configured: boolean;
  total_sessions: number;
  validated_sessions: number;
  pending_sessions: number;
  rejected_sessions: number;
  attendance_verified_sessions: number;
  validated_hours: number;
  pending_hours: number;
  total_hours: number;
  gross_amount_dzd: number;
  pending_amount_dzd: number;
  tax_rate_percent: number;
  tax_amount_dzd: number;
  net_amount_dzd: number;
  estimated_net_dzd: number;
  closure_status: 'open' | 'approved' | 'paid';
  payment_reference: string | null;
  paid_at: string | null;
}

interface VacationSummaryResponse {
  month: string;
  school_name: string;
  totals: {
    teachers_count: number;
    vacataires_count: number;
    validated_sessions: number;
    pending_sessions: number;
    validated_hours: number;
    pending_hours: number;
    gross_amount_dzd: number;
    pending_amount_dzd: number;
    tax_amount_dzd: number;
    net_amount_dzd: number;
  };
  teachers: TeacherSummaryRow[];
}

interface SessionLogRow {
  id: string;
  teacher_id: string;
  teacher_name: string;
  class_id: string | null;
  class_name: string | null;
  course_name: string;
  session_date: string;
  start_time: string;
  end_time: string;
  duration_minutes: number;
  duration_hours: number;
  session_type: SessionType;
  status: 'pointed' | 'validated' | 'rejected';
  source: string;
  attendance_linked: boolean;
  hourly_rate_dzd: number;
  amount_dzd: number;
  notes: string | null;
  rejection_reason: string | null;
}

interface VacationProfileRow {
  teacher_id: string;
  teacher_name: string;
  teacher_email: string;
  contract_type: 'vacataire' | 'permanent';
  hourly_rate_dzd: number;
  cm_rate_dzd: number | null;
  td_rate_dzd: number | null;
  tp_rate_dzd: number | null;
  tax_rate_percent: number;
  bank_rib: string | null;
  notes: string | null;
  configured: boolean;
}

async function downloadBlob(url: string, filename: string) {
  const res = await api.get(url, { responseType: 'blob' });
  const blobUrl = URL.createObjectURL(res.data as Blob);
  const link = document.createElement('a');
  link.href = blobUrl;
  link.download = filename;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(blobUrl), 1500);
}

interface VacationsAdminPanelProps {
  classes: SchoolClass[];
  staffMembers: StaffMember[];
  addToast: AddToastFn;
}

export default function VacationsAdminPanel({ classes, staffMembers, addToast }: VacationsAdminPanelProps) {
  const { t, locale } = useLocale();
  const { confirm } = useConfirm();
  const queryClient = useQueryClient();

  const [month, setMonth] = useState(() => todayInAlgiers().slice(0, 7));
  const [subTab, setSubTab] = useState<SubTab>('summary');
  const [teacherFilter, setTeacherFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [typeFilter, setTypeFilter] = useState('');

  const [editingProfile, setEditingProfile] = useState<VacationProfileRow | null>(null);
  const [creatingSession, setCreatingSession] = useState(false);
  const [rejectingSession, setRejectingSession] = useState<SessionLogRow | null>(null);
  const [rejectReason, setRejectReason] = useState('');
  const [closingTeacher, setClosingTeacher] = useState<TeacherSummaryRow | null>(null);

  const summaryQuery = useQuery<VacationSummaryResponse>({
    queryKey: ['vacations-summary', month],
    queryFn: async () => (await api.get('/vacations/summary', { params: { month } })).data,
  });

  const sessionsQuery = useQuery<SessionLogRow[]>({
    queryKey: ['vacations-sessions', month, teacherFilter, statusFilter, typeFilter],
    enabled: subTab === 'sessions',
    queryFn: async () =>
      (
        await api.get('/vacations/sessions', {
          params: {
            month,
            teacher_id: teacherFilter || undefined,
            status: statusFilter || undefined,
            session_type: typeFilter || undefined,
          },
        })
      ).data,
  });

  const profilesQuery = useQuery<VacationProfileRow[]>({
    queryKey: ['vacations-profiles'],
    enabled: subTab === 'rates' || creatingSession,
    queryFn: async () => (await api.get('/vacations/profiles')).data,
  });

  const teachersList = useMemo(() => {
    const fromSummary = summaryQuery.data?.teachers ?? [];
    if (fromSummary.length > 0) {
      return fromSummary.map((r) => ({ id: r.teacher_id, full_name: r.teacher_name }));
    }
    return staffMembers
      .filter((m) => m.role === 'teacher' && !m.deactivated_at)
      .map((m) => ({ id: m.id, full_name: m.full_name }));
  }, [staffMembers, summaryQuery.data?.teachers]);

  const refreshAll = () => {
    void queryClient.invalidateQueries({ queryKey: ['vacations-summary'] });
    void queryClient.invalidateQueries({ queryKey: ['vacations-sessions'] });
    void queryClient.invalidateQueries({ queryKey: ['vacations-profiles'] });
  };

  const syncMonthMutation = useMutation({
    mutationFn: async () =>
      (await api.post('/vacations/sync-month', { month, auto_validate: false })).data as {
        created: number;
        skipped: number;
        attendance_linked: number;
      },
    onSuccess: (res) => {
      refreshAll();
      addToast(
        t('vacations.toast.synced', {
          created: res.created,
          linked: res.attendance_linked,
          skipped: res.skipped,
        }),
        'success',
      );
    },
    onError: (err) => addToast(getApiErrorMessage(err), 'error'),
  });

  const bulkValidateMutation = useMutation({
    mutationFn: async (teacherId?: string) =>
      (await api.post('/vacations/sessions/bulk-validate', { month, teacher_id: teacherId || null })).data as {
        validated: number;
      },
    onSuccess: (res) => {
      refreshAll();
      addToast(t('vacations.toast.bulkValidated', { count: res.validated }), 'success');
    },
    onError: (err) => addToast(getApiErrorMessage(err), 'error'),
  });

  const validateOneMutation = useMutation({
    mutationFn: async (sessionId: string) => api.post(`/vacations/sessions/${sessionId}/validate`),
    onSuccess: () => {
      refreshAll();
      addToast(t('vacations.toast.sessionValidated'), 'success');
    },
    onError: (err) => addToast(getApiErrorMessage(err), 'error'),
  });

  const rejectOneMutation = useMutation({
    mutationFn: async ({ sessionId, reason }: { sessionId: string; reason: string }) =>
      api.post(`/vacations/sessions/${sessionId}/reject`, { reason }),
    onSuccess: () => {
      refreshAll();
      setRejectingSession(null);
      setRejectReason('');
      addToast(t('vacations.toast.sessionRejected'), 'success');
    },
    onError: (err) => addToast(getApiErrorMessage(err), 'error'),
  });

  const deleteOneMutation = useMutation({
    mutationFn: async (sessionId: string) => api.delete(`/vacations/sessions/${sessionId}`),
    onSuccess: () => {
      refreshAll();
      addToast(t('vacations.toast.sessionDeleted'), 'success');
    },
    onError: (err) => addToast(getApiErrorMessage(err), 'error'),
  });

  const summary = summaryQuery.data;
  const totals = summary?.totals;
  const money = (v: number) => formatDA(v, locale);
  const fmtHours = (h: number) =>
    `${h.toLocaleString(locale === 'ar' ? 'ar-DZ' : locale === 'en' ? 'en-US' : 'fr-DZ', {
      minimumFractionDigits: Number.isInteger(h) ? 0 : 2,
      maximumFractionDigits: 2,
    })} h`;

  const closureBadge = (status: 'open' | 'approved' | 'paid') => {
    if (status === 'paid') return <span className="status-badge status-badge--active">{t('vacations.closure.paid')}</span>;
    if (status === 'approved') return <span className="status-badge status-badge--warning">{t('vacations.closure.approved')}</span>;
    return <span className="badge badge-compact">{t('vacations.closure.open')}</span>;
  };

  return (
    <section className="admin-feature-panel animate-fade-in" aria-labelledby="vacations-title">
      <div className="glass-card dashboard-card-pad no-print">
        <div className="dashboard-toolbar">
          <div>
            <h2 id="vacations-title" className="dashboard-section-title dashboard-section-title--plain">
              <Calculator size={18} /> {t('vacations.admin.title')}
            </h2>
            <p className="dashboard-section-copy">{t('vacations.admin.copy')}</p>
          </div>
          <div className="management-actions vacation-toolbar-actions">
            <input
              type="month"
              className="form-input vacation-month-input"
              value={month}
              onChange={(e) => setMonth(e.target.value)}
              aria-label={t('vacations.monthLabel')}
            />
            <button
              type="button"
              className="btn btn-primary btn-compact"
              disabled={syncMonthMutation.isPending}
              onClick={() => syncMonthMutation.mutate()}
            >
              {syncMonthMutation.isPending ? <Loader2 size={14} className="spin-icon" /> : <RefreshCw size={14} />}
              {t('vacations.action.syncMonth')}
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-compact"
              disabled={!totals || totals.pending_sessions === 0 || bulkValidateMutation.isPending}
              onClick={() => {
                void confirm({
                  message: t('vacations.confirm.bulkValidate', { count: totals?.pending_sessions ?? 0 }),
                }).then((ok) => {
                  if (ok) bulkValidateMutation.mutate(undefined);
                });
              }}
            >
              <CheckCheck size={14} /> {t('vacations.action.validateAll')}
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-compact"
              onClick={() =>
                void downloadBlob(`/vacations/export?month=${encodeURIComponent(month)}`, `vacations_${month}.csv`).catch(() =>
                  addToast(t('common.errorGeneric'), 'error'),
                )
              }
            >
              <FileSpreadsheet size={14} /> {t('vacations.action.exportCsv')}
            </button>
            <button type="button" className="btn btn-secondary btn-compact" onClick={() => window.print()}>
              <Printer size={14} /> {t('vacations.action.printStatement')}
            </button>
          </div>
        </div>

        <div className="monthly-headline admin-kpi-grid">
          <div className="monthly-tile">
            <span className="monthly-tile-label">{t('vacations.kpi.validatedHours')}</span>
            <strong className="monthly-tile-value">{fmtHours(totals?.validated_hours ?? 0)}</strong>
            <span className="monthly-tile-note">
              {t('vacations.kpi.sessionsCount', { count: totals?.validated_sessions ?? 0 })}
            </span>
          </div>
          <div className="monthly-tile">
            <span className="monthly-tile-label">{t('vacations.kpi.pending')}</span>
            <strong className="monthly-tile-value">{totals?.pending_sessions ?? 0}</strong>
            <span className="monthly-tile-note">
              {fmtHours(totals?.pending_hours ?? 0)} · {money(totals?.pending_amount_dzd ?? 0)}
            </span>
          </div>
          <div className="monthly-tile">
            <span className="monthly-tile-label">{t('vacations.kpi.gross')}</span>
            <strong className="monthly-tile-value">{money(totals?.gross_amount_dzd ?? 0)}</strong>
            <span className="monthly-tile-note">
              {t('vacations.kpi.vacatairesCount', { count: totals?.vacataires_count ?? 0 })}
            </span>
          </div>
          <div className="monthly-tile">
            <span className="monthly-tile-label">{t('vacations.kpi.net')}</span>
            <strong className="monthly-tile-value">{money(totals?.net_amount_dzd ?? 0)}</strong>
            <span className="monthly-tile-note">
              {(totals?.tax_amount_dzd ?? 0) > 0
                ? t('vacations.kpi.afterIrg', { tax: money(totals?.tax_amount_dzd ?? 0) })
                : t('vacations.kpi.noIrg')}
            </span>
          </div>
        </div>

        <div className="admin-subtabs" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={subTab === 'summary'}
            className={`admin-subtab ${subTab === 'summary' ? 'admin-subtab--active' : ''}`}
            onClick={() => setSubTab('summary')}
          >
            <Banknote size={15} /> {t('vacations.tab.summary')}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={subTab === 'sessions'}
            className={`admin-subtab ${subTab === 'sessions' ? 'admin-subtab--active' : ''}`}
            onClick={() => setSubTab('sessions')}
          >
            <Clock size={15} /> {t('vacations.tab.sessions')}
            {(totals?.pending_sessions ?? 0) > 0 && (
              <span className="admin-subtab-badge">{totals?.pending_sessions}</span>
            )}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={subTab === 'rates'}
            className={`admin-subtab ${subTab === 'rates' ? 'admin-subtab--active' : ''}`}
            onClick={() => setSubTab('rates')}
          >
            <Settings2 size={15} /> {t('vacations.tab.rates')}
          </button>
        </div>
      </div>

      {/* Sub-tab 1: Monthly Summary (also print-ready statement!) */}
      {subTab === 'summary' && (
        <div className="glass-card dashboard-card-pad vacation-summary-sheet">
          <div className="vacation-print-header">
            <strong>{summary?.school_name}</strong>
            <h3>{t('vacations.print.statementTitle', { month })}</h3>
          </div>

          {summaryQuery.isLoading ? (
            <p className="dashboard-section-copy">{t('common.loading')}</p>
          ) : !summary || summary.teachers.length === 0 ? (
            <p className="dashboard-section-copy">{t('vacations.summary.empty')}</p>
          ) : (
            <div className="premium-table-wrapper">
              <table className="premium-table">
                <thead>
                  <tr>
                    <th>{t('vacations.col.teacher')}</th>
                    <th>{t('vacations.col.rate')}</th>
                    <th>{t('vacations.col.sessions')}</th>
                    <th>{t('vacations.col.hours')}</th>
                    <th>{t('vacations.col.gross')}</th>
                    <th>{t('vacations.col.irg')}</th>
                    <th>{t('vacations.col.net')}</th>
                    <th>{t('vacations.col.status')}</th>
                    <th className="no-print">{t('director.students.actions')}</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.teachers.map((row) => (
                    <tr key={row.teacher_id}>
                      <td>
                        <strong>{row.teacher_name}</strong>
                        <div className="table-cell-muted">
                          {t(`vacations.contract.${row.contract_type}`)}
                          {row.attendance_verified_sessions > 0 && (
                            <> · <ShieldCheck size={12} className="inline-icon" /> {row.attendance_verified_sessions} {t('vacations.proofShort')}</>
                          )}
                        </div>
                      </td>
                      <td>
                        {row.profile_configured ? (
                          <strong>{money(row.hourly_rate_dzd)}/h</strong>
                        ) : (
                          <span className="status-badge status-badge--warning">{t('vacations.rateNotSet')}</span>
                        )}
                      </td>
                      <td>
                        <div>{row.validated_sessions} {t('vacations.validatedShort')}</div>
                        {row.pending_sessions > 0 && (
                          <div className="table-cell-muted">+{row.pending_sessions} {t('vacations.pendingShort')}</div>
                        )}
                      </td>
                      <td>
                        <strong>{fmtHours(row.validated_hours)}</strong>
                        {row.pending_hours > 0 && (
                          <div className="table-cell-muted">+{fmtHours(row.pending_hours)}</div>
                        )}
                      </td>
                      <td className="fees-amount">{money(row.gross_amount_dzd)}</td>
                      <td className="table-cell-muted">
                        {row.tax_rate_percent > 0
                          ? `${row.tax_rate_percent}% (${money(row.tax_amount_dzd)})`
                          : '—'}
                      </td>
                      <td className="fees-amount"><strong>{money(row.net_amount_dzd)}</strong></td>
                      <td>
                        {closureBadge(row.closure_status)}
                        {row.payment_reference && <div className="table-cell-muted mono">{row.payment_reference}</div>}
                      </td>
                      <td className="no-print">
                        <div className="table-actions">
                          {row.pending_sessions > 0 && row.closure_status !== 'paid' && (
                            <button
                              type="button"
                              className="btn btn-primary btn-compact"
                              disabled={bulkValidateMutation.isPending}
                              onClick={() => bulkValidateMutation.mutate(row.teacher_id)}
                              title={t('vacations.action.validateTeacher')}
                            >
                              <Check size={14} />
                            </button>
                          )}
                          <button
                            type="button"
                            className="btn btn-secondary btn-compact"
                            onClick={() => {
                              setTeacherFilter(row.teacher_id);
                              setSubTab('sessions');
                            }}
                          >
                            {t('vacations.action.details')}
                          </button>
                          <button
                            type="button"
                            className="btn btn-secondary btn-compact"
                            onClick={() =>
                              void downloadBlob(
                                `/vacations/summary/${row.teacher_id}/pdf?month=${encodeURIComponent(month)}`,
                                `vacation_${row.teacher_name.toLowerCase().replaceAll(/\s+/g, '_')}_${month}.pdf`,
                              ).catch(() => addToast(t('common.errorGeneric'), 'error'))
                            }
                            title={t('vacations.action.slipPdf')}
                          >
                            <Download size={14} />
                          </button>
                          <button
                            type="button"
                            className="btn btn-secondary btn-compact"
                            onClick={() => setClosingTeacher(row)}
                          >
                            <CheckCircle2 size={14} /> {t('vacations.action.settle')}
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Sub-tab 2: Pointed Sessions Log */}
      {subTab === 'sessions' && (
        <div className="glass-card dashboard-card-pad no-print">
          <div className="dashboard-toolbar">
            <div className="fees-filters">
              <select className="form-input" value={teacherFilter} onChange={(e) => setTeacherFilter(e.target.value)}>
                <option value="">{t('vacations.filter.allTeachers')}</option>
                {teachersList.map((tr) => (
                  <option key={tr.id} value={tr.id}>{tr.full_name}</option>
                ))}
              </select>
              <select className="form-input" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
                <option value="">{t('vacations.filter.allStatuses')}</option>
                <option value="pointed">{t('vacations.sessionStatus.pointed')}</option>
                <option value="validated">{t('vacations.sessionStatus.validated')}</option>
                <option value="rejected">{t('vacations.sessionStatus.rejected')}</option>
              </select>
              <select className="form-input" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
                <option value="">{t('vacations.filter.allTypes')}</option>
                {(['CM', 'TD', 'TP', 'makeup', 'exam'] as SessionType[]).map((st) => (
                  <option key={st} value={st}>{t(`vacations.sessionType.${st}`)}</option>
                ))}
              </select>
            </div>
            <button type="button" className="btn btn-primary btn-compact" onClick={() => setCreatingSession(true)}>
              <Plus size={14} /> {t('vacations.action.addSession')}
            </button>
          </div>

          {sessionsQuery.isLoading ? (
            <p className="dashboard-section-copy">{t('common.loading')}</p>
          ) : (sessionsQuery.data ?? []).length === 0 ? (
            <p className="dashboard-section-copy">{t('vacations.sessions.empty')}</p>
          ) : (
            <div className="premium-table-wrapper">
              <table className="premium-table">
                <thead>
                  <tr>
                    <th>{t('vacations.col.dateTime')}</th>
                    <th>{t('vacations.col.teacher')}</th>
                    <th>{t('vacations.col.moduleClass')}</th>
                    <th>{t('vacations.col.type')}</th>
                    <th>{t('vacations.col.hours')}</th>
                    <th>{t('vacations.col.rate')}</th>
                    <th>{t('vacations.col.amount')}</th>
                    <th>{t('vacations.col.status')}</th>
                    <th>{t('director.students.actions')}</th>
                  </tr>
                </thead>
                <tbody>
                  {(sessionsQuery.data ?? []).map((s) => (
                    <tr key={s.id}>
                      <td>
                        <strong>{s.session_date}</strong>
                        <div className="table-cell-muted">{s.start_time} – {s.end_time}</div>
                      </td>
                      <td>{s.teacher_name}</td>
                      <td>
                        <strong>{s.course_name}</strong>
                        <div className="table-cell-muted">
                          {s.class_name || '—'}
                          {s.attendance_linked && (
                            <span className="attendance-proof-pill">
                              <ShieldCheck size={12} /> {t('vacations.attendanceVerified')}
                            </span>
                          )}
                        </div>
                      </td>
                      <td><span className="badge badge-compact">{t(`vacations.sessionType.${s.session_type}`)}</span></td>
                      <td>{fmtHours(s.duration_hours)}</td>
                      <td>{money(s.hourly_rate_dzd)}/h</td>
                      <td className="fees-amount"><strong>{money(s.amount_dzd)}</strong></td>
                      <td>
                        <span
                          className={`status-badge ${
                            s.status === 'validated'
                              ? 'status-badge--active'
                              : s.status === 'pointed'
                                ? 'status-badge--warning'
                                : 'status-badge--danger'
                          }`}
                        >
                          {t(`vacations.sessionStatus.${s.status}`)}
                        </span>
                        {s.rejection_reason && <div className="table-cell-muted">{s.rejection_reason}</div>}
                      </td>
                      <td>
                        <div className="table-actions">
                          {s.status !== 'validated' && (
                            <button
                              type="button"
                              className="btn btn-primary btn-compact"
                              onClick={() => validateOneMutation.mutate(s.id)}
                              title={t('vacations.action.validate')}
                            >
                              <Check size={14} />
                            </button>
                          )}
                          {s.status !== 'rejected' && (
                            <button
                              type="button"
                              className="btn btn-secondary btn-compact"
                              onClick={() => {
                                setRejectReason('');
                                setRejectingSession(s);
                              }}
                              title={t('vacations.action.reject')}
                            >
                              <XCircle size={14} />
                            </button>
                          )}
                          <button
                            type="button"
                            className="btn btn-danger btn-compact"
                            onClick={() => {
                              void confirm({ message: t('vacations.confirm.deleteSession'), danger: true }).then((ok) => {
                                if (ok) deleteOneMutation.mutate(s.id);
                              });
                            }}
                            title={t('common.delete')}
                          >
                            <Trash2 size={14} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Sub-tab 3: Teacher Hourly Rates Configuration */}
      {subTab === 'rates' && (
        <div className="glass-card dashboard-card-pad no-print">
          <h3 className="dashboard-section-title dashboard-section-title--plain">{t('vacations.rates.title')}</h3>
          <p className="dashboard-section-copy dashboard-section-copy--spaced">{t('vacations.rates.copy')}</p>

          {profilesQuery.isLoading ? (
            <p className="dashboard-section-copy">{t('common.loading')}</p>
          ) : (profilesQuery.data ?? []).length === 0 ? (
            <p className="dashboard-section-copy">{t('vacations.summary.empty')}</p>
          ) : (
            <div className="premium-table-wrapper">
              <table className="premium-table">
                <thead>
                  <tr>
                    <th>{t('vacations.col.teacher')}</th>
                    <th>{t('vacations.col.contract')}</th>
                    <th>{t('vacations.col.defaultRate')}</th>
                    <th>CM / TD / TP</th>
                    <th>{t('vacations.col.irg')}</th>
                    <th>RIB / CCP</th>
                    <th>{t('director.students.actions')}</th>
                  </tr>
                </thead>
                <tbody>
                  {(profilesQuery.data ?? []).map((p) => (
                    <tr key={p.teacher_id}>
                      <td>
                        <strong>{p.teacher_name}</strong>
                        <div className="table-cell-muted">{p.teacher_email}</div>
                      </td>
                      <td>
                        <span className={`badge badge-compact ${p.contract_type === 'vacataire' ? 'badge-warning' : ''}`}>
                          {t(`vacations.contract.${p.contract_type}`)}
                        </span>
                      </td>
                      <td><strong>{money(p.hourly_rate_dzd)}/h</strong></td>
                      <td className="table-cell-muted">
                        {[
                          p.cm_rate_dzd != null ? `CM: ${money(p.cm_rate_dzd)}` : null,
                          p.td_rate_dzd != null ? `TD: ${money(p.td_rate_dzd)}` : null,
                          p.tp_rate_dzd != null ? `TP: ${money(p.tp_rate_dzd)}` : null,
                        ]
                          .filter(Boolean)
                          .join(' · ') || '—'}
                      </td>
                      <td>{p.tax_rate_percent > 0 ? `${p.tax_rate_percent}%` : '0%'}</td>
                      <td className="mono table-cell-muted">{p.bank_rib || '—'}</td>
                      <td>
                        <button
                          type="button"
                          className="btn btn-secondary btn-compact"
                          onClick={() => setEditingProfile(p)}
                        >
                          <Settings2 size={14} /> {t('vacations.action.configure')}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Profile Rate Configuration Modal */}
      {editingProfile && (
        <RateConfigModal
          profile={editingProfile}
          onClose={() => setEditingProfile(null)}
          onSaved={() => {
            setEditingProfile(null);
            refreshAll();
            addToast(t('vacations.toast.rateSaved'), 'success');
          }}
          onError={(msg) => addToast(msg, 'error')}
        />
      )}

      {/* Manual Admin Session Creation Modal */}
      {creatingSession && (
        <AddSessionModal
          teachers={teachersList}
          classes={classes}
          onClose={() => setCreatingSession(false)}
          onSaved={() => {
            setCreatingSession(false);
            refreshAll();
            addToast(t('vacations.toast.sessionAdded'), 'success');
          }}
          onError={(msg) => addToast(msg, 'error')}
        />
      )}

      {/* Reject Session Modal */}
      {rejectingSession && (
        <Modal title={t('vacations.action.rejectTitle')} onClose={() => setRejectingSession(null)}>
          <form
            className="stacked-form"
            onSubmit={(e) => {
              e.preventDefault();
              if (rejectReason.trim().length < 2) return;
              rejectOneMutation.mutate({ sessionId: rejectingSession.id, reason: rejectReason.trim() });
            }}
          >
            <div className="form-group">
              <label className="form-label" htmlFor="vac-reject-reason">{t('docs.reasonLabel')}</label>
              <textarea
                id="vac-reject-reason"
                className="form-input"
                rows={3}
                value={rejectReason}
                onChange={(e) => setRejectReason(e.target.value)}
                required
              />
            </div>
            <div className="table-actions">
              <button type="submit" className="btn btn-danger" disabled={rejectOneMutation.isPending}>
                {t('vacations.action.reject')}
              </button>
              <button type="button" className="btn btn-secondary" onClick={() => setRejectingSession(null)}>
                {t('common.cancel')}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {/* Monthly Closure / Mark Paid Modal */}
      {closingTeacher && (
        <ClosureModal
          teacher={closingTeacher}
          month={month}
          onClose={() => setClosingTeacher(null)}
          onSaved={() => {
            setClosingTeacher(null);
            refreshAll();
            addToast(t('vacations.toast.closureSaved'), 'success');
          }}
          onError={(msg) => addToast(msg, 'error')}
        />
      )}
    </section>
  );
}

function RateConfigModal({
  profile,
  onClose,
  onSaved,
  onError,
}: {
  profile: VacationProfileRow;
  onClose: () => void;
  onSaved: () => void;
  onError: (msg: string) => void;
}) {
  const { t } = useLocale();
  const [contractType, setContractType] = useState<'vacataire' | 'permanent'>(profile.contract_type);
  const [hourlyRate, setHourlyRate] = useState(String(profile.hourly_rate_dzd || 2500));
  const [cmRate, setCmRate] = useState(profile.cm_rate_dzd != null ? String(profile.cm_rate_dzd) : '');
  const [tdRate, setTdRate] = useState(profile.td_rate_dzd != null ? String(profile.td_rate_dzd) : '');
  const [tpRate, setTpRate] = useState(profile.tp_rate_dzd != null ? String(profile.tp_rate_dzd) : '');
  const [taxRate, setTaxRate] = useState(String(profile.tax_rate_percent || 0));
  const [rib, setRib] = useState(profile.bank_rib || '');

  const saveMutation = useMutation({
    mutationFn: async () =>
      api.put(`/vacations/profiles/${profile.teacher_id}`, {
        contract_type: contractType,
        hourly_rate_dzd: Number(hourlyRate || 0),
        cm_rate_dzd: cmRate.trim() ? Number(cmRate) : null,
        td_rate_dzd: tdRate.trim() ? Number(tdRate) : null,
        tp_rate_dzd: tpRate.trim() ? Number(tpRate) : null,
        tax_rate_percent: Number(taxRate || 0),
        bank_rib: rib.trim() || null,
      }),
    onSuccess: onSaved,
    onError: (err) => onError(getApiErrorMessage(err)),
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    saveMutation.mutate();
  };

  return (
    <Modal title={`${t('vacations.rates.modalTitle')} — ${profile.teacher_name}`} onClose={onClose}>
      <form className="stacked-form" onSubmit={handleSubmit}>
        <div className="admin-form-grid">
          <div className="form-group">
            <label className="form-label" htmlFor="vac-contract">{t('vacations.col.contract')}</label>
            <select
              id="vac-contract"
              className="form-input"
              value={contractType}
              onChange={(e) => setContractType(e.target.value as 'vacataire' | 'permanent')}
            >
              <option value="vacataire">{t('vacations.contract.vacataire')}</option>
              <option value="permanent">{t('vacations.contract.permanent')}</option>
            </select>
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="vac-default-rate">{t('vacations.col.defaultRate')}</label>
            <input
              id="vac-default-rate"
              className="form-input"
              type="number"
              min="0"
              step="50"
              value={hourlyRate}
              onChange={(e) => setHourlyRate(e.target.value)}
              required
            />
          </div>
        </div>
        <div className="admin-form-grid-3">
          <div className="form-group">
            <label className="form-label" htmlFor="vac-cm-rate">CM (DA/h)</label>
            <input
              id="vac-cm-rate"
              className="form-input"
              type="number"
              min="0"
              step="50"
              value={cmRate}
              onChange={(e) => setCmRate(e.target.value)}
              placeholder={t('vacations.optional')}
            />
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="vac-td-rate">TD (DA/h)</label>
            <input
              id="vac-td-rate"
              className="form-input"
              type="number"
              min="0"
              step="50"
              value={tdRate}
              onChange={(e) => setTdRate(e.target.value)}
              placeholder={t('vacations.optional')}
            />
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="vac-tp-rate">TP (DA/h)</label>
            <input
              id="vac-tp-rate"
              className="form-input"
              type="number"
              min="0"
              step="50"
              value={tpRate}
              onChange={(e) => setTpRate(e.target.value)}
              placeholder={t('vacations.optional')}
            />
          </div>
        </div>
        <div className="admin-form-grid">
          <div className="form-group">
            <label className="form-label" htmlFor="vac-tax">{t('vacations.rates.irgLabel')}</label>
            <input
              id="vac-tax"
              className="form-input"
              type="number"
              min="0"
              max="50"
              step="0.5"
              value={taxRate}
              onChange={(e) => setTaxRate(e.target.value)}
            />
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="vac-rib">RIB / CCP</label>
            <input
              id="vac-rib"
              className="form-input"
              value={rib}
              onChange={(e) => setRib(e.target.value)}
              placeholder="00799999..."
            />
          </div>
        </div>
        <div className="table-actions">
          <button type="submit" className="btn btn-primary" disabled={saveMutation.isPending}>
            {saveMutation.isPending && <Loader2 size={14} className="spin-icon" />}
            {t('common.save')}
          </button>
          <button type="button" className="btn btn-secondary" onClick={onClose}>
            {t('common.cancel')}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function AddSessionModal({
  teachers,
  classes,
  onClose,
  onSaved,
  onError,
}: {
  teachers: Array<{ id: string; full_name: string }>;
  classes: SchoolClass[];
  onClose: () => void;
  onSaved: () => void;
  onError: (msg: string) => void;
}) {
  const { t } = useLocale();
  const [teacherId, setTeacherId] = useState(teachers[0]?.id || '');
  const [classId, setClassId] = useState(classes[0]?.id || '');
  const [courseName, setCourseName] = useState('');
  const [sessionDate, setSessionDate] = useState(todayInAlgiers());
  const [startTime, setStartTime] = useState('08:30');
  const [endTime, setEndTime] = useState('10:00');
  const [sessionType, setSessionType] = useState<SessionType>('CM');
  const [customRate, setCustomRate] = useState('');
  const [autoValidate, setAutoValidate] = useState(true);
  const [notes, setNotes] = useState('');

  const createMutation = useMutation({
    mutationFn: async () =>
      api.post('/vacations/sessions', {
        teacher_id: teacherId,
        class_id: classId || null,
        course_name: courseName.trim(),
        session_date: sessionDate,
        start_time: startTime,
        end_time: endTime,
        session_type: sessionType,
        source: 'admin',
        hourly_rate_dzd: customRate.trim() ? Number(customRate) : null,
        auto_validate: autoValidate,
        notes: notes.trim() || null,
      }),
    onSuccess: onSaved,
    onError: (err) => onError(getApiErrorMessage(err)),
  });

  return (
    <Modal title={t('vacations.action.addSession')} onClose={onClose}>
      <form
        className="stacked-form"
        onSubmit={(e) => {
          e.preventDefault();
          createMutation.mutate();
        }}
      >
        <div className="admin-form-grid">
          <div className="form-group">
            <label className="form-label" htmlFor="vac-add-teacher">{t('vacations.col.teacher')}</label>
            <select
              id="vac-add-teacher"
              className="form-input"
              value={teacherId}
              onChange={(e) => setTeacherId(e.target.value)}
              required
            >
              {teachers.map((tr) => (
                <option key={tr.id} value={tr.id}>{tr.full_name}</option>
              ))}
            </select>
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="vac-add-class">{t('codes.class')}</label>
            <select
              id="vac-add-class"
              className="form-input"
              value={classId}
              onChange={(e) => setClassId(e.target.value)}
            >
              <option value="">—</option>
              {classes.map((cls) => (
                <option key={cls.id} value={cls.id}>{cls.name}</option>
              ))}
            </select>
          </div>
        </div>

        <div className="admin-form-grid">
          <div className="form-group">
            <label className="form-label" htmlFor="vac-add-course">{t('vacations.col.moduleClass')}</label>
            <input
              id="vac-add-course"
              className="form-input"
              value={courseName}
              onChange={(e) => setCourseName(e.target.value)}
              placeholder={t('vacations.modulePlaceholder')}
              required
            />
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="vac-add-type">{t('vacations.col.type')}</label>
            <select
              id="vac-add-type"
              className="form-input"
              value={sessionType}
              onChange={(e) => setSessionType(e.target.value as SessionType)}
            >
              {(['CM', 'TD', 'TP', 'makeup', 'exam'] as SessionType[]).map((st) => (
                <option key={st} value={st}>{t(`vacations.sessionType.${st}`)}</option>
              ))}
            </select>
          </div>
        </div>

        <div className="admin-form-grid-3">
          <div className="form-group">
            <label className="form-label" htmlFor="vac-add-date">{t('fees.date')}</label>
            <input
              id="vac-add-date"
              className="form-input"
              type="date"
              value={sessionDate}
              onChange={(e) => setSessionDate(e.target.value)}
              required
            />
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="vac-add-start">{t('teacher.examStartTime')}</label>
            <input
              id="vac-add-start"
              className="form-input"
              type="time"
              value={startTime}
              onChange={(e) => setStartTime(e.target.value)}
              required
            />
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="vac-add-end">{t('teacher.examEndTime')}</label>
            <input
              id="vac-add-end"
              className="form-input"
              type="time"
              value={endTime}
              onChange={(e) => setEndTime(e.target.value)}
              required
            />
          </div>
        </div>

        <div className="admin-form-grid">
          <div className="form-group">
            <label className="form-label" htmlFor="vac-add-rate">{t('vacations.customRateOptional')}</label>
            <input
              id="vac-add-rate"
              className="form-input"
              type="number"
              min="0"
              step="50"
              value={customRate}
              onChange={(e) => setCustomRate(e.target.value)}
              placeholder={t('vacations.profileRateDefault')}
            />
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="vac-add-notes">{t('fees.note')}</label>
            <input
              id="vac-add-notes"
              className="form-input"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
          </div>
        </div>

        <label className="checkbox-row">
          <input
            type="checkbox"
            checked={autoValidate}
            onChange={(e) => setAutoValidate(e.target.checked)}
          />
          <span>{t('vacations.autoValidateNow')}</span>
        </label>

        <div className="table-actions">
          <button type="submit" className="btn btn-primary" disabled={createMutation.isPending}>
            {createMutation.isPending && <Loader2 size={14} className="spin-icon" />}
            {t('common.save')}
          </button>
          <button type="button" className="btn btn-secondary" onClick={onClose}>
            {t('common.cancel')}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function ClosureModal({
  teacher,
  month,
  onClose,
  onSaved,
  onError,
}: {
  teacher: TeacherSummaryRow;
  month: string;
  onClose: () => void;
  onSaved: () => void;
  onError: (msg: string) => void;
}) {
  const { t, locale } = useLocale();
  const [status, setStatus] = useState<'approved' | 'paid'>(teacher.closure_status === 'paid' ? 'paid' : 'approved');
  const [paymentRef, setPaymentRef] = useState(teacher.payment_reference || '');
  const [notes, setNotes] = useState('');

  const saveMutation = useMutation({
    mutationFn: async () =>
      api.post('/vacations/closures', {
        teacher_id: teacher.teacher_id,
        month,
        status,
        payment_reference: paymentRef.trim() || null,
        notes: notes.trim() || null,
      }),
    onSuccess: onSaved,
    onError: (err) => onError(getApiErrorMessage(err)),
  });

  return (
    <Modal title={`${t('vacations.closure.modalTitle')} — ${teacher.teacher_name}`} onClose={onClose}>
      <p className="dashboard-section-copy dashboard-section-copy--spaced">
        {t('vacations.closure.summaryLine', {
          month,
          hours: teacher.validated_hours,
          net: formatDA(teacher.net_amount_dzd, locale),
        })}
      </p>
      <form
        className="stacked-form"
        onSubmit={(e) => {
          e.preventDefault();
          saveMutation.mutate();
        }}
      >
        <div className="form-group">
          <label className="form-label" htmlFor="vac-closure-status">{t('vacations.col.status')}</label>
          <select
            id="vac-closure-status"
            className="form-input"
            value={status}
            onChange={(e) => setStatus(e.target.value as 'approved' | 'paid')}
          >
            <option value="approved">{t('vacations.closure.approved')}</option>
            <option value="paid">{t('vacations.closure.paid')}</option>
          </select>
        </div>
        <div className="form-group">
          <label className="form-label" htmlFor="vac-closure-ref">{t('vacations.closure.paymentRef')}</label>
          <input
            id="vac-closure-ref"
            className="form-input"
            value={paymentRef}
            onChange={(e) => setPaymentRef(e.target.value)}
            placeholder="VIR-2026-12-001"
          />
        </div>
        <div className="form-group">
          <label className="form-label" htmlFor="vac-closure-notes">{t('fees.note')}</label>
          <input
            id="vac-closure-notes"
            className="form-input"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />
        </div>
        <div className="table-actions">
          <button type="submit" className="btn btn-primary" disabled={saveMutation.isPending}>
            {saveMutation.isPending && <Loader2 size={14} className="spin-icon" />}
            {t('common.save')}
          </button>
          <button type="button" className="btn btn-secondary" onClick={onClose}>
            {t('common.cancel')}
          </button>
        </div>
      </form>
    </Modal>
  );
}
