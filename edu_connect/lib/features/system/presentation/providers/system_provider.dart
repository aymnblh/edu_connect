import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../auth/presentation/providers/auth_provider.dart';
import '../../data/repositories/system_repository.dart';

final systemRepositoryProvider = Provider<SystemRepository>((ref) {
  return SystemRepository();
});

final systemSchoolsProvider =
    FutureProvider<List<Map<String, dynamic>>>((ref) async {
  final userId =
      ref.watch(authNotifierProvider.select((s) => s.valueOrNull?.id));
  if (userId == null) return const [];
  final repo = ref.watch(systemRepositoryProvider);
  return repo.getSchools();
});
