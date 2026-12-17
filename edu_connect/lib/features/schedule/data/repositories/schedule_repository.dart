import '../../../../core/services/api_service.dart';
import '../models/schedule_model.dart';

class ScheduleRepository {
  final ApiService _api = ApiService.instance;

  /// Get all recurring timetable slots assigned to the signed-in teacher.
  Future<List<ScheduleSlotModel>> getMyTeacherSchedule({
    String? semesterId,
  }) async {
    final query = semesterId != null && semesterId.isNotEmpty
        ? '?semester_id=${Uri.encodeQueryComponent(semesterId)}'
        : '';
    final data = await _api.get('/schedule/my$query') as List<dynamic>;
    return data
        .map((e) => ScheduleSlotModel.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  /// Get the full weekly timetable for a class.
  Future<List<ScheduleSlotModel>> getClassSchedule(
    String classId, {
    String? semesterId,
  }) async {
    final query = semesterId != null && semesterId.isNotEmpty
        ? '?semester_id=${Uri.encodeQueryComponent(semesterId)}'
        : '';
    final data =
        await _api.get('/schedule/class/$classId$query') as List<dynamic>;
    return data
        .map((e) => ScheduleSlotModel.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  /// Create a new timetable slot (principal/secretary only).
  Future<ScheduleSlotModel> createSlot({
    required String classId,
    required String courseName,
    required String teacherId,
    required int dayOfWeek,
    required String startTime,
    required String endTime,
    String? room,
    String? color,
    String? semesterId,
  }) async {
    final data = await _api.post('/schedule/', data: {
      'class_id': classId,
      'course_name': courseName,
      'teacher_id': teacherId,
      'day_of_week': dayOfWeek,
      'start_time': startTime,
      'end_time': endTime,
      if (room != null) 'room': room,
      if (color != null) 'color': color,
      if (semesterId != null && semesterId.isNotEmpty)
        'semester_id': semesterId,
    });
    return ScheduleSlotModel.fromJson(data as Map<String, dynamic>);
  }

  /// Update an existing slot (principal/secretary only).
  Future<ScheduleSlotModel> updateSlot(
    String slotId, {
    String? courseName,
    String? teacherId,
    int? dayOfWeek,
    String? startTime,
    String? endTime,
    String? room,
    String? color,
    String? semesterId,
  }) async {
    final body = <String, dynamic>{
      if (courseName != null) 'course_name': courseName,
      if (teacherId != null) 'teacher_id': teacherId,
      if (dayOfWeek != null) 'day_of_week': dayOfWeek,
      if (startTime != null) 'start_time': startTime,
      if (endTime != null) 'end_time': endTime,
      if (room != null) 'room': room,
      if (color != null) 'color': color,
      if (semesterId != null && semesterId.isNotEmpty)
        'semester_id': semesterId,
    };
    final data = await _api.put('/schedule/$slotId', data: body);
    return ScheduleSlotModel.fromJson(data as Map<String, dynamic>);
  }

  /// Delete a slot (principal/secretary only).
  Future<void> deleteSlot(String slotId) async {
    await _api.delete('/schedule/$slotId');
  }

  /// Cancel a specific session date with optional replacement date/time.
  Future<CancellationModel> cancelSession({
    required String slotId,
    required String cancelledDate,
    String? reason,
    String? replacementDate,
    String? replacementStartTime,
    String? replacementEndTime,
    String? replacementRoom,
  }) async {
    final data = await _api.post('/schedule/$slotId/cancel', data: {
      'cancelled_date': cancelledDate,
      if (reason != null && reason.isNotEmpty) 'reason': reason,
      if (replacementDate != null && replacementDate.isNotEmpty) ...{
        'replacement_date': replacementDate,
        if (replacementStartTime != null)
          'replacement_start_time': replacementStartTime,
        if (replacementEndTime != null)
          'replacement_end_time': replacementEndTime,
        if (replacementRoom != null && replacementRoom.isNotEmpty)
          'replacement_room': replacementRoom,
      },
    });
    return CancellationModel.fromJson(data as Map<String, dynamic>);
  }

  /// Update reason or replacement date/time on an existing cancellation.
  Future<CancellationModel> updateCancellation({
    required String slotId,
    required String cancellationId,
    String? reason,
    String? replacementDate,
    String? replacementStartTime,
    String? replacementEndTime,
    String? replacementRoom,
    bool clearReplacement = false,
  }) async {
    final data = await _api.put(
      '/schedule/$slotId/cancellations/$cancellationId',
      data: {
        'reason': reason,
        'clear_replacement': clearReplacement,
        if (!clearReplacement &&
            replacementDate != null &&
            replacementDate.isNotEmpty) ...{
          'replacement_date': replacementDate,
          if (replacementStartTime != null)
            'replacement_start_time': replacementStartTime,
          if (replacementEndTime != null)
            'replacement_end_time': replacementEndTime,
          'replacement_room': replacementRoom,
        },
      },
    );
    return CancellationModel.fromJson(data as Map<String, dynamic>);
  }

  /// Restore a cancelled session.
  Future<void> deleteCancellation({
    required String slotId,
    required String cancellationId,
  }) async {
    await _api.delete('/schedule/$slotId/cancellations/$cancellationId');
  }
}
