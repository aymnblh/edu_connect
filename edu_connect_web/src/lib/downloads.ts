import { api } from './api';

function triggerBlobDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function filenameFromDisposition(disposition: string | undefined, fallback: string): string {
  if (!disposition) return fallback;
  const match = disposition.match(/filename\*?=(?:UTF-8'')?["']?([^"';]+)["']?/i);
  return match?.[1] ? decodeURIComponent(match[1]) : fallback;
}

/** Excel-ready CSV or .xlsx template of the columns the student import understands. */
export async function downloadStudentTemplate(format: 'csv' | 'xlsx' = 'csv') {
  const res = await api.get('/admin/import/students/template', {
    params: { format },
    responseType: 'blob',
  });
  const ext = format === 'xlsx' ? 'xlsx' : 'csv';
  triggerBlobDownload(res.data as Blob, `modele_import_eleves.${ext}`);
}

/** Download official Excel (.xlsx) grade transcript for a class or a single student. */
export async function downloadReportCardExcel(options: {
  classId: string;
  semesterId: string;
  studentId?: string;
  lang: 'fr' | 'ar' | 'en';
  fallbackFilename?: string;
}) {
  const res = await api.get('/report-cards/export-excel', {
    params: {
      class_id: options.classId,
      semester_id: options.semesterId,
      ...(options.studentId ? { student_id: options.studentId } : {}),
      lang: options.lang,
    },
    responseType: 'blob',
  });
  const fallback = options.fallbackFilename || (options.studentId ? 'releve_eleve.xlsx' : 'releve_classe.xlsx');
  const disposition = res.headers?.['content-disposition'] as string | undefined;
  triggerBlobDownload(res.data as Blob, filenameFromDisposition(disposition, fallback));
}
