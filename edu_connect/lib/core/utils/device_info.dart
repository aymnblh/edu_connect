import 'dart:math';

import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:device_info_plus/device_info_plus.dart';

// BUG FIX: Original file had `import 'dart:io' show Platform` at the top level.
// dart:io does not exist on Flutter Web, causing a compile error.
//
// Correct pattern: use Dart's conditional imports to select a platform-specific
// implementation. The web stub returns safe defaults; the native stub uses dart:io.
import '../services/app_secure_storage.dart';
import 'device_info_stub.dart' if (dart.library.io) 'device_info_native.dart';

class DeviceInfoUtil {
  static final DeviceInfoPlugin _deviceInfo = DeviceInfoPlugin();
  static const String _installIdKey = 'device_installation_id';
  static Map<String, String>? _cached;

  static String _generateRandomHexId() {
    final rng = Random.secure();
    final bytes = List<int>.generate(16, (_) => rng.nextInt(256));
    return bytes.map((b) => b.toRadixString(16).padLeft(2, '0')).join();
  }

  static Future<String> _getOrCreateInstallationId() async {
    try {
      final existing = await appSecureStorage.read(key: _installIdKey);
      if (existing != null && existing.trim().isNotEmpty) {
        return existing;
      }
      final fresh = _generateRandomHexId();
      await appSecureStorage.write(key: _installIdKey, value: fresh);
      return fresh;
    } catch (_) {
      return _generateRandomHexId();
    }
  }

  static Future<Map<String, String>> getDeviceAuditInfo() async {
    if (_cached != null) {
      return Map<String, String>.from(_cached!);
    }
    String deviceId = 'unknown';
    String platform = 'web';

    try {
      if (kIsWeb) {
        final webBrowserInfo = await _deviceInfo.webBrowserInfo;
        deviceId = webBrowserInfo.userAgent ?? 'web-unknown';
        platform = 'web';
      } else {
        final result = await getNativeDeviceInfo(_deviceInfo);
        platform = result['platform'] ?? 'unknown';
        if (platform == 'android' ||
            result['id'] == null ||
            result['id']!.isEmpty ||
            result['id'] == 'unknown') {
          deviceId = await _getOrCreateInstallationId();
        } else {
          deviceId = result['id']!;
        }
      }
    } catch (_) {
      // Fallback to defaults
    }

    _cached = {'id': deviceId, 'platform': platform};
    return Map<String, String>.from(_cached!);
  }
}
