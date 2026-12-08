import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Calculator,
  CheckCircle2,
  Clock,
  Download,
  Loader2,
  Plus,
  ShieldCheck,
  Trash2,
} from 'lucide-react';
import { api } from '../../lib/api';
import { getApiErrorMessage, todayInAlgiers } from '../../lib/formatters';
import { useLocale } from '../../lib/i18n';
import { formatDA } from '../../lib/money';
import type { AddTeacherToastFn, SchoolClass } from './types';

type SessionType = 'CM' | 'TD' | 'TP' | 'exam' | 'makeup';

interface TodaySlotItem {
  schedule_slot_id: string;
  class_id: string;
  class_name: string | null;
  course_id: string | null;
  course_name: string;
  session_date: string;
  start_time: string;
  end_time: string;
  duration_minutes: number;
  duration_hours: number;
  session_type: SessionType;
  room: string | null;
  attendance_recorded_today: boolean;
  already_pointed: boolean;
  session_log_id: string | null;
  session_status: string | null;
  estimated_rate_dzd: number;
  estimated_amount_dzd: number;
}

interface TodayResponse {
  date: string;
  profile: {
    contract_type: string;
    hourly_rate_dzd: number;
    cm_rate_dzd: number | null;
    td_rate_dzd: number | null;
    tp_rate_dzd: number | null;
    tax_rate_percent: number;
    configured: boolean;
  };
  sessions: TodaySlotItem[];
}

interface SessionRow {
  id: string;
  class_name: string | null;
  course_name: string;
  session_date: string;
  start_time: string;
  end_time: string;
  duration_hours: number;
  session_type: SessionType;
  status: 'pointed' | 'validated' | 'rejected';
  attendance_linked: boolean;
  hourly_rate_dzd: number;
  amount_dzd: number;
  rejection_reason: string | null;
}

interface MySummaryResponse {
  month: string;
  teachers: Array<{
    teacher_id: string;
    hourly_rate_dzd: number;
    validated_sessions: number;
    pending_sessions: number;
    validated_hours: number;
    pending_hours: number;
    gross_amount_dzd: number;
    tax_rate_percent: number;
    tax_amount_dzd: number;
    net_amount_dzd: number;
    estimated_net_dzd: number;
    closure_status: 'open' | 'approved' | 'paid';
  }>;
}

interface TeacherVacationsTabProps {
  classes: SchoolClass[];
  myId?: string;
  addToast: AddTeacherToastFn;
}

export default function TeacherVacationsTab({ classes, myId, addToast }: TeacherVacationsTabProps) {
  const { t, locale } = useLocale();
  const queryClient = useQueryClient();

  const [month, setMonth] = useState(() => todayInAlgiers().slice(0, 7));
  const [classId, setClassId] = useState(classes[0]?.id || '');
  const [courseName, setCourseName] = useState('');
  const [sessionDate, setSessionDate] = useState(todayInAlgiers());
  const [startTime, setStartTime] = useState('08:30');
  const [endTime, setEndTime] = useState('10:00');
  const [sessionType, setSessionType] = useState<SessionType>('CM');
  const [notes, setNotes] = useState('');

  const todayQuery = useQuery<TodayResponse>({
    queryKey: ['teacher', 'vacations-today'],
    queryFn: async () => (await api.get('/vacations/my-today')).data,
  });

  const summaryQuery = useQuery<MySummaryResponse>({
    queryKey: ['teacher', 'vacations-summary', month],
    queryFn: async () => (await api.get('/vacations/summary', { params: { month } })).data,
  });

  const sessionsQuery = useQuery<SessionRow[]>({
    queryKey: ['teacher', 'vacations-sessions', month],
    queryFn: async () => (await api.get('/vacations/sessions', { params: { month } })).data,
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ['teacher', 'vacations-today'] });
    void queryClient.invalidateQueries({ queryKey: ['teacher', 'vacations-summary'] });
    void queryClient.invalidateQueries({ queryKey: ['teacher', 'vacations-sessions'] });
  };

  const quickPointMutation = useMutation({
    mutationFn: async (slot: TodaySlotItem) =>
      api.post('/vacations/sessions', {
        class_id: slot.class_id,
        course_id: slot.course_id,
        schedule_slot_id: slot.schedule_slot_id,
        course_name: slot.course_name,
        session_date: slot.session_date,
        start_time: slot.start_time,
        end_time: slot.end_time,
        session_type: slot.session_type,
        source: 'timetable_checkin',
      }),
    onSuccess: () => {
      refresh();
      addToast(t('vacations.toast.sessionPointed'), 'success');
    },
    onError: (err) => addToast(getApiErrorMessage(err), 'error'),
  });

  const manualPointMutation = useMutation({
    mutationFn: async () =>
      api.post('/vacations/sessions', {
        class_id: classId || null,
        course_name: courseName.trim(),
        session_date: sessionDate,
        start_time: startTime,
        end_time: endTime,
        session_type: sessionType,
        source: 'manual',
        notes: notes.trim() || null,
      }),
    onSuccess: () => {
      setCourseName('');
      setNotes('');
      refresh();
      addToast(t('vacations.toast.sessionPointed'), 'success');
    },
    onError: (err) => addToast(getApiErrorMessage(err), 'error'),
  });

  const deleteMutation = useMutation({
    mutationFn: async (id: string) => api.delete(`/vacations/sessions/${id}`),
    onSuccess: () => {
      refresh();
      addToast(t('vacations.toast.sessionDeleted'), 'success');
    },
    onError: (err) => addToast(getApiErrorMessage(err), 'error'),
  });

  const handleManualSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!courseName.trim()) return;
    manualPointMutation.mutate();
  };

  const handleDownloadSlip = async () => {
    const teacherId = myId || summaryQuery.data?.teachers?.[0]?.teacher_id;
    if (!teacherId) return;
    try {
      const res = await api.get(`/vacations/summary/${teacherId}/pdf`, {
        params: { month },
        responseType: 'blob',
      });
      const url = URL.createObjectURL(res.data as Blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `ma_fiche_vacation_${month}.pdf`;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1500);
    } catch {
      addToast(t('common.errorGeneric'), 'error');
    }
  };

  const myRow = summaryQuery.data?.teachers?.[0];
  const profile = todayQuery.data?.profile;
  const todaySlots = todayQuery.data?.sessions ?? [];
  const money = (v: number) => formatDA(v, locale);

  return (
    <div className="animate-fade-in teacher-vacations-tab" role="tabpanel">
      <div className="dashboard-toolbar">
        <div>
          <h3 className="dashboard-section-title dashboard-section-title--tight">
            <Calculator size={17} /> {t('vacations.teacher.title')}
          </h3>
          <p className="dashboard-section-copy">{t('vacations.teacher.copy')}</p>
        </div>
        <div className="management-actions">
          <input
            type="month"
            className="form-input vacation-month-input"
            value={month}
            onChange={(e) => setMonth(e.target.value)}
            aria-label={t('vacations.monthLabel')}
          />
          <button type="button" className="btn btn-secondary btn-compact" onClick={() => void handleDownloadSlip()}>
            <Download size={14} /> {t('vacations.action.slipPdf')}
          </button>
        </div>
      </div>

      {/* KPIs */}
      <div className="monthly-headline admin-kpi-grid">
        <div className="monthly-tile">
          <span className="monthly-tile-label">{t('vacations.col.defaultRate')}</span>
          <strong className="monthly-tile-value">
            {profile?.configured ? `${money(profile.hourly_rate_dzd)}/h` : '—'}
          </strong>
          <span className="monthly-tile-note">
            {profile?.configured ? t(`vacations.contract.${profile.contract_type}`) : t('vacations.rateNotSet')}
          </span>
        </div>
        <div className="monthly-tile">
          <span className="monthly-tile-label">{t('vacations.kpi.validatedHours')}</span>
          <strong className="monthly-tile-value">{(myRow?.validated_hours ?? 0).toFixed(2)} h</strong>
          <span className="monthly-tile-note">
            {t('vacations.kpi.sessionsCount', { count: myRow?.validated_sessions ?? 0 })}
          </span>
        </div>
        <div className="monthly-tile">
          <span className="monthly-tile-label">{t('vacations.kpi.pending')}</span>
          <strong className="monthly-tile-value">{(myRow?.pending_hours ?? 0).toFixed(2)} h</strong>
          <span className="monthly-tile-note">
            {t('vacations.kpi.sessionsCount', { count: myRow?.pending_sessions ?? 0 })}
          </span>
        </div>
        <div className="monthly-tile">
          <span className="monthly-tile-label">{t('vacations.kpi.net')}</span>
          <strong className="monthly-tile-value">{money(myRow?.net_amount_dzd ?? 0)}</strong>
          <span className="monthly-tile-note">
            {t('vacations.teacher.estimated', { amount: money(myRow?.estimated_net_dzd ?? 0) })}
          </span>
        </div>
      </div>

      {/* Today's 1-click check-in */}
      <div className="vacation-today-box">
        <h4 className="dashboard-section-title dashboard-section-title--plain">
          <Clock size={16} /> {t('vacations.teacher.todayTitle')}
        </h4>
        {todayQuery.isLoading ? (
          <p className="empty-list-copy">{t('common.loading')}</p>
        ) : todaySlots.length === 0 ? (
          <p className="empty-list-copy">{t('vacations.teacher.noSlotsToday')}</p>
        ) : (
          <div className="vacation-today-list">
            {todaySlots.map((slot) => (
              <div key={`${slot.schedule_slot_id}-${slot.start_time}`} className="vacation-today-card">
                <div>
                  <strong>{slot.course_name}</strong>
                  <div className="table-cell-muted">
                    {slot.class_name || '—'} · {slot.start_time} – {slot.end_time} ({slot.duration_hours} h)
                    {slot.room ? ` · ${slot.room}` : ''}
                  </div>
                  <div className="vacation-today-badges">
                    {slot.attendance_recorded_today && (
                      <span className="attendance-proof-pill">
                        <ShieldCheck size={12} /> {t('vacations.attendanceVerified')}
                      </span>
                    )}
                    {slot.estimated_amount_dzd > 0 && (
                      <span className="badge badge-compact">{money(slot.estimated_amount_dzd)}</span>
                    )}
                  </div>
                </div>
                {slot.already_pointed ? (
                  <span className="status-badge status-badge--active">
                    <CheckCircle2 size={14} /> {t('vacations.teacher.alreadyPointed')}
                  </span>
                ) : (
                  <button
                    type="button"
                    className="btn btn-primary btn-compact"
                    disabled={quickPointMutation.isPending}
                    onClick={() => quickPointMutation.mutate(slot)}
                  >
                    {quickPointMutation.isPending ? <Loader2 size={14} className="spin-icon" /> : <CheckCircle2 size={14} />}
                    {t('vacations.teacher.pointNow')}
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Manual session declaration + Monthly history */}
      <div className="teacher-homework-entry-grid">
        <form className="stacked-form teacher-homework-form" onSubmit={handleManualSubmit}>
          <h4 className="dashboard-section-title dashboard-section-title--plain">
            <Plus size={16} /> {t('vacations.teacher.declareTitle')}
          </h4>
          <div className="form-group">
            <label className="form-label" htmlFor="tv-class">{t('teacher.class')}</label>
            <select id="tv-class" className="form-input" value={classId} onChange={(e) => setClassId(e.target.value)}>
              <option value="">—</option>
              {classes.map((cls) => (
                <option key={cls.id} value={cls.id}>{cls.name}</option>
              ))}
            </select>
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="tv-course">{t('vacations.col.moduleClass')}</label>
            <input
              id="tv-course"
              className="form-input"
              value={courseName}
              onChange={(e) => setCourseName(e.target.value)}
              placeholder={t('vacations.modulePlaceholder')}
              required
            />
          </div>
          <div className="teacher-homework-form-row">
            <div className="form-group">
              <label className="form-label" htmlFor="tv-type">{t('vacations.col.type')}</label>
              <select
                id="tv-type"
                className="form-input"
                value={sessionType}
                onChange={(e) => setSessionType(e.target.value as SessionType)}
              >
                {(['CM', 'TD', 'TP', 'makeup', 'exam'] as SessionType[]).map((st) => (
                  <option key={st} value={st}>{t(`vacations.sessionType.${st}`)}</option>
                ))}
              </select>
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="tv-date">{t('fees.date')}</label>
              <input
                id="tv-date"
                className="form-input"
                type="date"
                value={sessionDate}
                onChange={(e) => setSessionDate(e.target.value)}
                required
              />
            </div>
          </div>
          <div className="teacher-homework-form-row">
            <div className="form-group">
              <label className="form-label" htmlFor="tv-start">{t('teacher.examStartTime')}</label>
              <input
                id="tv-start"
                className="form-input"
                type="time"
                value={startTime}
                onChange={(e) => setStartTime(e.target.value)}
                required
              />
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="tv-end">{t('teacher.examEndTime')}</label>
              <input
                id="tv-end"
                className="form-input"
                type="time"
                value={endTime}
                onChange={(e) => setEndTime(e.target.value)}
                required
              />
            </div>
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="tv-notes">{t('fees.note')}</label>
            <input id="tv-notes" className="form-input" value={notes} onChange={(e) => setNotes(e.target.value)} />
          </div>
          <button type="submit" className="btn btn-primary btn-full" disabled={manualPointMutation.isPending}>
            {manualPointMutation.isPending ? <Loader2 size={15} className="spin-icon" /> : <Plus size={15} />}
            {t('vacations.teacher.declareBtn')}
          </button>
        </form>

        <div>
          <h4 className="dashboard-section-title">{t('vacations.teacher.monthLogTitle', { month })}</h4>
          {sessionsQuery.isLoading ? (
            <p className="empty-list-copy">{t('common.loading')}</p>
          ) : (sessionsQuery.data ?? []).length === 0 ? (
            <p className="empty-list-copy">{t('vacations.sessions.empty')}</p>
          ) : (
            <div className="premium-table-wrapper">
              <table className="premium-table">
                <thead>
                  <tr>
                    <th>{t('vacations.col.dateTime')}</th>
                    <th>{t('vacations.col.moduleClass')}</th>
                    <th>{t('vacations.col.hours')}</th>
                    <th>{t('vacations.col.amount')}</th>
                    <th>{t('vacations.col.status')}</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {(sessionsQuery.data ?? []).map((s) => (
                    <tr key={s.id}>
                      <td>
                        <strong>{s.session_date}</strong>
                        <div className="table-cell-muted">{s.start_time} – {s.end_time}</div>
                      </td>
                      <td>
                        <strong>{s.course_name}</strong>
                        <div className="table-cell-muted">
                          {t(`vacations.sessionType.${s.session_type}`)}
                          {s.class_name ? ` · ${s.class_name}` : ''}
                        </div>
                      </td>
                      <td>{s.duration_hours} h</td>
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
                        {s.status === 'pointed' && (
                          <button
                            type="button"
                            className="btn btn-danger btn-compact"
                            onClick={() => deleteMutation.mutate(s.id)}
                            title={t('common.delete')}
                          >
                            <Trash2 size={14} />
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
