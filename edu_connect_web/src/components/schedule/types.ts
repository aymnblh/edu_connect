export interface SessionCancellation {
  id: string;
  slot_id: string;
  cancelled_date: string;
  reason?: string | null;
  replacement_date?: string | null;
  replacement_start_time?: string | null;
  replacement_end_time?: string | null;
  replacement_room?: string | null;
  cancelled_by: string;
  created_at: string;
}

export interface ScheduleSlot {
  id: string;
  school_id?: string;
  class_id: string;
  class_name?: string | null;
  course_id?: string | null;
  course_name: string;
  teacher_id: string;
  teacher_name?: string | null;
  semester_id?: string | null;
  semester_name?: string | null;
  day_of_week: number; // 0=Mon .. 6=Sun
  day_name: string;
  start_time: string; // "HH:MM"
  end_time: string;   // "HH:MM"
  room?: string | null;
  color?: string | null;
  cancellations?: SessionCancellation[];
}

export interface SemesterSummary {
  id: string;
  name: string;
  academic_year?: string | null;
  start_date: string;
  end_date: string;
  is_active: boolean;
}

export type WeekPreset = 'sun_thu' | 'mon_fri' | 'mon_sat' | 'all';
