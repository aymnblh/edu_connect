import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../../core/services/api_service.dart';
import '../models/schedule_slot_model.dart';

class ScheduleRepository {
  final ApiService _api = ApiService.instance;

  Future<List<ScheduleSlotModel>> getMyTeacherSchedule() async {
    final data = await _api.get('/schedule/my');
    final list = data as List<dynamic>? ?? [];
    return list
        .map((e) => ScheduleSlotModel.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<List<ScheduleSlotModel>> getClassSchedule(String classId) async {
    final data = await _api.get('/schedule/class/$classId');
    final list = data as List<dynamic>? ?? [];
    return list
        .map((e) => ScheduleSlotModel.fromJson(e as Map<String, dynamic>))
        .toList();
  }
}

final scheduleRepositoryProvider = Provider<ScheduleRepository>((ref) {
  return ScheduleRepository();
});
