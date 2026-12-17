import 'dart:async';
import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../config/runtime_config_validator.dart';
import '../constants/app_constants.dart';
import '../utils/device_info.dart';
import 'app_secure_storage.dart';
import 'tls_pinning.dart';

/// Singleton Dio client that injects Bearer token and Device Audit headers.
class ApiService {
  ApiService._();
  static final ApiService instance = ApiService._();
  static final ValueNotifier<int> unauthorizedEvents = ValueNotifier<int>(0);
  static final ValueNotifier<bool> isOffline = ValueNotifier<bool>(false);
  static final ValueNotifier<bool> isSlowNetwork = ValueNotifier<bool>(false);
  static final ValueNotifier<bool> sessionExpiredNotice =
      ValueNotifier<bool>(false);
  static final ValueNotifier<String?> permissionDeniedNotice =
      ValueNotifier<String?>(null);

  late final Dio _dio;
  final _storage = appSecureStorage;
  static const Duration _preRequestTimeout = Duration(seconds: 2);
  static const Duration _slowRequestThreshold = Duration(seconds: 4);
  final Set<RequestOptions> _activeSlowRequests = <RequestOptions>{};
  Timer? _slowNoticeDecayTimer;
  Future<String?>? _refreshFuture;
  bool lastRefreshFailedByNetwork = false;
  bool _sessionSignedOut = false;

  void _startSlowTimer(RequestOptions options) {
    _clearSlowTimer(options);
    options.extra['_slowTimer'] = Timer(_slowRequestThreshold, () {
      _activeSlowRequests.add(options);
      _slowNoticeDecayTimer?.cancel();
      isSlowNetwork.value = true;
    });
  }

  void _clearSlowTimer(RequestOptions options) {
    final timer = options.extra.remove('_slowTimer');
    if (timer is Timer) {
      timer.cancel();
    }
    if (_activeSlowRequests.remove(options) && _activeSlowRequests.isEmpty) {
      isSlowNetwork.value = false;
    }
  }

  void _flagTimeoutAsSlowNetwork() {
    isSlowNetwork.value = true;
    _slowNoticeDecayTimer?.cancel();
    _slowNoticeDecayTimer = Timer(const Duration(seconds: 6), () {
      if (_activeSlowRequests.isEmpty) {
        isSlowNetwork.value = false;
      }
    });
  }

  void markSignedIn() {
    _sessionSignedOut = false;
    sessionExpiredNotice.value = false;
    permissionDeniedNotice.value = null;
  }

  void markSignedOut() {
    _sessionSignedOut = true;
  }

  /// Single-flight refresh token rotation shared by startup and 401 retry.
  Future<String?> refreshAccessToken() {
    if (_refreshFuture != null) {
      return _refreshFuture!;
    }
    final future = _performRefresh().whenComplete(() {
      _refreshFuture = null;
    });
    _refreshFuture = future;
    return future;
  }

  Future<String?> _performRefresh() async {
    lastRefreshFailedByNetwork = false;
    String? refresh;
    try {
      refresh = await _storage
          .read(key: 'refresh_token')
          .timeout(_preRequestTimeout);
    } catch (_) {
      lastRefreshFailedByNetwork = true;
      return null;
    }
    if (refresh == null || refresh.isEmpty) {
      return null;
    }

    try {
      final res = await _dio.post(
        '/auth/refresh',
        data: {'refresh_token': refresh},
        options: Options(extra: {'_skipAuthRefresh': true}),
      );
      if (_sessionSignedOut) {
        return null;
      }
      final data = res.data;
      if (data is Map &&
          data['access_token'] is String &&
          data['refresh_token'] is String) {
        final accessToken = data['access_token'] as String;
        final refreshToken = data['refresh_token'] as String;
        await _storage.write(key: 'access_token', value: accessToken);
        await _storage.write(key: 'refresh_token', value: refreshToken);
        return accessToken;
      }
      return null;
    } on DioException catch (e) {
      if (e.type == DioExceptionType.connectionTimeout ||
          e.type == DioExceptionType.receiveTimeout ||
          e.type == DioExceptionType.sendTimeout ||
          e.type == DioExceptionType.connectionError ||
          e.response == null) {
        lastRefreshFailedByNetwork = true;
        return null;
      }
      // Server explicitly rejected the refresh token (401/403) — clear local session.
      await _clearSessionStorage();
      return null;
    } catch (_) {
      lastRefreshFailedByNetwork = true;
      return null;
    }
  }

  Future<void> _clearSessionStorage() async {
    try {
      await _storage.delete(key: 'access_token').timeout(_preRequestTimeout);
      await _storage.delete(key: 'refresh_token').timeout(_preRequestTimeout);
      await _storage.delete(key: 'user_profile').timeout(_preRequestTimeout);
    } catch (_) {
      // Best effort cleanup.
    }
  }

  void initialize() {
    _validateRuntimeConfig();

    _dio = Dio(BaseOptions(
      baseUrl: AppConstants.apiBaseUrl,
      connectTimeout: const Duration(seconds: 15),
      receiveTimeout: const Duration(seconds: 20),
      sendTimeout: const Duration(seconds: 15),
      headers: {'Content-Type': 'application/json'},
    ));
    configureTlsPinning(_dio);

    // Inject Headers before every request
    _dio.interceptors.add(InterceptorsWrapper(
      onRequest: (options, handler) async {
        _startSlowTimer(options);
        // 1. Audit Headers
        final device = await _getDeviceAuditInfo();
        options.headers['X-Device-Id'] = device['id'];
        options.headers['X-Device-Platform'] = device['platform'];

        // 2. Auth Header — skip on public auth/demo endpoints so stale tokens
        // never interfere, and validate token before attaching.
        if (!_isPublicAuthEndpoint(options.path)) {
          final token = await _readAccessToken();
          if (token != null && _isValidJwt(token)) {
            options.headers['Authorization'] = 'Bearer $token';
          } else if (token != null && !_isValidJwt(token)) {
            // Corrupted token — clear it so the user can log in fresh
            await _deleteAccessToken();
          }
        }

        handler.next(options);
      },
      onResponse: (response, handler) {
        _clearSlowTimer(response.requestOptions);
        if (isOffline.value) {
          isOffline.value = false;
        }
        handler.next(response);
      },
      onError: (err, handler) async {
        _clearSlowTimer(err.requestOptions);

        if (err.type == DioExceptionType.connectionTimeout ||
            err.type == DioExceptionType.receiveTimeout ||
            err.type == DioExceptionType.sendTimeout) {
          _flagTimeoutAsSlowNetwork();
        } else if (err.type == DioExceptionType.connectionError ||
            (err.response == null && err.type != DioExceptionType.cancel)) {
          isOffline.value = true;
        } else if (err.response != null && isOffline.value) {
          isOffline.value = false;
        }

        if (err.response?.statusCode == 403 &&
            !_isAuthEndpoint(err.requestOptions.path)) {
          final data = err.response?.data;
          final detail = data is Map ? data['detail'] : null;
          final msg = detail is String
              ? detail
              : (detail is Map && detail['message'] is String
                  ? detail['message'] as String
                  : '');
          permissionDeniedNotice.value = msg;
        }

        if (err.response?.statusCode == 401 &&
            !_isAuthEndpoint(err.requestOptions.path) &&
            err.requestOptions.data is! FormData &&
            err.requestOptions.extra['_skipAuthRefresh'] != true &&
            err.requestOptions.extra['_retried'] != true) {
          final newToken = await refreshAccessToken();
          if (newToken != null) {
            err.requestOptions.headers['Authorization'] = 'Bearer $newToken';
            err.requestOptions.extra['_retried'] = true;
            try {
              final retryResponse = await _dio.fetch(err.requestOptions);
              handler.resolve(retryResponse);
              return;
            } on DioException catch (retryErr) {
              handler.next(retryErr);
              return;
            }
          } else if (!lastRefreshFailedByNetwork && !_sessionSignedOut) {
            sessionExpiredNotice.value = true;
            unauthorizedEvents.value++;
          }
        }

        handler.next(err);
      },
    ));
  }

  static void _validateRuntimeConfig() {
    if (!kReleaseMode && AppConstants.appEnv != 'production') return;

    RuntimeConfigValidator.validateProduction(
      appEnv: AppConstants.appEnv,
      apiBaseUrl: AppConstants.apiBaseUrl,
      wsBaseUrl: AppConstants.wsBaseUrl,
      ntfyBaseUrl: AppConstants.ntfyBaseUrl,
      ntfyWsBaseUrl: AppConstants.ntfyWsBaseUrl,
    );
  }

  /// Returns true if [token] looks like a valid JWT:
  /// - starts with "ey" (base64-encoded JSON header)
  /// - contains only safe ASCII printable characters (no control chars)
  static bool _isValidJwt(String token) {
    if (!token.startsWith('ey')) return false;
    // HTTP header field values must contain only printable US-ASCII chars (0x21-0x7E + spaces)
    return token.codeUnits.every((c) => c >= 0x20 && c <= 0x7E);
  }

  Dio get dio => _dio;

  Future<Map<String, String>> _getDeviceAuditInfo() async {
    try {
      return await DeviceInfoUtil.getDeviceAuditInfo()
          .timeout(_preRequestTimeout);
    } catch (_) {
      return {'id': 'unknown', 'platform': 'unknown'};
    }
  }

  Future<String?> _readAccessToken() async {
    try {
      return await _storage
          .read(key: 'access_token')
          .timeout(_preRequestTimeout);
    } catch (_) {
      return null;
    }
  }

  Future<void> _deleteAccessToken() async {
    try {
      await _storage.delete(key: 'access_token').timeout(_preRequestTimeout);
    } catch (_) {
      // Best effort cleanup. The request should not be blocked by storage.
    }
  }

  static bool _isPublicAuthEndpoint(String path) {
    return path.startsWith('/auth/login') ||
        path.startsWith('/auth/demo') ||
        path.startsWith('/auth/register') ||
        path.startsWith('/auth/verify-code') ||
        path.startsWith('/auth/complete-teacher-code');
  }

  static bool _isAuthEndpoint(String path) {
    return _isPublicAuthEndpoint(path) ||
        path.startsWith('/auth/refresh') ||
        path.startsWith('/auth/logout') ||
        path.startsWith('/auth/set-password');
  }

  // ── Convenience wrappers ──────────────────────────────────────────────────

  Future<dynamic> get(String path, {Map<String, dynamic>? query}) async {
    final res = await _dio.get(path, queryParameters: query);
    return res.data;
  }

  Future<dynamic> post(String path, {dynamic data}) async {
    final res = await _dio.post(path, data: data);
    return res.data;
  }

  Future<dynamic> put(String path, {dynamic data}) async {
    final res = await _dio.put(path, data: data);
    return res.data;
  }

  Future<dynamic> patch(String path, {dynamic data}) async {
    final res = await _dio.patch(path, data: data);
    return res.data;
  }

  Future<dynamic> delete(String path, {dynamic data}) async {
    final res = await _dio.delete(path, data: data);
    return res.data;
  }
}

final apiServiceProvider = Provider<ApiService>((ref) => ApiService.instance);
