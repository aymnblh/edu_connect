import { useState } from 'react';
import { Check, Copy, Download, Loader2, Printer, ShieldCheck } from 'lucide-react';
import { QRCodeSVG } from 'qrcode.react';
import { useSchoolBranding } from '../lib/branding';
import { copyTextToClipboard, localeToIntl } from '../lib/formatters';
import { useLocale } from '../lib/i18n';
import { formatDA, formatDay } from '../lib/money';
import {
  downloadOfficialDocumentPdf,
  officialVerifyUrl,
  type OfficialDocumentRecord,
} from '../lib/officialDocuments';

interface OfficialDocumentViewProps {
  doc: OfficialDocumentRecord;
  onError?: (message: string) => void;
}

export default function OfficialDocumentView({ doc, onError }: OfficialDocumentViewProps) {
  const { t, locale } = useLocale();
  const logo = useSchoolBranding().data?.logo;
  const [downloading, setDownloading] = useState(false);
  const [copied, setCopied] = useState(false);

  const snap = doc.snapshot || {};
  const docType = doc.document_type;
  const schoolName = snap.school_name || '';
  const academicYear = doc.academic_year || snap.academic_year || '—';
  const issuedDate = doc.issued_at
    ? new Date(doc.issued_at).toLocaleDateString(localeToIntl(locale), {
        day: '2-digit',
        month: 'long',
        year: 'numeric',
      })
    : '—';
  const verifyLink = doc.verify_code ? officialVerifyUrl(doc.verify_code) : '';
  const payment = snap.payment;

  const handleDownloadPdf = async () => {
    setDownloading(true);
    try {
      await downloadOfficialDocumentPdf(doc);
    } catch {
      onError?.(t('docs.downloadError'));
    } finally {
      setDownloading(false);
    }
  };

  const handleCopyVerifyLink = async () => {
    if (!verifyLink) return;
    const ok = await copyTextToClipboard(verifyLink);
    if (ok) {
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2200);
    }
  };

  const introKey =
    docType === 'attestation_inscription'
      ? 'docs.sheet.introInscription'
      : docType === 'recu_paiement'
        ? 'docs.sheet.introReceipt'
        : 'docs.sheet.introScolarite';

  return (
    <div className="official-doc-preview">
      <div className="official-doc-toolbar no-print">
        {doc.status === 'issued' && (
          <button
            type="button"
            className="btn btn-primary btn-compact"
            disabled={downloading}
            onClick={() => void handleDownloadPdf()}
          >
            {downloading ? <Loader2 size={14} className="spin-icon" /> : <Download size={14} />}
            {t('docs.downloadPdf')}
          </button>
        )}
        <button type="button" className="btn btn-secondary btn-compact" onClick={() => window.print()}>
          <Printer size={14} /> {t('docs.printPdf')}
        </button>
        {verifyLink && (
          <button type="button" className="btn btn-secondary btn-compact" onClick={() => void handleCopyVerifyLink()}>
            {copied ? <Check size={14} /> : <Copy size={14} />}
            {copied ? t('docs.verifyLinkCopied') : t('docs.copyVerifyLink')}
          </button>
        )}
      </div>

      <article className="official-doc-sheet">
        <div className="official-doc-accent" />
        <header className="official-doc-header">
          <div className="official-doc-republic">{t('reportCards.republic')}</div>
          {snap.school_subtitle && <div className="official-doc-subtitle">{snap.school_subtitle}</div>}
          <div className="official-doc-school-row">
            {logo && <img className="printed-logo official-doc-logo" src={logo} alt="" />}
            <div>
              <strong className="official-doc-school-name">{schoolName}</strong>
              {(snap.school_address || snap.school_phone || snap.registration_number) && (
                <div className="official-doc-contact">
                  {[snap.school_address, snap.school_phone, snap.registration_number].filter(Boolean).join(' · ')}
                </div>
              )}
            </div>
          </div>
        </header>

        <div className="official-doc-meta-bar">
          <span>
            {t('docs.referenceLabel')} : <strong className="mono">{doc.reference_number || '—'}</strong>
          </span>
          <span>
            {t('docs.academicYear')} : <strong>{academicYear}</strong>
          </span>
        </div>

        <div className="official-doc-title-banner">
          <h2>{t(`docs.title.${docType}`)}</h2>
          {doc.status === 'revoked' && (
            <span className="status-badge status-badge--danger">{t('docs.status.revoked')}</span>
          )}
        </div>

        <p className="official-doc-intro">
          {t(introKey, { school: schoolName, year: academicYear })}
        </p>

        <dl className="official-doc-facts">
          <div>
            <dt>{t('docs.field.studentName')}</dt>
            <dd><strong>{snap.student_name || doc.student_name}</strong></dd>
          </div>
          <div>
            <dt>{t('docs.field.matricule')}</dt>
            <dd className="mono">{snap.student_number || doc.student_number || '—'}</dd>
          </div>
          <div>
            <dt>{t('docs.field.classProgram')}</dt>
            <dd>{snap.class_name || doc.class_name || '—'}</dd>
          </div>
          <div>
            <dt>{t('docs.academicYear')}</dt>
            <dd>{academicYear}</dd>
          </div>
          {docType === 'attestation_inscription' && snap.enrolled_at && (
            <div>
              <dt>{t('docs.field.enrolledAt')}</dt>
              <dd>{formatDay(snap.enrolled_at, locale)}</dd>
            </div>
          )}
          {docType === 'recu_paiement' && payment && (
            <>
              <div>
                <dt>{t('fees.fee')}</dt>
                <dd>{payment.invoice_label || '—'}</dd>
              </div>
              <div>
                <dt>{t('fees.receiptNumber')}</dt>
                <dd className="mono">{payment.receipt_number || '—'}</dd>
              </div>
              <div>
                <dt>{t('fees.date')}</dt>
                <dd>{formatDay(payment.paid_at, locale)}</dd>
              </div>
              <div>
                <dt>{t('fees.method')}</dt>
                <dd>{payment.payment_method ? t(`fees.method.${payment.payment_method}`) : '—'}</dd>
              </div>
              <div className="official-doc-amount-row">
                <dt>{t('fees.amountReceived')}</dt>
                <dd><strong>{formatDA(Number(payment.amount ?? 0), locale)}</strong></dd>
              </div>
              <div>
                <dt>{t('fees.totalDue')}</dt>
                <dd>{formatDA(Number(payment.amount_due ?? 0), locale)}</dd>
              </div>
              <div>
                <dt>{t('fees.leftAfter')}</dt>
                <dd>
                  {Number(payment.remaining_after ?? 0) > 0
                    ? formatDA(Number(payment.remaining_after), locale)
                    : t('fees.settled')}
                </dd>
              </div>
            </>
          )}
          {(doc.purpose || snap.purpose) && (
            <div>
              <dt>{t('docs.field.purpose')}</dt>
              <dd>{doc.purpose || snap.purpose}</dd>
            </div>
          )}
        </dl>

        <p className="official-doc-clause">
          {docType === 'recu_paiement' ? t('docs.sheet.clauseReceipt') : t('docs.sheet.clauseAttestation')}
        </p>

        <footer className="official-doc-footer">
          {verifyLink && (
            <div className="official-doc-qr-box">
              <QRCodeSVG value={verifyLink} size={86} level="M" />
              <div className="official-doc-qr-meta">
                <strong className="official-doc-qr-badge">
                  <ShieldCheck size={13} /> {t('docs.qrVerifiedBadge')}
                </strong>
                <span>{t('docs.qrHint')}</span>
                <code className="mono">{doc.verify_code}</code>
              </div>
            </div>
          )}

          <div className="official-doc-signature">
            <div className="official-doc-place-date">
              {t('docs.sheet.doneAt', { city: snap.school_city || 'Alger', date: issuedDate })}
            </div>
            <strong>{snap.director_title || t('docs.sheet.directorDefault')}</strong>
            {snap.director_name && <span>{snap.director_name}</span>}
            <div className="official-doc-stamp-box">{t('docs.sheet.stampAndSignature')}</div>
          </div>
        </footer>
      </article>
    </div>
  );
}
