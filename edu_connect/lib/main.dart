import 'dart:async' show unawaited;
import 'package:flutter/foundation.dart' show FlutterError, PlatformDispatcher, kDebugMode;
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:edu_connect/l10n/app_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'core/services/api_service.dart';
import 'core/services/ntfy_service.dart';
import 'core/theme/app_theme.dart';
import 'core/routing/app_router.dart';
import 'core/providers/locale_provider.dart';
import 'core/providers/theme_provider.dart';
import 'core/widgets/adaptive_scroll_behavior.dart';
import 'core/widgets/app_lock_gate.dart';
import 'core/widgets/demo_banner.dart';
import 'core/widgets/network_status_banner.dart';
import 'features/auth/presentation/providers/app_lock_provider.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();

  FlutterError.onError = (FlutterErrorDetails details) {
    FlutterError.presentError(details);
    if (kDebugMode) {
      debugPrint('[FlutterError] ${details.exceptionAsString()}');
    }
  };
  PlatformDispatcher.instance.onError = (Object error, StackTrace stack) {
    if (kDebugMode) {
      debugPrint('[PlatformError] $error\n$stack');
    }
    return true;
  };

  // Initialize Private Backend Service (Dio)
  ApiService.instance.initialize();

  // Initialize Push Notifications (Ntfy) — fire-and-forget, must NOT block startup
  unawaited(NtfyService.instance.initialize());

  SystemChrome.setSystemUIOverlayStyle(
    const SystemUiOverlayStyle(
      statusBarColor: Colors.transparent,
      statusBarIconBrightness: Brightness.dark,
      statusBarBrightness: Brightness.light,
    ),
  );

  runApp(
    const ProviderScope(
      child: WaselEduApp(),
    ),
  );
}

class WaselEduApp extends ConsumerStatefulWidget {
  const WaselEduApp({super.key});

  @override
  ConsumerState<WaselEduApp> createState() => _WaselEduAppState();
}

class _WaselEduAppState extends ConsumerState<WaselEduApp>
    with WidgetsBindingObserver {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    NtfyService.instance.suspend();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      unawaited(NtfyService.instance.initialize());
      ref.read(appLockProvider.notifier).onAppResumed();
    } else if (state == AppLifecycleState.paused ||
        state == AppLifecycleState.hidden) {
      NtfyService.instance.suspend();
      ref.read(appLockProvider.notifier).onAppPaused();
    } else if (state == AppLifecycleState.inactive ||
        state == AppLifecycleState.detached) {
      NtfyService.instance.suspend();
    }
  }

  @override
  Widget build(BuildContext context) {
    final router = ref.watch(appRouterProvider);
    final locale = ref.watch(localeProvider);
    final themeMode = ref.watch(themeModeProvider);

    return MaterialApp.router(
      title: 'WaselEdu',
      debugShowCheckedModeBanner: false,
      locale: locale,
      localizationsDelegates: const [
        AppLocalizations.delegate,
        GlobalMaterialLocalizations.delegate,
        GlobalWidgetsLocalizations.delegate,
        GlobalCupertinoLocalizations.delegate,
      ],
      supportedLocales: const [
        Locale('en'),
        Locale('fr'),
        Locale('ar'),
      ],
      scrollBehavior: const AdaptiveScrollBehavior(),
      theme: AppTheme.getTheme(locale),
      darkTheme: AppTheme.getDarkTheme(locale),
      themeMode: themeMode,
      routerConfig: router,
      builder: (context, child) {
        return GestureDetector(
          behavior: HitTestBehavior.translucent,
          onTap: () => FocusManager.instance.primaryFocus?.unfocus(),
          child: AppLockGate(
            child: NetworkStatusBanner(
              child: DemoBanner(child: child ?? const SizedBox.shrink()),
            ),
          ),
        );
      },
    );
  }
}
