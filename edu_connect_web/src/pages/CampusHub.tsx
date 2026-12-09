import { useMemo, useState, type FormEvent } from 'react';
import { createPortal } from 'react-dom';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  ArrowLeft,
  Backpack,
  Calendar,
  CheckCircle2,
  Compass,
  Copy,
  Gift,
  Loader2,
  MapPin,
  PackageSearch,
  Phone,
  Plus,
  QrCode,
  ShieldCheck,
  Trash2,
  Users,
  X,
} from 'lucide-react';
import { QRCodeSVG } from 'qrcode.react';
import CampusActivitiesTab from '../components/campus/CampusActivitiesTab';
import CampusCommunityTab from '../components/campus/CampusCommunityTab';
import { useConfirm } from '../components/confirmContextValue';
import { useWorkspace } from '../contexts/useWorkspace';
import { api } from '../lib/api';
import { formatShortDate, getApiErrorMessage, todayInAlgiers } from '../lib/formatters';
import { type Locale, useLocale } from '../lib/i18n';

type HubTab = 'benefits' | 'lostFound' | 'activities';
type OfferType = 'partnership' | 'kit' | 'tutoring';
type RequestStatus = 'pending' | 'confirmed' | 'completed' | 'cancelled';
type LostStatus = 'found' | 'claimed' | 'returned';

interface MemberCard {
  eligible: boolean;
  member_code: string;
  full_name: string;
  role: string;
  school_name: string;
  enrolled_children_count: number;
  valid_month: string;
  qr_payload: string;
}

interface CampusOffer {
  id: string;
  school_id: string;
  broadcast_group_id?: string | null;
  is_network_wide: boolean;
  offer_type: OfferType;
  title: string;
  partner_name: string;
  description: string;
  badge_label?: string | null;
  promo_code?: string | null;
  price_dzd?: number | null;
  location?: string | null;
  contact_info?: string | null;
  valid_until?: string | null;
  is_active: boolean;
  created_at: string;
  schools_count: number;
  request_count?: number | null;
  my_request_status?: RequestStatus | null;
}

interface CampusOfferRequest {
  id: string;
  offer_id: string;
  user_id: string;
  requester_name?: string | null;
  student_id?: string | null;
  student_name?: string | null;
  quantity: number;
  note?: string | null;
  status: RequestStatus;
  created_at: string;
}

interface LostItem {
  id: string;
  title: string;
  description: string;
  found_location?: string | null;
  found_date: string;
  status: LostStatus;
  claimed_by_user_id?: string | null;
  claimed_by_name?: string | null;
  claimed_note?: string | null;
  claimed_at?: string | null;
  returned_at?: string | null;
  created_at: string;
}

const emptyOfferForm = {
  offer_type: 'partnership' as OfferType,
  title: '',
  partner_name: '',
  description: '',
  badge_label: '',
  promo_code: '',
  price_dzd: '',
  location: '',
  contact_info: '',
  valid_until: '',
};

const emptyLostForm = {
  title: '',
  description: '',
  found_location: '',
  found_date: todayInAlgiers(),
};

export default function CampusHub() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { t, locale, setLocale } = useLocale();
  const { confirm } = useConfirm();
  const { activeRole, routeForActiveRole } = useWorkspace();

  const isSuperAdmin = activeRole === 'system_admin';
  const isSchoolAdmin = activeRole === 'principal' || activeRole === 'secretary';
  const isStaff = isSchoolAdmin || activeRole === 'teacher';
  const canPublishOffers = isSchoolAdmin || isSuperAdmin;
  const canClaimOffers = activeRole === 'parent' || activeRole === 'teacher';

  const [activeTab, setActiveTab] = useState<HubTab>('benefits');
  const [offerFilter, setOfferFilter] = useState<'all' | OfferType>('all');
  const [communitySection, setCommunitySection] = useState<'lostFound' | 'books_uniforms' | 'carpool'>('lostFound');
  const [lostFilter, setLostFilter] = useState<'all' | LostStatus>('all');
  const [toast, setToast] = useState<{ message: string; isError?: boolean } | null>(null);

  const [cardModalOpen, setCardModalOpen] = useState(false);
  const [offerModalOpen, setOfferModalOpen] = useState(false);
  const [activityModalOpen, setActivityModalOpen] = useState(false);
  const [communityModalOpen, setCommunityModalOpen] = useState(false);
  const [offerForm, setOfferForm] = useState(emptyOfferForm);

  const [requestOfferTarget, setRequestOfferTarget] = useState<CampusOffer | null>(null);
  const [requestQuantity, setRequestQuantity] = useState(1);
  const [requestNote, setRequestNote] = useState('');

  const [requestsOfferId, setRequestsOfferId] = useState<string | null>(null);

  const [lostModalOpen, setLostModalOpen] = useState(false);
  const [lostForm, setLostForm] = useState(emptyLostForm);
  const [claimItemTarget, setClaimItemTarget] = useState<LostItem | null>(null);
  const [claimNote, setClaimNote] = useState('');

  const showToast = (message: string, isError = false) => {
    setToast({ message, isError });
    window.setTimeout(() => setToast(null), 3600);
  };

  const memberCardQuery = useQuery<MemberCard>({
    queryKey: ['campus', 'member-card'],
    queryFn: async () => (await api.get('/campus/member-card')).data,
  });

  const offersQuery = useQuery<CampusOffer[]>({
    queryKey: ['campus', 'offers'],
    queryFn: async () => (await api.get('/campus/offers')).data,
  });

  const lostItemsQuery = useQuery<LostItem[]>({
    queryKey: ['campus', 'lost-items'],
    enabled: !isSuperAdmin,
    queryFn: async () => (await api.get('/campus/lost-items')).data,
  });

  const offerRequestsQuery = useQuery<CampusOfferRequest[]>({
    queryKey: ['campus', 'offer-requests', requestsOfferId],
    enabled: Boolean(requestsOfferId) && isSchoolAdmin,
    queryFn: async () => (await api.get(`/campus/offers/${requestsOfferId}/requests`)).data,
  });

  const offers = useMemo(() => offersQuery.data ?? [], [offersQuery.data]);
  const filteredOffers = useMemo(
    () => (offerFilter === 'all' ? offers : offers.filter((o) => o.offer_type === offerFilter)),
    [offers, offerFilter],
  );

  const lostItems = useMemo(() => lostItemsQuery.data ?? [], [lostItemsQuery.data]);
  const filteredLostItems = useMemo(
    () => (lostFilter === 'all' ? lostItems : lostItems.filter((i) => i.status === lostFilter)),
    [lostItems, lostFilter],
  );

  const createOfferMutation = useMutation({
    mutationFn: async () => {
      const priceVal = offerForm.price_dzd.trim() ? Number(offerForm.price_dzd) : null;
      await api.post('/campus/offers', {
        offer_type: offerForm.offer_type,
        title: offerForm.title.trim(),
        partner_name: offerForm.partner_name.trim(),
        description: offerForm.description.trim(),
        badge_label: offerForm.badge_label.trim() || null,
        promo_code: offerForm.promo_code.trim() || null,
        price_dzd: Number.isFinite(priceVal) ? priceVal : null,
        location: offerForm.location.trim() || null,
        contact_info: offerForm.contact_info.trim() || null,
        valid_until: offerForm.valid_until || null,
        target_schools: 'active',
      });
    },
    onSuccess: () => {
      setOfferForm(emptyOfferForm);
      setOfferModalOpen(false);
      void queryClient.invalidateQueries({ queryKey: ['campus', 'offers'] });
      showToast(t('campus.toast.offerCreated'));
    },
    onError: (err) => showToast(getApiErrorMessage(err), true),
  });

  const deleteOfferMutation = useMutation({
    mutationFn: async (offerId: string) => {
      await api.delete(`/campus/offers/${offerId}`);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['campus', 'offers'] });
      showToast(t('campus.toast.offerDeleted'));
    },
    onError: (err) => showToast(getApiErrorMessage(err), true),
  });

  const requestOfferMutation = useMutation({
    mutationFn: async () => {
      if (!requestOfferTarget) return;
      await api.post(`/campus/offers/${requestOfferTarget.id}/request`, {
        quantity: requestQuantity,
        note: requestNote.trim() || null,
      });
    },
    onSuccess: () => {
      setRequestOfferTarget(null);
      setRequestQuantity(1);
      setRequestNote('');
      void queryClient.invalidateQueries({ queryKey: ['campus', 'offers'] });
      showToast(t('campus.toast.requestSent'));
    },
    onError: (err) => showToast(getApiErrorMessage(err), true),
  });

  const updateRequestStatusMutation = useMutation({
    mutationFn: async ({ requestId, status }: { requestId: string; status: RequestStatus }) => {
      await api.patch(`/campus/offers/requests/${requestId}`, { status });
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['campus', 'offer-requests', requestsOfferId] });
      showToast(t('campus.toast.lostUpdated'));
    },
    onError: (err) => showToast(getApiErrorMessage(err), true),
  });

  const createLostMutation = useMutation({
    mutationFn: async () => {
      await api.post('/campus/lost-items', {
        title: lostForm.title.trim(),
        description: lostForm.description.trim(),
        found_location: lostForm.found_location.trim() || null,
        found_date: lostForm.found_date || null,
      });
    },
    onSuccess: () => {
      setLostForm({ ...emptyLostForm, found_date: todayInAlgiers() });
      setLostModalOpen(false);
      void queryClient.invalidateQueries({ queryKey: ['campus', 'lost-items'] });
      showToast(t('campus.toast.lostCreated'));
    },
    onError: (err) => showToast(getApiErrorMessage(err), true),
  });

  const claimLostMutation = useMutation({
    mutationFn: async () => {
      if (!claimItemTarget) return;
      await api.post(`/campus/lost-items/${claimItemTarget.id}/claim`, {
        note: claimNote.trim() || null,
      });
    },
    onSuccess: () => {
      setClaimItemTarget(null);
      setClaimNote('');
      void queryClient.invalidateQueries({ queryKey: ['campus', 'lost-items'] });
      showToast(t('campus.toast.lostClaimed'));
    },
    onError: (err) => showToast(getApiErrorMessage(err), true),
  });

  const updateLostStatusMutation = useMutation({
    mutationFn: async ({ itemId, status }: { itemId: string; status: LostStatus }) => {
      await api.patch(`/campus/lost-items/${itemId}/status`, { status });
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['campus', 'lost-items'] });
      showToast(t('campus.toast.lostUpdated'));
    },
    onError: (err) => showToast(getApiErrorMessage(err), true),
  });

  const deleteLostMutation = useMutation({
    mutationFn: async (itemId: string) => {
      await api.delete(`/campus/lost-items/${itemId}`);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['campus', 'lost-items'] });
      showToast(t('campus.toast.offerDeleted'));
    },
    onError: (err) => showToast(getApiErrorMessage(err), true),
  });

  const handleCopyCode = async (code: string) => {
    try {
      await navigator.clipboard.writeText(code);
      showToast(t('campus.codeCopied'));
    } catch {
      showToast(code);
    }
  };

  const handleOfferSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    createOfferMutation.mutate();
  };

  const handleLostSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    createLostMutation.mutate();
  };

  const card = memberCardQuery.data;

  return (
    <div className="campus-page">
      <header className="campus-topbar">
        <div className="campus-topbar-inner">
          <div className="campus-topbar-left">
            <button
              type="button"
              className="btn btn-secondary btn-compact"
              onClick={() => navigate(routeForActiveRole())}
            >
              <ArrowLeft size={16} /> {t('campus.backToWorkspace')}
            </button>
            <div className="campus-brand-pill">
              <img src="/wasel-edu-mark.svg" alt="" aria-hidden="true" />
              <div>
                <h1>{t('campus.brandTitle')}</h1>
                <span>{card?.school_name || t('campus.brandSubtitle')}</span>
              </div>
            </div>
          </div>

          <nav className="campus-nav-tabs" aria-label={t('campus.brandTitle')}>
            <button
              type="button"
              className={`campus-nav-tab ${activeTab === 'benefits' ? 'campus-nav-tab--active' : ''}`}
              onClick={() => setActiveTab('benefits')}
            >
              <Gift size={15} /> {t('campus.tab.benefits')}
            </button>
            <button
              type="button"
              className={`campus-nav-tab ${activeTab === 'activities' ? 'campus-nav-tab--active' : ''}`}
              onClick={() => setActiveTab('activities')}
            >
              <Compass size={15} /> {t('campus.tab.activities')}
            </button>
            <button
              type="button"
              className={`campus-nav-tab ${activeTab === 'lostFound' ? 'campus-nav-tab--active' : ''}`}
              onClick={() => setActiveTab('lostFound')}
            >
              <PackageSearch size={15} /> {t('campus.tab.lostFound')}
            </button>
          </nav>

          <div className="campus-topbar-actions">
            <button
              type="button"
              className="btn btn-primary btn-compact"
              onClick={() => setCardModalOpen(true)}
            >
              <QrCode size={15} /> {t('campus.myCard')}
            </button>
            <select
              aria-label="Language"
              className="form-input"
              style={{ width: 'auto', padding: '0.35rem 0.6rem', fontSize: '0.82rem' }}
              value={locale}
              onChange={(e) => setLocale(e.target.value as Locale)}
            >
              <option value="fr">FR</option>
              <option value="ar">AR</option>
              <option value="en">EN</option>
            </select>
          </div>
        </div>
      </header>

      <main className="campus-main">
        <section className="campus-hero">
          <div>
            <h2>{t('campus.brandTitle')}</h2>
            <p>{t('campus.brandSubtitle')}</p>
          </div>
          <div className="campus-hero-actions">
            <button
              type="button"
              className="campus-btn-hero campus-btn-hero--solid"
              onClick={() => setCardModalOpen(true)}
            >
              <QrCode size={16} /> {t('campus.myCard')}
            </button>
            {canPublishOffers && activeTab === 'benefits' && (
              <button
                type="button"
                className="campus-btn-hero"
                onClick={() => setOfferModalOpen(true)}
              >
                <Plus size={16} />{' '}
                {isSuperAdmin ? t('campus.broadcastOffer') : t('campus.newOffer')}
              </button>
            )}
            {activeTab === 'lostFound' && !isSuperAdmin && communitySection === 'lostFound' && isStaff && (
              <button
                type="button"
                className="campus-btn-hero"
                onClick={() => setLostModalOpen(true)}
              >
                <Plus size={16} /> {t('campus.newLostItem')}
              </button>
            )}
            {activeTab === 'lostFound' &&
              !isSuperAdmin &&
              communitySection !== 'lostFound' &&
              (communitySection === 'books_uniforms' || activeRole === 'parent' || isSchoolAdmin) && (
                <button
                  type="button"
                  className="campus-btn-hero"
                  onClick={() => setCommunityModalOpen(true)}
                >
                  <Plus size={16} /> {t('campus.community.newListing')}
                </button>
              )}
            {canPublishOffers && activeTab === 'activities' && (
              <button
                type="button"
                className="campus-btn-hero"
                onClick={() => setActivityModalOpen(true)}
              >
                <Plus size={16} />{' '}
                {isSuperAdmin ? t('campus.activity.broadcast') : t('campus.activity.new')}
              </button>
            )}
          </div>
        </section>

        {activeTab === 'benefits' && (
          <>
            <div className="campus-filter-row">
              <div className="campus-chips" role="tablist">
                {(['all', 'partnership', 'kit', 'tutoring'] as const).map((chip) => (
                  <button
                    key={chip}
                    type="button"
                    className={`campus-chip ${offerFilter === chip ? 'campus-chip--active' : ''}`}
                    onClick={() => setOfferFilter(chip)}
                  >
                    {chip === 'all' ? t('campus.filter.all') : t(`campus.type.${chip}`)}
                  </button>
                ))}
              </div>
              {canPublishOffers && (
                <button
                  type="button"
                  className="btn btn-primary btn-compact"
                  onClick={() => setOfferModalOpen(true)}
                >
                  <Plus size={15} />{' '}
                  {isSuperAdmin ? t('campus.broadcastOffer') : t('campus.newOffer')}
                </button>
              )}
            </div>

            {offersQuery.isLoading ? (
              <p className="empty-list-copy">{t('common.loading')}</p>
            ) : filteredOffers.length === 0 ? (
              <div className="campus-card">
                <p className="campus-card-desc">{t('campus.emptyOffers')}</p>
              </div>
            ) : (
              <div className="campus-grid">
                {filteredOffers.map((offer) => (
                  <article key={offer.id} className="campus-card">
                    <div className="campus-card-top">
                      <div className="campus-card-badges">
                        <span className="badge badge-compact badge-info">
                          {t(`campus.type.${offer.offer_type}`)}
                        </span>
                        <span className={`badge badge-compact ${offer.is_network_wide ? 'badge-success' : 'badge-warning'}`}>
                          {offer.is_network_wide
                            ? isSuperAdmin
                              ? `${t('campus.scope.network')} · ${t('campus.schoolsReached', { count: offer.schools_count })}`
                              : t('campus.scope.network')
                            : t('campus.scope.school')}
                        </span>
                      </div>
                      {offer.badge_label && (
                        <span className="campus-highlight-badge">{offer.badge_label}</span>
                      )}
                    </div>

                    <div>
                      <h3 className="campus-card-title">{offer.title}</h3>
                      <div className="campus-card-partner">{offer.partner_name}</div>
                    </div>

                    <p className="campus-card-desc">{offer.description}</p>

                    {offer.promo_code && (
                      <div className="campus-promo-box">
                        <div>
                          <small style={{ display: 'block', fontSize: '0.72rem', color: '#46605d' }}>
                            {t('campus.promoCode')}
                          </small>
                          <code>{offer.promo_code}</code>
                        </div>
                        <button
                          type="button"
                          className="btn btn-secondary btn-compact"
                          onClick={() => void handleCopyCode(offer.promo_code!)}
                        >
                          <Copy size={14} /> {t('campus.copyCode')}
                        </button>
                      </div>
                    )}

                    <div className="campus-meta-list">
                      {offer.location && (
                        <span>
                          <MapPin size={13} /> {offer.location}
                        </span>
                      )}
                      {offer.contact_info && (
                        <span>
                          <Phone size={13} /> {offer.contact_info}
                        </span>
                      )}
                      {offer.valid_until && (
                        <span>
                          <Calendar size={13} />{' '}
                          {t('campus.validUntil', { date: formatShortDate(offer.valid_until, locale) })}
                        </span>
                      )}
                    </div>

                    <div className="campus-card-footer">
                      <div>
                        {offer.price_dzd !== null && offer.price_dzd !== undefined && (
                          <span className="campus-price-tag">
                            {t('campus.priceLabel', { amount: offer.price_dzd.toLocaleString('fr-DZ') })}
                          </span>
                        )}
                      </div>

                      <div className="management-actions">
                        {canClaimOffers && (
                          offer.my_request_status ? (
                            <span className="badge badge-compact badge-success">
                              <CheckCircle2 size={13} />{' '}
                              {t('campus.requestedBadge', {
                                status: t(`campus.requestStatus.${offer.my_request_status}`),
                              })}
                            </span>
                          ) : (
                            <button
                              type="button"
                              className="btn btn-primary btn-compact"
                              onClick={() => {
                                setRequestOfferTarget(offer);
                                setRequestQuantity(1);
                                setRequestNote('');
                              }}
                            >
                              <Backpack size={14} /> {t('campus.requestOffer')}
                            </button>
                          )
                        )}

                        {isSchoolAdmin && (
                          <button
                            type="button"
                            className="btn btn-secondary btn-compact"
                            onClick={() => setRequestsOfferId(offer.id)}
                          >
                            <Users size={14} />{' '}
                            {t('campus.viewRequests', { count: offer.request_count ?? 0 })}
                          </button>
                        )}

                        {((isSchoolAdmin && !offer.is_network_wide) || isSuperAdmin) && (
                          <button
                            type="button"
                            className="btn btn-danger btn-compact"
                            aria-label={t('common.delete')}
                            onClick={() => {
                              void confirm({
                                message: t('campus.deleteOfferConfirm'),
                                danger: true,
                              }).then((ok) => {
                                if (ok) deleteOfferMutation.mutate(offer.id);
                              });
                            }}
                          >
                            <Trash2 size={14} />
                          </button>
                        )}
                      </div>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </>
        )}

        {activeTab === 'lostFound' && (
          <>
            {isSuperAdmin ? (
              <div className="campus-card">
                <p className="campus-card-desc">{t('campus.community.superadminHint')}</p>
              </div>
            ) : (
              <>
                <div className="campus-filter-row" style={{ marginBottom: '1rem' }}>
                  <div className="campus-chips" role="tablist">
                    <button
                      type="button"
                      className={`campus-chip ${communitySection === 'lostFound' ? 'campus-chip--active' : ''}`}
                      onClick={() => setCommunitySection('lostFound')}
                    >
                      {t('campus.community.subtab.lostFound')}
                    </button>
                    <button
                      type="button"
                      className={`campus-chip ${communitySection === 'books_uniforms' ? 'campus-chip--active' : ''}`}
                      onClick={() => setCommunitySection('books_uniforms')}
                    >
                      {t('campus.community.subtab.books')}
                    </button>
                    {(activeRole === 'parent' || isSchoolAdmin) && (
                      <button
                        type="button"
                        className={`campus-chip ${communitySection === 'carpool' ? 'campus-chip--active' : ''}`}
                        onClick={() => setCommunitySection('carpool')}
                      >
                        {t('campus.community.subtab.carpool')}
                      </button>
                    )}
                  </div>
                </div>

                {communitySection === 'lostFound' ? (
                  <>
                    <div className="campus-filter-row">
                      <div className="campus-chips">
                        {(['all', 'found', 'claimed', 'returned'] as const).map((st) => (
                          <button
                            key={st}
                            type="button"
                            className={`campus-chip ${lostFilter === st ? 'campus-chip--active' : ''}`}
                            onClick={() => setLostFilter(st)}
                          >
                            {st === 'all' ? t('campus.filter.all') : t(`campus.lost.status.${st}`)}
                          </button>
                        ))}
                      </div>
                      {isStaff && (
                        <button
                          type="button"
                          className="btn btn-primary btn-compact"
                          onClick={() => setLostModalOpen(true)}
                        >
                          <Plus size={15} /> {t('campus.newLostItem')}
                        </button>
                      )}
                    </div>

                    {lostItemsQuery.isLoading ? (
                      <p className="empty-list-copy">{t('common.loading')}</p>
                    ) : filteredLostItems.length === 0 ? (
                      <div className="campus-card">
                        <p className="campus-card-desc">{t('campus.emptyLostItems')}</p>
                      </div>
                    ) : (
                      <div className="campus-grid">
                        {filteredLostItems.map((item) => (
                          <article key={item.id} className="campus-card">
                            <div className="campus-card-top">
                              <h3 className="campus-card-title">{item.title}</h3>
                              <span
                                className={`badge badge-compact ${
                                  item.status === 'returned'
                                    ? 'badge-success'
                                    : item.status === 'claimed'
                                      ? 'badge-warning'
                                      : 'badge-info'
                                }`}
                              >
                                {t(`campus.lost.status.${item.status}`)}
                              </span>
                            </div>
                            <p className="campus-card-desc">{item.description}</p>
                            <div className="campus-meta-list">
                              {item.found_location && (
                                <span>
                                  <MapPin size={13} /> {item.found_location}
                                </span>
                              )}
                              <span>
                                <Calendar size={13} /> {formatShortDate(item.found_date, locale)}
                              </span>
                            </div>
                            {item.claimed_by_name && (
                              <div className="campus-meta-list">
                                <span>
                                  <ShieldCheck size={13} />{' '}
                                  {t('campus.lost.claimedBy', { name: item.claimed_by_name })}
                                  {item.claimed_note ? ` — ${item.claimed_note}` : ''}
                                </span>
                              </div>
                            )}
                            <div className="campus-card-footer">
                              <div className="management-actions">
                                {canClaimOffers && item.status === 'found' && (
                                  <button
                                    type="button"
                                    className="btn btn-primary btn-compact"
                                    onClick={() => {
                                      setClaimItemTarget(item);
                                      setClaimNote('');
                                    }}
                                  >
                                    {t('campus.lost.claimBtn')}
                                  </button>
                                )}
                                {isSchoolAdmin && item.status !== 'returned' && (
                                  <button
                                    type="button"
                                    className="btn btn-primary btn-compact"
                                    onClick={() =>
                                      updateLostStatusMutation.mutate({ itemId: item.id, status: 'returned' })
                                    }
                                  >
                                    <CheckCircle2 size={14} /> {t('campus.lost.markReturned')}
                                  </button>
                                )}
                                {isSchoolAdmin && item.status !== 'found' && (
                                  <button
                                    type="button"
                                    className="btn btn-secondary btn-compact"
                                    onClick={() =>
                                      updateLostStatusMutation.mutate({ itemId: item.id, status: 'found' })
                                    }
                                  >
                                    {t('campus.lost.reopen')}
                                  </button>
                                )}
                              </div>
                              {isSchoolAdmin && (
                                <button
                                  type="button"
                                  className="btn btn-danger btn-compact"
                                  aria-label={t('common.delete')}
                                  onClick={() => {
                                    void confirm({
                                      message: t('campus.deleteLostConfirm'),
                                      danger: true,
                                    }).then((ok) => {
                                      if (ok) deleteLostMutation.mutate(item.id);
                                    });
                                  }}
                                >
                                  <Trash2 size={14} />
                                </button>
                              )}
                            </div>
                          </article>
                        ))}
                      </div>
                    )}
                  </>
                ) : (
                  <CampusCommunityTab
                    activeRole={activeRole}
                    listingType={communitySection}
                    showToast={showToast}
                    createModalOpen={communityModalOpen}
                    setCreateModalOpen={setCommunityModalOpen}
                  />
                )}
              </>
            )}
          </>
        )}

        {activeTab === 'activities' && (
          <CampusActivitiesTab
            activeRole={activeRole}
            showToast={showToast}
            createModalOpen={activityModalOpen}
            setCreateModalOpen={setActivityModalOpen}
          />
        )}
      </main>

      {/* Member QR Card Modal */}
      {cardModalOpen &&
        createPortal(
          <div
            className="workspace-modal-backdrop"
            onClick={(e) => {
              if (e.target === e.currentTarget) setCardModalOpen(false);
            }}
          >
            <div className="workspace-modal timetable-modal" role="dialog" aria-modal="true">
              <div className="timetable-modal-header">
                <h2>{t('campus.card.title')}</h2>
                <button
                  type="button"
                  className="btn btn-secondary btn-compact"
                  onClick={() => setCardModalOpen(false)}
                >
                  <X size={16} />
                </button>
              </div>
              {memberCardQuery.isLoading || !card ? (
                <p className="empty-list-copy">{t('common.loading')}</p>
              ) : (
                <div className="campus-qr-card">
                  <strong>{card.full_name}</strong>
                  <span style={{ opacity: 0.9, fontSize: '0.88rem' }}>{card.school_name}</span>
                  {card.eligible ? (
                    <>
                      <div className="campus-qr-frame">
                        <QRCodeSVG value={card.qr_payload} size={172} />
                      </div>
                      <span className="campus-qr-code-text">{card.member_code}</span>
                      <span style={{ fontSize: '0.84rem', fontWeight: 700 }}>
                        <ShieldCheck size={14} style={{ verticalAlign: 'middle', marginRight: 4 }} />
                        {t('campus.card.verified')} · {t('campus.card.validMonth', { month: card.valid_month })}
                      </span>
                      {card.enrolled_children_count > 0 && (
                        <span style={{ fontSize: '0.8rem', opacity: 0.9 }}>
                          {t('campus.card.childrenCount', { count: card.enrolled_children_count })}
                        </span>
                      )}
                      <p style={{ margin: 0, fontSize: '0.82rem', opacity: 0.88 }}>
                        {t('campus.card.hint')}
                      </p>
                    </>
                  ) : (
                    <p style={{ margin: 0 }}>{t('campus.card.notEligible')}</p>
                  )}
                </div>
              )}
            </div>
          </div>,
          document.body,
        )}

      {/* Publish Offer Modal */}
      {offerModalOpen &&
        createPortal(
          <div
            className="workspace-modal-backdrop"
            onClick={(e) => {
              if (e.target === e.currentTarget) setOfferModalOpen(false);
            }}
          >
            <div className="workspace-modal timetable-modal" role="dialog" aria-modal="true">
              <div className="timetable-modal-header">
                <h2>{isSuperAdmin ? t('campus.broadcastOffer') : t('campus.newOffer')}</h2>
                <button
                  type="button"
                  className="btn btn-secondary btn-compact"
                  onClick={() => setOfferModalOpen(false)}
                >
                  <X size={16} />
                </button>
              </div>
              <form className="stacked-form" onSubmit={handleOfferSubmit}>
                <p className="dashboard-section-copy">
                  {isSuperAdmin ? t('campus.offerForm.broadcastHint') : t('campus.offerForm.schoolHint')}
                </p>
                <div className="teacher-homework-form-row">
                  <div className="form-group">
                    <label className="form-label" htmlFor="campus-offer-type">
                      {t('campus.offerForm.type')}
                    </label>
                    <select
                      id="campus-offer-type"
                      className="form-input"
                      value={offerForm.offer_type}
                      onChange={(e) =>
                        setOfferForm((c) => ({ ...c, offer_type: e.target.value as OfferType }))
                      }
                    >
                      <option value="partnership">{t('campus.type.partnership')}</option>
                      <option value="kit">{t('campus.type.kit')}</option>
                      <option value="tutoring">{t('campus.type.tutoring')}</option>
                    </select>
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="campus-offer-badge">
                      {t('campus.offerForm.badge')}
                    </label>
                    <input
                      id="campus-offer-badge"
                      className="form-input"
                      maxLength={60}
                      value={offerForm.badge_label}
                      onChange={(e) => setOfferForm((c) => ({ ...c, badge_label: e.target.value }))}
                    />
                  </div>
                </div>
                <div className="form-group">
                  <label className="form-label" htmlFor="campus-offer-title">
                    {t('campus.offerForm.title')}
                  </label>
                  <input
                    id="campus-offer-title"
                    className="form-input"
                    required
                    maxLength={200}
                    value={offerForm.title}
                    onChange={(e) => setOfferForm((c) => ({ ...c, title: e.target.value }))}
                  />
                </div>
                <div className="form-group">
                  <label className="form-label" htmlFor="campus-offer-partner">
                    {t('campus.offerForm.partner')}
                  </label>
                  <input
                    id="campus-offer-partner"
                    className="form-input"
                    required
                    maxLength={160}
                    value={offerForm.partner_name}
                    onChange={(e) => setOfferForm((c) => ({ ...c, partner_name: e.target.value }))}
                  />
                </div>
                <div className="form-group">
                  <label className="form-label" htmlFor="campus-offer-desc">
                    {t('campus.offerForm.description')}
                  </label>
                  <textarea
                    id="campus-offer-desc"
                    className="form-input"
                    rows={3}
                    required
                    maxLength={4000}
                    value={offerForm.description}
                    onChange={(e) => setOfferForm((c) => ({ ...c, description: e.target.value }))}
                  />
                </div>
                <div className="teacher-homework-form-row">
                  <div className="form-group">
                    <label className="form-label" htmlFor="campus-offer-promo">
                      {t('campus.offerForm.promo')}
                    </label>
                    <input
                      id="campus-offer-promo"
                      className="form-input"
                      maxLength={80}
                      value={offerForm.promo_code}
                      onChange={(e) => setOfferForm((c) => ({ ...c, promo_code: e.target.value }))}
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="campus-offer-price">
                      {t('campus.offerForm.price')}
                    </label>
                    <input
                      id="campus-offer-price"
                      type="number"
                      min={0}
                      className="form-input"
                      value={offerForm.price_dzd}
                      onChange={(e) => setOfferForm((c) => ({ ...c, price_dzd: e.target.value }))}
                    />
                  </div>
                </div>
                <div className="teacher-homework-form-row">
                  <div className="form-group">
                    <label className="form-label" htmlFor="campus-offer-location">
                      {t('campus.offerForm.location')}
                    </label>
                    <input
                      id="campus-offer-location"
                      className="form-input"
                      maxLength={200}
                      value={offerForm.location}
                      onChange={(e) => setOfferForm((c) => ({ ...c, location: e.target.value }))}
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="campus-offer-valid">
                      {t('campus.offerForm.validUntil')}
                    </label>
                    <input
                      id="campus-offer-valid"
                      type="date"
                      className="form-input"
                      value={offerForm.valid_until}
                      onChange={(e) => setOfferForm((c) => ({ ...c, valid_until: e.target.value }))}
                    />
                  </div>
                </div>
                <div className="form-group">
                  <label className="form-label" htmlFor="campus-offer-contact">
                    {t('campus.offerForm.contact')}
                  </label>
                  <input
                    id="campus-offer-contact"
                    className="form-input"
                    maxLength={200}
                    value={offerForm.contact_info}
                    onChange={(e) => setOfferForm((c) => ({ ...c, contact_info: e.target.value }))}
                  />
                </div>
                <div className="timetable-modal-actions">
                  <button
                    type="submit"
                    className="btn btn-primary"
                    disabled={createOfferMutation.isPending}
                  >
                    {createOfferMutation.isPending && <Loader2 size={15} className="spin-icon" />}
                    {t('common.save')}
                  </button>
                </div>
              </form>
            </div>
          </div>,
          document.body,
        )}

      {/* Request / Order Offer Modal */}
      {requestOfferTarget &&
        createPortal(
          <div
            className="workspace-modal-backdrop"
            onClick={(e) => {
              if (e.target === e.currentTarget) setRequestOfferTarget(null);
            }}
          >
            <div className="workspace-modal timetable-modal" role="dialog" aria-modal="true">
              <div className="timetable-modal-header">
                <h2>{t('campus.requestModal.title')}</h2>
                <button
                  type="button"
                  className="btn btn-secondary btn-compact"
                  onClick={() => setRequestOfferTarget(null)}
                >
                  <X size={16} />
                </button>
              </div>
              <p className="dashboard-section-copy">
                <strong>{requestOfferTarget.title}</strong> — {requestOfferTarget.partner_name}
              </p>
              <div className="stacked-form">
                <div className="form-group">
                  <label className="form-label" htmlFor="campus-req-qty">
                    {t('campus.requestModal.quantity')}
                  </label>
                  <input
                    id="campus-req-qty"
                    type="number"
                    min={1}
                    max={20}
                    className="form-input"
                    value={requestQuantity}
                    onChange={(e) => setRequestQuantity(Math.max(1, Number(e.target.value) || 1))}
                  />
                </div>
                <div className="form-group">
                  <label className="form-label" htmlFor="campus-req-note">
                    {t('campus.requestModal.note')}
                  </label>
                  <textarea
                    id="campus-req-note"
                    className="form-input"
                    rows={3}
                    maxLength={500}
                    value={requestNote}
                    onChange={(e) => setRequestNote(e.target.value)}
                  />
                </div>
                <div className="timetable-modal-actions">
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={requestOfferMutation.isPending}
                    onClick={() => requestOfferMutation.mutate()}
                  >
                    {requestOfferMutation.isPending && <Loader2 size={15} className="spin-icon" />}
                    {t('campus.requestModal.submit')}
                  </button>
                </div>
              </div>
            </div>
          </div>,
          document.body,
        )}

      {/* Admin View Offer Requests Modal */}
      {requestsOfferId &&
        createPortal(
          <div
            className="workspace-modal-backdrop"
            onClick={(e) => {
              if (e.target === e.currentTarget) setRequestsOfferId(null);
            }}
          >
            <div className="workspace-modal timetable-modal" role="dialog" aria-modal="true">
              <div className="timetable-modal-header">
                <h2>{t('campus.requestsTitle')}</h2>
                <button
                  type="button"
                  className="btn btn-secondary btn-compact"
                  onClick={() => setRequestsOfferId(null)}
                >
                  <X size={16} />
                </button>
              </div>
              {offerRequestsQuery.isLoading ? (
                <p className="empty-list-copy">{t('common.loading')}</p>
              ) : (offerRequestsQuery.data?.length ?? 0) === 0 ? (
                <p className="empty-list-copy">{t('campus.noRequests')}</p>
              ) : (
                <div className="campus-requests-list">
                  {(offerRequestsQuery.data ?? []).map((req) => (
                    <div key={req.id} className="campus-request-row">
                      <div>
                        <strong>{req.requester_name || req.user_id}</strong> × {req.quantity}
                        {req.student_name && (
                          <div style={{ fontSize: '0.82rem', color: '#5c7270' }}>{req.student_name}</div>
                        )}
                        {req.note && (
                          <div style={{ fontSize: '0.82rem', color: '#46605d' }}>{req.note}</div>
                        )}
                      </div>
                      <select
                        className="form-input"
                        style={{ width: 'auto' }}
                        value={req.status}
                        onChange={(e) =>
                          updateRequestStatusMutation.mutate({
                            requestId: req.id,
                            status: e.target.value as RequestStatus,
                          })
                        }
                      >
                        <option value="pending">{t('campus.requestStatus.pending')}</option>
                        <option value="confirmed">{t('campus.requestStatus.confirmed')}</option>
                        <option value="completed">{t('campus.requestStatus.completed')}</option>
                        <option value="cancelled">{t('campus.requestStatus.cancelled')}</option>
                      </select>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>,
          document.body,
        )}

      {/* Report Lost Item Modal */}
      {lostModalOpen &&
        createPortal(
          <div
            className="workspace-modal-backdrop"
            onClick={(e) => {
              if (e.target === e.currentTarget) setLostModalOpen(false);
            }}
          >
            <div className="workspace-modal timetable-modal" role="dialog" aria-modal="true">
              <div className="timetable-modal-header">
                <h2>{t('campus.lost.formTitle')}</h2>
                <button
                  type="button"
                  className="btn btn-secondary btn-compact"
                  onClick={() => setLostModalOpen(false)}
                >
                  <X size={16} />
                </button>
              </div>
              <form className="stacked-form" onSubmit={handleLostSubmit}>
                <div className="form-group">
                  <label className="form-label" htmlFor="campus-lost-title">
                    {t('campus.lost.itemName')}
                  </label>
                  <input
                    id="campus-lost-title"
                    className="form-input"
                    required
                    maxLength={200}
                    value={lostForm.title}
                    onChange={(e) => setLostForm((c) => ({ ...c, title: e.target.value }))}
                  />
                </div>
                <div className="teacher-homework-form-row">
                  <div className="form-group">
                    <label className="form-label" htmlFor="campus-lost-location">
                      {t('campus.lost.location')}
                    </label>
                    <input
                      id="campus-lost-location"
                      className="form-input"
                      maxLength={160}
                      value={lostForm.found_location}
                      onChange={(e) => setLostForm((c) => ({ ...c, found_location: e.target.value }))}
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="campus-lost-date">
                      {t('campus.lost.date')}
                    </label>
                    <input
                      id="campus-lost-date"
                      type="date"
                      className="form-input"
                      value={lostForm.found_date}
                      onChange={(e) => setLostForm((c) => ({ ...c, found_date: e.target.value }))}
                    />
                  </div>
                </div>
                <div className="form-group">
                  <label className="form-label" htmlFor="campus-lost-desc">
                    {t('campus.lost.description')}
                  </label>
                  <textarea
                    id="campus-lost-desc"
                    className="form-input"
                    rows={3}
                    required
                    maxLength={2000}
                    value={lostForm.description}
                    onChange={(e) => setLostForm((c) => ({ ...c, description: e.target.value }))}
                  />
                </div>
                <div className="timetable-modal-actions">
                  <button
                    type="submit"
                    className="btn btn-primary"
                    disabled={createLostMutation.isPending}
                  >
                    {createLostMutation.isPending && <Loader2 size={15} className="spin-icon" />}
                    {t('common.save')}
                  </button>
                </div>
              </form>
            </div>
          </div>,
          document.body,
        )}

      {/* Claim Lost Item Modal */}
      {claimItemTarget &&
        createPortal(
          <div
            className="workspace-modal-backdrop"
            onClick={(e) => {
              if (e.target === e.currentTarget) setClaimItemTarget(null);
            }}
          >
            <div className="workspace-modal timetable-modal" role="dialog" aria-modal="true">
              <div className="timetable-modal-header">
                <h2>{claimItemTarget.title}</h2>
                <button
                  type="button"
                  className="btn btn-secondary btn-compact"
                  onClick={() => setClaimItemTarget(null)}
                >
                  <X size={16} />
                </button>
              </div>
              <p className="dashboard-section-copy">{t('campus.lost.claimPrompt')}</p>
              <div className="stacked-form">
                <textarea
                  className="form-input"
                  rows={3}
                  maxLength={300}
                  value={claimNote}
                  onChange={(e) => setClaimNote(e.target.value)}
                />
                <div className="timetable-modal-actions">
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={claimLostMutation.isPending}
                    onClick={() => claimLostMutation.mutate()}
                  >
                    {claimLostMutation.isPending && <Loader2 size={15} className="spin-icon" />}
                    {t('campus.lost.claimBtn')}
                  </button>
                </div>
              </div>
            </div>
          </div>,
          document.body,
        )}

      {toast && (
        <div
          className={`campus-toast ${toast.isError ? 'campus-toast--error' : ''}`}
          role="status"
          aria-live="polite"
        >
          {toast.message}
        </div>
      )}
    </div>
  );
}
