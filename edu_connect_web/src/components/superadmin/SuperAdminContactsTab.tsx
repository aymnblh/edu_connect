import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Archive,
  Building2,
  CheckCircle2,
  Mail,
  Phone,
  RefreshCw,
  Trash2,
} from 'lucide-react';
import { api } from '../../lib/api';
import { useLocale } from '../../lib/i18n';
import type { AddToastFn, ContactRequestItem } from './types';

interface SuperAdminContactsTabProps {
  addToast: AddToastFn;
}

type StatusFilter = 'all' | 'new' | 'contacted' | 'archived';

const SUBJECT_KEYS: Record<string, string> = {
  demo: 'landing.contact.subjectDemo',
  pricing: 'landing.contact.subjectPricing',
  partnership: 'landing.contact.subjectPartnership',
  support: 'landing.contact.subjectSupport',
  other: 'landing.contact.subjectOther',
};

export default function SuperAdminContactsTab({ addToast }: SuperAdminContactsTabProps) {
  const { t, locale } = useLocale();
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all');

  const { data: requests = [], isLoading, refetch, isFetching } = useQuery<ContactRequestItem[]>({
    queryKey: ['superadmin-contacts', statusFilter],
    queryFn: async () =>
      (await api.get('/system/contact-requests', { params: { status_filter: statusFilter } })).data,
  });

  const updateStatusMutation = useMutation({
    mutationFn: async ({ id, status }: { id: string; status: ContactRequestItem['status'] }) => {
      await api.patch(`/system/contact-requests/${id}`, { status });
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['superadmin-contacts'] });
      addToast(t('superadmin.contacts.statusUpdated'), 'success');
    },
    onError: () => {
      addToast(t('superadmin.contacts.actionError'), 'error');
    },
  });

  const deleteMutation = useMutation({
    mutationFn: async (id: string) => {
      await api.delete(`/system/contact-requests/${id}`);
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['superadmin-contacts'] });
      addToast(t('superadmin.contacts.deleted'), 'success');
    },
    onError: () => {
      addToast(t('superadmin.contacts.actionError'), 'error');
    },
  });

  const formatDate = (iso: string) => {
    try {
      return new Intl.DateTimeFormat(locale === 'ar' ? 'ar-DZ' : locale === 'en' ? 'en-GB' : 'fr-FR', {
        dateStyle: 'medium',
        timeStyle: 'short',
      }).format(new Date(iso));
    } catch {
      return iso;
    }
  };

  return (
    <section className="glass-card" style={{ padding: '1.5rem' }}>
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '1rem',
          marginBottom: '1.25rem',
        }}
      >
        <div>
          <h2 style={{ margin: 0, fontSize: '1.2rem' }}>{t('superadmin.contacts.title')}</h2>
          <p style={{ margin: '0.25rem 0 0', color: 'var(--text-secondary)', fontSize: '0.9rem' }}>
            {t('superadmin.contacts.subtitle')}
          </p>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem', alignItems: 'center' }}>
          {(['all', 'new', 'contacted', 'archived'] as const).map((filter) => (
            <button
              key={filter}
              type="button"
              className={`btn btn-compact ${statusFilter === filter ? 'btn-primary' : 'btn-secondary'}`}
              onClick={() => setStatusFilter(filter)}
            >
              {t(`superadmin.contacts.filter.${filter}`)}
            </button>
          ))}
          <button
            type="button"
            className="btn btn-secondary btn-compact"
            onClick={() => void refetch()}
            disabled={isFetching}
            aria-label={t('common.refresh')}
          >
            <RefreshCw size={15} />
          </button>
        </div>
      </div>

      {isLoading ? (
        <div className="loading-spinner" style={{ padding: '2rem 0' }}>
          <div className="spinner" />
        </div>
      ) : requests.length === 0 ? (
        <p style={{ textAlign: 'center', color: 'var(--text-secondary)', padding: '2rem 0', margin: 0 }}>
          {t('superadmin.contacts.empty')}
        </p>
      ) : (
        <div style={{ display: 'grid', gap: '1rem' }}>
          {requests.map((item) => (
            <article
              key={item.id}
              className="glass-card"
              style={{
                padding: '1.15rem 1.25rem',
                borderInlineStart: `4px solid ${
                  item.status === 'new'
                    ? 'var(--primary)'
                    : item.status === 'contacted'
                      ? '#10b981'
                      : 'var(--border-color)'
                }`,
              }}
            >
              <div
                style={{
                  display: 'flex',
                  flexWrap: 'wrap',
                  justifyContent: 'space-between',
                  alignItems: 'flex-start',
                  gap: '0.75rem',
                  marginBottom: '0.65rem',
                }}
              >
                <div>
                  <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '0.5rem' }}>
                    <strong style={{ fontSize: '1rem' }}>{item.full_name}</strong>
                    <span className="badge">
                      {t(SUBJECT_KEYS[item.subject] ?? 'landing.contact.subjectOther')}
                    </span>
                    <span className="badge">
                      {t(`superadmin.contacts.status.${item.status}`)}
                    </span>
                  </div>
                  <div
                    style={{
                      display: 'flex',
                      flexWrap: 'wrap',
                      gap: '0.9rem',
                      marginTop: '0.35rem',
                      fontSize: '0.86rem',
                      color: 'var(--text-secondary)',
                    }}
                  >
                    <a
                      href={`mailto:${item.email}`}
                      style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem', color: 'inherit' }}
                    >
                      <Mail size={14} /> {item.email}
                    </a>
                    {item.phone && (
                      <a
                        href={`tel:${item.phone}`}
                        style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem', color: 'inherit' }}
                      >
                        <Phone size={14} /> {item.phone}
                      </a>
                    )}
                    {item.school_name && (
                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}>
                        <Building2 size={14} /> {item.school_name}
                      </span>
                    )}
                  </div>
                </div>

                <small style={{ color: 'var(--text-secondary)' }}>{formatDate(item.created_at)}</small>
              </div>

              <p style={{ margin: '0.5rem 0 0.9rem', whiteSpace: 'pre-wrap', lineHeight: 1.55 }}>
                {item.message}
              </p>

              <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem' }}>
                {item.status !== 'contacted' && (
                  <button
                    type="button"
                    className="btn btn-primary btn-compact"
                    disabled={updateStatusMutation.isPending}
                    onClick={() => updateStatusMutation.mutate({ id: item.id, status: 'contacted' })}
                  >
                    <CheckCircle2 size={14} /> {t('superadmin.contacts.markContacted')}
                  </button>
                )}
                {item.status !== 'archived' && (
                  <button
                    type="button"
                    className="btn btn-secondary btn-compact"
                    disabled={updateStatusMutation.isPending}
                    onClick={() => updateStatusMutation.mutate({ id: item.id, status: 'archived' })}
                  >
                    <Archive size={14} /> {t('superadmin.contacts.archive')}
                  </button>
                )}
                <button
                  type="button"
                  className="btn btn-secondary btn-compact"
                  disabled={deleteMutation.isPending}
                  onClick={() => deleteMutation.mutate(item.id)}
                >
                  <Trash2 size={14} /> {t('common.delete')}
                </button>
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
