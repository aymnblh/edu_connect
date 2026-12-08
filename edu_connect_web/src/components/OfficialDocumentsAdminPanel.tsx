import { useMemo, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Ban,
  CheckCircle2,
  Clock,
  Download,
  Eye,
  FileBadge2,
  FileCheck2,
  FilePlus2,
  Loader2,
  QrCode,
  Search,
  Settings2,
  XCircle,
} from 'lucide-react';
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
import type { AddToastFn, Student } from './director/types';

type DocType = 'attestation_inscription' | 'attestation_scolarite' | 'recu_paiement';
type SubTab = 'pending' | 'direct' | 'register';

interface StudentPaymentOption {
  id: string;
  receipt_number: string;
  invoice_label: string;
  amount: number;
  payment_method: string;
  paid_at: string;
}

interface DocSettings {
  school_name: string;
  ministry_name: string;
  education_directorate: string;
  school_subtitle: string;
  school_city: string;
  school_address: string;
  school_phone: string;
  registration_number: string;
  director_title: string;
  director_name: string;
}

const PURPOSE_PRESETS = [
  'Dossier administratif',
  'Dossier bourse',
  'CNAS / Sécurité sociale',
  'Transport universitaire',
  'Banque / Visa',
];

interface OfficialDocumentsAdminPanelProps {
  students: Student[];
  initialStudentId?: string | null;
  addToast: AddToastFn;
}

export default function OfficialDocumentsAdminPanel({
  students,
  initialStudentId,
  addToast,
}: OfficialDocumentsAdminPanelProps) {
  const { t, locale } = useLocale();
  const queryClient = useQueryClient();

  const [subTab, setSubTab] = useState<SubTab>(initialStudentId ? 'direct' : 'pending');
  const [search, setSearch] = useState('');
  const [typeFilter, setTypeFilter] = useState<string>('all');
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [previewDoc, setPreviewDoc] = useState<OfficialDocumentRecord | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [reasonModal, setReasonModal] = useState<{ mode: 'reject' | 'revoke'; doc: OfficialDocumentRecord } | null>(null);
  const [reasonText, setReasonText] = useState('');
  const [pendingPaymentChoice, setPendingPaymentChoice] = useState<Record<string, string>>({});
  const [pendingReceiptPickerDoc, setPendingReceiptPickerDoc] = useState<OfficialDocumentRecord | null>(null);

  // Direct 1-click issue state
  const [directStudentSearch, setDirectStudentSearch] = useState('');
  const [directStudentId, setDirectStudentId] = useState(initialStudentId || '');
  const [directDocType, setDirectDocType] = useState<DocType>('attestation_scolarite');
  const [directPaymentId, setDirectPaymentId] = useState('');
  const [directPurpose, setDirectPurpose] = useState('');
  const [directAcademicYear, setDirectAcademicYear] = useState('');

  const docsQuery = useQuery<OfficialDocumentRecord[]>({
    queryKey: ['official-documents'],
    queryFn: async () => (await api.get('/documents/')).data,
  });

  const settingsQuery = useQuery<DocSettings>({
    queryKey: ['official-documents-settings'],
    enabled: settingsOpen,
    queryFn: async () => (await api.get('/documents/settings')).data,
  });

  const paymentStudentId = pendingReceiptPickerDoc?.student_id || (directDocType === 'recu_paiement' ? directStudentId : '');
  const studentPaymentsQuery = useQuery<StudentPaymentOption[]>({
    queryKey: ['official-doc-student-payments', paymentStudentId],
    enabled: Boolean(paymentStudentId),
    queryFn: async () => (await api.get(`/documents/student/${paymentStudentId}/payments`)).data,
  });

  const docs = useMemo(() => docsQuery.data ?? [], [docsQuery.data]);
  const pendingDocs = useMemo(() => docs.filter((d) => d.status === 'requested'), [docs]);
  const issuedDocs = useMemo(() => docs.filter((d) => d.status === 'issued'), [docs]);

  const issuedThisMonth = useMemo(() => {
    const monthPrefix = new Date().toISOString().slice(0, 7);
    return issuedDocs.filter((d) => (d.issued_at || '').startsWith(monthPrefix)).length;
  }, [issuedDocs]);

  const registerDocs = useMemo(() => {
    const needle = search.trim().toLowerCase();
    return docs.filter((doc) => {
      if (typeFilter !== 'all' && doc.document_type !== typeFilter) return false;
      if (statusFilter !== 'all' && doc.status !== statusFilter) return false;
      if (!needle) return true;
      return [doc.student_name, doc.student_number, doc.reference_number, doc.class_name, doc.purpose]
        .filter(Boolean)
        .some((v) => String(v).toLowerCase().includes(needle));
    });
  }, [docs, search, statusFilter, typeFilter]);

  const filteredStudents = useMemo(() => {
    const active = students.filter((s) => !s.archived_at);
    const needle = directStudentSearch.trim().toLowerCase();
    if (!needle) return active.slice(0, 120);
    return active
      .filter((s) =>
        [s.full_name, s.student_id].filter(Boolean).some((v) => String(v).toLowerCase().includes(needle)),
      )
      .slice(0, 120);
  }, [students, directStudentSearch]);

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ['official-documents'] });
  };

  const issuePendingMutation = useMutation({
    mutationFn: async ({ doc, paymentId }: { doc: OfficialDocumentRecord; paymentId?: string }) => {
      const res = await api.post<OfficialDocumentRecord>(`/documents/${doc.id}/issue`, {
        payment_id: paymentId || doc.payment_id || undefined,
      });
      return res.data;
    },
    onSuccess: (issued) => {
      refresh();
      setPendingReceiptPickerDoc(null);
      setPreviewDoc(issued);
      addToast(t('docs.toast.issued', { ref: issued.reference_number || '' }), 'success');
    },
    onError: (err) => addToast(getApiErrorMessage(err), 'error'),
  });

  const directIssueMutation = useMutation({
    mutationFn: async () => {
      const res = await api.post<OfficialDocumentRecord>('/documents/issue', {
        student_id: directStudentId,
        document_type: directDocType,
        payment_id: directDocType === 'recu_paiement' ? directPaymentId || null : null,
        academic_year: directAcademicYear.trim() || null,
        purpose: directPurpose.trim() || null,
      });
      return res.data;
    },
    onSuccess: (issued) => {
      refresh();
      setDirectPurpose('');
      setDirectPaymentId('');
      setPreviewDoc(issued);
      addToast(t('docs.toast.issued', { ref: issued.reference_number || '' }), 'success');
    },
    onError: (err) => addToast(getApiErrorMessage(err), 'error'),
  });

  const reasonMutation = useMutation({
    mutationFn: async ({ mode, docId, reason }: { mode: 'reject' | 'revoke'; docId: string; reason: string }) => {
      const endpoint = mode === 'reject' ? `/documents/${docId}/reject` : `/documents/${docId}/revoke`;
      return (await api.post<OfficialDocumentRecord>(endpoint, { reason })).data;
    },
    onSuccess: (_data, vars) => {
      refresh();
      setReasonModal(null);
      setReasonText('');
      addToast(t(vars.mode === 'reject' ? 'docs.toast.rejected' : 'docs.toast.revoked'), 'success');
    },
    onError: (err) => addToast(getApiErrorMessage(err), 'error'),
  });

  const handleQuickIssue = (doc: OfficialDocumentRecord) => {
    if (doc.document_type === 'recu_paiement' && !doc.payment_id && !pendingPaymentChoice[doc.id]) {
      setPendingReceiptPickerDoc(doc);
      return;
    }
    issuePendingMutation.mutate({ doc, paymentId: pendingPaymentChoice[doc.id] });
  };

  const handleDirectSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!directStudentId) {
      addToast(t('docs.selectStudentRequired'), 'warning');
      return;
    }
    if (directDocType === 'recu_paiement' && !directPaymentId) {
      addToast(t('docs.selectPaymentRequired'), 'warning');
      return;
    }
    directIssueMutation.mutate();
  };

  const statusBadge = (status: OfficialDocumentRecord['status']) => {
    if (status === 'issued') return <span className="status-badge status-badge--active">{t('docs.status.issued')}</span>;
    if (status === 'requested') return <span className="status-badge status-badge--warning">{t('docs.status.requested')}</span>;
    return <span className="status-badge status-badge--danger">{t(`docs.status.${status}`)}</span>;
  };

  return (
    <section className="admin-feature-panel animate-fade-in" aria-labelledby="official-docs-title">
      <div className="glass-card dashboard-card-pad">
        <div className="dashboard-toolbar">
          <div>
            <h2 id="official-docs-title" className="dashboard-section-title dashboard-section-title--plain">
              <FileBadge2 size={18} /> {t('docs.admin.title')}
            </h2>
            <p className="dashboard-section-copy">{t('docs.admin.copy')}</p>
          </div>
          <div className="management-actions">
            <button
              type="button"
              className="btn btn-primary btn-compact"
              onClick={() => setSubTab('direct')}
            >
              <FilePlus2 size={14} /> {t('docs.admin.quickIssueBtn')}
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-compact"
              onClick={() => setSettingsOpen(true)}
            >
              <Settings2 size={14} /> {t('docs.settings.openBtn')}
            </button>
          </div>
        </div>

        <div className="monthly-headline admin-kpi-grid">
          <div className="monthly-tile">
            <span className="monthly-tile-label">{t('docs.kpi.pending')}</span>
            <strong className="monthly-tile-value">{pendingDocs.length}</strong>
            <span className="monthly-tile-note">{t('docs.kpi.pendingHint')}</span>
          </div>
          <div className="monthly-tile">
            <span className="monthly-tile-label">{t('docs.kpi.issuedMonth')}</span>
            <strong className="monthly-tile-value">{issuedThisMonth}</strong>
            <span className="monthly-tile-note">{t('docs.kpi.issuedMonthHint')}</span>
          </div>
          <div className="monthly-tile">
            <span className="monthly-tile-label">{t('docs.kpi.totalIssued')}</span>
            <strong className="monthly-tile-value">{issuedDocs.length}</strong>
            <span className="monthly-tile-note">{t('docs.kpi.totalIssuedHint')}</span>
          </div>
          <div className="monthly-tile">
            <span className="monthly-tile-label">{t('docs.kpi.qrSecurity')}</span>
            <strong className="monthly-tile-value">
              <QrCode size={22} /> 100%
            </strong>
            <span className="monthly-tile-note">{t('docs.kpi.qrSecurityHint')}</span>
          </div>
        </div>

        <div className="admin-subtabs" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={subTab === 'pending'}
            className={`admin-subtab ${subTab === 'pending' ? 'admin-subtab--active' : ''}`}
            onClick={() => setSubTab('pending')}
          >
            <Clock size={15} /> {t('docs.tab.pending')}
            {pendingDocs.length > 0 && <span className="admin-subtab-badge">{pendingDocs.length}</span>}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={subTab === 'direct'}
            className={`admin-subtab ${subTab === 'direct' ? 'admin-subtab--active' : ''}`}
            onClick={() => setSubTab('direct')}
          >
            <FilePlus2 size={15} /> {t('docs.tab.direct')}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={subTab === 'register'}
            className={`admin-subtab ${subTab === 'register' ? 'admin-subtab--active' : ''}`}
            onClick={() => setSubTab('register')}
          >
            <FileCheck2 size={15} /> {t('docs.tab.register')} ({docs.length})
          </button>
        </div>
      </div>

      {/* Sub-tab 1: Pending Student/Parent Requests -> 1-Click PDF */}
      {subTab === 'pending' && (
        <div className="glass-card dashboard-card-pad">
          {docsQuery.isLoading ? (
            <p className="dashboard-section-copy">{t('common.loading')}</p>
          ) : pendingDocs.length === 0 ? (
            <div className="empty-state-box">
              <CheckCircle2 size={28} />
              <strong>{t('docs.pending.emptyTitle')}</strong>
              <p>{t('docs.pending.emptyCopy')}</p>
            </div>
          ) : (
            <div className="premium-table-wrapper">
              <table className="premium-table">
                <thead>
                  <tr>
                    <th>{t('docs.field.studentName')}</th>
                    <th>{t('docs.field.type')}</th>
                    <th>{t('docs.field.purpose')}</th>
                    <th>{t('docs.field.requestedAt')}</th>
                    <th>{t('director.students.actions')}</th>
                  </tr>
                </thead>
                <tbody>
                  {pendingDocs.map((doc) => (
                    <tr key={doc.id}>
                      <td>
                        <strong>{doc.student_name}</strong>
                        <div className="table-cell-muted">
                          {doc.class_name || '—'}
                          {doc.student_number ? ` · ${doc.student_number}` : ''}
                        </div>
                      </td>
                      <td>
                        <span className="badge badge-compact">{t(`docs.type.${doc.document_type}`)}</span>
                      </td>
                      <td>
                        <div>{doc.purpose || '—'}</div>
                        {doc.request_note && <div className="table-cell-muted">{doc.request_note}</div>}
                      </td>
                      <td className="table-cell-muted">
                        <div>{formatDateTime(doc.requested_at, locale)}</div>
                        {doc.requested_by_name && <div>{doc.requested_by_name}</div>}
                      </td>
                      <td>
                        <div className="table-actions">
                          <button
                            type="button"
                            className="btn btn-primary btn-compact"
                            disabled={issuePendingMutation.isPending}
                            onClick={() => handleQuickIssue(doc)}
                          >
                            {issuePendingMutation.isPending ? (
                              <Loader2 size={14} className="spin-icon" />
                            ) : (
                              <QrCode size={14} />
                            )}
                            {t('docs.action.generateOneClick')}
                          </button>
                          <button
                            type="button"
                            className="btn btn-danger btn-compact"
                            onClick={() => {
                              setReasonText('');
                              setReasonModal({ mode: 'reject', doc });
                            }}
                          >
                            <XCircle size={14} /> {t('docs.action.reject')}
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

      {/* Sub-tab 2: Direct 1-Click Issuance */}
      {subTab === 'direct' && (
        <div className="glass-card dashboard-card-pad">
          <h3 className="dashboard-section-title dashboard-section-title--plain">{t('docs.direct.title')}</h3>
          <p className="dashboard-section-copy dashboard-section-copy--spaced">{t('docs.direct.copy')}</p>

          <form className="stacked-form" onSubmit={handleDirectSubmit}>
            <div className="doc-type-cards">
              {(['attestation_inscription', 'attestation_scolarite', 'recu_paiement'] as DocType[]).map((type) => (
                <button
                  key={type}
                  type="button"
                  className={`doc-type-card ${directDocType === type ? 'doc-type-card--active' : ''}`}
                  onClick={() => {
                    setDirectDocType(type);
                    setDirectPaymentId('');
                  }}
                >
                  <FileBadge2 size={20} />
                  <strong>{t(`docs.type.${type}`)}</strong>
                  <span>{t(`docs.typeDesc.${type}`)}</span>
                </button>
              ))}
            </div>

            <div className="admin-form-grid">
              <div className="form-group">
                <label className="form-label" htmlFor="doc-student-search">{t('docs.direct.searchStudent')}</label>
                <div className="student-filter-bar">
                  <Search size={15} />
                  <input
                    id="doc-student-search"
                    value={directStudentSearch}
                    onChange={(e) => setDirectStudentSearch(e.target.value)}
                    placeholder={t('docs.direct.searchPlaceholder')}
                  />
                </div>
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="doc-student-select">{t('docs.field.studentName')}</label>
                <select
                  id="doc-student-select"
                  className="form-input"
                  value={directStudentId}
                  onChange={(e) => {
                    setDirectStudentId(e.target.value);
                    setDirectPaymentId('');
                  }}
                  required
                >
                  <option value="">{t('docs.direct.chooseStudent')}</option>
                  {filteredStudents.map((st) => (
                    <option key={st.id} value={st.id}>
                      {st.full_name} {st.student_id ? `(${st.student_id})` : ''}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {directDocType === 'recu_paiement' && directStudentId && (
              <div className="form-group">
                <label className="form-label" htmlFor="doc-payment-select">{t('docs.direct.choosePayment')}</label>
                {studentPaymentsQuery.isLoading ? (
                  <p className="dashboard-section-copy">{t('common.loading')}</p>
                ) : (studentPaymentsQuery.data ?? []).length === 0 ? (
                  <p className="dashboard-section-copy">{t('docs.direct.noPaymentsForStudent')}</p>
                ) : (
                  <select
                    id="doc-payment-select"
                    className="form-input"
                    value={directPaymentId}
                    onChange={(e) => setDirectPaymentId(e.target.value)}
                    required
                  >
                    <option value="">{t('docs.direct.choosePaymentPlaceholder')}</option>
                    {(studentPaymentsQuery.data ?? []).map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.receipt_number} — {p.invoice_label} — {formatDA(p.amount, locale)} ({formatDay(p.paid_at, locale)})
                      </option>
                    ))}
                  </select>
                )}
              </div>
            )}

            <div className="admin-form-grid">
              <div className="form-group">
                <label className="form-label" htmlFor="doc-purpose">{t('docs.field.purpose')}</label>
                <input
                  id="doc-purpose"
                  className="form-input"
                  value={directPurpose}
                  onChange={(e) => setDirectPurpose(e.target.value)}
                  placeholder={t('docs.purposePlaceholder')}
                />
                <div className="chip-presets">
                  {PURPOSE_PRESETS.map((preset) => (
                    <button
                      key={preset}
                      type="button"
                      className="chip-preset-btn"
                      onClick={() => setDirectPurpose(preset)}
                    >
                      {preset}
                    </button>
                  ))}
                </div>
              </div>

              <div className="form-group">
                <label className="form-label" htmlFor="doc-academic-year">{t('docs.academicYear')}</label>
                <input
                  id="doc-academic-year"
                  className="form-input"
                  value={directAcademicYear}
                  onChange={(e) => setDirectAcademicYear(e.target.value)}
                  placeholder="2026-2027"
                />
              </div>
            </div>

            <div className="table-actions">
              <button type="submit" className="btn btn-primary" disabled={directIssueMutation.isPending}>
                {directIssueMutation.isPending ? <Loader2 size={15} className="spin-icon" /> : <QrCode size={15} />}
                {t('docs.direct.submitBtn')}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Sub-tab 3: Register */}
      {subTab === 'register' && (
        <div className="glass-card dashboard-card-pad">
          <div className="fees-filters">
            <div className="student-filter-bar">
              <Search size={16} />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder={t('docs.register.searchPlaceholder')}
                aria-label={t('docs.register.searchPlaceholder')}
              />
            </div>
            <select className="form-input" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
              <option value="all">{t('docs.filter.allTypes')}</option>
              <option value="attestation_inscription">{t('docs.type.attestation_inscription')}</option>
              <option value="attestation_scolarite">{t('docs.type.attestation_scolarite')}</option>
              <option value="recu_paiement">{t('docs.type.recu_paiement')}</option>
            </select>
            <select className="form-input" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="all">{t('docs.filter.allStatuses')}</option>
              <option value="issued">{t('docs.status.issued')}</option>
              <option value="requested">{t('docs.status.requested')}</option>
              <option value="revoked">{t('docs.status.revoked')}</option>
              <option value="rejected">{t('docs.status.rejected')}</option>
            </select>
          </div>

          {registerDocs.length === 0 ? (
            <p className="dashboard-section-copy">{t('docs.register.empty')}</p>
          ) : (
            <div className="premium-table-wrapper">
              <table className="premium-table">
                <thead>
                  <tr>
                    <th>{t('docs.referenceLabel')}</th>
                    <th>{t('docs.field.studentName')}</th>
                    <th>{t('docs.field.type')}</th>
                    <th>{t('docs.field.status')}</th>
                    <th>{t('docs.field.issuedAt')}</th>
                    <th>{t('director.students.actions')}</th>
                  </tr>
                </thead>
                <tbody>
                  {registerDocs.map((doc) => (
                    <tr key={doc.id}>
                      <td className="mono">{doc.reference_number || '—'}</td>
                      <td>
                        <strong>{doc.student_name}</strong>
                        <div className="table-cell-muted">{doc.class_name || '—'}</div>
                      </td>
                      <td>{t(`docs.type.${doc.document_type}`)}</td>
                      <td>{statusBadge(doc.status)}</td>
                      <td className="table-cell-muted">
                        {doc.issued_at ? formatDateTime(doc.issued_at, locale) : formatDateTime(doc.requested_at, locale)}
                      </td>
                      <td>
                        <div className="table-actions">
                          {doc.status === 'requested' && (
                            <button
                              type="button"
                              className="btn btn-primary btn-compact"
                              onClick={() => handleQuickIssue(doc)}
                            >
                              <QrCode size={14} /> {t('docs.action.generateOneClick')}
                            </button>
                          )}
                          {(doc.status === 'issued' || doc.status === 'revoked') && (
                            <button
                              type="button"
                              className="btn btn-secondary btn-compact"
                              onClick={() => setPreviewDoc(doc)}
                              title={t('docs.action.preview')}
                            >
                              <Eye size={14} />
                            </button>
                          )}
                          {doc.status === 'issued' && (
                            <button
                              type="button"
                              className="btn btn-primary btn-compact"
                              onClick={() =>
                                void downloadOfficialDocumentPdf(doc).catch(() =>
                                  addToast(t('docs.downloadError'), 'error'),
                                )
                              }
                              title={t('docs.downloadPdf')}
                            >
                              <Download size={14} />
                            </button>
                          )}
                          {doc.status === 'issued' && (
                            <button
                              type="button"
                              className="btn btn-danger btn-compact"
                              onClick={() => {
                                setReasonText('');
                                setReasonModal({ mode: 'revoke', doc });
                              }}
                              title={t('docs.action.revoke')}
                            >
                              <Ban size={14} />
                            </button>
                          )}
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

      {/* Preview / Print / Download Modal */}
      {previewDoc && (
        <Modal title={t(`docs.type.${previewDoc.document_type}`)} onClose={() => setPreviewDoc(null)}>
          <OfficialDocumentView doc={previewDoc} onError={(msg) => addToast(msg, 'error')} />
        </Modal>
      )}

      {/* Payment Picker Modal for Pending Receipt Requests */}
      {pendingReceiptPickerDoc && (
        <Modal title={t('docs.direct.choosePayment')} onClose={() => setPendingReceiptPickerDoc(null)}>
          <p className="dashboard-section-copy dashboard-section-copy--spaced">
            {pendingReceiptPickerDoc.student_name}
          </p>
          {studentPaymentsQuery.isLoading ? (
            <p className="dashboard-section-copy">{t('common.loading')}</p>
          ) : (studentPaymentsQuery.data ?? []).length === 0 ? (
            <p className="dashboard-section-copy">{t('docs.direct.noPaymentsForStudent')}</p>
          ) : (
            <div className="stacked-form">
              <select
                className="form-input"
                value={pendingPaymentChoice[pendingReceiptPickerDoc.id] || ''}
                onChange={(e) =>
                  setPendingPaymentChoice((cur) => ({ ...cur, [pendingReceiptPickerDoc.id]: e.target.value }))
                }
              >
                <option value="">{t('docs.direct.choosePaymentPlaceholder')}</option>
                {(studentPaymentsQuery.data ?? []).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.receipt_number} — {p.invoice_label} — {formatDA(p.amount, locale)} ({formatDay(p.paid_at, locale)})
                  </option>
                ))}
              </select>
              <button
                type="button"
                className="btn btn-primary"
                disabled={!pendingPaymentChoice[pendingReceiptPickerDoc.id] || issuePendingMutation.isPending}
                onClick={() =>
                  issuePendingMutation.mutate({
                    doc: pendingReceiptPickerDoc,
                    paymentId: pendingPaymentChoice[pendingReceiptPickerDoc.id],
                  })
                }
              >
                <QrCode size={15} /> {t('docs.action.generateOneClick')}
              </button>
            </div>
          )}
        </Modal>
      )}

      {/* Reject / Revoke Reason Modal */}
      {reasonModal && (
        <Modal
          title={t(reasonModal.mode === 'reject' ? 'docs.action.rejectTitle' : 'docs.action.revokeTitle')}
          onClose={() => setReasonModal(null)}
        >
          <form
            className="stacked-form"
            onSubmit={(e) => {
              e.preventDefault();
              if (reasonText.trim().length < 2) return;
              reasonMutation.mutate({
                mode: reasonModal.mode,
                docId: reasonModal.doc.id,
                reason: reasonText.trim(),
              });
            }}
          >
            <div className="form-group">
              <label className="form-label" htmlFor="doc-reason-input">{t('docs.reasonLabel')}</label>
              <textarea
                id="doc-reason-input"
                className="form-input"
                rows={3}
                value={reasonText}
                onChange={(e) => setReasonText(e.target.value)}
                placeholder={t('docs.reasonPlaceholder')}
                required
              />
            </div>
            <div className="table-actions">
              <button type="submit" className="btn btn-danger" disabled={reasonMutation.isPending}>
                {reasonMutation.isPending && <Loader2 size={14} className="spin-icon" />}
                {t(reasonModal.mode === 'reject' ? 'docs.action.reject' : 'docs.action.revoke')}
              </button>
              <button type="button" className="btn btn-secondary" onClick={() => setReasonModal(null)}>
                {t('common.cancel')}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {/* Official Header Settings Modal */}
      {settingsOpen && (
        <DocumentHeaderSettingsModal
          initial={settingsQuery.data}
          isLoading={settingsQuery.isLoading}
          onClose={() => setSettingsOpen(false)}
          onSaved={() => {
            setSettingsOpen(false);
            void queryClient.invalidateQueries({ queryKey: ['official-documents-settings'] });
            addToast(t('docs.settings.saved'), 'success');
          }}
          onError={(msg) => addToast(msg, 'error')}
        />
      )}
    </section>
  );
}

function DocumentHeaderSettingsModal({
  initial,
  isLoading,
  onClose,
  onSaved,
  onError,
}: {
  initial?: DocSettings;
  isLoading: boolean;
  onClose: () => void;
  onSaved: () => void;
  onError: (msg: string) => void;
}) {
  const { t } = useLocale();
  const [form, setForm] = useState<Partial<DocSettings> | null>(null);
  const current = form ?? initial ?? {
    ministry_name: '',
    education_directorate: '',
    school_subtitle: '',
    school_city: 'Alger',
    school_address: '',
    school_phone: '',
    registration_number: '',
    director_title: 'Le Directeur',
    director_name: '',
  };

  const saveMutation = useMutation({
    mutationFn: async () => api.put('/documents/settings', current),
    onSuccess: onSaved,
    onError: (err) => onError(getApiErrorMessage(err)),
  });

  const updateField = (key: keyof DocSettings, value: string) => {
    setForm({ ...current, [key]: value });
  };

  return (
    <Modal title={t('docs.settings.title')} onClose={onClose}>
      {isLoading ? (
        <p className="dashboard-section-copy">{t('common.loading')}</p>
      ) : (
        <form
          className="stacked-form"
          onSubmit={(e) => {
            e.preventDefault();
            saveMutation.mutate();
          }}
        >
          <div className="admin-form-grid">
            <div className="form-group">
              <label className="form-label" htmlFor="doc-set-ministry">{t('docs.settings.ministry')}</label>
              <input
                id="doc-set-ministry"
                className="form-input"
                value={current.ministry_name || ''}
                onChange={(e) => updateField('ministry_name', e.target.value)}
                placeholder={t('docs.settings.ministryPlaceholder')}
              />
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="doc-set-directorate">{t('docs.settings.directorate')}</label>
              <input
                id="doc-set-directorate"
                className="form-input"
                value={current.education_directorate || ''}
                onChange={(e) => updateField('education_directorate', e.target.value)}
                placeholder={t('docs.settings.directoratePlaceholder')}
              />
            </div>
          </div>
          <div className="form-group">
            <label className="form-label" htmlFor="doc-set-subtitle">{t('docs.settings.subtitle')}</label>
            <input
              id="doc-set-subtitle"
              className="form-input"
              value={current.school_subtitle || ''}
              onChange={(e) => updateField('school_subtitle', e.target.value)}
              placeholder={t('docs.settings.subtitlePlaceholder')}
            />
          </div>
          <div className="admin-form-grid">
            <div className="form-group">
              <label className="form-label" htmlFor="doc-set-city">{t('docs.settings.city')}</label>
              <input
                id="doc-set-city"
                className="form-input"
                value={current.school_city || ''}
                onChange={(e) => updateField('school_city', e.target.value)}
                placeholder="Alger"
              />
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="doc-set-reg">{t('docs.settings.registration')}</label>
              <input
                id="doc-set-reg"
                className="form-input"
                value={current.registration_number || ''}
                onChange={(e) => updateField('registration_number', e.target.value)}
                placeholder={t('docs.settings.registrationPlaceholder')}
              />
            </div>
          </div>
          <div className="admin-form-grid">
            <div className="form-group">
              <label className="form-label" htmlFor="doc-set-addr">{t('docs.settings.address')}</label>
              <input
                id="doc-set-addr"
                className="form-input"
                value={current.school_address || ''}
                onChange={(e) => updateField('school_address', e.target.value)}
              />
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="doc-set-phone">{t('docs.settings.phone')}</label>
              <input
                id="doc-set-phone"
                className="form-input"
                value={current.school_phone || ''}
                onChange={(e) => updateField('school_phone', e.target.value)}
              />
            </div>
          </div>
          <div className="admin-form-grid">
            <div className="form-group">
              <label className="form-label" htmlFor="doc-set-dtitle">{t('docs.settings.directorTitle')}</label>
              <input
                id="doc-set-dtitle"
                className="form-input"
                value={current.director_title || ''}
                onChange={(e) => updateField('director_title', e.target.value)}
                placeholder="Le Directeur"
              />
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="doc-set-dname">{t('docs.settings.directorName')}</label>
              <input
                id="doc-set-dname"
                className="form-input"
                value={current.director_name || ''}
                onChange={(e) => updateField('director_name', e.target.value)}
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
      )}
    </Modal>
  );
}
