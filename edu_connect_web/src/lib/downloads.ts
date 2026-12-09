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
  if (!match?.[1]) return fallback;
  let decoded = match[1];
  try {
    decoded = decodeURIComponent(match[1]);
  } catch {
    decoded = match[1];
  }
  const sanitized = decoded.replace(/[/\\:\r\n\0]+/g, '_').trim();
  return sanitized || fallback;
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

/** Download Ministry "وثيقة حجز النقاط" Excel (.xlsx) or CSV (.csv) for a class/course. */
export async function downloadMinistryGradesExport(options: {
  classId: string;
  courseId?: string;
  semesterId?: string;
  format?: 'xlsx' | 'csv';
}) {
  const format = options.format ?? 'xlsx';
  const res = await api.get(`/classes/${encodeURIComponent(options.classId)}/grades/export-ministry`, {
    params: {
      ...(options.courseId ? { course_id: options.courseId } : {}),
      ...(options.semesterId ? { semester_id: options.semesterId } : {}),
      format,
    },
    responseType: 'blob',
  });
  const fallback = `ministry_notes_${options.classId}.${format}`;
  const disposition = res.headers?.['content-disposition'] as string | undefined;
  triggerBlobDownload(res.data as Blob, filenameFromDisposition(disposition, fallback));
}

/** Admin download of Ministry "وثيقة حجز النقاط" across one or more classes. */
export async function downloadAdminMinistryExport(options: {
  classIds: string[];
  semesterId: string;
  courseId?: string;
  format?: 'xlsx' | 'csv';
}) {
  const format = options.format ?? 'xlsx';
  const res = await api.get('/report-cards/export-ministry', {
    params: {
      class_ids: options.classIds.join(','),
      semester_id: options.semesterId,
      ...(options.courseId ? { course_id: options.courseId } : {}),
      format,
    },
    responseType: 'blob',
  });
  const fallback = `ministry_notes.${format}`;
  const disposition = res.headers?.['content-disposition'] as string | undefined;
  triggerBlobDownload(res.data as Blob, filenameFromDisposition(disposition, fallback));
}
