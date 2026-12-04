import { useMemo, useState, type ReactNode } from 'react';
import {
  ArrowRight,
  Calendar,
  CalendarCheck,
  ChevronLeft,
  ChevronRight,
  Clock,
  Edit3,
  MapPin,
  Printer,
  RotateCcw,
  User,
} from 'lucide-react';
import { formatClock, formatShortDate, todayInAlgiers } from '../../lib/formatters';
import { useLocale } from '../../lib/i18n';
import {
  addDaysIso,
  computeOverlapLayout,
  getWeekDates,
  inferDefaultWeekPreset,
  minutesToHHMM,
  resolveSlotPalette,
  timeToMinutes,
  weekdayFromIso,
} from './schedulePalette';
import type { ScheduleSlot, SemesterSummary, SessionCancellation, WeekPreset } from './types';

interface WeeklyTimetableGridProps {
  slots: ScheduleSlot[];
  mode: 'director' | 'teacher' | 'parent';
  activeSemester?: SemesterSummary | null;
  recurrenceScope?: 'year' | 'trimester';
  currentUserId?: string;
  showClassName?: boolean;
  showTeacherName?: boolean;
  classNamesById?: Record<string, string>;
  onSlotClick?: (slot: ScheduleSlot, contextDateIso?: string) => void;
  onReplacementClick?: (slot: ScheduleSlot, cancellation: SessionCancellation) => void;
  onEmptyCellClick?: (dayOfWeek: number, startTime: string, endTime: string) => void;
  onRestoreCancellation?: (slot: ScheduleSlot, cancellation: SessionCancellation) => void;
  headerExtra?: ReactNode;
}

type GridEntry =
  | {
      kind: 'slot';
      key: string;
      slot: ScheduleSlot;
      cancellation?: SessionCancellation;
      startMin: number;
      endMin: number;
    }
  | {
      kind: 'replacement';
      key: string;
      slot: ScheduleSlot;
      cancellation: SessionCancellation;
      startMin: number;
      endMin: number;
    };

const HOUR_HEIGHT = 68;

export default function WeeklyTimetableGrid({
  slots,
  mode,
  activeSemester,
  recurrenceScope,
  currentUserId,
  showClassName = false,
  showTeacherName = true,
  classNamesById,
  onSlotClick,
  onReplacementClick,
  onEmptyCellClick,
  onRestoreCancellation,
  headerExtra,
}: WeeklyTimetableGridProps) {
  const { t, locale, dir } = useLocale();
  const todayIso = todayInAlgiers();
  const [viewMode, setViewMode] = useState<'week' | 'template'>('week');
  const [anchorDateIso, setAnchorDateIso] = useState(todayIso);
  const [weekPresetOverride, setWeekPresetOverride] = useState<WeekPreset | null>(null);

  const inferredPreset = useMemo(() => inferDefaultWeekPreset(slots), [slots]);
  const weekPreset = weekPresetOverride ?? inferredPreset;

  const extraDays = useMemo(() => {
    const days = slots.map((s) => s.day_of_week);
    if (viewMode === 'week') {
      for (const s of slots) {
        for (const c of s.cancellations ?? []) {
          if (c.replacement_date) {
            days.push(weekdayFromIso(c.replacement_date));
          }
        }
      }
    }
    return days;
  }, [slots, viewMode]);

  const columns = useMemo(
    () => getWeekDates(anchorDateIso, weekPreset, extraDays),
    [anchorDateIso, weekPreset, extraDays],
  );

  const { minHour, maxHour } = useMemo(() => {
    let minH = 8;
    let maxH = 16;
    const considerRange = (startStr: string, endStr: string) => {
      const sMin = timeToMinutes(startStr);
      const eMin = timeToMinutes(endStr);
      minH = Math.min(minH, Math.floor(sMin / 60));
      maxH = Math.max(maxH, Math.ceil(eMin / 60));
    };
    for (const slot of slots) {
      considerRange(slot.start_time, slot.end_time);
      for (const c of slot.cancellations ?? []) {
        if (c.replacement_start_time && c.replacement_end_time) {
          considerRange(c.replacement_start_time, c.replacement_end_time);
        }
      }
    }
    return { minHour: Math.max(6, minH), maxHour: Math.min(22, Math.max(minH + 4, maxH)) };
  }, [slots]);

  const hours = useMemo(
    () => Array.from({ length: maxHour - minHour }, (_, idx) => minHour + idx),
    [minHour, maxHour],
  );

  const legendItems = useMemo(() => {
    const map = new Map<string, ReturnType<typeof resolveSlotPalette>>();
    for (const slot of slots) {
      if (!map.has(slot.course_name)) {
        map.set(slot.course_name, resolveSlotPalette(slot.course_name, slot.color));
      }
    }
    return Array.from(map.entries());
  }, [slots]);

  const upcomingChanges = useMemo(() => {
    const list: Array<{ slot: ScheduleSlot; cancellation: SessionCancellation }> = [];
    for (const slot of slots) {
      for (const c of slot.cancellations ?? []) {
        if (c.cancelled_date >= todayIso || (c.replacement_date && c.replacement_date >= todayIso)) {
          list.push({ slot, cancellation: c });
        }
      }
    }
    return list.sort((a, b) => a.cancellation.cancelled_date.localeCompare(b.cancellation.cancelled_date));
  }, [slots, todayIso]);

  const columnEntries = useMemo(() => {
    const byCol = new Map<number, ReturnType<typeof computeOverlapLayout<GridEntry>>>();
    for (const col of columns) {
      const raw: GridEntry[] = [];
      for (const slot of slots) {
        if (slot.day_of_week === col.dayOfWeek) {
          const cancellation =
            viewMode === 'week'
              ? slot.cancellations?.find((c) => c.cancelled_date === col.dateIso)
              : undefined;
          raw.push({
            kind: 'slot',
            key: `slot-${slot.id}-${col.dateIso}`,
            slot,
            cancellation,
            startMin: timeToMinutes(slot.start_time),
            endMin: timeToMinutes(slot.end_time),
          });
        }
        if (viewMode === 'week') {
          for (const c of slot.cancellations ?? []) {
            if (c.replacement_date === col.dateIso) {
              const repStart = c.replacement_start_time || slot.start_time;
              const repEnd = c.replacement_end_time || slot.end_time;
              raw.push({
                kind: 'replacement',
                key: `rep-${c.id}`,
                slot,
                cancellation: c,
                startMin: timeToMinutes(repStart),
                endMin: timeToMinutes(repEnd),
              });
            }
          }
        }
      }
      byCol.set(col.dayOfWeek, computeOverlapLayout(raw));
    }
    return byCol;
  }, [columns, slots, viewMode]);

  const weekRangeLabel =
    columns.length > 0
      ? `${formatShortDate(columns[0].dateIso, locale)} – ${formatShortDate(columns[columns.length - 1].dateIso, locale)}`
      : '';

  const semesterLabel = activeSemester?.name || slots.find((s) => s.semester_name)?.semester_name || null;
  const isYearWide =
    recurrenceScope === 'year' ||
    (recurrenceScope !== 'trimester' && slots.length > 0 && slots.every((s) => !s.semester_id));

  const canManageEntry = (slot: ScheduleSlot) =>
    mode === 'director' || (mode === 'teacher' && Boolean(currentUserId) && slot.teacher_id === currentUserId);

  const PrevIcon = dir === 'rtl' ? ChevronRight : ChevronLeft;
  const NextIcon = dir === 'rtl' ? ChevronLeft : ChevronRight;

  return (
    <div className="timetable-shell">
      <div className="timetable-trimester-banner">
        <div className="timetable-trimester-pill">
          <CalendarCheck size={16} />
          <span>
            {isYearWide
              ? t('schedule.yearFixed')
              : semesterLabel
                ? t('schedule.trimesterFixedNamed', { name: semesterLabel })
                : t('schedule.trimesterFixedDefault')}
          </span>
          {!isYearWide && activeSemester && (
            <span className="timetable-trimester-dates">
              ({formatShortDate(activeSemester.start_date, locale)} – {formatShortDate(activeSemester.end_date, locale)})
            </span>
          )}
        </div>
        <span className="timetable-trimester-note">
          {isYearWide ? t('schedule.yearFixedHint') : t('schedule.trimesterFixedHint')}
        </span>
      </div>

      <div className="timetable-toolbar">
        <div className="timetable-toolbar-group">
          <div className="timetable-segmented" role="group" aria-label={t('schedule.viewModeLabel')}>
            <button
              type="button"
              className={`timetable-segmented-btn ${viewMode === 'week' ? 'timetable-segmented-btn--active' : ''}`}
              onClick={() => setViewMode('week')}
            >
              {t('schedule.viewWeek')}
            </button>
            <button
              type="button"
              className={`timetable-segmented-btn ${viewMode === 'template' ? 'timetable-segmented-btn--active' : ''}`}
              onClick={() => setViewMode('template')}
            >
              {t('schedule.viewTemplate')}
            </button>
          </div>

          {viewMode === 'week' && (
            <div className="timetable-week-nav">
              <button
                type="button"
                className="btn btn-secondary btn-compact"
                onClick={() => setAnchorDateIso((d) => addDaysIso(d, -7))}
                aria-label={t('schedule.prevWeek')}
              >
                <PrevIcon size={15} />
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-compact"
                onClick={() => setAnchorDateIso(todayIso)}
              >
                {t('schedule.today')}
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-compact"
                onClick={() => setAnchorDateIso((d) => addDaysIso(d, 7))}
                aria-label={t('schedule.nextWeek')}
              >
                <NextIcon size={15} />
              </button>
              <span className="timetable-week-range">{weekRangeLabel}</span>
            </div>
          )}
        </div>

        <div className="timetable-toolbar-group timetable-no-print">
          {headerExtra}
          <select
            className="form-input timetable-preset-select"
            aria-label={t('schedule.weekFormatLabel')}
            value={weekPreset}
            onChange={(event) => setWeekPresetOverride(event.target.value as WeekPreset)}
          >
            <option value="sun_thu">{t('schedule.preset.sunThu')}</option>
            <option value="mon_fri">{t('schedule.preset.monFri')}</option>
            <option value="mon_sat">{t('schedule.preset.monSat')}</option>
          </select>
          <button
            type="button"
            className="btn btn-secondary btn-compact"
            onClick={() => window.print()}
          >
            <Printer size={15} /> {t('schedule.print')}
          </button>
        </div>
      </div>

      {legendItems.length > 0 && (
        <div className="timetable-legend" aria-label={t('schedule.legendLabel')}>
          {legendItems.map(([courseName, palette]) => (
            <span
              key={courseName}
              className="timetable-legend-pill"
              style={{
                backgroundColor: palette.bg,
                borderColor: palette.border,
                color: palette.text,
              }}
            >
              <span className="timetable-color-dot" style={{ backgroundColor: palette.accent }} />
              {courseName}
            </span>
          ))}
        </div>
      )}

      {upcomingChanges.length > 0 && (
        <section className="timetable-changes-strip" aria-label={t('schedule.changesTitle')}>
          <div className="timetable-changes-heading">
            <Calendar size={16} />
            <strong>{t('schedule.changesTitle')}</strong>
            <span className="badge badge-compact">{upcomingChanges.length}</span>
          </div>
          <div className="timetable-changes-list">
            {upcomingChanges.map(({ slot, cancellation }) => {
              const palette = resolveSlotPalette(slot.course_name, slot.color);
              const classNameLabel = slot.class_name || classNamesById?.[slot.class_id];
              const editable = canManageEntry(slot);
              return (
                <div key={cancellation.id} className="timetable-change-item">
                  <div className="timetable-change-main">
                    <span className="timetable-color-dot" style={{ backgroundColor: palette.accent }} />
                    <div>
                      <div className="timetable-change-title">
                        <strong>{slot.course_name}</strong>
                        {showClassName && classNameLabel ? ` (${classNameLabel})` : ''}
                        <span className="timetable-change-absent-tag">
                          {t('schedule.absentOn', {
                            date: formatShortDate(cancellation.cancelled_date, locale),
                            time: `${formatClock(slot.start_time, locale)}–${formatClock(slot.end_time, locale)}`,
                          })}
                        </span>
                      </div>
                      <div className="timetable-change-meta">
                        {cancellation.replacement_date ? (
                          <span className="timetable-change-replacement-pill">
                            <ArrowRight size={13} />
                            {t('schedule.replacedOn', {
                              date: formatShortDate(cancellation.replacement_date, locale),
                              time: `${formatClock(cancellation.replacement_start_time || slot.start_time, locale)}–${formatClock(cancellation.replacement_end_time || slot.end_time, locale)}`,
                            })}
                            {cancellation.replacement_room ? ` · ${cancellation.replacement_room}` : ''}
                          </span>
                        ) : (
                          <span className="timetable-change-noreplace">{t('schedule.notReplacedYet')}</span>
                        )}
                        {cancellation.reason && (
                          <span className="timetable-change-reason">· {cancellation.reason}</span>
                        )}
                      </div>
                    </div>
                  </div>
                  {editable && (
                    <div className="timetable-change-actions timetable-no-print">
                      {onReplacementClick && (
                        <button
                          type="button"
                          className="btn btn-secondary btn-compact"
                          onClick={() => onReplacementClick(slot, cancellation)}
                        >
                          <Edit3 size={13} /> {t('common.edit')}
                        </button>
                      )}
                      {onRestoreCancellation && (
                        <button
                          type="button"
                          className="btn btn-secondary btn-compact"
                          onClick={() => onRestoreCancellation(slot, cancellation)}
                        >
                          <RotateCcw size={13} /> {t('schedule.restoreShort')}
                        </button>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      )}

      {slots.length === 0 ? (
        <div className="timetable-empty-state">
          <Calendar size={28} />
          <p>{t('schedule.emptyGrid')}</p>
          {mode === 'director' && onEmptyCellClick && (
            <button
              type="button"
              className="btn btn-primary btn-compact"
              onClick={() => onEmptyCellClick(columns[0]?.dayOfWeek ?? 6, '08:00', '09:00')}
            >
              {t('schedule.director.addSlot')}
            </button>
          )}
        </div>
      ) : (
        <div className="timetable-scroll">
          <div
            className="timetable-grid"
            style={{
              gridTemplateColumns: `72px repeat(${columns.length}, minmax(150px, 1fr))`,
            }}
          >
            {/* Header Row */}
            <div className="timetable-corner-cell">
              <Clock size={14} />
              <span>{t('schedule.hourHeader')}</span>
            </div>
            {columns.map((col) => {
              const isToday = viewMode === 'week' && col.dateIso === todayIso;
              return (
                <div
                  key={col.dayOfWeek}
                  className={`timetable-day-header ${isToday ? 'timetable-day-header--today' : ''}`}
                >
                  <span className="timetable-day-name">{t(`calendar.weekday.${col.dayOfWeek}`)}</span>
                  {viewMode === 'week' && (
                    <span className="timetable-day-date">{formatShortDate(col.dateIso, locale)}</span>
                  )}
                </div>
              );
            })}

            {/* Time Axis */}
            <div
              className="timetable-time-col"
              style={{ height: hours.length * HOUR_HEIGHT }}
            >
              {hours.map((hour) => (
                <div
                  key={hour}
                  className="timetable-time-tick"
                  style={{ height: HOUR_HEIGHT }}
                >
                  <span>{formatClock(`${String(hour).padStart(2, '0')}:00`, locale)}</span>
                </div>
              ))}
            </div>

            {/* Day Columns */}
            {columns.map((col) => {
              const isToday = viewMode === 'week' && col.dateIso === todayIso;
              const laidOut = columnEntries.get(col.dayOfWeek) ?? [];

              return (
                <div
                  key={col.dayOfWeek}
                  className={`timetable-day-col ${isToday ? 'timetable-day-col--today' : ''}`}
                  style={{ height: hours.length * HOUR_HEIGHT }}
                >
                  {/* Hour background cells */}
                  {hours.map((hour) => {
                    const startStr = minutesToHHMM(hour * 60);
                    const endStr = minutesToHHMM((hour + 1) * 60);
                    return (
                      <div
                        key={hour}
                        className={`timetable-hour-cell ${mode === 'director' && onEmptyCellClick ? 'timetable-hour-cell--clickable' : ''}`}
                        style={{ height: HOUR_HEIGHT }}
                        onClick={
                          mode === 'director' && onEmptyCellClick
                            ? () => onEmptyCellClick(col.dayOfWeek, startStr, endStr)
                            : undefined
                        }
                        title={
                          mode === 'director' && onEmptyCellClick
                            ? t('schedule.director.clickToAdd', {
                                day: t(`calendar.weekday.${col.dayOfWeek}`),
                                time: startStr,
                              })
                            : undefined
                        }
                      >
                        <div className="timetable-half-hour-line" />
                      </div>
                    );
                  })}

                  {/* Positioned Slot & Replacement Cards */}
                  {laidOut.map(({ item, colIndex, colCount }) => {
                    const topPx = ((item.startMin - minHour * 60) / 60) * HOUR_HEIGHT + 2;
                    const heightPx = Math.max(46, ((item.endMin - item.startMin) / 60) * HOUR_HEIGHT - 4);
                    const widthPct = 100 / colCount;
                    const leftPct = colIndex * widthPct;

                    const palette = resolveSlotPalette(item.slot.course_name, item.slot.color);
                    const classNameLabel = item.slot.class_name || classNamesById?.[item.slot.class_id];

                    if (item.kind === 'replacement') {
                      const repStart = item.cancellation.replacement_start_time || item.slot.start_time;
                      const repEnd = item.cancellation.replacement_end_time || item.slot.end_time;
                      const repRoom = item.cancellation.replacement_room || item.slot.room;
                      const editable = canManageEntry(item.slot);
                      const interactive = Boolean(editable && onReplacementClick);
                      return (
                        <button
                          key={item.key}
                          type="button"
                          disabled={!interactive}
                          onClick={(event) => {
                            event.stopPropagation();
                            if (interactive && onReplacementClick) {
                              onReplacementClick(item.slot, item.cancellation);
                            }
                          }}
                          className={`timetable-slot-card timetable-slot-card--replacement ${interactive ? 'timetable-slot-card--interactive' : ''}`}
                          style={{
                            top: topPx,
                            height: heightPx,
                            insetInlineStart: `calc(${leftPct}% + 3px)`,
                            width: `calc(${widthPct}% - 6px)`,
                            backgroundColor: palette.bg,
                            borderColor: palette.accent,
                            borderInlineStartColor: palette.accent,
                            color: palette.text,
                          }}
                        >
                          <div className="timetable-slot-top">
                            <span
                              className="timetable-slot-badge timetable-slot-badge--replacement"
                              style={{ backgroundColor: palette.accent, color: '#ffffff' }}
                            >
                              {t('schedule.replacementBadge')}
                            </span>
                            <span className="timetable-slot-time">
                              {formatClock(repStart, locale)}–{formatClock(repEnd, locale)}
                            </span>
                          </div>
                          <div className="timetable-slot-course">{item.slot.course_name}</div>
                          <div className="timetable-slot-meta">
                            <span>
                              {t('schedule.replacesDate', {
                                date: formatShortDate(item.cancellation.cancelled_date, locale),
                              })}
                            </span>
                            {showClassName && classNameLabel && <span>{classNameLabel}</span>}
                            {showTeacherName && item.slot.teacher_name && (
                              <span className="timetable-slot-detail">
                                <User size={11} /> {item.slot.teacher_name}
                              </span>
                            )}
                            {repRoom && (
                              <span className="timetable-slot-detail">
                                <MapPin size={11} /> {repRoom}
                              </span>
                            )}
                          </div>
                        </button>
                      );
                    }

                    const isCancelled = Boolean(item.cancellation);
                    const editable = canManageEntry(item.slot);
                    const interactive = Boolean(
                      onSlotClick && (mode === 'director' || mode === 'parent' || editable),
                    );

                    return (
                      <button
                        key={item.key}
                        type="button"
                        disabled={!interactive}
                        onClick={(event) => {
                          event.stopPropagation();
                          if (!interactive || !onSlotClick) return;
                          if (isCancelled && item.cancellation && editable && onReplacementClick) {
                            onReplacementClick(item.slot, item.cancellation);
                            return;
                          }
                          onSlotClick(item.slot, viewMode === 'week' ? col.dateIso : undefined);
                        }}
                        title={
                          editable && mode === 'teacher'
                            ? t('schedule.teacherClickHint')
                            : undefined
                        }
                        className={`timetable-slot-card ${isCancelled ? 'timetable-slot-card--cancelled' : ''} ${interactive ? 'timetable-slot-card--interactive' : ''}`}
                        style={{
                          top: topPx,
                          height: heightPx,
                          insetInlineStart: `calc(${leftPct}% + 3px)`,
                          width: `calc(${widthPct}% - 6px)`,
                          ...(isCancelled
                            ? {}
                            : {
                                backgroundColor: palette.bg,
                                borderColor: palette.border,
                                borderInlineStartColor: palette.accent,
                                color: palette.text,
                              }),
                        }}
                      >
                        <div className="timetable-slot-top">
                          <span className="timetable-slot-time">
                            {formatClock(item.slot.start_time, locale)}–{formatClock(item.slot.end_time, locale)}
                          </span>
                          {isCancelled && (
                            <span className="timetable-slot-badge timetable-slot-badge--cancelled">
                              {t('schedule.cancelledBadge')}
                            </span>
                          )}
                        </div>
                        <div className={`timetable-slot-course ${isCancelled ? 'timetable-slot-course--cancelled' : ''}`}>
                          {item.slot.course_name}
                        </div>
                        <div className="timetable-slot-meta">
                          {showClassName && classNameLabel && (
                            <span
                              className="timetable-slot-class-chip"
                              style={
                                isCancelled
                                  ? undefined
                                  : { backgroundColor: palette.softBadgeBg, color: palette.text }
                              }
                            >
                              {classNameLabel}
                            </span>
                          )}
                          {showTeacherName && item.slot.teacher_name && (
                            <span className="timetable-slot-detail">
                              <User size={11} /> {item.slot.teacher_name}
                            </span>
                          )}
                          {item.slot.room && (
                            <span className="timetable-slot-detail">
                              <MapPin size={11} /> {item.slot.room}
                            </span>
                          )}
                          {isCancelled && item.cancellation?.replacement_date && (
                            <span className="timetable-slot-moved-chip">
                              <ArrowRight size={11} />
                              {formatShortDate(item.cancellation.replacement_date, locale)}{' '}
                              {formatClock(
                                item.cancellation.replacement_start_time || item.slot.start_time,
                                locale,
                              )}
                            </span>
                          )}
                        </div>
                      </button>
                    );
                  })}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
