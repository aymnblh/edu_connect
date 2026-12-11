import { useMemo, useRef, useState, type ChangeEvent, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { QRCodeSVG } from 'qrcode.react';
import {
  ClipboardCopy,
  FileSpreadsheet,
  FileText,
  FileUp,
  FolderOpen,
  KeyRound,
  Link2Off,
  Loader2,
  LogOut,
  Pencil,
  Plus,
  Printer,
  QrCode,
  Search,
  Share2,
  X,
} from 'lucide-react';
import { api } from '../../lib/api';
import { downloadStudentTemplate } from '../../lib/downloads';
import { formatDate, formatDateTime, getApiErrorMessage } from '../../lib/formatters';
import { useLocale } from '../../lib/i18n';
import { useConfirm } from '../confirmContextValue';
import { Modal } from '../DirectorRecordsPanels';
import type {
  AddToastFn,
  CopyTextFn,
  GenerateTokensResponse,
  LinkedParent,
  ParentLinkAudit,
  ParentLinkToken,
  SchoolClass,
  SignOutUserFn,
  StaffMember,
  Student,
} from './types';

interface DirectorStudentsTabProps {
  students: Student[];
  activeStudents: Student[];
  isLoadingStudents: boolean;
  addToast: AddToastFn;
  copyText: CopyTextFn;
  signOutUser: SignOutUserFn;
  isSigningOut: boolean;
  onOpenCodesSheet: () => void;
  onOpenStudentFile: (studentId: string) => void;
}

export default function DirectorStudentsTab({
  students,
  activeStudents,
  isLoadingStudents,
  addToast,
  copyText,
  signOutUser,
  isSigningOut,
  onOpenCodesSheet,
  onOpenStudentFile,
}: DirectorStudentsTabProps) {
  const { t, locale } = useLocale();
  const { confirm } = useConfirm();
  const queryClient = useQueryClient();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const ministrySheetInputRef = useRef<HTMLInputElement | null>(null);
  const [studentSearch, setStudentSearch] = useState('');
  const [selectedStudentId, setSelectedStudentId] = useState<string | null>(null);
  const [linkLabel, setLinkLabel] = useState('parent');
  const [qrModal, setQrModal] = useState<{ student: Student; token: ParentLinkToken } | null>(null);
  const [parentResetCode, setParentResetCode] = useState<{ name: string; code: string } | null>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [editingStudent, setEditingStudent] = useState<Student | null>(null);
  const [studentForm, setStudentForm] = useState({
    full_name: '',
    matricule: '',
    date_of_birth: '',
    place_of_birth: '',
    class_id: '',
  });

  const classesQuery = useQuery<SchoolClass[]>({
    queryKey: ['director-classes'],
    enabled: createOpen,
    queryFn: async () => (await api.get('/classes/')).data,
  });

  const resolvedSelectedStudentId = selectedStudentId ?? students[0]?.id ?? null;
  const selectedStudent = students.find((student) => student.id === resolvedSelectedStudentId) ?? null;

  const filteredStudents = useMemo(() => {
    const search = studentSearch.trim().toLowerCase();
    if (!search) return students;
    return students.filter((student) =>
      [student.full_name, student.student_id, student.matricule, student.linking_pin]
        .filter(Boolean)
        .some((value) => String(value).toLowerCase().includes(search)),
    );
  }, [studentSearch, students]);

  const linkedParentsQuery = useQuery<LinkedParent[]>({
    queryKey: ['student-parents', resolvedSelectedStudentId],
    enabled: Boolean(resolvedSelectedStudentId),
    queryFn: async () => {
      const res = await api.get(`/admin/students/${resolvedSelectedStudentId}/parents`);
      return res.data;
    },
  });

  const linkAuditQuery = useQuery<ParentLinkAudit[]>({
    queryKey: ['student-links', resolvedSelectedStudentId],
    enabled: Boolean(resolvedSelectedStudentId),
    queryFn: async () => {
      const res = await api.get(`/admin/students/${resolvedSelectedStudentId}/links`);
      return res.data;
    },
  });

  const importStudentsMutation = useMutation({
    mutationFn: async (file: File) => {
      const formData = new FormData();
      formData.append('file', file);
      const res = await api.post('/admin/import/students', formData);
      return res.data as {
        imported: number;
        updated?: number;
        skipped: number;
        assigned?: number;
        unknown_classes?: string[];
        invalid_matricules?: string[];
      };
    },
    onSuccess: (result) => {
      queryClient.invalidateQueries({ queryKey: ['director-students'] });
      queryClient.invalidateQueries({ queryKey: ['director-analytics'] });
      addToast(t('director.toast.importedStudents', { imported: result.imported, skipped: result.skipped }), 'success');
      if (result.assigned) addToast(t('director.toast.importedAssigned', { count: result.assigned }), 'success');
      if (result.unknown_classes?.length) {
        addToast(t('director.toast.importedUnknownClasses', { classes: result.unknown_classes.join(', ') }), 'error');
      }
      if (result.invalid_matricules?.length) {
        addToast(
          t('director.toast.importedInvalidMatricules', {
            count: result.invalid_matricules.length,
            samples: result.invalid_matricules.slice(0, 3).join(', '),
          }),
          'error',
        );
      }
      if (fileInputRef.current) fileInputRef.current.value = '';
    },
    onError: (error) => addToast(getApiErrorMessage(error), 'error'),
  });

  const importMinistrySheetMutation = useMutation({
    mutationFn: async (file: File) => {
      const formData = new FormData();
      formData.append('file', file);
      const res = await api.post('/admin/import/ministry-sheet', formData);
      return res.data as {
        blocks: number;
        classes_created: number;
        students_created: number;
        students_updated: number;
        grades_imported: number;
      };
    },
    onSuccess: (result) => {
      queryClient.invalidateQueries({ queryKey: ['director-students'] });
      queryClient.invalidateQueries({ queryKey: ['director-classes'] });
      queryClient.invalidateQueries({ queryKey: ['director-courses'] });
      queryClient.invalidateQueries({ queryKey: ['director-analytics'] });
      addToast(
        t('director.toast.ministrySheetImported', {
          created: result.students_created,
          updated: result.students_updated,
          grades: result.grades_imported,
        }),
        'success',
      );
      if (ministrySheetInputRef.current) ministrySheetInputRef.current.value = '';
    },
    onError: (error) => addToast(getApiErrorMessage(error), 'error'),
  });

  const createStudentMutation = useMutation({
    mutationFn: async () => {
      const res = await api.post<Student>('/admin/students', {
        full_name: studentForm.full_name.trim(),
        matricule: studentForm.matricule.trim() || null,
        date_of_birth: studentForm.date_of_birth || null,
        place_of_birth: studentForm.place_of_birth.trim() || null,
        class_id: studentForm.class_id || null,
      });
      return res.data;
    },
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ['director-students'] });
      queryClient.invalidateQueries({ queryKey: ['director-classes'] });
      queryClient.invalidateQueries({ queryKey: ['director-analytics'] });
      setCreateOpen(false);
      setSelectedStudentId(created.id);
      setStudentForm({ full_name: '', matricule: '', date_of_birth: '', place_of_birth: '', class_id: '' });
      addToast(t('director.toast.studentCreated', { name: created.full_name }), 'success');
    },
    onError: (error) => addToast(getApiErrorMessage(error), 'error'),
  });

  const updateStudentMutation = useMutation({
    mutationFn: async (studentId: string) => {
      const res = await api.patch<Student>(`/admin/students/${studentId}`, {
        full_name: studentForm.full_name.trim(),
        matricule: studentForm.matricule.trim() || null,
        date_of_birth: studentForm.date_of_birth || null,
        place_of_birth: studentForm.place_of_birth.trim() || null,
      });
      return res.data;
    },
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ['director-students'] });
      setEditingStudent(null);
      addToast(t('director.toast.studentUpdated', { name: updated.full_name }), 'success');
    },
    onError: (error) => addToast(getApiErrorMessage(error), 'error'),
  });

  const generateTokenMutation = useMutation({
    mutationFn: async ({ student, label }: { student: Student; label: string }) => {
      const res = await api.post<GenerateTokensResponse>(`/admin/students/${student.id}/generate-link-tokens`, {
        labels: [label],
        expires_in_hours: 168,
      });
      return { student, token: res.data.tokens[0] };
    },
    onSuccess: ({ student, token }) => {
      queryClient.invalidateQueries({ queryKey: ['student-links', student.id] });
      setQrModal({ student, token });
      addToast(t('director.toast.parentQrGenerated'), 'success');
    },
    onError: (error) => addToast(getApiErrorMessage(error), 'error'),
  });

  const regeneratePinMutation = useMutation({
    mutationFn: async (student: Student) => {
      const res = await api.post(`/admin/students/${student.id}/regenerate-pin`, { notify: false });
      return { student, newPin: String(res.data.new_pin) };
    },
    onSuccess: ({ student, newPin }) => {
      queryClient.invalidateQueries({ queryKey: ['director-students'] });
      addToast(t('director.toast.pinRegenerated', { student: student.full_name, pin: newPin }), 'success');
    },
    onError: (error) => addToast(getApiErrorMessage(error), 'error'),
  });

  const revokeLinkMutation = useMutation({
    mutationFn: async ({ studentId, linkId }: { studentId: string; linkId: string }) => {
      await api.post(`/admin/students/${studentId}/revoke-link/${linkId}`);
      return { studentId };
    },
    onSuccess: ({ studentId }) => {
      queryClient.invalidateQueries({ queryKey: ['student-links', studentId] });
      addToast(t('director.toast.linkRevoked'), 'success');
    },
    onError: (error) => addToast(getApiErrorMessage(error), 'error'),
  });

  const resetParentAccessMutation = useMutation({
    mutationFn: async (parent: LinkedParent) => {
      const res = await api.post<StaffMember>(`/admin/parents/${parent.id}/reset-access`);
      return res.data;
    },
    onSuccess: (parent) => {
      if (parent.invite_code) setParentResetCode({ name: parent.full_name, code: parent.invite_code });
      addToast(t('director.toast.parentAccessReset'), 'success');
    },
    onError: (error) => addToast(getApiErrorMessage(error), 'error'),
  });

  const resetParentAccess = (parent: LinkedParent) => {
    void confirm({ message: t('director.parents.resetConfirm', { name: parent.full_name }), danger: true }).then((ok) => {
      if (ok) resetParentAccessMutation.mutate(parent);
    });
  };

  const handleStudentImport = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) importStudentsMutation.mutate(file);
  };

  const handleMinistrySheetImport = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) importMinistrySheetMutation.mutate(file);
  };

  const parentLinkLabel = (label?: string | null) => {
    const normalized = label?.trim().toLowerCase();
    const labelKeyByValue: Record<string, string> = {
      mother: 'mother',
      mere: 'mother',
      'mère': 'mother',
      'mã¨re': 'mother',
      father: 'father',
      pere: 'father',
      'père': 'father',
      'pã¨re': 'father',
      tuteur: 'guardian',
      guardian: 'guardian',
      parent: 'parent',
    };
    const labelKey = normalized ? labelKeyByValue[normalized] : 'parent';
    return labelKey ? t(`director.parentLink.${labelKey}`) : label || t('director.parentLink.parent');
  };

  const getQrShareText = () => {
    if (!qrModal) return '';
    return [
      t('common.appName'),
      t('director.qr.student', { name: qrModal.student.full_name }),
      t('director.qr.parentToken', { token: qrModal.token.token }),
      `${t('director.qr.expiresOn', { date: formatDateTime(qrModal.token.expires_at, locale) })}`,
      t('director.qr.shareInstructions'),
    ].join('\n');
  };

  const shareQrToken = async () => {
    if (!qrModal) return;
    const text = getQrShareText();

    if (navigator.share) {
      try {
        await navigator.share({ title: t('director.qr.shareTitle'), text });
        return;
      } catch (error) {
        if (error instanceof DOMException && error.name === 'AbortError') {
          return;
        }
      }
    }

    const whatsappUrl = `https://wa.me/?text=${encodeURIComponent(text)}`;
    const opened = window.open(whatsappUrl, '_blank', 'noopener,noreferrer');
    if (!opened) {
      window.location.href = whatsappUrl;
    }
    void copyText(text, t('director.toast.shareFallback'));
  };

  const shareQrBySms = () => {
    const text = getQrShareText();
    void copyText(text, t('director.toast.smsCopied'));
    window.location.href = `sms:?&body=${encodeURIComponent(text)}`;
  };

  return (
    <>
      <div className="director-management-grid">
        <section className="glass-card management-card management-card--wide">
          <div className="dashboard-toolbar">
            <div>
              <h2 className="dashboard-section-title dashboard-section-title--plain">{t('director.students.title')}</h2>
              <p className="dashboard-section-copy">{t('director.students.copy')}</p>
            </div>
            <div className="management-actions">
              <input
                ref={fileInputRef}
                type="file"
                className="sr-only"
                accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                onChange={handleStudentImport}
              />
              <input
                ref={ministrySheetInputRef}
                type="file"
                className="sr-only"
                accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                onChange={handleMinistrySheetImport}
              />
              <button
                type="button"
                className="btn btn-primary btn-compact"
                onClick={() => {
                  setStudentForm({ full_name: '', matricule: '', date_of_birth: '', place_of_birth: '', class_id: '' });
                  setCreateOpen(true);
                }}
              >
                <Plus size={15} />
                {t('director.students.addStudent')}
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-compact"
                onClick={() => void downloadStudentTemplate('xlsx').catch(() => addToast(t('common.errorGeneric'), 'error'))}
              >
                <FileSpreadsheet size={15} />
                {t('director.students.templateXlsx')}
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-compact"
                onClick={() => void downloadStudentTemplate('csv').catch(() => addToast(t('common.errorGeneric'), 'error'))}
              >
                <FileText size={15} />
                {t('setup.template')}
              </button>
              <button type="button" className="btn btn-secondary btn-compact" onClick={onOpenCodesSheet}>
                <Printer size={15} />
                {t('codes.print')}
              </button>
              <button
                type="button"
                className="btn btn-primary btn-compact"
                onClick={() => fileInputRef.current?.click()}
                disabled={importStudentsMutation.isPending}
              >
                {importStudentsMutation.isPending ? <Loader2 size={15} className="spin-icon" /> : <FileUp size={15} />}
                {t('director.students.importCsv')}
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-compact"
                onClick={() => ministrySheetInputRef.current?.click()}
                disabled={importMinistrySheetMutation.isPending}
              >
                {importMinistrySheetMutation.isPending ? <Loader2 size={15} className="spin-icon" /> : <FileUp size={15} />}
                {t('director.students.importMinistrySheet')}
              </button>
            </div>
          </div>

          <div className="student-filter-bar">
            <Search size={17} />
            <input
              value={studentSearch}
              onChange={(event) => setStudentSearch(event.target.value)}
              placeholder={t('director.students.search')}
              aria-label={t('director.students.search')}
            />
          </div>

          <div className="director-stat-strip">
            <div>
              <span>{t('director.students.active')}</span>
              <strong>{activeStudents.length}</strong>
            </div>
            <div>
              <span>{t('director.students.archives')}</span>
              <strong>{students.length - activeStudents.length}</strong>
            </div>
            <div>
              <span>{t('director.students.qrIssued')}</span>
              <strong>{linkAuditQuery.data?.length ?? '-'}</strong>
            </div>
          </div>

          <div className="premium-table-wrapper">
            <table className="premium-table">
              <thead>
                <tr>
                  <th>{t('director.students.student')}</th>
                  <th>{t('director.students.identifier')}</th>
                  <th>PIN</th>
                  <th>{t('director.students.status')}</th>
                  <th>{t('director.students.actions')}</th>
                </tr>
              </thead>
              <tbody>
                {isLoadingStudents && (
                  <tr>
                    <td colSpan={5}>{t('director.students.loading')}</td>
                  </tr>
                )}
                {!isLoadingStudents && filteredStudents.map((student) => (
                  <tr key={student.id} className={resolvedSelectedStudentId === student.id ? 'table-row-selected' : ''}>
                    <td>
                      <button
                        type="button"
                        className="table-link-button"
                        onClick={() => setSelectedStudentId(student.id)}
                      >
                        {student.full_name}
                      </button>
                      <div className="table-cell-muted">{formatDate(student.created_at, locale)}</div>
                    </td>
                    <td>
                      <div>{student.student_id || '-'}</div>
                      {student.matricule && <div className="table-cell-muted">{student.matricule}</div>}
                    </td>
                    <td>
                      <span className="token-inline">{student.linking_pin || '-'}</span>
                    </td>
                    <td>
                      {student.archived_at ? (
                        <span className="status-badge status-badge--expired">
                          {t('director.students.archives')} - {t(`director.archive.${student.archive_reason || 'other'}`)}
                        </span>
                      ) : (
                        <span className="status-badge status-badge--active">{t('director.status.active')}</span>
                      )}
                    </td>
                    <td>
                      <div className="table-actions">
                        <button
                          type="button"
                          className="btn btn-secondary btn-compact"
                          onClick={() => {
                            setSelectedStudentId(student.id);
                            generateTokenMutation.mutate({ student, label: linkLabel.trim() || 'parent' });
                          }}
                          disabled={Boolean(student.archived_at) || generateTokenMutation.isPending}
                        >
                          <QrCode size={14} />
                          QR
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary btn-compact"
                          onClick={() => regeneratePinMutation.mutate(student)}
                          disabled={Boolean(student.archived_at) || regeneratePinMutation.isPending}
                        >
                          <KeyRound size={14} />
                          PIN
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                {!isLoadingStudents && filteredStudents.length === 0 && (
                  <tr>
                    <td colSpan={5}>
                      {studentSearch.trim().length > 0 && students.length > 0 ? (
                        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
                          <span>{t('common.noResults')}</span>
                          <button
                            type="button"
                            className="btn btn-secondary btn-compact"
                            onClick={() => setStudentSearch('')}
                          >
                            {t('common.clearFilter')}
                          </button>
                        </div>
                      ) : (
                        t('director.students.empty')
                      )}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>

        <aside className="glass-card management-card">
          <h2 className="dashboard-section-title dashboard-section-title--plain">{t('director.parentLink.title')}</h2>
          <p className="dashboard-section-copy dashboard-section-copy--spaced">{t('director.parentLink.copy')}</p>

          <label className="form-label" htmlFor="link-label">{t('director.parentLink.label')}</label>
          <select
            id="link-label"
            className="form-input"
            value={linkLabel}
            onChange={(event) => setLinkLabel(event.target.value)}
          >
            <option value="mother">{t('director.parentLink.mother')}</option>
            <option value="father">{t('director.parentLink.father')}</option>
            <option value="guardian">{t('director.parentLink.guardian')}</option>
            <option value="parent">{t('director.parentLink.parent')}</option>
          </select>

          {selectedStudent ? (
            <div className="selected-student-panel">
              <div className="selected-student-avatar">
                {selectedStudent.full_name.charAt(0).toUpperCase()}
              </div>
              <div>
                <strong>{selectedStudent.full_name}</strong>
                <span>{selectedStudent.student_id || t('director.parentLink.undefinedId')}</span>
                {selectedStudent.matricule && <span>{t('director.students.matricule')}: {selectedStudent.matricule}</span>}
                {(selectedStudent.date_of_birth || selectedStudent.place_of_birth) && (
                  <span>
                    {[selectedStudent.date_of_birth ? formatDate(selectedStudent.date_of_birth, locale) : '', selectedStudent.place_of_birth]
                      .filter(Boolean)
                      .join(' · ')}
                  </span>
                )}
              </div>
            </div>
          ) : (
            <div className="empty-state">{t('director.parentLink.selectStudent')}</div>
          )}

          {selectedStudent && (
            <button
              type="button"
              className="btn btn-secondary btn-full"
              onClick={() => {
                setStudentForm({
                  full_name: selectedStudent.full_name,
                  matricule: selectedStudent.matricule || '',
                  date_of_birth: selectedStudent.date_of_birth || '',
                  place_of_birth: selectedStudent.place_of_birth || '',
                  class_id: '',
                });
                setEditingStudent(selectedStudent);
              }}
            >
              <Pencil size={16} /> {t('director.students.editStudent')}
            </button>
          )}

          <button
            type="button"
            className="btn btn-secondary btn-full"
            disabled={!selectedStudent}
            onClick={() => selectedStudent && onOpenStudentFile(selectedStudent.id)}
          >
            <FolderOpen size={16} /> {t('records.openFile')}
          </button>

          <button
            type="button"
            className="btn btn-primary btn-full"
            disabled={!selectedStudent || Boolean(selectedStudent?.archived_at) || generateTokenMutation.isPending}
            onClick={() => selectedStudent && generateTokenMutation.mutate({ student: selectedStudent, label: linkLabel })}
          >
            {generateTokenMutation.isPending ? <Loader2 size={16} className="spin-icon" /> : <QrCode size={16} />}
            {t('director.parentLink.generateQr')}
          </button>

          <div className="link-audit-list">
            <h3>{t('director.parents.title')}</h3>
            {linkedParentsQuery.isLoading && <p className="dashboard-section-copy">{t('common.loading')}</p>}
            {linkedParentsQuery.data?.map((parent) => (
              <div key={parent.id} className="link-audit-item">
                <div className="link-audit-info">
                  <strong>{parent.full_name}</strong>
                  <span>{parent.email}</span>
                </div>
                <div className="link-audit-actions">
                  <button
                    type="button"
                    className="btn btn-secondary btn-compact"
                    onClick={() => resetParentAccess(parent)}
                    disabled={resetParentAccessMutation.isPending}
                  >
                    <KeyRound size={14} />
                    {t('director.team.resetAccess')}
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary btn-compact"
                    aria-label={t('director.signOut')}
                    title={t('director.signOut')}
                    onClick={() => signOutUser(parent.id, parent.full_name)}
                    disabled={isSigningOut}
                  >
                    <LogOut size={14} />
                  </button>
                </div>
              </div>
            ))}
            {selectedStudent && !linkedParentsQuery.isLoading && (linkedParentsQuery.data?.length ?? 0) === 0 && (
              <p className="dashboard-section-copy">{t('director.parents.empty')}</p>
            )}
            {parentResetCode && (
              <div className="notice-box">
                <strong>{t('director.team.inviteCode')}</strong>
                <button type="button" className="token-code" onClick={() => copyText(parentResetCode.code, t('director.toast.inviteCopied'))}>
                  {parentResetCode.code}
                </button>
                <span>{t('director.parents.shareCode', { name: parentResetCode.name })}</span>
              </div>
            )}
          </div>

          <div className="link-audit-list">
            <h3>{t('director.parentLink.history')}</h3>
            {linkAuditQuery.isLoading && <p className="dashboard-section-copy">{t('common.loading')}</p>}
            {linkAuditQuery.data?.map((link) => (
              <div key={link.id} className="link-audit-item">
                <div className="link-audit-info">
                  <strong>{parentLinkLabel(link.label)}</strong>
                  <span>
                    {link.parent_name
                      ? t('director.parentLink.usedBy', { name: link.parent_name })
                      : link.revoked_at
                        ? t('director.parentLink.revokedOn', { date: formatDateTime(link.revoked_at, locale) })
                        : link.used_at
                          ? t('director.parentLink.usedOn', { date: formatDateTime(link.used_at, locale) })
                          : t('director.status.pending')}
                  </span>
                </div>
                {!link.revoked_at && (
                  <button
                    type="button"
                    className="btn btn-danger btn-compact"
                    onClick={() =>
                      resolvedSelectedStudentId &&
                      revokeLinkMutation.mutate({ studentId: resolvedSelectedStudentId, linkId: link.id })
                    }
                    disabled={revokeLinkMutation.isPending}
                  >
                    <Link2Off size={14} />
                    {t('director.parentLink.revoke')}
                  </button>
                )}
              </div>
            ))}
            {selectedStudent && !linkAuditQuery.isLoading && (!linkAuditQuery.data || linkAuditQuery.data.length === 0) && (
              <p className="dashboard-section-copy">{t('director.parentLink.empty')}</p>
            )}
          </div>
        </aside>
      </div>

      {qrModal && (
        <div className="workspace-modal-backdrop" role="presentation">
          <section
            className="workspace-modal qr-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="qr-modal-title"
          >
            <button
              type="button"
              className="modal-close-btn"
              aria-label={t('director.qr.close')}
              onClick={() => setQrModal(null)}
            >
              <X size={18} />
            </button>
            <div className="workspace-modal-header">
              <h2 id="qr-modal-title">{t('director.qr.title')}</h2>
              <p>{qrModal.student.full_name} - {t('director.qr.expiresOn', { date: formatDateTime(qrModal.token.expires_at, locale) })}</p>
            </div>

            <div className="director-print-sheet">
              <div className="qr-panel">
                <img src="/wasel-edu-logo.png" alt={t('common.appName')} />
                <QRCodeSVG value={qrModal.token.token} size={220} level="M" includeMargin />
                <h3>{qrModal.student.full_name}</h3>
                <p>{t('director.qr.scanCopy')}</p>
                <div className="token-code">{qrModal.token.token}</div>
                <span>{t('director.qr.validUntil', { date: formatDateTime(qrModal.token.expires_at, locale) })}</span>
              </div>
            </div>

            <div className="payment-actions">
              <button type="button" className="btn btn-secondary" onClick={() => copyText(qrModal.token.token, t('director.toast.qrCopied'))}>
                <ClipboardCopy size={16} />
                {t('director.qr.copy')}
              </button>
              <button type="button" className="btn btn-secondary" onClick={shareQrToken}>
                <Share2 size={16} />
                {t('director.qr.share')}
              </button>
              <button type="button" className="btn btn-secondary" onClick={shareQrBySms}>
                <Share2 size={16} />
                SMS
              </button>
              <button type="button" className="btn btn-primary" onClick={() => window.print()}>
                <QrCode size={16} />
                {t('director.qr.print')}
              </button>
            </div>
          </section>
        </div>
      )}
      {(createOpen || editingStudent) && (
        <Modal
          title={editingStudent ? t('director.students.editStudent') : t('director.students.addStudent')}
          onClose={() => {
            setCreateOpen(false);
            setEditingStudent(null);
          }}
        >
          <form
            className="stacked-form"
            onSubmit={(event: FormEvent) => {
              event.preventDefault();
              if (editingStudent) {
                updateStudentMutation.mutate(editingStudent.id);
              } else {
                createStudentMutation.mutate();
              }
            }}
          >
            <div className="form-group">
              <label className="form-label" htmlFor="student-full-name">{t('director.students.fullName')}</label>
              <input
                id="student-full-name"
                className="form-input"
                value={studentForm.full_name}
                onChange={(e) => setStudentForm((cur) => ({ ...cur, full_name: e.target.value }))}
                required
              />
            </div>
            <div className="form-group">
              <label className="form-label" htmlFor="student-matricule">{t('director.students.matricule')}</label>
              <input
                id="student-matricule"
                className="form-input"
                inputMode="numeric"
                maxLength={16}
                pattern="\d{16}"
                placeholder="1001116380138700"
                value={studentForm.matricule}
                onChange={(e) =>
                  setStudentForm((cur) => ({
                    ...cur,
                    matricule: e.target.value.replace(/\D/g, '').slice(0, 16),
                  }))
                }
              />
            </div>
            <div className="admin-form-grid">
              <div className="form-group">
                <label className="form-label" htmlFor="student-dob">{t('director.students.dateOfBirth')}</label>
                <input
                  id="student-dob"
                  type="date"
                  className="form-input"
                  value={studentForm.date_of_birth}
                  onChange={(e) => setStudentForm((cur) => ({ ...cur, date_of_birth: e.target.value }))}
                />
              </div>
              <div className="form-group">
                <label className="form-label" htmlFor="student-pob">{t('director.students.placeOfBirth')}</label>
                <input
                  id="student-pob"
                  className="form-input"
                  value={studentForm.place_of_birth}
                  onChange={(e) => setStudentForm((cur) => ({ ...cur, place_of_birth: e.target.value }))}
                />
              </div>
            </div>
            {!editingStudent && (
              <div className="form-group">
                <label className="form-label" htmlFor="student-class-opt">{t('director.students.classOptional')}</label>
                <select
                  id="student-class-opt"
                  className="form-input"
                  value={studentForm.class_id}
                  onChange={(e) => setStudentForm((cur) => ({ ...cur, class_id: e.target.value }))}
                >
                  <option value="">{t('director.students.noClass')}</option>
                  {(classesQuery.data ?? []).map((cls) => (
                    <option key={cls.id} value={cls.id}>{cls.name}</option>
                  ))}
                </select>
              </div>
            )}
            <div className="table-actions">
              <button
                type="submit"
                className="btn btn-primary"
                disabled={createStudentMutation.isPending || updateStudentMutation.isPending}
              >
                {(createStudentMutation.isPending || updateStudentMutation.isPending) && <Loader2 size={14} className="spin-icon" />}
                {t('common.save')}
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => {
                  setCreateOpen(false);
                  setEditingStudent(null);
                }}
              >
                {t('common.cancel')}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </>
  );
}
