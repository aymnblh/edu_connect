import { useMemo, useState, type FormEvent } from 'react';
import { createPortal } from 'react-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Calendar,
  CheckCircle2,
  Clock,
  Download,
  FileCheck2,
  Loader2,
  MapPin,
  Plus,
  Trash2,
  UserCheck,
  Users,
  X,
} from 'lucide-react';
import { useConfirm } from '../confirmContextValue';
import { api } from '../../lib/api';
import { formatShortDate, getApiErrorMessage } from '../../lib/formatters';
import { useLocale } from '../../lib/i18n';

export type ActivityType = 'club' | 'trip' | 'competition' | 'conference' | 'solidarity';
type RegStatus = 'registered' | 'confirmed' | 'cancelled';

interface EnrolledChild {
  id: string;
  full_name: string;
}

interface MyRegistrationSummary {
  id: string;
  student_id?: string | null;
  student_name?: string | null;
  status: RegStatus;
  consent_granted: boolean;
  consented_at?: string | null;
}

interface CampusActivity {
  id: string;
  school_id: string;
  broadcast_group_id?: string | null;
  is_network_wide: boolean;
  activity_type: ActivityType;
  title: string;
  description: string;
  organizer?: string | null;
  location?: string | null;
  starts_on?: string | null;
  ends_on?: string | null;
  schedule_text?: string | null;
  price_dzd?: number | null;
  max_spots?: number | null;
  requires_consent: boolean;
  is_active: boolean;
  created_at: string;
  schools_count: number;
  registered_count: number;
  spots_left?: number | null;
  my_registrations: MyRegistrationSummary[];
}

interface ActivityRegistration {
  id: string;
  activity_id: string;
  user_id: string;
  user_name?: string | null;
  student_id?: string | null;
  student_name?: string | null;
  status: RegStatus;
  consent_granted: boolean;
  consented_at?: string | null;
  consent_note?: string | null;
  created_at: string;
}

interface CampusActivitiesTabProps {
  activeRole: string | null;
  showToast: (message: string, isError?: boolean) => void;
  createModalOpen: boolean;
  setCreateModalOpen: (open: boolean) => void;
}

const emptyActivityForm = {
  activity_type: 'club' as ActivityType,
  title: '',
  description: '',
  organizer: '',
  location: '',
  starts_on: '',
  ends_on: '',
  schedule_text: '',
  price_dzd: '',
  max_spots: '',
  requires_consent: false,
};

function csvEscape(value: string): string {
  const safe = value.replace(/"/g, '""');
  return `"${safe}"`;
}

export default function CampusActivitiesTab({
  activeRole,
  showToast,
  createModalOpen,
  setCreateModalOpen,
}: CampusActivitiesTabProps) {
  const { t, locale } = useLocale();
  const { confirm } = useConfirm();
  const queryClient = useQueryClient();

  const isSuperAdmin = activeRole === 'system_admin';
  const isSchoolAdmin = activeRole === 'principal' || activeRole === 'secretary';
  const isParent = activeRole === 'parent';
  const canPublish = isSchoolAdmin || isSuperAdmin;
  const canRegister = activeRole === 'parent' || activeRole === 'teacher';

  const [typeFilter, setTypeFilter] = useState<'all' | ActivityType>('all');
  const [activityForm, setActivityForm] = useState(emptyActivityForm);

  const [enrollTarget, setEnrollTarget] = useState<CampusActivity | null>(null);
  const [selectedChildId, setSelectedChildId] = useState('');
  const [consentChecked, setConsentChecked] = useState(false);
  const [consentNote, setConsentNote] = useState('');

  const [regsActivity, setRegsActivity] = useState<CampusActivity | null>(null);

  const activitiesQuery = useQuery<CampusActivity[]>({
    queryKey: ['campus', 'activities'],
    queryFn: async () => (await api.get('/campus/activities')).data,
  });

  const childrenQuery = useQuery<EnrolledChild[]>({
    queryKey: ['campus', 'my-children'],
    enabled: isParent,
    queryFn: async () => (await api.get('/campus/my-children')).data,
  });

  const registrationsQuery = useQuery<ActivityRegistration[]>({
    queryKey: ['campus', 'activity-registrations', regsActivity?.id],
    enabled: Boolean(regsActivity?.id) && isSchoolAdmin,
    queryFn: async () => (await api.get(`/campus/activities/${regsActivity?.id}/registrations`)).data,
  });

  const activities = useMemo(() => activitiesQuery.data ?? [], [activitiesQuery.data]);
  const children = useMemo(() => childrenQuery.data ?? [], [childrenQuery.data]);

  const filteredActivities = useMemo(
    () => (typeFilter === 'all' ? activities : activities.filter((a) => a.activity_type === typeFilter)),
    [activities, typeFilter],
  );

  const createMutation = useMutation({
    mutationFn: async () => {
      const priceVal = activityForm.price_dzd.trim() ? Number(activityForm.price_dzd) : null;
      const maxVal = activityForm.max_spots.trim() ? Number(activityForm.max_spots) : null;
      await api.post('/campus/activities', {
        activity_type: activityForm.activity_type,
        title: activityForm.title.trim(),
        description: activityForm.description.trim(),
        organizer: activityForm.organizer.trim() || null,
        location: activityForm.location.trim() || null,
        starts_on: activityForm.starts_on || null,
        ends_on: activityForm.ends_on || null,
        schedule_text: activityForm.schedule_text.trim() || null,
        price_dzd: priceVal !== null && Number.isFinite(priceVal) ? priceVal : null,
        max_spots: maxVal !== null && Number.isFinite(maxVal) ? maxVal : null,
        requires_consent: activityForm.activity_type === 'trip' ? true : activityForm.requires_consent,
        target_schools: 'active',
      });
    },
    onSuccess: () => {
      setActivityForm(emptyActivityForm);
      setCreateModalOpen(false);
      void queryClient.invalidateQueries({ queryKey: ['campus', 'activities'] });
      showToast(t('campus.toast.activityCreated'));
    },
    onError: (err) => showToast(getApiErrorMessage(err), true),
  });

  const deleteMutation = useMutation({
    mutationFn: async (activityId: string) => {
      await api.delete(`/campus/activities/${activityId}`);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['campus', 'activities'] });
      showToast(t('campus.toast.activityDeleted'));
    },
    onError: (err) => showToast(getApiErrorMessage(err), true),
  });

  const registerMutation = useMutation({
    mutationFn: async () => {
      if (!enrollTarget) return;
      const needsChild = isParent && ['club', 'trip', 'competition'].includes(enrollTarget.activity_type);
      await api.post(`/campus/activities/${enrollTarget.id}/register`, {
        student_id: needsChild ? selectedChildId || children[0]?.id || null : selectedChildId || null,
        consent_granted: consentChecked,
        consent_note: consentNote.trim() || null,
      });
    },
    onSuccess: () => {
      setEnrollTarget(null);
      setConsentChecked(false);
      setConsentNote('');
      void queryClient.invalidateQueries({ queryKey: ['campus', 'activities'] });
      showToast(t('campus.toast.registered'));
    },
    onError: (err) => showToast(getApiErrorMessage(err), true),
  });

  const cancelRegMutation = useMutation({
    mutationFn: async ({ activityId, registrationId }: { activityId: string; registrationId: string }) => {
      await api.delete(`/campus/activities/${activityId}/register/${registrationId}`);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['campus', 'activities'] });
      showToast(t('campus.toast.registrationCancelled'));
    },
    onError: (err) => showToast(getApiErrorMessage(err), true),
  });

  const updateRegStatusMutation = useMutation({
    mutationFn: async ({ registrationId, status }: { registrationId: string; status: RegStatus }) => {
      await api.patch(`/campus/activities/registrations/${registrationId}`, { status });
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['campus', 'activity-registrations', regsActivity?.id] });
      void queryClient.invalidateQueries({ queryKey: ['campus', 'activities'] });
      showToast(t('campus.toast.lostUpdated'));
    },
    onError: (err) => showToast(getApiErrorMessage(err), true),
  });

  const openEnrollModal = (act: CampusActivity) => {
    const enrolledChildIds = new Set(act.my_registrations.map((r) => r.student_id).filter(Boolean));
    const availableChild = children.find((c) => !enrolledChildIds.has(c.id)) ?? children[0];
    setSelectedChildId(availableChild?.id ?? '');
    setConsentChecked(false);
    setConsentNote('');
    setEnrollTarget(act);
  };

  const handleExportCsv = () => {
    if (!regsActivity) return;
    const rows = registrationsQuery.data ?? [];
    const header = ['Parent / Membre', 'Eleve', 'Statut', 'Autorisation signee', 'Date signature', 'Remarque'];
    const lines = [
      header.map(csvEscape).join(','),
      ...rows.map((r) =>
        [
          r.user_name ?? r.user_id,
          r.student_name ?? '',
          r.status,
          r.consent_granted ? 'OUI' : 'NON',
          r.consented_at ? new Date(r.consented_at).toLocaleString('fr-DZ') : '',
          r.consent_note ?? '',
        ]
          .map(csvEscape)
          .join(','),
      ),
    ];
    const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `inscriptions-${regsActivity.title.toLowerCase().replace(/[^a-z0-9]+/g, '-')}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  const handleCreateSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    createMutation.mutate();
  };

  const formatRange = (start?: string | null, end?: string | null) => {
    if (!start) return '';
    if (end && end !== start) {
      return `${formatShortDate(start, locale)} – ${formatShortDate(end, locale)}`;
    }
    return formatShortDate(start, locale);
  };

  return (
    <>
      <div className="campus-filter-row">
        <div className="campus-chips" role="tablist">
          {(['all', 'club', 'trip', 'competition', 'conference', 'solidarity'] as const).map((chip) => (
            <button
              key={chip}
              type="button"
              className={`campus-chip ${typeFilter === chip ? 'campus-chip--active' : ''}`}
              onClick={() => setTypeFilter(chip)}
            >
              {chip === 'all' ? t('campus.filter.all') : t(`campus.activity.type.${chip}`)}
            </button>
          ))}
        </div>
        {canPublish && (
          <button
            type="button"
            className="btn btn-primary btn-compact"
            onClick={() => setCreateModalOpen(true)}
          >
            <Plus size={15} />{' '}
            {isSuperAdmin ? t('campus.activity.broadcast') : t('campus.activity.new')}
          </button>
        )}
      </div>

      {activitiesQuery.isLoading ? (
        <p className="empty-list-copy">{t('common.loading')}</p>
      ) : filteredActivities.length === 0 ? (
        <div className="campus-card">
          <p className="campus-card-desc">{t('campus.activity.empty')}</p>
        </div>
      ) : (
        <div className="campus-grid">
          {filteredActivities.map((act) => {
            const isFull = act.max_spots !== null && act.max_spots !== undefined && (act.spots_left ?? 0) <= 0;
            const childOriented = isParent && ['club', 'trip', 'competition'].includes(act.activity_type);
            const enrolledChildIds = new Set(act.my_registrations.map((r) => r.student_id).filter(Boolean));
            const hasMoreChildrenToEnroll =
              childOriented && children.some((c) => !enrolledChildIds.has(c.id));
            const alreadyRegisteredSelf = !childOriented && act.my_registrations.length > 0;

            return (
              <article key={act.id} className="campus-card">
                <div className="campus-card-top">
                  <div className="campus-card-badges">
                    <span className="badge badge-compact badge-info">
                      {t(`campus.activity.type.${act.activity_type}`)}
                    </span>
                    <span className={`badge badge-compact ${act.is_network_wide ? 'badge-success' : 'badge-warning'}`}>
                      {act.is_network_wide
                        ? isSuperAdmin
                          ? `${t('campus.scope.network')} · ${t('campus.schoolsReached', { count: act.schools_count })}`
                          : t('campus.scope.network')
                        : t('campus.scope.school')}
                    </span>
                  </div>
                  {isFull ? (
                    <span className="badge badge-compact badge-danger">{t('campus.activity.fullBadge')}</span>
                  ) : act.max_spots ? (
                    <span className="campus-highlight-badge">
                      {t('campus.activity.spotsCount', {
                        registered: act.registered_count,
                        max: act.max_spots,
                      })}
                    </span>
                  ) : (
                    !isSuperAdmin && (
                      <span className="badge badge-compact badge-info">
                        {t('campus.activity.participantsCount', { count: act.registered_count })}
                      </span>
                    )
                  )}
                </div>

                <div>
                  <h3 className="campus-card-title">{act.title}</h3>
                  {act.organizer && <div className="campus-card-partner">{act.organizer}</div>}
                </div>

                <p className="campus-card-desc">{act.description}</p>

                {act.requires_consent && (
                  <div className="campus-meta-list">
                    <span style={{ color: '#0d655d', fontWeight: 700 }}>
                      <FileCheck2 size={14} /> {t('campus.activity.consentBadge')}
                    </span>
                  </div>
                )}

                <div className="campus-meta-list">
                  {act.starts_on && (
                    <span>
                      <Calendar size={13} /> {formatRange(act.starts_on, act.ends_on)}
                    </span>
                  )}
                  {act.schedule_text && (
                    <span>
                      <Clock size={13} /> {act.schedule_text}
                    </span>
                  )}
                  {act.location && (
                    <span>
                      <MapPin size={13} /> {act.location}
                    </span>
                  )}
                </div>

                {act.my_registrations.length > 0 && (
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.4rem' }}>
                    {act.my_registrations.map((reg) => (
                      <span
                        key={reg.id}
                        className="badge badge-compact badge-success"
                        style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}
                      >
                        <CheckCircle2 size={12} />
                        {reg.student_name ? reg.student_name : t('campus.activity.regStatus.registered')}
                        {reg.consent_granted ? ` · ${t('campus.activity.consentSigned')}` : ''}
                        <button
                          type="button"
                          aria-label={t('common.delete')}
                          style={{
                            border: 0,
                            background: 'transparent',
                            color: 'inherit',
                            cursor: 'pointer',
                            padding: 0,
                            display: 'inline-flex',
                          }}
                          onClick={() => {
                            void confirm({
                              message: t('campus.activity.cancelConfirm'),
                              danger: true,
                            }).then((ok) => {
                              if (ok) cancelRegMutation.mutate({ activityId: act.id, registrationId: reg.id });
                            });
                          }}
                        >
                          <X size={12} />
                        </button>
                      </span>
                    ))}
                  </div>
                )}

                <div className="campus-card-footer">
                  <div>
                    {act.price_dzd !== null && act.price_dzd !== undefined && (
                      <span className="campus-price-tag">
                        {t('campus.priceLabel', { amount: act.price_dzd.toLocaleString('fr-DZ') })}
                      </span>
                    )}
                  </div>

                  <div className="management-actions">
                    {canRegister && !isFull && (!alreadyRegisteredSelf || hasMoreChildrenToEnroll) && (
                      (!childOriented || children.length > 0) && (
                        <button
                          type="button"
                          className="btn btn-primary btn-compact"
                          onClick={() => openEnrollModal(act)}
                        >
                          <UserCheck size={14} />{' '}
                          {act.requires_consent && isParent
                            ? t('campus.activity.authorizeEnroll')
                            : childOriented
                              ? t('campus.activity.enrollChild')
                              : t('campus.activity.participate')}
                        </button>
                      )
                    )}

                    {isSchoolAdmin && (
                      <button
                        type="button"
                        className="btn btn-secondary btn-compact"
                        onClick={() => setRegsActivity(act)}
                      >
                        <Users size={14} />{' '}
                        {t('campus.activity.viewRegistrations', { count: act.registered_count })}
                      </button>
                    )}

                    {((isSchoolAdmin && !act.is_network_wide) || isSuperAdmin) && (
                      <button
                        type="button"
                        className="btn btn-danger btn-compact"
                        aria-label={t('common.delete')}
                        onClick={() => {
                          void confirm({
                            message: t('campus.activity.deleteConfirm'),
                            danger: true,
                          }).then((ok) => {
                            if (ok) deleteMutation.mutate(act.id);
                          });
                        }}
                      >
                        <Trash2 size={14} />
                      </button>
                    )}
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {/* Create Activity Modal */}
      {createModalOpen &&
        createPortal(
          <div
            className="workspace-modal-backdrop"
            onClick={(e) => {
              if (e.target === e.currentTarget) setCreateModalOpen(false);
            }}
          >
            <div className="workspace-modal timetable-modal" role="dialog" aria-modal="true">
              <div className="timetable-modal-header">
                <h2>{isSuperAdmin ? t('campus.activity.broadcast') : t('campus.activity.new')}</h2>
                <button
                  type="button"
                  className="btn btn-secondary btn-compact"
                  onClick={() => setCreateModalOpen(false)}
                >
                  <X size={16} />
                </button>
              </div>
              <form className="stacked-form" onSubmit={handleCreateSubmit}>
                <p className="dashboard-section-copy">
                  {isSuperAdmin ? t('campus.offerForm.broadcastHint') : t('campus.offerForm.schoolHint')}
                </p>
                <div className="teacher-homework-form-row">
                  <div className="form-group">
                    <label className="form-label" htmlFor="campus-act-type">
                      {t('campus.offerForm.type')}
                    </label>
                    <select
                      id="campus-act-type"
                      className="form-input"
                      value={activityForm.activity_type}
                      onChange={(e) => {
                        const next = e.target.value as ActivityType;
                        setActivityForm((c) => ({
                          ...c,
                          activity_type: next,
                          requires_consent: next === 'trip' ? true : c.requires_consent,
                        }));
                      }}
                    >
                      <option value="club">{t('campus.activity.type.club')}</option>
                      <option value="trip">{t('campus.activity.type.trip')}</option>
                      <option value="competition">{t('campus.activity.type.competition')}</option>
                      <option value="conference">{t('campus.activity.type.conference')}</option>
                      <option value="solidarity">{t('campus.activity.type.solidarity')}</option>
                    </select>
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="campus-act-organizer">
                      {t('campus.activity.form.organizer')}
                    </label>
                    <input
                      id="campus-act-organizer"
                      className="form-input"
                      maxLength={160}
                      value={activityForm.organizer}
                      onChange={(e) => setActivityForm((c) => ({ ...c, organizer: e.target.value }))}
                    />
                  </div>
                </div>
                <div className="form-group">
                  <label className="form-label" htmlFor="campus-act-title">
                    {t('campus.activity.form.title')}
                  </label>
                  <input
                    id="campus-act-title"
                    className="form-input"
                    required
                    maxLength={200}
                    value={activityForm.title}
                    onChange={(e) => setActivityForm((c) => ({ ...c, title: e.target.value }))}
                  />
                </div>
                <div className="form-group">
                  <label className="form-label" htmlFor="campus-act-desc">
                    {t('campus.offerForm.description')}
                  </label>
                  <textarea
                    id="campus-act-desc"
                    className="form-input"
                    rows={3}
                    required
                    maxLength={4000}
                    value={activityForm.description}
                    onChange={(e) => setActivityForm((c) => ({ ...c, description: e.target.value }))}
                  />
                </div>
                <div className="teacher-homework-form-row">
                  <div className="form-group">
                    <label className="form-label" htmlFor="campus-act-start">
                      {t('campus.activity.form.startsOn')}
                    </label>
                    <input
                      id="campus-act-start"
                      type="date"
                      className="form-input"
                      value={activityForm.starts_on}
                      onChange={(e) => setActivityForm((c) => ({ ...c, starts_on: e.target.value }))}
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="campus-act-end">
                      {t('campus.activity.form.endsOn')}
                    </label>
                    <input
                      id="campus-act-end"
                      type="date"
                      min={activityForm.starts_on || undefined}
                      className="form-input"
                      value={activityForm.ends_on}
                      onChange={(e) => setActivityForm((c) => ({ ...c, ends_on: e.target.value }))}
                    />
                  </div>
                </div>
                <div className="teacher-homework-form-row">
                  <div className="form-group">
                    <label className="form-label" htmlFor="campus-act-schedule">
                      {t('campus.activity.form.schedule')}
                    </label>
                    <input
                      id="campus-act-schedule"
                      className="form-input"
                      maxLength={160}
                      value={activityForm.schedule_text}
                      onChange={(e) => setActivityForm((c) => ({ ...c, schedule_text: e.target.value }))}
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="campus-act-location">
                      {t('campus.offerForm.location')}
                    </label>
                    <input
                      id="campus-act-location"
                      className="form-input"
                      maxLength={200}
                      value={activityForm.location}
                      onChange={(e) => setActivityForm((c) => ({ ...c, location: e.target.value }))}
                    />
                  </div>
                </div>
                <div className="teacher-homework-form-row">
                  <div className="form-group">
                    <label className="form-label" htmlFor="campus-act-price">
                      {t('campus.offerForm.price')}
                    </label>
                    <input
                      id="campus-act-price"
                      type="number"
                      min={0}
                      className="form-input"
                      value={activityForm.price_dzd}
                      onChange={(e) => setActivityForm((c) => ({ ...c, price_dzd: e.target.value }))}
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="campus-act-spots">
                      {t('campus.activity.form.maxSpots')}
                    </label>
                    <input
                      id="campus-act-spots"
                      type="number"
                      min={1}
                      className="form-input"
                      value={activityForm.max_spots}
                      onChange={(e) => setActivityForm((c) => ({ ...c, max_spots: e.target.value }))}
                    />
                  </div>
                </div>
                <label className="checkbox-row">
                  <input
                    type="checkbox"
                    checked={activityForm.activity_type === 'trip' || activityForm.requires_consent}
                    disabled={activityForm.activity_type === 'trip'}
                    onChange={(e) =>
                      setActivityForm((c) => ({ ...c, requires_consent: e.target.checked }))
                    }
                  />
                  <span>{t('campus.activity.form.requiresConsent')}</span>
                </label>
                <div className="timetable-modal-actions">
                  <button
                    type="submit"
                    className="btn btn-primary"
                    disabled={createMutation.isPending}
                  >
                    {createMutation.isPending && <Loader2 size={15} className="spin-icon" />}
                    {t('common.save')}
                  </button>
                </div>
              </form>
            </div>
          </div>,
          document.body,
        )}

      {/* Enroll / Digital Parental Authorization Modal */}
      {enrollTarget &&
        createPortal(
          <div
            className="workspace-modal-backdrop"
            onClick={(e) => {
              if (e.target === e.currentTarget) setEnrollTarget(null);
            }}
          >
            <div className="workspace-modal timetable-modal" role="dialog" aria-modal="true">
              <div className="timetable-modal-header">
                <h2>{enrollTarget.title}</h2>
                <button
                  type="button"
                  className="btn btn-secondary btn-compact"
                  onClick={() => setEnrollTarget(null)}
                >
                  <X size={16} />
                </button>
              </div>
              <div className="stacked-form">
                {isParent && ['club', 'trip', 'competition'].includes(enrollTarget.activity_type) && (
                  <div className="form-group">
                    <label className="form-label" htmlFor="campus-enroll-child">
                      {t('campus.activity.modal.childLabel')}
                    </label>
                    {children.length === 0 ? (
                      <p className="dashboard-section-copy">{t('campus.activity.modal.noChildren')}</p>
                    ) : (
                      <select
                        id="campus-enroll-child"
                        className="form-input"
                        value={selectedChildId}
                        onChange={(e) => setSelectedChildId(e.target.value)}
                      >
                        {children.map((child) => (
                          <option key={child.id} value={child.id}>
                            {child.full_name}
                          </option>
                        ))}
                      </select>
                    )}
                  </div>
                )}

                {enrollTarget.requires_consent && isParent && (
                  <label
                    className="checkbox-row"
                    style={{
                      background: '#edf7f5',
                      border: '1px solid #99d5c9',
                      borderRadius: 12,
                      padding: '0.75rem',
                      alignItems: 'flex-start',
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={consentChecked}
                      onChange={(e) => setConsentChecked(e.target.checked)}
                      style={{ marginTop: 3 }}
                    />
                    <span style={{ fontSize: '0.88rem', lineHeight: 1.45 }}>
                      {t('campus.activity.modal.consentCheck')}
                    </span>
                  </label>
                )}

                <div className="form-group">
                  <label className="form-label" htmlFor="campus-enroll-note">
                    {t('campus.activity.modal.noteLabel')}
                  </label>
                  <textarea
                    id="campus-enroll-note"
                    className="form-input"
                    rows={3}
                    maxLength={400}
                    value={consentNote}
                    onChange={(e) => setConsentNote(e.target.value)}
                  />
                </div>

                <div className="timetable-modal-actions">
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={
                      registerMutation.isPending ||
                      (enrollTarget.requires_consent && isParent && !consentChecked)
                    }
                    onClick={() => registerMutation.mutate()}
                  >
                    {registerMutation.isPending && <Loader2 size={15} className="spin-icon" />}
                    {enrollTarget.requires_consent && isParent
                      ? t('campus.activity.authorizeEnroll')
                      : t('campus.requestModal.submit')}
                  </button>
                </div>
              </div>
            </div>
          </div>,
          document.body,
        )}

      {/* Admin View Registrations & Parental Consents Modal */}
      {regsActivity &&
        createPortal(
          <div
            className="workspace-modal-backdrop"
            onClick={(e) => {
              if (e.target === e.currentTarget) setRegsActivity(null);
            }}
          >
            <div className="workspace-modal timetable-modal" role="dialog" aria-modal="true">
              <div className="timetable-modal-header">
                <h2>{t('campus.activity.registrationsTitle')}</h2>
                <div className="management-actions">
                  {(registrationsQuery.data?.length ?? 0) > 0 && (
                    <button
                      type="button"
                      className="btn btn-secondary btn-compact"
                      onClick={handleExportCsv}
                    >
                      <Download size={14} /> {t('campus.activity.exportCsv')}
                    </button>
                  )}
                  <button
                    type="button"
                    className="btn btn-secondary btn-compact"
                    onClick={() => setRegsActivity(null)}
                  >
                    <X size={16} />
                  </button>
                </div>
              </div>
              <p className="dashboard-section-copy">
                <strong>{regsActivity.title}</strong>
              </p>
              {registrationsQuery.isLoading ? (
                <p className="empty-list-copy">{t('common.loading')}</p>
              ) : (registrationsQuery.data?.length ?? 0) === 0 ? (
                <p className="empty-list-copy">{t('campus.activity.noRegistrations')}</p>
              ) : (
                <div className="campus-requests-list">
                  {(registrationsQuery.data ?? []).map((reg) => (
                    <div key={reg.id} className="campus-request-row">
                      <div>
                        <strong>{reg.student_name || reg.user_name || reg.user_id}</strong>
                        {reg.student_name && reg.user_name && (
                          <div style={{ fontSize: '0.8rem', color: '#5c7270' }}>{reg.user_name}</div>
                        )}
                        {reg.consent_granted && (
                          <div style={{ fontSize: '0.78rem', color: '#0d655d', fontWeight: 700 }}>
                            <FileCheck2 size={12} style={{ verticalAlign: 'middle', marginRight: 4 }} />
                            {t('campus.activity.consentSigned')}
                            {reg.consented_at
                              ? ` · ${new Date(reg.consented_at).toLocaleString(locale === 'ar' ? 'ar-DZ' : locale === 'en' ? 'en-US' : 'fr-DZ')}`
                              : ''}
                          </div>
                        )}
                        {reg.consent_note && (
                          <div style={{ fontSize: '0.8rem', color: '#46605d' }}>{reg.consent_note}</div>
                        )}
                      </div>
                      <select
                        className="form-input"
                        style={{ width: 'auto' }}
                        value={reg.status}
                        onChange={(e) =>
                          updateRegStatusMutation.mutate({
                            registrationId: reg.id,
                            status: e.target.value as RegStatus,
                          })
                        }
                      >
                        <option value="registered">{t('campus.activity.regStatus.registered')}</option>
                        <option value="confirmed">{t('campus.activity.regStatus.confirmed')}</option>
                        <option value="cancelled">{t('campus.activity.regStatus.cancelled')}</option>
                      </select>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>,
          document.body,
        )}
    </>
  );
}
