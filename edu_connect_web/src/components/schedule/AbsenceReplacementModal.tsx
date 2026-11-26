import { useState, type FormEvent } from 'react';
import { createPortal } from 'react-dom';
import { useMutation } from '@tanstack/react-query';
import { CalendarClock, Loader2, RotateCcw, X } from 'lucide-react';
import { api } from '../../lib/api';
import { formatClock, formatShortDate, getApiErrorMessage, todayInAlgiers } from '../../lib/formatters';
import { useLocale } from '../../lib/i18n';
import { nextOccurrencesOfWeekday, resolveSlotPalette } from './schedulePalette';
import type { ScheduleSlot, SessionCancellation } from './types';

interface AbsenceReplacementModalProps {
  slot: ScheduleSlot;
  initialDateIso?: string;
  existingCancellation?: SessionCancellation | null;
  onClose: () => void;
  onSaved: (message: string) => void;
}

const REASON_PRESETS = ['schedule.reason.illness', 'schedule.reason.training', 'schedule.reason.unavailable'] as const;

export default function AbsenceReplacementModal({
  slot,
  initialDateIso,
  existingCancellation,
  onClose,
  onSaved,
}: AbsenceReplacementModalProps) {
  const { t, locale } = useLocale();
  const todayIso = todayInAlgiers();
  const upcomingDates = nextOccurrencesOfWeekday(slot.day_of_week, todayIso, 4);
  const defaultDate = existingCancellation?.cancelled_date || initialDateIso || upcomingDates[0] || todayIso;

  const [cancelledDate, setCancelledDate] = useState(defaultDate);
  const [reason, setReason] = useState(existingCancellation?.reason ?? '');
  const [hasReplacement, setHasReplacement] = useState(
    Boolean(existingCancellation?.replacement_date || !existingCancellation),
  );
  const [replacementDate, setReplacementDate] = useState(
    existingCancellation?.replacement_date ?? '',
  );
  const [replacementStartTime, setReplacementStartTime] = useState(
    existingCancellation?.replacement_start_time ?? slot.start_time,
  );
  const [replacementEndTime, setReplacementEndTime] = useState(
    existingCancellation?.replacement_end_time ?? slot.end_time,
  );
  const [replacementRoom, setReplacementRoom] = useState(
    existingCancellation?.replacement_room ?? slot.room ?? '',
  );
  const [validationError, setValidationError] = useState('');

  const palette = resolveSlotPalette(slot.course_name, slot.color);

  const saveMutation = useMutation({
    mutationFn: async () => {
      setValidationError('');
      if (!cancelledDate) {
        throw new Error(t('schedule.error.absenceDateRequired'));
      }
      if (hasReplacement) {
        if (!replacementDate) {
          throw new Error(t('schedule.error.replacementDateRequired'));
        }
        if (!replacementStartTime || !replacementEndTime || replacementStartTime >= replacementEndTime) {
          throw new Error(t('schedule.error.timeRange'));
        }
        if (
          replacementDate === cancelledDate &&
          replacementStartTime === slot.start_time &&
          replacementEndTime === slot.end_time
        ) {
          throw new Error(t('schedule.error.replacementSameSlot'));
        }
      }

      if (existingCancellation) {
        await api.put(`/schedule/${slot.id}/cancellations/${existingCancellation.id}`, {
          reason: reason.trim() || null,
          clear_replacement: !hasReplacement,
          ...(hasReplacement
            ? {
                replacement_date: replacementDate,
                replacement_start_time: replacementStartTime,
                replacement_end_time: replacementEndTime,
                replacement_room: replacementRoom.trim() || null,
              }
            : {}),
        });
      } else {
        await api.post(`/schedule/${slot.id}/cancel`, {
          cancelled_date: cancelledDate,
          reason: reason.trim() || null,
          ...(hasReplacement
            ? {
                replacement_date: replacementDate,
                replacement_start_time: replacementStartTime,
                replacement_end_time: replacementEndTime,
                replacement_room: replacementRoom.trim() || null,
              }
            : {}),
        });
      }
    },
    onSuccess: () => {
      onSaved(
        hasReplacement
          ? t('schedule.toast.absenceReplaced')
          : t('schedule.toast.absenceSaved'),
      );
      onClose();
    },
    onError: (err) => {
      setValidationError(getApiErrorMessage(err));
    },
  });

  const restoreMutation = useMutation({
    mutationFn: async () => {
      if (!existingCancellation) return;
      await api.delete(`/schedule/${slot.id}/cancellations/${existingCancellation.id}`);
    },
    onSuccess: () => {
      onSaved(t('schedule.toast.sessionRestored'));
      onClose();
    },
    onError: (err) => {
      setValidationError(getApiErrorMessage(err));
    },
  });

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    saveMutation.mutate();
  };

  const dayLabel =
    slot.day_of_week >= 0 && slot.day_of_week <= 6
      ? t(`calendar.weekday.${slot.day_of_week}`)
      : slot.day_name;

  return createPortal(
    <div
      className="workspace-modal-backdrop"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
      onKeyDown={(event) => {
        if (event.key === 'Escape') onClose();
      }}
    >
      <div
        className="workspace-modal timetable-modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="absence-modal-title"
      >
        <div className="timetable-modal-header">
          <div className="timetable-modal-title-row">
            <span className="timetable-color-dot" style={{ backgroundColor: palette.accent }} />
            <div>
              <h2 id="absence-modal-title">
                {existingCancellation ? t('schedule.absence.editTitle') : t('schedule.absence.title')}
              </h2>
              <p className="timetable-modal-subtitle">
                <strong>{slot.course_name}</strong>
                {slot.class_name ? ` · ${slot.class_name}` : ''} · {dayLabel}{' '}
                {formatClock(slot.start_time, locale)} – {formatClock(slot.end_time, locale)}
              </p>
            </div>
          </div>
          <button
            type="button"
            className="btn btn-secondary btn-compact"
            onClick={onClose}
            aria-label={t('common.close')}
          >
            <X size={16} />
          </button>
        </div>

        <form className="stacked-form" onSubmit={handleSubmit}>
          <div className="form-group">
            <label className="form-label" htmlFor="absence-date">
              {t('schedule.absence.dateLabel')}
            </label>
            {!existingCancellation && upcomingDates.length > 0 && (
              <div className="timetable-quick-chips" role="group" aria-label={t('schedule.absence.quickDates')}>
                {upcomingDates.map((iso) => (
                  <button
                    key={iso}
                    type="button"
                    className={`timetable-chip-btn ${cancelledDate === iso ? 'timetable-chip-btn--active' : ''}`}
                    onClick={() => setCancelledDate(iso)}
                  >
                    {formatShortDate(iso, locale)}
                  </button>
                ))}
              </div>
            )}
            <input
              id="absence-date"
              className="form-input"
              type="date"
              value={cancelledDate}
              disabled={Boolean(existingCancellation)}
              onChange={(event) => setCancelledDate(event.target.value)}
              required
            />
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="absence-reason">
              {t('schedule.absence.reasonLabel')}
            </label>
            <div className="timetable-quick-chips">
              {REASON_PRESETS.map((presetKey) => {
                const presetText = t(presetKey);
                return (
                  <button
                    key={presetKey}
                    type="button"
                    className={`timetable-chip-btn ${reason === presetText ? 'timetable-chip-btn--active' : ''}`}
                    onClick={() => setReason(presetText)}
                  >
                    {presetText}
                  </button>
                );
              })}
            </div>
            <input
              id="absence-reason"
              className="form-input"
              type="text"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              placeholder={t('schedule.absence.reasonPlaceholder')}
            />
          </div>

          <div className="timetable-replacement-box">
            <label className="checkbox-row timetable-replacement-toggle">
              <input
                type="checkbox"
                checked={hasReplacement}
                onChange={(event) => setHasReplacement(event.target.checked)}
              />
              <span>
                <strong>{t('schedule.replacement.toggleTitle')}</strong>
                <small>{t('schedule.replacement.toggleHint')}</small>
              </span>
            </label>

            {hasReplacement && (
              <div className="timetable-replacement-fields">
                <div className="teacher-homework-form-row">
                  <div className="form-group">
                    <label className="form-label" htmlFor="replacement-date">
                      {t('schedule.replacement.dateLabel')}
                    </label>
                    <input
                      id="replacement-date"
                      className="form-input"
                      type="date"
                      value={replacementDate}
                      min={todayIso}
                      onChange={(event) => setReplacementDate(event.target.value)}
                      required={hasReplacement}
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="replacement-room">
                      {t('schedule.replacement.roomLabel')}
                    </label>
                    <input
                      id="replacement-room"
                      className="form-input"
                      type="text"
                      value={replacementRoom}
                      onChange={(event) => setReplacementRoom(event.target.value)}
                      placeholder={slot.room || t('teacher.examRoomPlaceholder')}
                    />
                  </div>
                </div>

                <div className="teacher-homework-form-row">
                  <div className="form-group">
                    <label className="form-label" htmlFor="replacement-start">
                      {t('schedule.replacement.startLabel')}
                    </label>
                    <input
                      id="replacement-start"
                      className="form-input"
                      type="time"
                      value={replacementStartTime}
                      onChange={(event) => setReplacementStartTime(event.target.value)}
                      required={hasReplacement}
                    />
                  </div>
                  <div className="form-group">
                    <label className="form-label" htmlFor="replacement-end">
                      {t('schedule.replacement.endLabel')}
                    </label>
                    <input
                      id="replacement-end"
                      className="form-input"
                      type="time"
                      value={replacementEndTime}
                      onChange={(event) => setReplacementEndTime(event.target.value)}
                      required={hasReplacement}
                    />
                  </div>
                </div>
              </div>
            )}
          </div>

          {validationError && (
            <div className="login-error" role="alert">
              {validationError}
            </div>
          )}

          <p className="dashboard-section-copy timetable-notify-hint">
            {t('schedule.absence.notifyHint')}
          </p>

          <div className="timetable-modal-actions">
            {existingCancellation && (
              <button
                type="button"
                className="btn btn-secondary"
                disabled={restoreMutation.isPending || saveMutation.isPending}
                onClick={() => restoreMutation.mutate()}
              >
                {restoreMutation.isPending ? (
                  <Loader2 size={16} className="spin-icon" />
                ) : (
                  <RotateCcw size={16} />
                )}
                {t('schedule.absence.restoreButton')}
              </button>
            )}
            <button
              type="submit"
              className="btn btn-primary"
              disabled={saveMutation.isPending || restoreMutation.isPending}
            >
              {saveMutation.isPending ? (
                <Loader2 size={16} className="spin-icon" />
              ) : (
                <CalendarClock size={16} />
              )}
              {existingCancellation
                ? t('schedule.absence.updateButton')
                : hasReplacement
                  ? t('schedule.absence.confirmWithReplacement')
                  : t('schedule.absence.confirmCancelOnly')}
            </button>
          </div>
        </form>
      </div>
    </div>,
    document.body,
  );
}
