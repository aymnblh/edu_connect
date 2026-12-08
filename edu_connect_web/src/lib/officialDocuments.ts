import { api } from './api';

export interface OfficialDocumentSnapshot {
  document_type?: 'attestation_inscription' | 'attestation_scolarite' | 'recu_paiement' | string;
  reference_number?: string | null;
  verify_code?: string | null;
  school_name?: string | null;
  school_subtitle?: string | null;
  school_city?: string | null;
  school_address?: string | null;
  school_phone?: string | null;
  registration_number?: string | null;
  director_title?: string | null;
  director_name?: string | null;
  student_id?: string;
  student_name?: string;
  student_number?: string | null;
  class_name?: string | null;
  academic_year?: string | null;
  enrolled_at?: string | null;
  purpose?: string | null;
  issued_by_name?: string | null;
  issued_at?: string | null;
  payment?: {
    payment_id?: string;
    receipt_number?: string | null;
    invoice_label?: string | null;
    amount?: number;
    amount_due?: number;
    remaining_after?: number;
    payment_method?: string;
    paid_at?: string | null;
    notes?: string | null;
  } | null;
}

export interface OfficialDocumentRecord {
  id: string;
  student_id: string;
  student_name: string;
  student_number?: string | null;
  class_name?: string | null;
  payment_id?: string | null;
  document_type: 'attestation_inscription' | 'attestation_scolarite' | 'recu_paiement';
  status: 'requested' | 'issued' | 'rejected' | 'revoked';
  reference_number?: string | null;
  verify_code?: string | null;
  academic_year?: string | null;
  purpose?: string | null;
  request_note?: string | null;
  rejection_reason?: string | null;
  revoked_reason?: string | null;
  snapshot: OfficialDocumentSnapshot;
  requested_by_name?: string | null;
  requested_at: string;
  issued_by_name?: string | null;
  issued_at?: string | null;
  revoked_at?: string | null;
}

export function officialVerifyUrl(code: string): string {
  return `${window.location.origin}/verify-document/${encodeURIComponent(code)}`;
}

export async function downloadOfficialDocumentPdf(
  doc: Pick<OfficialDocumentRecord, 'id' | 'document_type' | 'reference_number'>,
): Promise<void> {
  const res = await api.get(`/documents/${doc.id}/pdf`, { responseType: 'blob' });
  const blob = new Blob([res.data], { type: 'application/pdf' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  const safeRef = (doc.reference_number || doc.id).replaceAll('/', '_');
  link.href = url;
  link.download = `${doc.document_type}_${safeRef}.pdf`;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1500);
}
