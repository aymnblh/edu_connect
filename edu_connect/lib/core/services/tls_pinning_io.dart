import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:dio/dio.dart';
import 'package:dio/io.dart';

import '../constants/app_constants.dart';

final RegExp _hexSha256Re = RegExp(r'^[0-9a-f]{64}$');
final RegExp _base64Sha256Re = RegExp(r'^[A-Za-z0-9+/]{43}=$');

bool isValidSha256Pin(String normalizedPin) {
  return _hexSha256Re.hasMatch(normalizedPin) ||
      _base64Sha256Re.hasMatch(normalizedPin);
}

Set<String> parseCertificatePins(String rawPins) {
  return rawPins
      .split(',')
      .map((entry) {
        final cleaned = entry.trim().replaceAll(':', '');
        if (cleaned.length == 64 && RegExp(r'^[0-9a-fA-F]{64}$').hasMatch(cleaned)) {
          return cleaned.toLowerCase();
        }
        return cleaned;
      })
      .where((entry) => entry.isNotEmpty)
      .toSet();
}

bool certificateMatchesPins(List<int> derBytes, Set<String> normalizedPins) {
  if (normalizedPins.isEmpty) {
    return true;
  }
  final digest = sha256.convert(derBytes);
  final hexPin = digest.toString().toLowerCase();
  final base64Pin = base64Encode(digest.bytes);
  return normalizedPins.contains(hexPin) || normalizedPins.contains(base64Pin);
}

/// Enforces SHA-256 certificate pinning on native HTTP connections when
/// `API_CERT_SHA256_PINS` is provided via `--dart-define`.
void configureTlsPinning(Dio dio) {
  final pins = parseCertificatePins(AppConstants.apiCertSha256Pins);
  if (pins.isEmpty) {
    return;
  }
  for (final pin in pins) {
    if (!isValidSha256Pin(pin)) {
      throw StateError('Invalid API_CERT_SHA256_PINS entry: must be SHA-256 hex or base64.');
    }
  }

  final apiHost = Uri.tryParse(AppConstants.apiBaseUrl)?.host.toLowerCase();
  dio.httpClientAdapter = IOHttpClientAdapter(
    createHttpClient: () {
      final client = HttpClient(context: SecurityContext(withTrustedRoots: true));
      // Never bypass system CA trust; validateCertificate adds pinning on top.
      client.badCertificateCallback = (X509Certificate cert, String host, int port) => false;
      return client;
    },
    validateCertificate: (X509Certificate? cert, String host, int port) {
      if (cert == null) {
        return false;
      }
      if (apiHost != null && apiHost.isNotEmpty && host.toLowerCase() != apiHost) {
        return true;
      }
      return certificateMatchesPins(cert.der, pins);
    },
  );
}
