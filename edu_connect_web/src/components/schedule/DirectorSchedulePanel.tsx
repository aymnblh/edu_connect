import { useMemo, useState, type FormEvent } from 'react';
import { createPortal } from 'react-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { CalendarClock, Copy, Loader2, Plus, Repeat, Trash2, X } from 'lucide-react';
import { api } from '../../lib/api';
import { getApiErrorMessage } from '../../lib/formatters';
import { useLocale } from '../../lib/i18n';
import { useConfirm } from '../confirmContextValue';
import type {
  AddToastFn,
  ClassCourseAssignment,
  Course,
  SchoolClass,
  Semester,
  Teacher,
} from '../director/types';
import AbsenceReplacementModal from './AbsenceReplacementModal';
import WeeklyTimetableGrid from './WeeklyTimetableGrid';
import { SLOT_COLOR_THEMES, resolveSlotPalette } from './schedulePalette';
import type { ScheduleSlot, SessionCancellation } from './types';

interface DirectorSchedulePanelProps {
  classes: SchoolClass[];
  addToast: AddToastFn;
}

const emptyCourses: Course[] = [];
const emptyTeachers: Teacher[] = [];
const emptySemesters: Semester[] = [];
const emptySlots: ScheduleSlot[] = [];

export default function DirectorSchedulePanel({ classes, addToast }: DirectorSchedulePanelProps) {
  const { t } = useLocale();
  const { confirm } = useConfirm();
  const queryClient = useQueryClient();

  const [selectedClassId, setSelectedClassId] = useState('');
  const [selectedSemesterId, setSelectedSemesterId] = useState<string>('auto');

  const [slotModalOpen, setSlotModalOpen] = useState(false);
  const [editingSlot, setEditingSlot] = useState<ScheduleSlot | null>(null);
  const [slotForm, setSlotForm] = useState({
    course_id: '',
    course_name: '',
    teacher_id: '',
    semester_id: '',
    day_of_week: 6,
    start_time: '08:00',
    end_time: '09:00',
    room: '',
    color: 'teal',
  });
  const [slotFormError, setSlotFormError] = useState('');

  const [absenceContext, setAbsenceContext] = useState<{
    slot: ScheduleSlot;
    initialDateIso?: string;
    existing?: SessionCancellation | null;
  } | null>(null);

  const [copyModalOpen, setCopyModalOpen] = useState(false);
  const [copySourceSemesterId, setCopySourceSemesterId] = useState('');
  const [copyTargetSemesterId, setCopyTargetSemesterId] = useState('');

  const activeClasses = useMemo(() => classes.filter((c) => !c.archived_at), [classes]);
  const resolvedClassId = selectedClassId || activeClasses[0]?.id || '';

  const semestersQuery = useQuery<Semester[]>({
    queryKey: ['director-semesters'],
    queryFn: async () => {
      const res = await api.get('/admin/semesters');
      return res.data;
    },
  });

  const coursesQuery = useQuery<Course[]>({
    queryKey: ['director-courses'],
    queryFn: async () => {
      const res = await api.get('/admin/courses');
      return res.data;
    },
  });

  const teachersQuery = useQuery<Teacher[]>({
    queryKey: ['director-teachers'],
    queryFn: async () => {
      const res = await api.get('/classes/teachers/all');
      return res.data;
    },
  });

  const classCoursesQuery = useQuery<ClassCourseAssignment[]>({
    queryKey: ['class-courses', resolvedClassId],
    enabled: Boolean(resolvedClassId),
    queryFn: async () => {
      const res = await api.get(`/classes/${resolvedClassId}/courses`);
      return res.data;
    },
  });

  const semesters = semestersQuery.data ?? emptySemesters;
  const activeSemester = useMemo(
    () => semesters.find((sem) => sem.is_active) ?? semesters[0] ?? null,
    [semesters],
  );
  const isYearMode = selectedSemesterId === '' || (selectedSemesterId === 'auto' && !activeSemester);
  const resolvedSemesterId = isYearMode
    ? ''
    : selectedSemesterId === 'auto'
      ? (activeSemester?.id ?? '')
      : selectedSemesterId;
  const displayedSemester = isYearMode
    ? null
    : (semesters.find((sem) => sem.id === resolvedSemesterId) ?? activeSemester);

  const scheduleQuery = useQuery<ScheduleSlot[]>({
    queryKey: ['director', 'schedule', resolvedClassId, isYearMode ? 'year' : resolvedSemesterId],
    enabled: Boolean(resolvedClassId),
    queryFn: async () => {
      const res = await api.get(`/schedule/class/${resolvedClassId}`, {
        params: isYearMode ? { scope: 'year' } : { semester_id: resolvedSemesterId },
      });
      return res.data;
    },
  });

  const courses = coursesQuery.data ?? emptyCourses;
  const teachers = teachersQuery.data ?? emptyTeachers;
  const classCourses = classCoursesQuery.data ?? [];
  const slots = scheduleQuery.data ?? emptySlots;

  const invalidateSchedule = () => {
    void queryClient.invalidateQueries({ queryKey: ['director', 'schedule', resolvedClassId] });
  };

  const openCreateModal = (dayOfWeek = 6, startTime = '08:00', endTime = '09:00') => {
    const firstCourse = courses[0];
    const assigned = firstCourse
      ? classCourses.find((cc) => cc.course_id === firstCourse.id)
      : undefined;
    const defaultTeacherId = assigned?.teacher_id ?? teachers[0]?.id ?? '';
    const defaultCourseName = firstCourse?.name ?? '';
    setEditingSlot(null);
    setSlotFormError('');
    setSlotForm({
      course_id: firstCourse?.id ?? '',
      course_name: defaultCourseName,
      teacher_id: defaultTeacherId,
      semester_id: resolvedSemesterId,
      day_of_week: dayOfWeek,
      start_time: startTime,
      end_time: endTime,
      room: '',
      color: resolveSlotPalette(defaultCourseName).key,
    });
    setSlotModalOpen(true);
  };

  const openEditModal = (slot: ScheduleSlot) => {
    setEditingSlot(slot);
    setSlotFormError('');
    setSlotForm({
      course_id: slot.course_id ?? '',
      course_name: slot.course_name,
      teacher_id: slot.teacher_id,
      semester_id: slot.semester_id ?? '',
      day_of_week: slot.day_of_week,
      start_time: slot.start_time,
      end_time: slot.end_time,
      room: slot.room ?? '',
      color: slot.color ?? resolveSlotPalette(slot.course_name).key,
    });
    setSlotModalOpen(true);
  };

  const saveSlotMutation = useMutation({
    mutationFn: async () => {
      if (!resolvedClassId) throw new Error(t('director.error.chooseClass'));
      const courseName = slotForm.course_name.trim();
      if (!courseName) throw new Error(t('schedule.error.courseRequired'));
      if (!slotForm.teacher_id) throw new Error(t('schedule.error.teacherRequired'));
      if (slotForm.start_time >= slotForm.end_time) throw new Error(t('schedule.error.timeRange'));

      if (editingSlot) {
        await api.put(`/schedule/${editingSlot.id}`, {
          course_id: slotForm.course_id || null,
          course_name: courseName,
          teacher_id: slotForm.teacher_id,
          semester_id: slotForm.semester_id || null,
          clear_semester: !slotForm.semester_id,
          day_of_week: slotForm.day_of_week,
          start_time: slotForm.start_time,
          end_time: slotForm.end_time,
          room: slotForm.room.trim() || null,
          color: slotForm.color || null,
        });
      } else {
        await api.post('/schedule/', {
          class_id: resolvedClassId,
          course_id: slotForm.course_id || null,
          course_name: courseName,
          teacher_id: slotForm.teacher_id,
          semester_id: slotForm.semester_id || null,
          day_of_week: slotForm.day_of_week,
          start_time: slotForm.start_time,
          end_time: slotForm.end_time,
          room: slotForm.room.trim() || null,
          color: slotForm.color || null,
        });
      }
    },
    onSuccess: () => {
      invalidateSchedule();
      setSlotModalOpen(false);
      addToast(
        editingSlot ? t('schedule.toast.slotUpdated') : t('schedule.toast.slotCreated'),
        'success',
      );
    },
    onError: (err) => {
      setSlotFormError(getApiErrorMessage(err));
    },
  });

  const deleteSlotMutation = useMutation({
    mutationFn: async (slotId: string) => {
      await api.delete(`/schedule/${slotId}`);
    },
    onSuccess: () => {
      invalidateSchedule();
      setSlotModalOpen(false);
      addToast(t('schedule.toast.slotDeleted'), 'success');
    },
    onError: (err) => {
      addToast(getApiErrorMessage(err), 'error');
    },
  });

  const restoreCancellationMutation = useMutation({
    mutationFn: async ({ slotId, cancellationId }: { slotId: string; cancellationId: string }) => {
      await api.delete(`/schedule/${slotId}/cancellations/${cancellationId}`);
    },
    onSuccess: () => {
      invalidateSchedule();
      addToast(t('schedule.toast.sessionRestored'), 'success');
    },
    onError: (err) => {
      addToast(getApiErrorMessage(err), 'error');
    },
  });

  const copyTrimesterMutation = useMutation({
    mutationFn: async () => {
      if (!resolvedClassId || !copyTargetSemesterId) return { copied: 0 };
      const isAllTrimesters = copyTargetSemesterId === '__all__';
      const res = await api.post(`/schedule/class/${resolvedClassId}/copy-trimester`, {
        source_semester_id: copySourceSemesterId || null,
        target_semester_id: isAllTrimesters ? null : copyTargetSemesterId,
        target_all_trimesters: isAllTrimesters,
      });
      return res.data as { copied: number };
    },
    onSuccess: (data) => {
      invalidateSchedule();
      setCopyModalOpen(false);
      addToast(t('schedule.toast.trimesterCopied', { count: data.copied }), 'success');
    },
    onError: (err) => {
      addToast(getApiErrorMessage(err), 'error');
    },
  });

  const applyYearMutation = useMutation({
    mutationFn: async () => {
      if (!resolvedClassId) return { updated: 0 };
      const res = await api.post(`/schedule/class/${resolvedClassId}/apply-year`, {
        source_semester_id: resolvedSemesterId || null,
      });
      return res.data as { updated: number };
    },
    onSuccess: (data) => {
      setSelectedSemesterId('');
      invalidateSchedule();
      addToast(t('schedule.toast.appliedToYear', { count: data.updated }), 'success');
    },
    onError: (err) => {
      addToast(getApiErrorMessage(err), 'error');
    },
  });

  const hasTrimesterSpecificSlots = useMemo(
    () => Boolean(resolvedSemesterId) && slots.some((slot) => slot.semester_id === resolvedSemesterId),
    [resolvedSemesterId, slots],
  );

  const handleSlotSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSlotFormError('');
    saveSlotMutation.mutate();
  };

  return (
    <section className="glass-card management-card management-card--wide animate-fade-in">
      <div className="dashboard-toolbar">
        <div>
          <h2 className="dashboard-section-title dashboard-section-title--plain">
            {t('schedule.director.title')}
          </h2>
          <p className="dashboard-section-copy">{t('schedule.director.copy')}</p>
        </div>
        <div className="management-actions">
          {!isYearMode && hasTrimesterSpecificSlots && (
            <button
              type="button"
              className="btn btn-secondary btn-compact"
              disabled={applyYearMutation.isPending}
              onClick={() => {
                void confirm({ message: t('schedule.director.applyYearConfirm') }).then((ok) => {
                  if (ok) applyYearMutation.mutate();
                });
              }}
            >
              {applyYearMutation.isPending ? (
                <Loader2 size={15} className="spin-icon" />
              ) : (
                <Repeat size={15} />
              )}{' '}
              {t('schedule.director.applyYearAction')}
            </button>
          )}
          {semesters.length >= 2 && resolvedClassId && (
            <button
              type="button"
              className="btn btn-secondary btn-compact"
              onClick={() => {
                setCopySourceSemesterId(resolvedSemesterId);
                const other = semesters.find((s) => s.id !== resolvedSemesterId);
                setCopyTargetSemesterId(other?.id ?? semesters[0]?.id ?? '');
                setCopyModalOpen(true);
              }}
            >
              <Copy size={15} /> {t('schedule.director.copyTrimester')}
            </button>
          )}
          <button
            type="button"
            className="btn btn-primary btn-compact"
            disabled={!resolvedClassId}
            onClick={() => openCreateModal()}
          >
            <Plus size={16} /> {t('schedule.director.addSlot')}
          </button>
        </div>
      </div>

      <div className="timetable-filter-bar">
        <div className="form-group">
          <label className="form-label" htmlFor="director-schedule-class">
            {t('director.classes.title')}
          </label>
          <select
            id="director-schedule-class"
            className="form-input"
            value={resolvedClassId}
            onChange={(event) => setSelectedClassId(event.target.value)}
          >
            {activeClasses.length === 0 && (
              <option value="">{t('director.classes.empty')}</option>
            )}
            {activeClasses.map((schoolClass) => (
              <option key={schoolClass.id} value={schoolClass.id}>
                {schoolClass.name}
              </option>
            ))}
          </select>
        </div>

        <div className="form-group">
          <span className="form-label">{t('schedule.director.recurrenceLabel')}</span>
          <div className="timetable-segmented" role="group" aria-label={t('schedule.director.recurrenceLabel')}>
            <button
              type="button"
              className={`timetable-segmented-btn ${isYearMode ? 'timetable-segmented-btn--active' : ''}`}
              onClick={() => setSelectedSemesterId('')}
            >
              {t('schedule.director.modeYear')}
            </button>
            {semesters.length > 0 && (
              <button
                type="button"
                className={`timetable-segmented-btn ${!isYearMode ? 'timetable-segmented-btn--active' : ''}`}
                onClick={() => setSelectedSemesterId(activeSemester?.id ?? semesters[0]?.id ?? '')}
              >
                {t('schedule.director.modeTrimester')}
              </button>
            )}
          </div>
        </div>

        {!isYearMode && semesters.length > 0 && (
          <div className="form-group">
            <label className="form-label" htmlFor="director-schedule-semester">
              {t('schedule.director.trimesterFilter')}
            </label>
            <select
              id="director-schedule-semester"
              className="form-input"
              value={resolvedSemesterId}
              onChange={(event) => setSelectedSemesterId(event.target.value)}
            >
              {semesters.map((sem) => (
                <option key={sem.id} value={sem.id}>
                  {[sem.academic_year, sem.name].filter(Boolean).join(' · ')}
                  {sem.is_active ? ` (${t('director.status.active')})` : ''}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      {scheduleQuery.isLoading ? (
        <p className="empty-list-copy">{t('common.loading')}</p>
      ) : (
        <WeeklyTimetableGrid
          slots={slots}
          mode="director"
          activeSemester={displayedSemester}
          recurrenceScope={isYearMode ? 'year' : 'trimester'}
          showTeacherName
          onSlotClick={(slot) => openEditModal(slot)}
          onEmptyCellClick={(dayOfWeek, startTime, endTime) =>
            openCreateModal(dayOfWeek, startTime, endTime)
          }
          onReplacementClick={(slot, cancellation) =>
            setAbsenceContext({ slot, existing: cancellation })
          }
          onRestoreCancellation={(slot, cancellation) => {
            void confirm({ message: t('schedule.absence.restoreConfirm') }).then((ok) => {
              if (ok) {
                restoreCancellationMutation.mutate({
                  slotId: slot.id,
                  cancellationId: cancellation.id,
                });
              }
            });
          }}
        />
      )}

      {slotModalOpen &&
        createPortal(
          <div
            className="workspace-modal-backdrop"
            onClick={(event) => {
              if (event.target === event.currentTarget) setSlotModalOpen(false);
            }}
            onKeyDown={(event) => {
              if (event.key === 'Escape') setSlotModalOpen(false);
            }}
          >
            <div
              className="workspace-modal timetable-modal"
              role="dialog"
              aria-modal="true"
              aria-labelledby="director-slot-modal-title"
            >
              <div className="timetable-modal-header">
                <h2 id="director-slot-modal-title">
                  {editingSlot ? t('schedule.director.editSlot') : t('schedule.director.newSlot')}
                </h2>
                <button
                  type="button"
                  className="btn btn-secondary btn-compact"
                  onClick={() => setSlotModalOpen(false)}
                  aria-label={t('common.close')}
                >
                  <X size={16} />
                </button>
              </div>

              <form className="stacked-form" onSubmit={handleSlotSubmit}>
                <div className="teacher-homework-form-row">
                  <div className="form-group">
                    <label className="form-label" htmlFor="slot-course-select">
                      {t('director.classes.course')}
                    </label>
                    <select
                      id="slot-course-select"
                      className="form-input"
                      value={slotForm.course_id}
                      onChange={(event) => {
                        const course = courses.find((c) => c.id === event.target.value);
                        const assigned = classCourses.find((cc) => cc.course_id === event.target.value);
                        setSlotForm((current) => ({
                          ...current,
                          course_id: event.target.value,
                          course_name: course?.name ?? current.course_name,
                          teacher_id: assigned?.teacher_id ?? current.teacher_id,
                          color: course
                            ? resolveSlotPalette(course.name).key
                            : current.color,
                        }));
                      }}
                    >
                      <option value="">{t('teacher.gradeManualSubject')}</option>
                      {courses.map((course) => (
                        <option key={course.id} value={course.id}>
                          {course.name}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="form-group">
                    <label className="form-label" htmlFor="slot-course-name">
                      {t('teacher.gradeSubject')}
                    </label>
                    <input
                      id="slot-course-name"
                      className="form-input"
                      type="text"
                      value={slotForm.course_name}
                      onChange={(event) =>
                        setSlotForm((current) => ({ ...current, course_name: event.target.value }))
                      }
                      required
                    />
                  </div>
                </div>

                <div className="teacher-homework-form-row">
                  <div className="form-group">
                    <label className="form-label" htmlFor="slot-teacher">
                      {t('director.classes.teacher')}
                    </label>
                    <select
                      id="slot-teacher"
                      className="form-input"
                      value={slotForm.teacher_id}
                      onChange={(event) =>
                        setSlotForm((current) => ({ ...current, teacher_id: event.target.value }))
                      }
                      required
                    >
                      <option value="">{t('director.classes.chooseTeacher')}</option>
                      {teachers.map((teacher) => (
                        <option key={teacher.id} value={teacher.id}>
                          {teacher.full_name}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="form-group">
                    <label className="form-label" htmlFor="slot-room">
                      {t('teacher.room')}
                    </label>
                    <input
                      id="slot-room"
                      className="form-input"
                      type="text"
                      value={slotForm.room}
                      onChange={(event) =>
                        setSlotForm((current) => ({ ...current, room: event.target.value }))
                      }
                      placeholder={t('teacher.examRoomPlaceholder')}
                    />
                  </div>
                </div>

                <div className="teacher-homework-form-row">
                  <div className="form-group">
                    <label className="form-label" htmlFor="slot-day">
                      {t('teacher.day')}
                    </label>
                    <select
                      id="slot-day"
                      className="form-input"
                      value={slotForm.day_of_week}
                      onChange={(event) =>
                        setSlotForm((current) => ({
                          ...current,
                          day_of_week: Number(event.target.value),
                        }))
                      }
                    >
                      {[6, 0, 1, 2, 3, 4, 5].map((dayIdx) => (
                        <option key={dayIdx} value={dayIdx}>
                          {t(`calendar.weekday.${dayIdx}`)}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="form-group">
                    <label className="form-label" htmlFor="slot-semester">
                      {t('schedule.director.trimesterScope')}
                    </label>
                    <select
                      id="slot-semester"
                      className="form-input"
                      value={slotForm.semester_id}
                      onChange={(event) =>
                        setSlotForm((current) => ({ ...current, semester_id: event.target.value }))
                      }
                    >
                      <option value="">{t('schedule.director.allTrimestersFixed')}</option>
                      {semesters.map((sem) => (
                        <option key={sem.id} value={sem.id}>
                          {[sem.academic_year, sem.name].filter(Boolean).join(' · ')}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="teacher-homework-form-row">
                  <div className="form-group">
                    <label className="form-label" htmlFor="slot-start">
                      {t('teacher.examStartTime')}
                    </label>
                    <input
                      id="slot-start"
                      className="form-input"
                      type="time"
                      value={slotForm.start_time}
                      onChange={(event) =>
                        setSlotForm((current) => ({ ...current, start_time: event.target.value }))
                      }
                      required
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="slot-end">
                      {t('teacher.examEndTime')}
                    </label>
                    <input
                      id="slot-end"
                      className="form-input"
                      type="time"
                      value={slotForm.end_time}
                      onChange={(event) =>
                        setSlotForm((current) => ({ ...current, end_time: event.target.value }))
                      }
                      required
                    />
                  </div>
                </div>

                <div className="form-group">
                  <span className="form-label">{t('schedule.director.colorLabel')}</span>
                  <div className="timetable-color-swatches" role="radiogroup" aria-label={t('schedule.director.colorLabel')}>
                    {SLOT_COLOR_THEMES.map((theme) => {
                      const active = slotForm.color === theme.key;
                      return (
                        <button
                          key={theme.key}
                          type="button"
                          role="radio"
                          aria-checked={active}
                          aria-label={theme.key}
                          className={`timetable-color-swatch ${active ? 'timetable-color-swatch--active' : ''}`}
                          style={{
                            backgroundColor: theme.accent,
                            boxShadow: active ? `0 0 0 3px ${theme.border}` : undefined,
                          }}
                          onClick={() => setSlotForm((current) => ({ ...current, color: theme.key }))}
                        />
                      );
                    })}
                  </div>
                </div>

                {slotFormError && (
                  <div className="login-error" role="alert">
                    {slotFormError}
                  </div>
                )}

                <div className="timetable-modal-actions timetable-modal-actions--spread">
                  {editingSlot ? (
                    <div className="management-actions">
                      <button
                        type="button"
                        className="btn btn-secondary btn-compact"
                        onClick={() => {
                          const targetSlot = editingSlot;
                          setSlotModalOpen(false);
                          setAbsenceContext({ slot: targetSlot });
                        }}
                      >
                        <CalendarClock size={15} /> {t('schedule.absence.openAction')}
                      </button>
                      <button
                        type="button"
                        className="btn btn-secondary btn-compact"
                        disabled={deleteSlotMutation.isPending}
                        onClick={() => {
                          const targetId = editingSlot.id;
                          void confirm({
                            message: t('schedule.director.deleteConfirm'),
                            danger: true,
                          }).then((ok) => {
                            if (ok) deleteSlotMutation.mutate(targetId);
                          });
                        }}
                      >
                        <Trash2 size={15} /> {t('common.delete')}
                      </button>
                    </div>
                  ) : (
                    <span />
                  )}
                  <button
                    type="submit"
                    className="btn btn-primary"
                    disabled={saveSlotMutation.isPending}
                  >
                    {saveSlotMutation.isPending && <Loader2 size={16} className="spin-icon" />}
                    {t('common.save')}
                  </button>
                </div>
              </form>
            </div>
          </div>,
          document.body,
        )}

      {copyModalOpen &&
        createPortal(
          <div
            className="workspace-modal-backdrop"
            onClick={(event) => {
              if (event.target === event.currentTarget) setCopyModalOpen(false);
            }}
          >
            <div className="workspace-modal timetable-modal" role="dialog" aria-modal="true">
              <div className="timetable-modal-header">
                <h2>{t('schedule.director.copyTrimester')}</h2>
                <button
                  type="button"
                  className="btn btn-secondary btn-compact"
                  onClick={() => setCopyModalOpen(false)}
                >
                  <X size={16} />
                </button>
              </div>
              <div className="stacked-form">
                <div className="form-group">
                  <label className="form-label" htmlFor="copy-source-sem">
                    {t('schedule.director.copySource')}
                  </label>
                  <select
                    id="copy-source-sem"
                    className="form-input"
                    value={copySourceSemesterId}
                    onChange={(event) => setCopySourceSemesterId(event.target.value)}
                  >
                    <option value="">{t('schedule.director.allTrimestersFixed')}</option>
                    {semesters.map((sem) => (
                      <option key={sem.id} value={sem.id}>
                        {[sem.academic_year, sem.name].filter(Boolean).join(' · ')}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="form-group">
                  <label className="form-label" htmlFor="copy-target-sem">
                    {t('schedule.director.copyTarget')}
                  </label>
                  <select
                    id="copy-target-sem"
                    className="form-input"
                    value={copyTargetSemesterId}
                    onChange={(event) => setCopyTargetSemesterId(event.target.value)}
                  >
                    <option value="__all__">{t('schedule.director.copyAllTrimesters')}</option>
                    {semesters.map((sem) => (
                      <option key={sem.id} value={sem.id}>
                        {[sem.academic_year, sem.name].filter(Boolean).join(' · ')}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="timetable-modal-actions">
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={
                      !copyTargetSemesterId ||
                      copyTargetSemesterId === copySourceSemesterId ||
                      copyTrimesterMutation.isPending
                    }
                    onClick={() => copyTrimesterMutation.mutate()}
                  >
                    {copyTrimesterMutation.isPending ? (
                      <Loader2 size={16} className="spin-icon" />
                    ) : (
                      <Copy size={16} />
                    )}
                    {t('schedule.director.copyConfirm')}
                  </button>
                </div>
              </div>
            </div>
          </div>,
          document.body,
        )}

      {absenceContext && (
        <AbsenceReplacementModal
          slot={absenceContext.slot}
          initialDateIso={absenceContext.initialDateIso}
          existingCancellation={absenceContext.existing}
          onClose={() => setAbsenceContext(null)}
          onSaved={(message) => {
            invalidateSchedule();
            addToast(message, 'success');
          }}
        />
      )}
    </section>
  );
}
