import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../auth/presentation/providers/auth_provider.dart';
import '../../data/repositories/notification_repository.dart';
import '../../data/models/notification_model.dart';

final notificationsProvider =
    FutureProvider<List<NotificationModel>>((ref) async {
  final userId =
      ref.watch(authNotifierProvider.select((s) => s.valueOrNull?.id));
  if (userId == null) return const [];
  return ref.watch(notificationRepositoryProvider).getNotifications();
});

class NotificationNotifier
    extends StateNotifier<AsyncValue<List<NotificationModel>>> {
  final NotificationRepository _repo;

  NotificationNotifier(this._repo) : super(const AsyncValue.loading());

  Future<void> load() async {
    state = const AsyncValue.loading();
    final result = await AsyncValue.guard(() => _repo.getNotifications());
    if (mounted) {
      state = result;
    }
  }

  Future<void> markRead(String id) async {
    await _repo.markAsRead(id);
    if (mounted) {
      await load();
    }
  }

  Future<void> markAllRead() async {
    await _repo.markAllAsRead();
    if (mounted) {
      await load();
    }
  }

  void clear() {
    state = const AsyncValue.data([]);
  }
}

final notificationNotifierProvider = StateNotifierProvider<NotificationNotifier,
    AsyncValue<List<NotificationModel>>>((ref) {
  final userId =
      ref.watch(authNotifierProvider.select((s) => s.valueOrNull?.id));
  final repo = ref.watch(notificationRepositoryProvider);
  final notifier = NotificationNotifier(repo);
  if (userId != null) {
    notifier.load();
  } else {
    notifier.clear();
  }
  return notifier;
});

final unreadNotificationsCountProvider = Provider<int>((ref) {
  final notifications =
      ref.watch(notificationNotifierProvider).asData?.value ?? [];
  return notifications.where((n) => !n.isRead).length;
});
