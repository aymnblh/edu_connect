import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

// ── ThemeExtension<AppColors> ──────────────────────────────────────────────
class AppColors extends ThemeExtension<AppColors> {
  final Color cardBg;
  final Color cardBorder;
  final Color subtitleText;
  final Color glassSurface;
  final Color tealAccent;
  final Color tealLight;
  final Color tealDark;
  final Color successGreen;
  final Color dangerRed;
  final Color warningAmber;
  final Color mutedText;
  final Color inputBg;
  final Color inputBorder;
  final Color dividerColor;
  final Color shimmerBase;
  final Color shimmerHighlight;

  const AppColors({
    required this.cardBg,
    required this.cardBorder,
    required this.subtitleText,
    required this.glassSurface,
    required this.tealAccent,
    required this.tealLight,
    required this.tealDark,
    required this.successGreen,
    required this.dangerRed,
    required this.warningAmber,
    required this.mutedText,
    required this.inputBg,
    required this.inputBorder,
    required this.dividerColor,
    required this.shimmerBase,
    required this.shimmerHighlight,
  });

  static const light = AppColors(
    cardBg: Color(0xFFFFFFFF),
    cardBorder: Color(0xFFE2E8EE),
    subtitleText: Color(0xFF5A6D82),
    glassSurface: Color(0xFFF8FAF9),
    tealAccent: Color(0xFF0E8A9E),
    tealLight: Color(0xFFE8F6F8),
    tealDark: Color(0xFF0A6C7D),
    successGreen: Color(0xFF74B83F),
    dangerRed: Color(0xFFD94848),
    warningAmber: Color(0xFFF2B830),
    mutedText: Color(0xFF5A6D82),
    inputBg: Color(0xFFFFFFFF),
    inputBorder: Color(0xFFE2E8EE),
    dividerColor: Color(0xFFE2E8EE),
    shimmerBase: Color(0xFFE2E8EE),
    shimmerHighlight: Color(0xFFF8FAF9),
  );

  static const dark = AppColors(
    cardBg: Color(0xFF1E293B),
    cardBorder: Color(0xFF334155),
    subtitleText: Color(0xFF94A3B8),
    glassSurface: Color(0xFF172033),
    tealAccent: Color(0xFF2DD4BF),
    tealLight: Color(0xFF134E4A),
    tealDark: Color(0xFF5EEAD4),
    successGreen: Color(0xFF34D399),
    dangerRed: Color(0xFFFB7185),
    warningAmber: Color(0xFFFBBF24),
    mutedText: Color(0xFF94A3B8),
    inputBg: Color(0xFF172033),
    inputBorder: Color(0xFF334155),
    dividerColor: Color(0xFF334155),
    shimmerBase: Color(0xFF273449),
    shimmerHighlight: Color(0xFF334155),
  );

  @override
  AppColors copyWith({
    Color? cardBg,
    Color? cardBorder,
    Color? subtitleText,
    Color? glassSurface,
    Color? tealAccent,
    Color? tealLight,
    Color? tealDark,
    Color? successGreen,
    Color? dangerRed,
    Color? warningAmber,
    Color? mutedText,
    Color? inputBg,
    Color? inputBorder,
    Color? dividerColor,
    Color? shimmerBase,
    Color? shimmerHighlight,
  }) {
    return AppColors(
      cardBg: cardBg ?? this.cardBg,
      cardBorder: cardBorder ?? this.cardBorder,
      subtitleText: subtitleText ?? this.subtitleText,
      glassSurface: glassSurface ?? this.glassSurface,
      tealAccent: tealAccent ?? this.tealAccent,
      tealLight: tealLight ?? this.tealLight,
      tealDark: tealDark ?? this.tealDark,
      successGreen: successGreen ?? this.successGreen,
      dangerRed: dangerRed ?? this.dangerRed,
      warningAmber: warningAmber ?? this.warningAmber,
      mutedText: mutedText ?? this.mutedText,
      inputBg: inputBg ?? this.inputBg,
      inputBorder: inputBorder ?? this.inputBorder,
      dividerColor: dividerColor ?? this.dividerColor,
      shimmerBase: shimmerBase ?? this.shimmerBase,
      shimmerHighlight: shimmerHighlight ?? this.shimmerHighlight,
    );
  }

  @override
  AppColors lerp(covariant AppColors? other, double t) {
    if (other is! AppColors) return this;
    return AppColors(
      cardBg: Color.lerp(cardBg, other.cardBg, t)!,
      cardBorder: Color.lerp(cardBorder, other.cardBorder, t)!,
      subtitleText: Color.lerp(subtitleText, other.subtitleText, t)!,
      glassSurface: Color.lerp(glassSurface, other.glassSurface, t)!,
      tealAccent: Color.lerp(tealAccent, other.tealAccent, t)!,
      tealLight: Color.lerp(tealLight, other.tealLight, t)!,
      tealDark: Color.lerp(tealDark, other.tealDark, t)!,
      successGreen: Color.lerp(successGreen, other.successGreen, t)!,
      dangerRed: Color.lerp(dangerRed, other.dangerRed, t)!,
      warningAmber: Color.lerp(warningAmber, other.warningAmber, t)!,
      mutedText: Color.lerp(mutedText, other.mutedText, t)!,
      inputBg: Color.lerp(inputBg, other.inputBg, t)!,
      inputBorder: Color.lerp(inputBorder, other.inputBorder, t)!,
      dividerColor: Color.lerp(dividerColor, other.dividerColor, t)!,
      shimmerBase: Color.lerp(shimmerBase, other.shimmerBase, t)!,
      shimmerHighlight:
          Color.lerp(shimmerHighlight, other.shimmerHighlight, t)!,
    );
  }
}

extension AppThemeContext on BuildContext {
  AppColors get appColors => Theme.of(this).extension<AppColors>()!;
}

class AppTheme {
  // ── Light Design Tokens (Synced with edu_connect_web/src/styles/tokens.css) ──
  static const _primary = Color(0xFF0E8A9E);
  static const _primaryDark = Color(0xFF0A6C7D);
  static const _primaryLight = Color(0xFFE8F6F8);
  static const _onPrimary = Colors.white;
  static const _accent = Color(0xFFF08344);
  static const _success = Color(0xFF74B83F);
  static const _warning = Color(0xFFF2B830);
  static const _error = Color(0xFFD94848);
  static const _surface = Color(0xFFFFFFFF);
  static const _scaffoldBg = Color(0xFFF8FAF9);
  static const _surfaceSoft = Color(0xFFF1F5F6);
  static const _textPrimary = Color(0xFF1D354D);
  static const _textSecondary = Color(0xFF5A6D82);
  static const _border = Color(0xFFE2E8EE);
  static const _inputFill = Color(0xFFFFFFFF);
  static const _shadow = Color(0x121D354D);

  // ── Dark Design Tokens ──────────────────────────────────────────────────
  static const _primaryDarkTheme = Color(0xFF2DD4BF);
  static const _onPrimaryDark = Color(0xFF0F172A);
  static const _surfaceDark = Color(0xFF1E293B);
  static const _scaffoldBgDark = Color(0xFF0F172A);
  static const _textPrimaryDark = Color(0xFFF8FAFC);
  static const _textSecondaryDark = Color(0xFF94A3B8);
  static const _borderDark = Color(0xFF334155);
  static const _inputFillDark = Color(0xFF172033);
  static const _errorDark = Color(0xFFFB7185);
  static const _shadowDark = Color(0x33000000);

  static TextTheme _getArabicBalancedTextTheme(
      TextTheme base, String fontFamily) {
    // Custom height offsets to prevent clipping of Arabic accents/harakat
    return base.copyWith(
      displayLarge:
          base.displayLarge?.copyWith(height: 1.45, fontFamily: fontFamily),
      displayMedium:
          base.displayMedium?.copyWith(height: 1.45, fontFamily: fontFamily),
      displaySmall:
          base.displaySmall?.copyWith(height: 1.45, fontFamily: fontFamily),
      headlineLarge:
          base.headlineLarge?.copyWith(height: 1.4, fontFamily: fontFamily),
      headlineMedium:
          base.headlineMedium?.copyWith(height: 1.4, fontFamily: fontFamily),
      headlineSmall:
          base.headlineSmall?.copyWith(height: 1.4, fontFamily: fontFamily),
      titleLarge:
          base.titleLarge?.copyWith(height: 1.4, fontFamily: fontFamily),
      titleMedium:
          base.titleMedium?.copyWith(height: 1.4, fontFamily: fontFamily),
      titleSmall:
          base.titleSmall?.copyWith(height: 1.4, fontFamily: fontFamily),
      bodyLarge: base.bodyLarge?.copyWith(height: 1.5, fontFamily: fontFamily),
      bodyMedium:
          base.bodyMedium?.copyWith(height: 1.5, fontFamily: fontFamily),
      bodySmall: base.bodySmall?.copyWith(height: 1.5, fontFamily: fontFamily),
      labelLarge:
          base.labelLarge?.copyWith(height: 1.4, fontFamily: fontFamily),
      labelMedium:
          base.labelMedium?.copyWith(height: 1.4, fontFamily: fontFamily),
      labelSmall:
          base.labelSmall?.copyWith(height: 1.4, fontFamily: fontFamily),
    );
  }

  static ThemeData getTheme(Locale? locale) {
    final isArabic = locale?.languageCode == 'ar';
    final fontFamily = isArabic ? 'Cairo' : 'Inter';
    final isApplePlatform = defaultTargetPlatform == TargetPlatform.iOS ||
        defaultTargetPlatform == TargetPlatform.macOS;

    final colorScheme = ColorScheme.fromSeed(
      seedColor: _primary,
      brightness: Brightness.light,
      primary: _primary,
      error: _error,
      surface: _surface,
      surfaceContainerHighest: _scaffoldBg,
    );

    final baseTheme = ThemeData(
      useMaterial3: true,
      colorScheme: colorScheme,
      fontFamily: fontFamily,
      scaffoldBackgroundColor: _scaffoldBg,
      splashFactory: isApplePlatform ? NoSplash.splashFactory : null,
      highlightColor: isApplePlatform ? Colors.transparent : null,
      pageTransitionsTheme: const PageTransitionsTheme(
        builders: {
          TargetPlatform.android: ZoomPageTransitionsBuilder(),
          TargetPlatform.iOS: CupertinoPageTransitionsBuilder(),
          TargetPlatform.macOS: CupertinoPageTransitionsBuilder(),
        },
      ),

      // ── App Bar ──────────────────────────────────────────────────────
      appBarTheme: AppBarTheme(
        backgroundColor: _surface,
        foregroundColor: _textPrimary,
        elevation: 0,
        scrolledUnderElevation: 0.5,
        centerTitle: isApplePlatform,
        systemOverlayStyle: const SystemUiOverlayStyle(
          statusBarColor: Colors.transparent,
          statusBarIconBrightness: Brightness.dark,
          statusBarBrightness: Brightness.light,
        ),
        titleTextStyle: TextStyle(
          fontFamily: fontFamily,
          fontSize: 18,
          fontWeight: FontWeight.w600,
          color: _textPrimary,
        ),
      ),

      // ── Cards ────────────────────────────────────────────────────────
      cardTheme: CardThemeData(
        color: _surface,
        elevation: 1,
        shadowColor: _shadow,
        surfaceTintColor: Colors.transparent,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: const BorderSide(color: _border, width: 1),
        ),
      ),

      // ── Buttons ──────────────────────────────────────────────────────
      elevatedButtonTheme: ElevatedButtonThemeData(
        style: ElevatedButton.styleFrom(
          backgroundColor: _primary,
          foregroundColor: _onPrimary,
          elevation: 0,
          shadowColor: _shadow,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(12),
          ),
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 14),
          textStyle: TextStyle(
            fontFamily: fontFamily,
            fontSize: 15,
            fontWeight: FontWeight.w600,
          ),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: _primary,
          side: const BorderSide(color: _border, width: 1.5),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(8),
          ),
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 14),
          textStyle: TextStyle(
            fontFamily: fontFamily,
            fontSize: 15,
            fontWeight: FontWeight.w600,
          ),
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(
          foregroundColor: _primary,
          textStyle: TextStyle(
            fontFamily: fontFamily,
            fontSize: 14,
            fontWeight: FontWeight.w600,
          ),
        ),
      ),

      // ── Inputs ───────────────────────────────────────────────────────
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: _inputFill,
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(8),
          borderSide: BorderSide.none,
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(8),
          borderSide: BorderSide.none,
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(8),
          borderSide: const BorderSide(color: _primary, width: 1.5),
        ),
        errorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(8),
          borderSide: const BorderSide(color: _error, width: 1),
        ),
        focusedErrorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(8),
          borderSide: const BorderSide(color: _error, width: 1.5),
        ),
        contentPadding:
            const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
        hintStyle: const TextStyle(color: _textSecondary, fontSize: 14),
        labelStyle: const TextStyle(color: _textSecondary, fontSize: 14),
        prefixIconColor: _textSecondary,
      ),
      switchTheme: SwitchThemeData(
        thumbColor: WidgetStateProperty.resolveWith((states) {
          if (states.contains(WidgetState.selected)) return _surface;
          return null;
        }),
        trackColor: WidgetStateProperty.resolveWith((states) {
          if (states.contains(WidgetState.selected)) return _primary;
          return null;
        }),
      ),

      // ── Floating Action Button ───────────────────────────────────────
      floatingActionButtonTheme: const FloatingActionButtonThemeData(
        backgroundColor: _primary,
        foregroundColor: _onPrimary,
        elevation: 3,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.all(Radius.circular(12)),
        ),
      ),

      // ── Snack Bars ───────────────────────────────────────────────────
      snackBarTheme: SnackBarThemeData(
        behavior: SnackBarBehavior.floating,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
        elevation: 4,
        insetPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
      ),

      // ── Bottom Nav ───────────────────────────────────────────────────
      bottomNavigationBarTheme: const BottomNavigationBarThemeData(
        backgroundColor: _surface,
        selectedItemColor: _primary,
        unselectedItemColor: _textSecondary,
        type: BottomNavigationBarType.fixed,
        elevation: 0,
      ),

      // ── Misc ─────────────────────────────────────────────────────────
      chipTheme: ChipThemeData(
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(6),
        ),
      ),
      dividerTheme: const DividerThemeData(
        color: _border,
        thickness: 1,
        space: 0,
      ),
      dialogTheme: DialogThemeData(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
        titleTextStyle: TextStyle(
          fontFamily: fontFamily,
          fontSize: 18,
          fontWeight: FontWeight.w700,
          color: _textPrimary,
        ),
      ),
      bottomSheetTheme: const BottomSheetThemeData(
        backgroundColor: _surface,
        modalBackgroundColor: _surface,
        showDragHandle: true,
        dragHandleColor: _border,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
        ),
      ),
    );

    final themed = baseTheme.copyWith(
      extensions: [AppColors.light],
    );

    return isArabic
        ? themed.copyWith(
            textTheme:
                _getArabicBalancedTextTheme(themed.textTheme, fontFamily),
          )
        : themed;
  }

  static ThemeData getDarkTheme(Locale? locale) {
    final isArabic = locale?.languageCode == 'ar';
    final fontFamily = isArabic ? 'Cairo' : 'Inter';
    final isApplePlatform = defaultTargetPlatform == TargetPlatform.iOS ||
        defaultTargetPlatform == TargetPlatform.macOS;

    final colorScheme = ColorScheme.fromSeed(
      seedColor: _primaryDarkTheme,
      brightness: Brightness.dark,
      primary: _primaryDarkTheme,
      error: _errorDark,
      surface: _surfaceDark,
      surfaceContainerHighest: _scaffoldBgDark,
    );

    final baseTheme = ThemeData(
      useMaterial3: true,
      colorScheme: colorScheme,
      fontFamily: fontFamily,
      scaffoldBackgroundColor: _scaffoldBgDark,
      splashFactory: isApplePlatform ? NoSplash.splashFactory : null,
      highlightColor: isApplePlatform ? Colors.transparent : null,
      pageTransitionsTheme: const PageTransitionsTheme(
        builders: {
          TargetPlatform.android: ZoomPageTransitionsBuilder(),
          TargetPlatform.iOS: CupertinoPageTransitionsBuilder(),
          TargetPlatform.macOS: CupertinoPageTransitionsBuilder(),
        },
      ),

      // ── App Bar ──────────────────────────────────────────────────────
      appBarTheme: AppBarTheme(
        backgroundColor: _surfaceDark,
        foregroundColor: _textPrimaryDark,
        elevation: 0,
        scrolledUnderElevation: 0.5,
        centerTitle: isApplePlatform,
        systemOverlayStyle: const SystemUiOverlayStyle(
          statusBarColor: Colors.transparent,
          statusBarIconBrightness: Brightness.light,
          statusBarBrightness: Brightness.dark,
        ),
        titleTextStyle: TextStyle(
          fontFamily: fontFamily,
          fontSize: 18,
          fontWeight: FontWeight.w600,
          color: _textPrimaryDark,
        ),
      ),

      // ── Cards ────────────────────────────────────────────────────────
      cardTheme: CardThemeData(
        color: _surfaceDark,
        elevation: 1,
        shadowColor: _shadowDark,
        surfaceTintColor: Colors.transparent,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: const BorderSide(color: _borderDark, width: 1),
        ),
      ),

      // ── Buttons ──────────────────────────────────────────────────────
      elevatedButtonTheme: ElevatedButtonThemeData(
        style: ElevatedButton.styleFrom(
          backgroundColor: _primaryDarkTheme,
          foregroundColor: _onPrimaryDark,
          elevation: 0,
          shadowColor: _shadowDark,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(12),
          ),
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 14),
          textStyle: TextStyle(
            fontFamily: fontFamily,
            fontSize: 15,
            fontWeight: FontWeight.w600,
          ),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: _primaryDarkTheme,
          side: const BorderSide(color: _borderDark, width: 1.5),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(8),
          ),
          padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 14),
          textStyle: TextStyle(
            fontFamily: fontFamily,
            fontSize: 15,
            fontWeight: FontWeight.w600,
          ),
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: TextButton.styleFrom(
          foregroundColor: _primaryDarkTheme,
          textStyle: TextStyle(
            fontFamily: fontFamily,
            fontSize: 14,
            fontWeight: FontWeight.w600,
          ),
        ),
      ),

      // ── Inputs ───────────────────────────────────────────────────────
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: _inputFillDark,
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(8),
          borderSide: BorderSide.none,
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(8),
          borderSide: BorderSide.none,
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(8),
          borderSide: const BorderSide(color: _primaryDarkTheme, width: 1.5),
        ),
        errorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(8),
          borderSide: const BorderSide(color: _errorDark, width: 1),
        ),
        focusedErrorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(8),
          borderSide: const BorderSide(color: _errorDark, width: 1.5),
        ),
        contentPadding:
            const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
        hintStyle: const TextStyle(color: _textSecondaryDark, fontSize: 14),
        labelStyle: const TextStyle(color: _textSecondaryDark, fontSize: 14),
        prefixIconColor: _textSecondaryDark,
      ),
      switchTheme: SwitchThemeData(
        thumbColor: WidgetStateProperty.resolveWith((states) {
          if (states.contains(WidgetState.selected)) return _onPrimaryDark;
          return null;
        }),
        trackColor: WidgetStateProperty.resolveWith((states) {
          if (states.contains(WidgetState.selected)) return _primaryDarkTheme;
          return null;
        }),
      ),

      // ── Floating Action Button ───────────────────────────────────────
      floatingActionButtonTheme: const FloatingActionButtonThemeData(
        backgroundColor: _primaryDarkTheme,
        foregroundColor: _onPrimaryDark,
        elevation: 3,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.all(Radius.circular(12)),
        ),
      ),

      // ── Snack Bars ───────────────────────────────────────────────────
      snackBarTheme: SnackBarThemeData(
        behavior: SnackBarBehavior.floating,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
        elevation: 4,
        insetPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
      ),

      // ── Bottom Nav ───────────────────────────────────────────────────
      bottomNavigationBarTheme: const BottomNavigationBarThemeData(
        backgroundColor: _surfaceDark,
        selectedItemColor: _primaryDarkTheme,
        unselectedItemColor: _textSecondaryDark,
        type: BottomNavigationBarType.fixed,
        elevation: 0,
      ),

      // ── Misc ─────────────────────────────────────────────────────────
      chipTheme: ChipThemeData(
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(6),
        ),
      ),
      dividerTheme: const DividerThemeData(
        color: _borderDark,
        thickness: 1,
        space: 0,
      ),
      dialogTheme: DialogThemeData(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
        titleTextStyle: TextStyle(
          fontFamily: fontFamily,
          fontSize: 18,
          fontWeight: FontWeight.w700,
          color: _textPrimaryDark,
        ),
      ),
      bottomSheetTheme: const BottomSheetThemeData(
        backgroundColor: _surfaceDark,
        modalBackgroundColor: _surfaceDark,
        showDragHandle: true,
        dragHandleColor: _borderDark,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
        ),
      ),
    );

    final themed = baseTheme.copyWith(
      extensions: [AppColors.dark],
    );

    return isArabic
        ? themed.copyWith(
            textTheme:
                _getArabicBalancedTextTheme(themed.textTheme, fontFamily),
          )
        : themed;
  }

  // ── Convenience Getters ──────────────────────────────────────────────
  static Color get primary => _primary;
  static Color get primaryDark => _primaryDark;
  static Color get primaryLight => _primaryLight;
  static Color get accent => _accent;
  static Color get success => _success;
  static Color get warning => _warning;
  static Color get error => _error;
  static Color get surface => _surface;
  static Color get surfaceSoft => _surfaceSoft;
  static Color get scaffoldBg => _scaffoldBg;
  static Color get textPrimary => _textPrimary;
  static Color get textSecondary => _textSecondary;
  static Color get border => _border;
  static Color get shadow => _shadow;
}
