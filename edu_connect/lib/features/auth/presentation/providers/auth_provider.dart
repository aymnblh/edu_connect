import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../../core/services/api_service.dart';
import '../../data/models/user_model.dart';
import '../../data/repositories/auth_repository.dart';

// ── Repository provider ────────────────────────────────────────────────────
final authRepositoryProvider = Provider<AuthRepository>((ref) {
  return AuthRepository();
});

/// Roles offered by the public demo school. Propagates network errors so the
/// login screen can show a loading/retry state during server cold starts.
final publicDemoRolesProvider =
    FutureProvider.autoDispose<List<String>>((ref) async {
  return ref.watch(authRepositoryProvider).demoRoles();
});

/// False when the demo is closed or the server cannot be reached.
final publicDemoAvailableProvider =
    FutureProvider.autoDispose<bool>((ref) async {
  try {
    final roles = await ref.watch(publicDemoRolesProvider.future);
    return roles.isNotEmpty;
  } catch (_) {
    return false;
  }
});

/// True only when the current session was restored from persisted storage on app startup.
final sessionRestoredFromCacheProvider = StateProvider<bool>((ref) => false);

// ── Auth notifier ──────────────────────────────────────────────────────────
class AuthNotifier extends StateNotifier<AsyncValue<UserModel?>> {
  final AuthRepository _repo;
  final Ref _ref;
  bool _handlingUnauthorized = false;

  AuthNotifier(this._repo, this._ref) : super(const AsyncValue.loading()) {
    ApiService.unauthorizedEvents.addListener(_handleUnauthorized);
    _ref.onDispose(() {
      ApiService.unauthorizedEvents.removeListener(_handleUnauthorized);
    });
    _init();
  }

  void _handleUnauthorized() {
    if (_handlingUnauthorized || state.valueOrNull == null) return;
    _handlingUnauthorized = true;
    ApiService.sessionExpiredNotice.value = true;
    _ref.read(sessionRestoredFromCacheProvider.notifier).state = false;
    state = const AsyncValue.data(null);
    unawaited(_repo.signOut().whenComplete(() {
      _handlingUnauthorized = false;
    }));
  }

  Future<void> _init() async {
    try {
      final user = await _repo.getCachedUser();
      if (user != null) {
        _ref.read(sessionRestoredFromCacheProvider.notifier).state = true;
        // ✅ Show cached data IMMEDIATELY — router unblocks, splash disappears
        state = AsyncValue.data(user);
        // Background refresh: don't await, never block the UI
        _repo.refreshToken().then((success) {
          if (!success && !_repo.lastFailWasNetwork) {
            // Server explicitly rejected the token (e.g. 401) — log out
            if (mounted) {
              ApiService.sessionExpiredNotice.value = true;
              _ref.read(sessionRestoredFromCacheProvider.notifier).state = false;
              state = const AsyncValue.data(null);
            }
          }
        });
      } else {
        _ref.read(sessionRestoredFromCacheProvider.notifier).state = false;
        state = const AsyncValue.data(null);
      }
    } catch (e, st) {
      state = AsyncValue.error(e, st);
    }
  }

  Future<bool> registerSchool({
    required String schoolName,
    required String adminName,
    required String adminEmail,
    required String adminPassword,
    required bool termsAccepted,
    String? referralCode,
  }) async {
    // No state change yet, as we stay on the success screen or login.
    return _repo.registerSchool(
      schoolName: schoolName,
      adminName: adminName,
      adminEmail: adminEmail,
      adminPassword: adminPassword,
      termsAccepted: termsAccepted,
      referralCode: referralCode,
    );
  }

  Future<void> login({required String email, required String password}) async {
    state = const AsyncValue.loading();
    try {
      final user = await _repo.login(email: email, password: password);
      _ref.read(sessionRestoredFromCacheProvider.notifier).state = false;
      state = AsyncValue.data(user);
    } catch (e, st) {
      state = AsyncValue.error(e, st);
      rethrow;
    }
  }

  Future<void> demoLogin(String role) async {
    state = const AsyncValue.loading();
    try {
      final user = await _repo.demoLogin(role);
      _ref.read(sessionRestoredFromCacheProvider.notifier).state = false;
      state = AsyncValue.data(user);
    } catch (e, st) {
      state = AsyncValue.error(e, st);
      rethrow;
    }
  }

  Future<void> register({
    required String email,
    required String password,
    required String name,
    required UserRole role,
  }) async {
    state = const AsyncValue.loading();
    try {
      final user = await _repo.register(
        email: email,
        password: password,
        name: name,
        role: role.name,
      );
      _ref.read(sessionRestoredFromCacheProvider.notifier).state = false;
      state = AsyncValue.data(user);
    } catch (e, st) {
      state = AsyncValue.error(e, st);
      rethrow;
    }
  }

  Future<void> signOut() async {
    // BUG FIX: await the server revocation BEFORE clearing local state.
    // The previous unawaited() meant the refresh token could remain valid
    // on the server if the request was still in-flight when the app closed.
    _ref.read(sessionRestoredFromCacheProvider.notifier).state = false;
    try {
      await _repo.signOut();
    } catch (_) {
      // Network failure during logout is acceptable — clear locally anyway.
    } finally {
      state = const AsyncValue.data(null);
    }
  }

  /// Deletes the account on the server first; the local session is only
  /// cleared once the server confirmed, so a failure is never hidden.
  Future<void> deleteAccount() async {
    await _repo.deleteAccount();
    _ref.read(sessionRestoredFromCacheProvider.notifier).state = false;
    try {
      await _repo.signOut();
    } catch (_) {
      // Sessions were already revoked server-side; clear locally anyway.
    } finally {
      state = const AsyncValue.data(null);
    }
  }

  /// Reloads the cached user from storage and updates the auth state.
  /// Called after code-based registration to update the router.
  Future<void> checkAuth() async {
    try {
      final user = await _repo.getCachedUser();
      if (mounted) {
        _ref.read(sessionRestoredFromCacheProvider.notifier).state = false;
        state = AsyncValue.data(user);
      }
    } catch (e, st) {
      if (mounted) state = AsyncValue.error(e, st);
    }
  }

  /// Directly sets a logged-in user (e.g., after invite-based registration).
  void setUser(UserModel user) {
    _ref.read(sessionRestoredFromCacheProvider.notifier).state = false;
    state = AsyncValue.data(user);
  }
}

final authNotifierProvider =
    StateNotifierProvider<AuthNotifier, AsyncValue<UserModel?>>((ref) {
  return AuthNotifier(ref.watch(authRepositoryProvider), ref);
});

// Deprecated providers cleaned up
final currentUserProvider = Provider<UserModel?>((ref) {
  return ref.watch(authNotifierProvider).valueOrNull;
});
