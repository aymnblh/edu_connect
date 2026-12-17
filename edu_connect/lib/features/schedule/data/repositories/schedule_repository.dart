import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../../core/network/dio_client.dart';
import '../models/schedule_slot_model.dart';

class ScheduleRepository {
  final Dio _dio;

  ScheduleRepository(this._dio);

  Future<List<ScheduleSlotModel>> getMyTeacherSchedule() async {
    final res = await _dio.get('/schedule/my');
    final list = res.data as List<dynamic>? ?? [];
    return list
        .map((e) => ScheduleSlotModel.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<List<ScheduleSlotModel>> getClassSchedule(String classId) async {
    final res = await _dio.get('/schedule/class/$classId');
    final list = res.data as List<dynamic>? ?? [];
    return list
        .map((e) => ScheduleSlotModel.fromJson(e as Map<String, dynamic>))
        .toList();
  }
}

final scheduleRepositoryProvider = Provider<ScheduleRepository>((ref) {
  return ScheduleRepository(ref.watch(dioClientProvider));
});
