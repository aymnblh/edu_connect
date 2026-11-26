import type { ScheduleSlot, WeekPreset } from './types';

export interface SlotColorTheme {
  key: string;
  accent: string;
  bg: string;
  border: string;
  text: string;
  softBadgeBg: string;
}

export const SLOT_COLOR_THEMES: readonly SlotColorTheme[] = [
  {
    key: 'teal',
    accent: '#0D655D',
    bg: '#E6F4F1',
    border: '#99D5C9',
    text: '#09453F',
    softBadgeBg: '#CCEAE4',
  },
  {
    key: 'indigo',
    accent: '#4338CA',
    bg: '#EEF0FF',
    border: '#B8C0F7',
    text: '#2B2487',
    softBadgeBg: '#DDE1FD',
  },
  {
    key: 'amber',
    accent: '#B45309',
    bg: '#FEF5E3',
    border: '#F3CB83',
    text: '#78350F',
    softBadgeBg: '#FDE7BC',
  },
  {
    key: 'rose',
    accent: '#BE123C',
    bg: '#FFF0F3',
    border: '#F5B5C5',
    text: '#881337',
    softBadgeBg: '#FDD9E2',
  },
  {
    key: 'emerald',
    accent: '#047857',
    bg: '#E8F7F0',
    border: '#9EDBBF',
    text: '#064E3B',
    softBadgeBg: '#CEEDDF',
  },
  {
    key: 'sky',
    accent: '#0369A1',
    bg: '#EBF6FE',
    border: '#9FD3F4',
    text: '#0C4A6E',
    softBadgeBg: '#D4ECFB',
  },
  {
    key: 'violet',
    accent: '#6D28D9',
    bg: '#F4EEFF',
    border: '#CBB5F7',
    text: '#4C1D95',
    softBadgeBg: '#E7DBFD',
  },
  {
    key: 'orange',
    accent: '#C2410C',
    bg: '#FFF2EB',
    border: '#F7C2A3',
    text: '#7C2D12',
    softBadgeBg: '#FDE1D0',
  },
  {
    key: 'cyan',
    accent: '#0E7490',
    bg: '#E8F8FB',
    border: '#9CDCE8',
    text: '#164E63',
    softBadgeBg: '#CEEFF6',
  },
  {
    key: 'slate',
    accent: '#334155',
    bg: '#F1F5F9',
    border: '#CBD5E1',
    text: '#1E293B',
    softBadgeBg: '#E2E8F0',
  },
] as const;

const THEME_BY_KEY = new Map<string, SlotColorTheme>(
  SLOT_COLOR_THEMES.map((theme) => [theme.key, theme]),
);

function hashString(value: string): number {
  let hash = 0;
  for (let i = 0; i < value.length; i += 1) {
    hash = (hash * 31 + value.charCodeAt(i)) >>> 0;
  }
  return hash;
}

function hexToRgba(hex: string, alpha: number): string {
  const clean = hex.replace('#', '');
  const r = Number.parseInt(clean.slice(0, 2), 16);
  const g = Number.parseInt(clean.slice(2, 4), 16);
  const b = Number.parseInt(clean.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

export function resolveSlotPalette(courseName: string, explicitColor?: string | null): SlotColorTheme {
  const normalized = explicitColor?.trim().toLowerCase();
  if (normalized) {
    const named = THEME_BY_KEY.get(normalized);
    if (named) return named;
    if (/^#[0-9a-f]{6}$/.test(normalized)) {
      return {
        key: normalized,
        accent: normalized,
        bg: hexToRgba(normalized, 0.11),
        border: hexToRgba(normalized, 0.36),
        text: '#18302E',
        softBadgeBg: hexToRgba(normalized, 0.18),
      };
    }
  }
  const index = hashString(courseName.trim().toLowerCase() || 'course') % SLOT_COLOR_THEMES.length;
  return SLOT_COLOR_THEMES[index];
}

export function timeToMinutes(hhmm: string): number {
  const [hours, minutes] = hhmm.split(':').map(Number);
  if (!Number.isFinite(hours) || !Number.isFinite(minutes)) return 8 * 60;
  return hours * 60 + minutes;
}

export function minutesToHHMM(totalMinutes: number): string {
  const clamped = Math.max(0, Math.min(23 * 60 + 59, totalMinutes));
  const h = Math.floor(clamped / 60);
  const m = clamped % 60;
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`;
}

export function parsePlainDate(isoDate: string): Date {
  const match = isoDate.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  if (match) {
    return new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
  }
  return new Date(isoDate);
}

export function formatPlainDateIso(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, '0');
  const d = String(date.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function addDaysIso(isoDate: string, deltaDays: number): string {
  const dt = parsePlainDate(isoDate);
  dt.setDate(dt.getDate() + deltaDays);
  return formatPlainDateIso(dt);
}

/** Converts JS Date.getDay() (0=Sun..6=Sat) to backend day_of_week (0=Mon..6=Sun). */
export function jsDayToWeekday(jsDay: number): number {
  return (jsDay + 6) % 7;
}

export function weekdayFromIso(isoDate: string): number {
  return jsDayToWeekday(parsePlainDate(isoDate).getDay());
}

const PRESET_DAYS: Record<WeekPreset, number[]> = {
  sun_thu: [6, 0, 1, 2, 3],
  mon_fri: [0, 1, 2, 3, 4],
  mon_sat: [0, 1, 2, 3, 4, 5],
  all: [6, 0, 1, 2, 3, 4, 5],
};

export function inferDefaultWeekPreset(slots: ScheduleSlot[]): WeekPreset {
  const days = new Set(slots.map((slot) => slot.day_of_week));
  if (days.has(6) && !days.has(4)) return 'sun_thu';
  if (days.has(5)) return 'mon_sat';
  if (days.has(6)) return 'all';
  return 'sun_thu';
}

export function getWeekDates(
  anchorIso: string,
  preset: WeekPreset,
  extraDays: number[] = [],
): Array<{ dayOfWeek: number; dateIso: string }> {
  const anchor = parsePlainDate(anchorIso);
  const anchorWeekday = jsDayToWeekday(anchor.getDay());
  const startsOnSunday = preset === 'sun_thu' || preset === 'all';

  // Find week start date (Sunday for sun_thu/all, Monday otherwise)
  const startWeekday = startsOnSunday ? 6 : 0;
  const diffFromStart = (anchorWeekday - startWeekday + 7) % 7;
  const weekStart = new Date(anchor);
  weekStart.setDate(anchor.getDate() - diffFromStart);

  const orderedOrder = startsOnSunday ? [6, 0, 1, 2, 3, 4, 5] : [0, 1, 2, 3, 4, 5, 6];
  const baseSet = new Set(PRESET_DAYS[preset]);
  for (const extra of extraDays) {
    if (extra >= 0 && extra <= 6) baseSet.add(extra);
  }

  return orderedOrder
    .filter((day) => baseSet.has(day))
    .map((day) => {
      const offset = (day - startWeekday + 7) % 7;
      const dt = new Date(weekStart);
      dt.setDate(weekStart.getDate() + offset);
      return {
        dayOfWeek: day,
        dateIso: formatPlainDateIso(dt),
      };
    });
}

export function nextOccurrencesOfWeekday(dayOfWeek: number, fromIso: string, count = 4): string[] {
  const start = parsePlainDate(fromIso);
  const currentWeekday = jsDayToWeekday(start.getDay());
  const delta = (dayOfWeek - currentWeekday + 7) % 7;
  const results: string[] = [];
  for (let i = 0; i < count; i += 1) {
    const dt = new Date(start);
    dt.setDate(start.getDate() + delta + i * 7);
    results.push(formatPlainDateIso(dt));
  }
  return results;
}

export interface OverlapItem<T> {
  item: T;
  colIndex: number;
  colCount: number;
}

export function computeOverlapLayout<T extends { startMin: number; endMin: number }>(
  items: T[],
): OverlapItem<T>[] {
  if (items.length === 0) return [];
  const sorted = [...items].sort((a, b) => a.startMin - b.startMin || a.endMin - b.endMin);

  // Partition into connected overlap clusters
  const clusters: T[][] = [];
  let currentCluster: T[] = [];
  let clusterEnd = -1;

  for (const item of sorted) {
    if (currentCluster.length === 0 || item.startMin < clusterEnd) {
      currentCluster.push(item);
      clusterEnd = Math.max(clusterEnd, item.endMin);
    } else {
      clusters.push(currentCluster);
      currentCluster = [item];
      clusterEnd = item.endMin;
    }
  }
  if (currentCluster.length > 0) {
    clusters.push(currentCluster);
  }

  const laidOut: OverlapItem<T>[] = [];
  for (const cluster of clusters) {
    const colEnds: number[] = [];
    const assigned: Array<{ item: T; colIndex: number }> = [];

    for (const item of cluster) {
      let placedCol = colEnds.findIndex((endMin) => endMin <= item.startMin);
      if (placedCol === -1) {
        placedCol = colEnds.length;
        colEnds.push(item.endMin);
      } else {
        colEnds[placedCol] = item.endMin;
      }
      assigned.push({ item, colIndex: placedCol });
    }

    const colCount = Math.max(1, colEnds.length);
    for (const entry of assigned) {
      laidOut.push({ item: entry.item, colIndex: entry.colIndex, colCount });
    }
  }
  return laidOut;
}
