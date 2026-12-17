class ScheduleSlotModel {
  final String id;
  final String classId;
  final String? className;
  final String courseName;
  final String? teacherName;
  final int dayOfWeek;
  final String dayName;
  final String startTime;
  final String endTime;
  final String? room;
  final String? color;

  const ScheduleSlotModel({
    required this.id,
    required this.classId,
    this.className,
    required this.courseName,
    this.teacherName,
    required this.dayOfWeek,
    required this.dayName,
    required this.startTime,
    required this.endTime,
    this.room,
    this.color,
  });

  factory ScheduleSlotModel.fromJson(Map<String, dynamic> json) {
    return ScheduleSlotModel(
      id: json['id'] as String? ?? '',
      classId: json['class_id'] as String? ?? '',
      className: json['class_name'] as String?,
      courseName: json['course_name'] as String? ?? '',
      teacherName: json['teacher_name'] as String?,
      dayOfWeek: (json['day_of_week'] as num?)?.toInt() ?? 0,
      dayName: json['day_name'] as String? ?? '',
      startTime: json['start_time'] as String? ?? '',
      endTime: json['end_time'] as String? ?? '',
      room: json['room'] as String?,
      color: json['color'] as String?,
    );
  }
}
