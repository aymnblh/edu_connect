import { useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { useQuery } from '@tanstack/react-query';
import {
  ArrowRight,
  FileBadge2,
  FolderOpen,
  History,
  Search,
  User,
  X,
  type LucideIcon,
} from 'lucide-react';
import { api } from '../lib/api';
import { useLocale } from '../lib/i18n';
import type { StaffMember, Student } from './director/types';

export interface QuickNavCommand {
  id: string;
  label: string;
  group: string;
  keywords?: string;
  icon: LucideIcon;
  onSelect: () => void;
}

interface QuickCommandPaletteProps {
  open: boolean;
  onClose: () => void;
  navCommands: QuickNavCommand[];
  onOpenStudentFile: (studentId: string) => void;
  onIssueDocumentForStudent: (studentId: string) => void;
  onOpenTeacherHistory: (teacherId: string) => void;
}

/** Fast Ctrl+K command palette: jump to any screen, student file, or 1-click QR certificate. */
export default function QuickCommandPalette({
  open,
  onClose,
  navCommands,
  onOpenStudentFile,
  onIssueDocumentForStudent,
  onOpenTeacherHistory,
}: QuickCommandPaletteProps) {
  const { t } = useLocale();
  const [query, setQuery] = useState('');
  const [selectedIndex, setSelectedIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);

  const studentsQuery = useQuery<Student[]>({
    queryKey: ['director-students'],
    enabled: open,
    staleTime: 60_000,
    queryFn: async () => (await api.get('/admin/students', { params: { include_archived: true } })).data,
  });

  const staffQuery = useQuery<StaffMember[]>({
    queryKey: ['director-staff'],
    enabled: open,
    staleTime: 60_000,
    queryFn: async () => (await api.get('/admin/staff')).data,
  });

  useEffect(() => {
    if (!open) return;
    const focusTimer = window.setTimeout(() => inputRef.current?.focus(), 10);
    return () => window.clearTimeout(focusTimer);
  }, [open]);

  const needle = query.trim().toLowerCase();

  const matchedNav = useMemo(() => {
    if (!needle) return navCommands.slice(0, 8);
    return navCommands
      .filter((cmd) =>
        [cmd.label, cmd.group, cmd.keywords]
          .filter(Boolean)
          .some((val) => String(val).toLowerCase().includes(needle)),
      )
      .slice(0, 8);
  }, [navCommands, needle]);

  const matchedStudents = useMemo(() => {
    if (!needle) return [];
    const active = (studentsQuery.data ?? []).filter((s) => !s.archived_at);
    return active
      .filter((s) =>
        [s.full_name, s.student_id]
          .filter(Boolean)
          .some((val) => String(val).toLowerCase().includes(needle)),
      )
      .slice(0, 6);
  }, [needle, studentsQuery.data]);

  const matchedTeachers = useMemo(() => {
    if (!needle) return [];
    return (staffQuery.data ?? [])
      .filter((m) => m.role === 'teacher' && !m.deactivated_at)
      .filter((m) =>
        [m.full_name, m.email]
          .filter(Boolean)
          .some((val) => String(val).toLowerCase().includes(needle)),
      )
      .slice(0, 4);
  }, [needle, staffQuery.data]);

  type FlatAction = { id: string; run: () => void };
  const flatActions = useMemo<FlatAction[]>(() => {
    const list: FlatAction[] = [];
    for (const cmd of matchedNav) {
      list.push({
        id: `nav:${cmd.id}`,
        run: () => {
          onClose();
          cmd.onSelect();
        },
      });
    }
    for (const st of matchedStudents) {
      list.push({
        id: `student:${st.id}`,
        run: () => {
          onClose();
          onOpenStudentFile(st.id);
        },
      });
    }
    for (const tr of matchedTeachers) {
      list.push({
        id: `teacher:${tr.id}`,
        run: () => {
          onClose();
          onOpenTeacherHistory(tr.id);
        },
      });
    }
    return list;
  }, [matchedNav, matchedStudents, matchedTeachers, onClose, onOpenStudentFile, onOpenTeacherHistory]);

  const clampedIndex = flatActions.length > 0 ? Math.min(selectedIndex, flatActions.length - 1) : 0;

  useEffect(() => {
    if (!open) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        onClose();
      } else if (event.key === 'ArrowDown' && flatActions.length > 0) {
        event.preventDefault();
        setSelectedIndex((idx) => (idx + 1) % flatActions.length);
      } else if (event.key === 'ArrowUp' && flatActions.length > 0) {
        event.preventDefault();
        setSelectedIndex((idx) => (idx - 1 + flatActions.length) % flatActions.length);
      } else if (event.key === 'Enter' && flatActions[clampedIndex]) {
        event.preventDefault();
        flatActions[clampedIndex].run();
      }
    };
    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [clampedIndex, flatActions, onClose, open]);

  if (!open) return null;

  let cursor = 0;

  return createPortal(
    <div
      className="workspace-modal-backdrop command-palette-backdrop"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        className="command-palette-dialog"
        role="dialog"
        aria-modal="true"
        aria-label={t('command.title')}
      >
        <div className="command-palette-input-row">
          <Search size={17} className="command-palette-search-icon" aria-hidden="true" />
          <input
            ref={inputRef}
            type="text"
            className="command-palette-input"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setSelectedIndex(0);
            }}
            placeholder={t('command.placeholder')}
            aria-label={t('command.placeholder')}
          />
          {query && (
            <button
              type="button"
              className="command-palette-clear"
              onClick={() => {
                setQuery('');
                setSelectedIndex(0);
                inputRef.current?.focus();
              }}
              aria-label={t('common.close')}
            >
              <X size={15} />
            </button>
          )}
          <kbd className="command-kbd">Esc</kbd>
        </div>

        <div className="command-palette-body">
          {matchedNav.length > 0 && (
            <div className="command-palette-section">
              <div className="command-palette-section-title">{t('command.sectionPages')}</div>
              {matchedNav.map((cmd) => {
                const idx = cursor++;
                const Icon = cmd.icon;
                return (
                  <button
                    key={cmd.id}
                    type="button"
                    className={`command-palette-item ${clampedIndex === idx ? 'command-palette-item--active' : ''}`}
                    onMouseEnter={() => setSelectedIndex(idx)}
                    onClick={() => {
                      onClose();
                      cmd.onSelect();
                    }}
                  >
                    <Icon size={16} aria-hidden="true" />
                    <span className="command-palette-item-main">
                      <strong>{cmd.label}</strong>
                      <span>{cmd.group}</span>
                    </span>
                    <ArrowRight size={14} className="command-palette-arrow" aria-hidden="true" />
                  </button>
                );
              })}
            </div>
          )}

          {matchedStudents.length > 0 && (
            <div className="command-palette-section">
              <div className="command-palette-section-title">{t('command.sectionStudents')}</div>
              {matchedStudents.map((st) => {
                const idx = cursor++;
                return (
                  <div
                    key={st.id}
                    className={`command-palette-row ${clampedIndex === idx ? 'command-palette-item--active' : ''}`}
                    onMouseEnter={() => setSelectedIndex(idx)}
                  >
                    <button
                      type="button"
                      className="command-palette-row-main"
                      onClick={() => {
                        onClose();
                        onOpenStudentFile(st.id);
                      }}
                    >
                      <User size={16} aria-hidden="true" />
                      <span className="command-palette-item-main">
                        <strong>{st.full_name}</strong>
                        <span>{st.student_id || t('command.studentFile')}</span>
                      </span>
                    </button>
                    <div className="command-palette-row-actions">
                      <button
                        type="button"
                        className="btn btn-secondary btn-compact"
                        onClick={() => {
                          onClose();
                          onOpenStudentFile(st.id);
                        }}
                      >
                        <FolderOpen size={13} /> {t('command.openFile')}
                      </button>
                      <button
                        type="button"
                        className="btn btn-primary btn-compact"
                        onClick={() => {
                          onClose();
                          onIssueDocumentForStudent(st.id);
                        }}
                      >
                        <FileBadge2 size={13} /> {t('command.issueQr')}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {matchedTeachers.length > 0 && (
            <div className="command-palette-section">
              <div className="command-palette-section-title">{t('command.sectionTeachers')}</div>
              {matchedTeachers.map((tr) => {
                const idx = cursor++;
                return (
                  <button
                    key={tr.id}
                    type="button"
                    className={`command-palette-item ${clampedIndex === idx ? 'command-palette-item--active' : ''}`}
                    onMouseEnter={() => setSelectedIndex(idx)}
                    onClick={() => {
                      onClose();
                      onOpenTeacherHistory(tr.id);
                    }}
                  >
                    <History size={16} aria-hidden="true" />
                    <span className="command-palette-item-main">
                      <strong>{tr.full_name}</strong>
                      <span>{tr.email}</span>
                    </span>
                    <ArrowRight size={14} className="command-palette-arrow" aria-hidden="true" />
                  </button>
                );
              })}
            </div>
          )}

          {flatActions.length === 0 && (
            <p className="command-palette-empty">{t('command.empty')}</p>
          )}
        </div>

        <footer className="command-palette-footer">
          <span>{t('command.footerHint')}</span>
        </footer>
      </div>
    </div>,
    document.body,
  );
}
