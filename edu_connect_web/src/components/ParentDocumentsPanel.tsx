import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, Eye, FileBadge2, Loader2, Send } from 'lucide-react';
import { api } from '../lib/api';
import { formatDateTime, getApiErrorMessage } from '../lib/formatters';
import { useLocale } from '../lib/i18n';
import { formatDA, formatDay } from '../lib/money';
import { Modal } from './DirectorRecordsPanels';
import OfficialDocumentView from './OfficialDocumentView';
import {
  downloadOfficialDocumentPdf,
  type OfficialDocumentRecord,
} from '../lib/officialDocuments';

type DocType = 'attestation_inscription' | 'attestation_scolarite' | 'recu_paiement';

interface StudentPaymentOption {
  id: string;
  receipt_number: string;
  invoice_label: string;
  amount: number;
  paid_at: string;
}

export default function ParentDocumentsPanel({ studentId }: { studentId: string }) {
  const { t, locale } = useLocale();
  const queryClient = useQueryClient();
  const [docType, setDocType] = useState<DocType>('attestation_scolarite');
  const [paymentId, setPaymentId] = useState('');
  const [purpose, setPurpose] = useState('');
  const [note, setNote] = useState('');
  const [feedback, setFeedback] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null);
  const [previewDoc, setPreviewDoc] = useState<OfficialDocumentRecord | null>(null);

  const docsQuery = useQuery<OfficialDocumentRecord[]>({
    queryKey: ['parent', 'official-documents', studentId],
    queryFn: async () => (await api.get('/documents/', { params: { student_id: studentId } })).data,
  });

  const paymentsQuery = useQuery<StudentPaymentOption[]>({
    queryKey: ['parent', 'doc-payments', studentId],
    enabled: docType === 'recu_paiement',
    queryFn: async () => (await api.get(`/documents/student/${studentId}/payments`)).data,
  });

  const requestMutation = useMutation({
    mutationFn: async () =>
      (
        await api.post<OfficialDocumentRecord>('/documents/requests', {
          student_id: studentId,
          document_type: docType,
          payment_id: docType === 'recu_paiement' ? paymentId || null : null,
          purpose: purpose.trim() || null,
          request_note: note.trim() || null,
        })
      ).data,
    onSuccess: () => {
      setPurpose('');
      setNote('');
      setPaymentId('');
      setFeedback({ kind: 'ok', text: t('docs.parent.requestSent') });
      void queryClient.invalidateQueries({ queryKey: ['parent', 'official-documents', studentId] });
    },
    onError: (err) => setFeedback({ kind: 'err', text: getApiErrorMessage(err) }),
  });

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    setFeedback(null);
    requestMutation.mutate();
  };

  const docs = docsQuery.data ?? [];

  return (
    <div className="animate-fade-in parent-docs-panel" role="tabpanel">
      <div className="parent-doc-request-card">
        <h3 className="dashboard-section-title dashboard-section-title--plain">
          <FileBadge2 size={17} /> {t('docs.parent.requestTitle')}
        </h3>
        <p className="dashboard-section-copy dashboard-section-copy--spaced">{t('docs.parent.requestCopy')}</p>

        <form className="stacked-form" onSubmit={handleSubmit}>
          <div className="admin-form-grid">
            <div className="form-group">
              <label className="form-label" htmlFor="parent-doc-type">{t('docs.field.type')}</label>
              <select
                id="parent-doc-type"
                className="form-input"
                value={docType}
                onChange={(e) => {
                  setDocType(e.target.value as DocType);
                  setPaymentId('');
                }}
              >
                <option value="attestation_scolarite">{t('docs.type.attestation_scolarite')}</option>
                <option value="attestation_inscription">{t('docs.type.attestation_inscription')}</option>
                <option value="recu_paiement">{t('docs.type.recu_paiement')}</option>
              </select>
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="parent-doc-purpose">{t('docs.field.purpose')}</label>
              <input
                id="parent-doc-purpose"
                className="form-input"
                value={purpose}
                onChange={(e) => setPurpose(e.target.value)}
                placeholder={t('docs.purposePlaceholder')}
              />
            </div>
          </div>

          {docType === 'recu_paiement' && (
            <div className="form-group">
              <label className="form-label" htmlFor="parent-doc-payment">{t('docs.direct.choosePayment')}</label>
              <select
                id="parent-doc-payment"
                className="form-input"
                value={paymentId}
                onChange={(e) => setPaymentId(e.target.value)}
              >
                <option value="">{t('docs.parent.anyPayment')}</option>
                {(paymentsQuery.data ?? []).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.receipt_number} — {p.invoice_label} — {formatDA(p.amount, locale)} ({formatDay(p.paid_at, locale)})
                  </option>
                ))}
              </select>
            </div>
          )}

          <div className="form-group">
            <label className="form-label" htmlFor="parent-doc-note">{t('docs.parent.noteLabel')}</label>
            <input
              id="parent-doc-note"
              className="form-input"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder={t('docs.parent.notePlaceholder')}
            />
          </div>

          {feedback && (
            <p className={feedback.kind === 'err' ? 'login-error' : 'dashboard-section-copy'} role="status">
              {feedback.text}
            </p>
          )}

          <button type="submit" className="btn btn-primary btn-compact" disabled={requestMutation.isPending}>
            {requestMutation.isPending ? <Loader2 size={14} className="spin-icon" /> : <Send size={14} />}
            {t('docs.parent.submitBtn')}
          </button>
        </form>
      </div>

      <h3 className="dashboard-section-title">{t('docs.parent.historyTitle')}</h3>
      {docsQuery.isLoading ? (
        <p className="empty-list-copy">{t('common.loading')}</p>
      ) : docs.length === 0 ? (
        <p className="empty-list-copy">{t('docs.parent.empty')}</p>
      ) : (
        <div className="parent-doc-list">
          {docs.map((doc) => (
            <article key={doc.id} className="parent-fee-card">
              <header>
                <div>
                  <strong>{t(`docs.type.${doc.document_type}`)}</strong>
                  {doc.reference_number && <div className="table-cell-muted mono">{doc.reference_number}</div>}
                </div>
                <span
                  className={`status-badge ${
                    doc.status === 'issued'
                      ? 'status-badge--active'
                      : doc.status === 'requested'
                        ? 'status-badge--warning'
                        : 'status-badge--danger'
                  }`}
                >
                  {t(`docs.status.${doc.status}`)}
                </span>
              </header>
              <div className="table-cell-muted">
                {doc.purpose && <div>{t('docs.field.purpose')} : {doc.purpose}</div>}
                <div>
                  {doc.issued_at
                    ? `${t('docs.field.issuedAt')} : ${formatDateTime(doc.issued_at, locale)}`
                    : `${t('docs.field.requestedAt')} : ${formatDateTime(doc.requested_at, locale)}`}
                </div>
                {doc.rejection_reason && <div className="text-danger">{doc.rejection_reason}</div>}
                {doc.revoked_reason && <div className="text-danger">{doc.revoked_reason}</div>}
              </div>
              {doc.status === 'issued' && (
                <div className="table-actions">
                  <button type="button" className="btn btn-secondary btn-compact" onClick={() => setPreviewDoc(doc)}>
                    <Eye size={14} /> {t('docs.action.preview')}
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary btn-compact"
                    onClick={() =>
                      void downloadOfficialDocumentPdf(doc).catch(() =>
                        setFeedback({ kind: 'err', text: t('docs.downloadError') }),
                      )
                    }
                  >
                    <Download size={14} /> {t('docs.downloadPdf')}
                  </button>
                </div>
              )}
            </article>
          ))}
        </div>
      )}

      {previewDoc && (
        <Modal title={t(`docs.type.${previewDoc.document_type}`)} onClose={() => setPreviewDoc(null)}>
          <OfficialDocumentView
            doc={previewDoc}
            onError={(msg) => setFeedback({ kind: 'err', text: msg })}
          />
        </Modal>
      )}
    </div>
  );
}
