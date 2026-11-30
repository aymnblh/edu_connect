import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// A provider that manages the user's selected locale and persists it.
final localeProvider = StateNotifierProvider<LocaleNotifier, Locale?>((ref) {
  return LocaleNotifier();
});

class LocaleNotifier extends StateNotifier<Locale?> {
  LocaleNotifier() : super(null) {
    _loadLocale();
  }

  static const _key = 'selected_language_code';

  /// Loads the persisted locale from SharedPreferences.
  Future<void> _loadLocale() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final code = prefs.getString(_key);
      if (code != null && mounted) {
        state = Locale(code);
      }
    } catch (_) {
      // Ignore storage failures so startup continues cleanly.
    }
  }

  /// Updates and persists the user's selected locale.
  Future<void> setLocale(Locale? locale) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      if (locale == null) {
        await prefs.remove(_key);
      } else {
        await prefs.setString(_key, locale.languageCode);
      }
    } catch (_) {
      // Ignore persistence errors and still update active UI locale.
    }
    if (mounted) {
      state = locale;
    }
  }
}
