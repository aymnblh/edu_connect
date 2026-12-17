class CancellationModel {
  final String id;
  final String slotId;
  final String cancelledDate;
  final String? reason;
  final String? replacementDate;
  final String? replacementStartTime;
  final String? replacementEndTime;
  final String? replacementRoom;
  final String cancelledBy;
  final DateTime createdAt;

  const CancellationModel({
    required this.id,
    required this.slotId,
    required this.cancelledDate,
    this.reason,
    this.replacementDate,
    this.replacementStartTime,
    this.replacementEndTime,
    this.replacementRoom,
    required this.cancelledBy,
    required this.createdAt,
  });

  bool get hasReplacement =>
      replacementDate != null && replacementDate!.isNotEmpty;

  factory CancellationModel.fromJson(Map<String, dynamic> json) {
    return CancellationModel(
      id: json['id'] as String? ?? '',
      slotId: json['slot_id'] as String? ?? '',
      cancelledDate: json['cancelled_date'] as String? ?? '',
      reason: json['reason'] as String?,
      replacementDate: json['replacement_date'] as String?,
      replacementStartTime: json['replacement_start_time'] as String?,
      replacementEndTime: json['replacement_end_time'] as String?,
      replacementRoom: json['replacement_room'] as String?,
      cancelledBy: json['cancelled_by'] as String? ?? '',
      createdAt: DateTime.tryParse(json['created_at'] as String? ?? '') ??
          DateTime.now(),
    );
  }

  /// True if this cancellation applies to [date] (format "YYYY-MM-DD")
  bool isForDate(String date) => cancelledDate == date;
}

class ScheduleSlotModel {
  final String id;
  final String schoolId;
  final String classId;
  final String? className;
  final String? courseId;
  final String courseName;
  final String teacherId;
  final String? teacherName;
  final String? semesterId;
  final String? semesterName;
  final int dayOfWeek; // 0=Mon … 6=Sun
  final String dayName; // "Lundi" … "Dimanche"
  final String startTime; // "HH:MM"
  final String endTime; // "HH:MM"
  final String? room;
  final String? color;
  final String createdBy;
  final DateTime createdAt;
  final DateTime updatedAt;
  final List<CancellationModel> cancellations;

  const ScheduleSlotModel({
    required this.id,
    required this.schoolId,
    required this.classId,
    this.className,
    this.courseId,
    required this.courseName,
    required this.teacherId,
    this.teacherName,
    this.semesterId,
    this.semesterName,
    required this.dayOfWeek,
    required this.dayName,
    required this.startTime,
    required this.endTime,
    this.room,
    this.color,
    required this.createdBy,
    required this.createdAt,
    required this.updatedAt,
    this.cancellations = const [],
  });

  /// Returns the cancellation record for [date] ("YYYY-MM-DD"), if any.
  CancellationModel? cancellationOn(String date) {
    for (final c in cancellations) {
      if (c.cancelledDate == date) return c;
    }
    return null;
  }

  /// Returns true if the slot is cancelled on [date] (format "YYYY-MM-DD").
  bool isCancelledOn(String date) =>
      cancellations.any((c) => c.cancelledDate == date);

  factory ScheduleSlotModel.fromJson(Map<String, dynamic> json) {
    return ScheduleSlotModel(
      id: json['id'] as String? ?? '',
      schoolId: json['school_id'] as String? ?? '',
      classId: json['class_id'] as String? ?? '',
      className: json['class_name'] as String?,
      courseId: json['course_id'] as String?,
      courseName: json['course_name'] as String? ?? '',
      teacherId: json['teacher_id'] as String? ?? '',
      teacherName: json['teacher_name'] as String?,
      semesterId: json['semester_id'] as String?,
      semesterName: json['semester_name'] as String?,
      dayOfWeek: (json['day_of_week'] as num?)?.toInt() ?? 0,
      dayName: json['day_name'] as String? ?? '',
      startTime: json['start_time'] as String? ?? '',
      endTime: json['end_time'] as String? ?? '',
      room: json['room'] as String?,
      color: json['color'] as String?,
      createdBy: json['created_by'] as String? ?? '',
      createdAt: DateTime.tryParse(json['created_at'] as String? ?? '') ??
          DateTime.now(),
      updatedAt: DateTime.tryParse(json['updated_at'] as String? ?? '') ??
          DateTime.now(),
      cancellations: (json['cancellations'] as List<dynamic>? ?? [])
          .map((c) => CancellationModel.fromJson(c as Map<String, dynamic>))
          .toList(),
    );
  }
}
