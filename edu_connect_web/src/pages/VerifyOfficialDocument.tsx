import { useQuery } from '@tanstack/react-query';
import { isAxiosError } from 'axios';
import { Ban, CheckCircle2, FileBadge2, ShieldAlert } from 'lucide-react';
import { Link, useParams } from 'react-router-dom';
import LocaleSwitcher from '../components/LocaleSwitcher';
import { api } from '../lib/api';
import { localeToIntl } from '../lib/formatters';
import { useLocale } from '../lib/i18n';
import { formatDA, formatDay } from '../lib/money';

interface VerifiedOfficialDocument {
  valid: boolean;
  status: 'issued' | 'revoked';
  document_type: 'attestation_inscription' | 'attestation_scolarite' | 'recu_paiement';
  reference_number: string | null;
  school_name: string | null;
  school_subtitle: string | null;
  student_name: string | null;
  student_number: string | null;
  class_name: string | null;
  academic_year: string | null;
  purpose: string | null;
  issued_by_name: string | null;
  issued_at: string | null;
  revoked_at: string | null;
  revoked_reason: string | null;
  payment: {
    receipt_number: string | null;
    invoice_label: string | null;
    amount: number;
    payment_method: string | null;
    paid_at: string | null;
  } | null;
}

/** Public verification page behind the QR code printed on every official attestation / receipt. */
export default function VerifyOfficialDocument() {
  const { code = '' } = useParams();
  const { t, locale } = useLocale();

  const docQuery = useQuery<VerifiedOfficialDocument>({
    queryKey: ['verify-official-document', code],
    queryFn: async () =>
      (await api.get(`/public/documents/${encodeURIComponent(code)}`, { _skipAuthRefresh: true })).data,
    retry: false,
  });

  const doc = docQuery.data;
  const notFound = docQuery.isError && isAxiosError(docQuery.error) && docQuery.error.response?.status === 404;

  return (
    <main className="verify-page">
      <div className="glass-card verify-card">
        <div className="login-card-actions"><LocaleSwitcher /></div>
        <Link to="/login" aria-label="WaselEdu">
          <img className="verify-brand" src="/wasel-edu-logo.png" alt="WaselEdu" />
        </Link>

        {docQuery.isLoading && <p>{t('common.loading')}</p>}

        {doc && (
          <>
            {doc.valid ? (
              <h1 className="verify-title verify-title--ok">
                <CheckCircle2 size={22} /> {t('docs.verify.authentic')}
              </h1>
            ) : (
              <h1 className="verify-title verify-title--bad">
                <Ban size={22} /> {t('docs.verify.revoked')}
              </h1>
            )}

            <p className="dashboard-section-copy">
              {doc.valid ? t('docs.verify.authenticCopy') : t('docs.verify.revokedCopy')}
            </p>

            {doc.status === 'revoked' && doc.revoked_reason && (
              <div className="login-error" role="alert">
                {t('docs.verify.revokedReason')} : {doc.revoked_reason}
              </div>
            )}

            <dl className="verify-facts">
              <div>
                <dt>{t('docs.field.type')}</dt>
                <dd><FileBadge2 size={14} /> {t(`docs.type.${doc.document_type}`)}</dd>
              </div>
              <div>
                <dt>{t('docs.referenceLabel')}</dt>
                <dd className="mono">{doc.reference_number || '—'}</dd>
              </div>
              <div>
                <dt>{t('verify.school')}</dt>
                <dd>{doc.school_name}</dd>
              </div>
              <div>
                <dt>{t('docs.field.studentName')}</dt>
                <dd>{doc.student_name}</dd>
              </div>
              {doc.student_number && (
                <div>
                  <dt>{t('docs.field.matricule')}</dt>
                  <dd className="mono">{doc.student_number}</dd>
                </div>
              )}
              {doc.class_name && (
                <div>
                  <dt>{t('docs.field.classProgram')}</dt>
                  <dd>{doc.class_name}</dd>
                </div>
              )}
              {doc.academic_year && (
                <div>
                  <dt>{t('docs.academicYear')}</dt>
                  <dd>{doc.academic_year}</dd>
                </div>
              )}
              {doc.payment && (
                <>
                  <div>
                    <dt>{t('fees.fee')}</dt>
                    <dd>{doc.payment.invoice_label}</dd>
                  </div>
                  <div>
                    <dt>{t('fees.amountReceived')}</dt>
                    <dd><strong>{formatDA(doc.payment.amount, locale)}</strong></dd>
                  </div>
                  <div>
                    <dt>{t('fees.receiptNumber')}</dt>
                    <dd className="mono">{doc.payment.receipt_number}</dd>
                  </div>
                  <div>
                    <dt>{t('fees.date')}</dt>
                    <dd>{formatDay(doc.payment.paid_at, locale)}</dd>
                  </div>
                </>
              )}
              {doc.issued_at && (
                <div>
                  <dt>{t('docs.field.issuedAt')}</dt>
                  <dd>{new Date(doc.issued_at).toLocaleDateString(localeToIntl(locale))}</dd>
                </div>
              )}
              {doc.revoked_at && (
                <div>
                  <dt>{t('docs.verify.revokedAt')}</dt>
                  <dd>{new Date(doc.revoked_at).toLocaleDateString(localeToIntl(locale))}</dd>
                </div>
              )}
            </dl>
            <p className="report-card-muted">{t('verify.compare')}</p>
          </>
        )}

        {docQuery.isError && (
          <>
            <h1 className="verify-title verify-title--bad">
              <ShieldAlert size={22} /> {notFound ? t('docs.verify.notFound') : t('common.errorGeneric')}
            </h1>
            {notFound && <p className="dashboard-section-copy">{t('docs.verify.notFoundCopy')}</p>}
          </>
        )}

        <Link to="/login" className="link-hover-primary">{t('verify.home')}</Link>
      </div>
    </main>
  );
}
