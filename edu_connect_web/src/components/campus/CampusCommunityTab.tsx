import { useMemo, useState, type FormEvent } from 'react';
import { createPortal } from 'react-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  BookOpen,
  Car,
  CheckCircle2,
  Clock,
  Loader2,
  MapPin,
  MessageCircle,
  Plus,
  Send,
  ShieldAlert,
  Trash2,
  Users,
  X,
  XCircle,
} from 'lucide-react';
import { useConfirm } from '../confirmContextValue';
import { api } from '../../lib/api';
import { getApiErrorMessage } from '../../lib/formatters';
import { useLocale } from '../../lib/i18n';

export type CommunityListingType = 'books_uniforms' | 'carpool';
type ModerationStatus = 'pending' | 'approved' | 'rejected' | 'closed';
type ItemCondition = 'new' | 'good' | 'fair';
type CarpoolDirection = 'round_trip' | 'to_school' | 'from_school';

interface CommunityListing {
  id: string;
  listing_type: CommunityListingType;
  title: string;
  description: string;
  grade_level?: string | null;
  condition?: ItemCondition | null;
  is_free: boolean;
  price_dzd?: number | null;
  neighborhood?: string | null;
  schedule_days?: string | null;
  seats_available?: number | null;
  direction?: CarpoolDirection | null;
  moderation_status: ModerationStatus;
  moderation_note?: string | null;
  author_id: string;
  author_name?: string | null;
  is_mine: boolean;
  interest_count?: number | null;
  my_interest_sent: boolean;
  created_at: string;
}

interface CommunityInterest {
  id: string;
  listing_id: string;
  user_id: string;
  sender_name?: string | null;
  message: string;
  created_at: string;
}

interface CampusCommunityTabProps {
  activeRole: string | null;
  listingType: CommunityListingType;
  showToast: (message: string, isError?: boolean) => void;
  createModalOpen: boolean;
  setCreateModalOpen: (open: boolean) => void;
}

const emptyForm = {
  title: '',
  description: '',
  grade_level: '',
  condition: 'good' as ItemCondition,
  is_free: true,
  price_dzd: '',
  neighborhood: '',
  schedule_days: '',
  seats_available: '2',
  direction: 'round_trip' as CarpoolDirection,
};

export default function CampusCommunityTab({
  activeRole,
  listingType,
  showToast,
  createModalOpen,
  setCreateModalOpen,
}: CampusCommunityTabProps) {
  const { t, locale } = useLocale();
  const { confirm } = useConfirm();
  const queryClient = useQueryClient();

  const isSchoolAdmin = activeRole === 'principal' || activeRole === 'secretary';
  const isParent = activeRole === 'parent';
  const canPost = listingType === 'carpool' ? isParent || isSchoolAdmin : isParent || isSchoolAdmin || activeRole === 'teacher';

  const [form, setForm] = useState(emptyForm);
  const [contactTarget, setContactTarget] = useState<CommunityListing | null>(null);
  const [contactMessage, setContactMessage] = useState('');
  const [messagesListing, setMessagesListing] = useState<CommunityListing | null>(null);

  const listingsQuery = useQuery<CommunityListing[]>({
    queryKey: ['campus', 'community', listingType],
    queryFn: async () =>
      (
        await api.get('/campus/community', {
          params: { listing_type: listingType, include_pending: isSchoolAdmin },
        })
      ).data,
  });

  const interestsQuery = useQuery<CommunityInterest[]>({
    queryKey: ['campus', 'community-interests', messagesListing?.id],
    enabled: Boolean(messagesListing?.id),
    queryFn: async () => (await api.get(`/campus/community/${messagesListing?.id}/interests`)).data,
  });

  const listings = useMemo(() => listingsQuery.data ?? [], [listingsQuery.data]);
  const pendingCount = useMemo(
    () => listings.filter((item) => item.moderation_status === 'pending').length,
    [listings],
  );

  const createMutation = useMutation({
    mutationFn: async () => {
      const priceVal = !form.is_free && form.price_dzd.trim() ? Number(form.price_dzd) : null;
      const seatsVal = form.seats_available.trim() ? Number(form.seats_available) : null;
      await api.post('/campus/community', {
        listing_type: listingType,
        title: form.title.trim(),
        description: form.description.trim(),
        grade_level: listingType === 'books_uniforms' ? form.grade_level.trim() || null : null,
        condition: listingType === 'books_uniforms' ? form.condition : null,
        is_free: listingType === 'carpool' ? true : form.is_free,
        price_dzd: listingType === 'books_uniforms' && priceVal !== null && Number.isFinite(priceVal) ? priceVal : null,
        neighborhood: listingType === 'carpool' ? form.neighborhood.trim() || null : null,
        schedule_days: listingType === 'carpool' ? form.schedule_days.trim() || null : null,
        seats_available:
          listingType === 'carpool' && seatsVal !== null && Number.isFinite(seatsVal) ? seatsVal : null,
        direction: listingType === 'carpool' ? form.direction : null,
      });
    },
    onSuccess: () => {
      setForm(emptyForm);
      setCreateModalOpen(false);
      void queryClient.invalidateQueries({ queryKey: ['campus', 'community', listingType] });
      showToast(isSchoolAdmin ? t('campus.toast.communityPublished') : t('campus.toast.communityCreated'));
    },
    onError: (err) => showToast(getApiErrorMessage(err), true),
  });

  const moderateMutation = useMutation({
    mutationFn: async ({
      listingId,
      moderationStatus,
    }: {
      listingId: string;
      moderationStatus: ModerationStatus;
    }) => {
      await api.patch(`/campus/community/${listingId}/moderate`, {
        moderation_status: moderationStatus,
      });
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['campus', 'community', listingType] });
      showToast(t('campus.toast.communityModerated'));
    },
    onError: (err) => showToast(getApiErrorMessage(err), true),
  });

  const deleteMutation = useMutation({
    mutationFn: async (listingId: string) => {
      await api.delete(`/campus/community/${listingId}`);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['campus', 'community', listingType] });
      showToast(t('campus.toast.offerDeleted'));
    },
    onError: (err) => showToast(getApiErrorMessage(err), true),
  });

  const interestMutation = useMutation({
    mutationFn: async () => {
      if (!contactTarget) return;
      await api.post(`/campus/community/${contactTarget.id}/interest`, {
        message: contactMessage.trim(),
      });
    },
    onSuccess: () => {
      setContactTarget(null);
      setContactMessage('');
      void queryClient.invalidateQueries({ queryKey: ['campus', 'community', listingType] });
      showToast(t('campus.toast.interestSent'));
    },
    onError: (err) => showToast(getApiErrorMessage(err), true),
  });

  const handleCreateSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    createMutation.mutate();
  };

  return (
    <>
      {isSchoolAdmin && pendingCount > 0 && (
        <div
          style={{
            background: '#fef3c7',
            border: '1px solid #fcd34d',
            color: '#92400e',
            borderRadius: 12,
            padding: '0.7rem 1rem',
            marginBottom: '1rem',
            display: 'flex',
            alignItems: 'center',
            gap: '0.5rem',
            fontWeight: 700,
            fontSize: '0.88rem',
          }}
        >
          <ShieldAlert size={16} />
          {t('campus.community.pendingBanner', { count: pendingCount })}
        </div>
      )}

      <div className="campus-filter-row">
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', color: '#0d655d', fontWeight: 700 }}>
          {listingType === 'carpool' ? <Car size={17} /> : <BookOpen size={17} />}
          <span>
            {listingType === 'carpool'
              ? t('campus.community.subtab.carpool')
              : t('campus.community.subtab.books')}
          </span>
        </div>
        {canPost && (
          <button
            type="button"
            className="btn btn-primary btn-compact"
            onClick={() => setCreateModalOpen(true)}
          >
            <Plus size={15} /> {t('campus.community.newListing')}
          </button>
        )}
      </div>

      {listingsQuery.isLoading ? (
        <p className="empty-list-copy">{t('common.loading')}</p>
      ) : listings.length === 0 ? (
        <div className="campus-card">
          <p className="campus-card-desc">{t('campus.community.empty')}</p>
        </div>
      ) : (
        <div className="campus-grid">
          {listings.map((item) => {
            const isApproved = item.moderation_status === 'approved';
            const canSeeMessages = isSchoolAdmin || item.is_mine;
            return (
              <article key={item.id} className="campus-card">
                <div className="campus-card-top">
                  <div className="campus-card-badges">
                    <span
                      className={`badge badge-compact ${
                        item.moderation_status === 'approved'
                          ? 'badge-success'
                          : item.moderation_status === 'pending'
                            ? 'badge-warning'
                            : 'badge-danger'
                      }`}
                    >
                      {t(`campus.community.mod.${item.moderation_status}`)}
                    </span>
                    {item.listing_type === 'books_uniforms' && item.grade_level && (
                      <span className="badge badge-compact badge-info">{item.grade_level}</span>
                    )}
                    {item.listing_type === 'books_uniforms' && item.condition && (
                      <span className="badge badge-compact badge-info">
                        {t(`campus.community.condition.${item.condition}`)}
                      </span>
                    )}
                    {item.listing_type === 'carpool' && item.direction && (
                      <span className="badge badge-compact badge-info">
                        {t(`campus.community.direction.${item.direction}`)}
                      </span>
                    )}
                  </div>
                  {item.listing_type === 'books_uniforms' && item.is_free && (
                    <span className="campus-highlight-badge">{t('campus.community.freeBadge')}</span>
                  )}
                  {item.listing_type === 'carpool' && item.seats_available && (
                    <span className="campus-highlight-badge">
                      {t('campus.community.seats', { count: item.seats_available })}
                    </span>
                  )}
                </div>

                <div>
                  <h3 className="campus-card-title">{item.title}</h3>
                  {item.author_name && <div className="campus-card-partner">{item.author_name}</div>}
                </div>

                <p className="campus-card-desc">{item.description}</p>

                <div className="campus-meta-list">
                  {item.neighborhood && (
                    <span>
                      <MapPin size={13} /> {item.neighborhood}
                    </span>
                  )}
                  {item.schedule_days && (
                    <span>
                      <Clock size={13} /> {item.schedule_days}
                    </span>
                  )}
                </div>

                <div className="campus-card-footer">
                  <div>
                    {item.listing_type === 'books_uniforms' && !item.is_free && item.price_dzd != null && (
                      <span className="campus-price-tag">
                        {t('campus.priceLabel', { amount: item.price_dzd.toLocaleString('fr-DZ') })}
                      </span>
                    )}
                  </div>

                  <div className="management-actions">
                    {isApproved && !item.is_mine && (
                      item.my_interest_sent ? (
                        <span className="badge badge-compact badge-success">
                          <CheckCircle2 size={13} /> {t('campus.community.contactSent')}
                        </span>
                      ) : (
                        <button
                          type="button"
                          className="btn btn-primary btn-compact"
                          onClick={() => {
                            setContactTarget(item);
                            setContactMessage('');
                          }}
                        >
                          <MessageCircle size={14} /> {t('campus.community.contactBtn')}
                        </button>
                      )
                    )}

                    {canSeeMessages && (
                      <button
                        type="button"
                        className="btn btn-secondary btn-compact"
                        onClick={() => setMessagesListing(item)}
                      >
                        <Users size={14} />{' '}
                        {t('campus.community.viewMessages', { count: item.interest_count ?? 0 })}
                      </button>
                    )}

                    {isSchoolAdmin && item.moderation_status === 'pending' && (
                      <>
                        <button
                          type="button"
                          className="btn btn-primary btn-compact"
                          onClick={() =>
                            moderateMutation.mutate({ listingId: item.id, moderationStatus: 'approved' })
                          }
                        >
                          <CheckCircle2 size={14} /> {t('campus.community.approve')}
                        </button>
                        <button
                          type="button"
                          className="btn btn-danger btn-compact"
                          onClick={() =>
                            moderateMutation.mutate({ listingId: item.id, moderationStatus: 'rejected' })
                          }
                        >
                          <XCircle size={14} /> {t('campus.community.reject')}
                        </button>
                      </>
                    )}

                    {(item.is_mine || isSchoolAdmin) && item.moderation_status === 'approved' && (
                      <button
                        type="button"
                        className="btn btn-secondary btn-compact"
                        onClick={() =>
                          moderateMutation.mutate({ listingId: item.id, moderationStatus: 'closed' })
                        }
                      >
                        {t('campus.community.close')}
                      </button>
                    )}

                    {(item.is_mine || isSchoolAdmin) && (
                      <button
                        type="button"
                        className="btn btn-danger btn-compact"
                        aria-label={t('common.delete')}
                        onClick={() => {
                          void confirm({
                            message: t('campus.community.deleteConfirm'),
                            danger: true,
                          }).then((ok) => {
                            if (ok) deleteMutation.mutate(item.id);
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

      {/* Create Community Listing Modal */}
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
                <h2>
                  {listingType === 'carpool'
                    ? t('campus.community.subtab.carpool')
                    : t('campus.community.subtab.books')}
                </h2>
                <button
                  type="button"
                  className="btn btn-secondary btn-compact"
                  onClick={() => setCreateModalOpen(false)}
                >
                  <X size={16} />
                </button>
              </div>
              <form className="stacked-form" onSubmit={handleCreateSubmit}>
                {!isSchoolAdmin && (
                  <p className="dashboard-section-copy">{t('campus.community.form.moderationHint')}</p>
                )}
                <div className="form-group">
                  <label className="form-label" htmlFor="campus-comm-title">
                    {t('campus.community.form.title')}
                  </label>
                  <input
                    id="campus-comm-title"
                    className="form-input"
                    required
                    maxLength={200}
                    value={form.title}
                    onChange={(e) => setForm((c) => ({ ...c, title: e.target.value }))}
                  />
                </div>

                {listingType === 'books_uniforms' ? (
                  <>
                    <div className="teacher-homework-form-row">
                      <div className="form-group">
                        <label className="form-label" htmlFor="campus-comm-grade">
                          {t('campus.community.form.gradeLevel')}
                        </label>
                        <input
                          id="campus-comm-grade"
                          className="form-input"
                          maxLength={60}
                          value={form.grade_level}
                          onChange={(e) => setForm((c) => ({ ...c, grade_level: e.target.value }))}
                        />
                      </div>
                      <div className="form-group">
                        <label className="form-label" htmlFor="campus-comm-cond">
                          {t('campus.community.form.condition')}
                        </label>
                        <select
                          id="campus-comm-cond"
                          className="form-input"
                          value={form.condition}
                          onChange={(e) =>
                            setForm((c) => ({ ...c, condition: e.target.value as ItemCondition }))
                          }
                        >
                          <option value="new">{t('campus.community.condition.new')}</option>
                          <option value="good">{t('campus.community.condition.good')}</option>
                          <option value="fair">{t('campus.community.condition.fair')}</option>
                        </select>
                      </div>
                    </div>
                    <label className="checkbox-row">
                      <input
                        type="checkbox"
                        checked={form.is_free}
                        onChange={(e) => setForm((c) => ({ ...c, is_free: e.target.checked }))}
                      />
                      <span>{t('campus.community.form.isFree')}</span>
                    </label>
                    {!form.is_free && (
                      <div className="form-group">
                        <label className="form-label" htmlFor="campus-comm-price">
                          {t('campus.offerForm.price')}
                        </label>
                        <input
                          id="campus-comm-price"
                          type="number"
                          min={0}
                          className="form-input"
                          value={form.price_dzd}
                          onChange={(e) => setForm((c) => ({ ...c, price_dzd: e.target.value }))}
                        />
                      </div>
                    )}
                  </>
                ) : (
                  <>
                    <div className="teacher-homework-form-row">
                      <div className="form-group">
                        <label className="form-label" htmlFor="campus-comm-hood">
                          {t('campus.community.form.neighborhood')}
                        </label>
                        <input
                          id="campus-comm-hood"
                          className="form-input"
                          required
                          maxLength={160}
                          value={form.neighborhood}
                          onChange={(e) => setForm((c) => ({ ...c, neighborhood: e.target.value }))}
                        />
                      </div>
                      <div className="form-group">
                        <label className="form-label" htmlFor="campus-comm-dir">
                          {t('campus.community.form.direction')}
                        </label>
                        <select
                          id="campus-comm-dir"
                          className="form-input"
                          value={form.direction}
                          onChange={(e) =>
                            setForm((c) => ({ ...c, direction: e.target.value as CarpoolDirection }))
                          }
                        >
                          <option value="round_trip">{t('campus.community.direction.round_trip')}</option>
                          <option value="to_school">{t('campus.community.direction.to_school')}</option>
                          <option value="from_school">{t('campus.community.direction.from_school')}</option>
                        </select>
                      </div>
                    </div>
                    <div className="teacher-homework-form-row">
                      <div className="form-group">
                        <label className="form-label" htmlFor="campus-comm-sched">
                          {t('campus.community.form.scheduleDays')}
                        </label>
                        <input
                          id="campus-comm-sched"
                          className="form-input"
                          maxLength={160}
                          value={form.schedule_days}
                          onChange={(e) => setForm((c) => ({ ...c, schedule_days: e.target.value }))}
                        />
                      </div>
                      <div className="form-group">
                        <label className="form-label" htmlFor="campus-comm-seats">
                          {t('campus.community.form.seats')}
                        </label>
                        <input
                          id="campus-comm-seats"
                          type="number"
                          min={1}
                          max={8}
                          className="form-input"
                          value={form.seats_available}
                          onChange={(e) => setForm((c) => ({ ...c, seats_available: e.target.value }))}
                        />
                      </div>
                    </div>
                  </>
                )}

                <div className="form-group">
                  <label className="form-label" htmlFor="campus-comm-desc">
                    {t('campus.lost.description')}
                  </label>
                  <textarea
                    id="campus-comm-desc"
                    className="form-input"
                    rows={3}
                    required
                    maxLength={3000}
                    value={form.description}
                    onChange={(e) => setForm((c) => ({ ...c, description: e.target.value }))}
                  />
                </div>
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

      {/* Private Contact Author Modal */}
      {contactTarget &&
        createPortal(
          <div
            className="workspace-modal-backdrop"
            onClick={(e) => {
              if (e.target === e.currentTarget) setContactTarget(null);
            }}
          >
            <div className="workspace-modal timetable-modal" role="dialog" aria-modal="true">
              <div className="timetable-modal-header">
                <h2>{contactTarget.title}</h2>
                <button
                  type="button"
                  className="btn btn-secondary btn-compact"
                  onClick={() => setContactTarget(null)}
                >
                  <X size={16} />
                </button>
              </div>
              <p className="dashboard-section-copy">{t('campus.community.contactPrompt')}</p>
              <div className="stacked-form">
                <textarea
                  className="form-input"
                  rows={3}
                  maxLength={500}
                  value={contactMessage}
                  onChange={(e) => setContactMessage(e.target.value)}
                />
                <div className="timetable-modal-actions">
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={interestMutation.isPending || contactMessage.trim().length < 2}
                    onClick={() => interestMutation.mutate()}
                  >
                    {interestMutation.isPending ? (
                      <Loader2 size={15} className="spin-icon" />
                    ) : (
                      <Send size={14} />
                    )}
                    {t('campus.community.contactBtn')}
                  </button>
                </div>
              </div>
            </div>
          </div>,
          document.body,
        )}

      {/* View Received Replies Modal (Author / Admin only) */}
      {messagesListing &&
        createPortal(
          <div
            className="workspace-modal-backdrop"
            onClick={(e) => {
              if (e.target === e.currentTarget) setMessagesListing(null);
            }}
          >
            <div className="workspace-modal timetable-modal" role="dialog" aria-modal="true">
              <div className="timetable-modal-header">
                <h2>{t('campus.community.messagesTitle')}</h2>
                <button
                  type="button"
                  className="btn btn-secondary btn-compact"
                  onClick={() => setMessagesListing(null)}
                >
                  <X size={16} />
                </button>
              </div>
              <p className="dashboard-section-copy">
                <strong>{messagesListing.title}</strong>
              </p>
              {interestsQuery.isLoading ? (
                <p className="empty-list-copy">{t('common.loading')}</p>
              ) : (interestsQuery.data?.length ?? 0) === 0 ? (
                <p className="empty-list-copy">{t('campus.community.noMessages')}</p>
              ) : (
                <div className="campus-requests-list">
                  {(interestsQuery.data ?? []).map((msg) => (
                    <div key={msg.id} className="campus-request-row">
                      <div>
                        <strong>{msg.sender_name || msg.user_id}</strong>
                        <div style={{ fontSize: '0.86rem', color: '#35524f', marginTop: 4 }}>
                          {msg.message}
                        </div>
                        <div style={{ fontSize: '0.75rem', color: '#5c7270', marginTop: 4 }}>
                          {new Date(msg.created_at).toLocaleString(
                            locale === 'ar' ? 'ar-DZ' : locale === 'en' ? 'en-US' : 'fr-DZ',
                          )}
                        </div>
                      </div>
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
