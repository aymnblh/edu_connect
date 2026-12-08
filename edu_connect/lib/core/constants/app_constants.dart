class AppConstants {
  AppConstants._();

  /// Release-safe defaults. Local/dev builds should override these at build
  /// time with --dart-define.
  static const String apiBaseUrl = String.fromEnvironment(
    'API_BASE_URL',
    defaultValue: 'https://api.educonnect.local',
  );
  static const String wsBaseUrl = String.fromEnvironment(
    'WS_BASE_URL',
    defaultValue: 'wss://api.educonnect.local',
  );
  static const String ntfyBaseUrl = String.fromEnvironment(
    'NTFY_BASE_URL',
    defaultValue: '',
  );
  static const String ntfyWsBaseUrl = String.fromEnvironment(
    'NTFY_WS_BASE_URL',
    defaultValue: '',
  );
  static const String appEnv = String.fromEnvironment(
    'APP_ENV',
    defaultValue: 'development',
  );

  /// Public URL of the WaselEdu web app (e.g. https://app.educonnect.dz).
  /// Used to open the Wasel Campus portal in the browser. Empty hides the entry.
  static const String webAppUrl = String.fromEnvironment(
    'WEB_APP_URL',
    defaultValue: '',
  );

  /// Full Wasel Campus URL, or null when [webAppUrl] is not configured.
  static Uri? get campusUri {
    var base = webAppUrl.trim();
    while (base.endsWith('/')) {
      base = base.substring(0, base.length - 1);
    }
    if (base.isEmpty) return null;
    final uri = Uri.tryParse('$base/campus');
    if (uri == null || !uri.hasScheme || uri.host.isEmpty) return null;
    return uri;
  }

  /// Optional comma-separated SHA-256 fingerprints (hex or base64, with or
  /// without colons) of allowed leaf X.509 certificates for
  /// [apiBaseUrl]. When non-empty, native builds reject any certificate not
  /// matching one of these pins.
  static const String apiCertSha256Pins = String.fromEnvironment(
    'API_CERT_SHA256_PINS',
    defaultValue: '',
  );

  // Firebase (push when the app is closed). All empty = push stays off.
  static const String firebaseApiKey =
      String.fromEnvironment('FIREBASE_API_KEY', defaultValue: '');
  static const String firebaseAppIdAndroid =
      String.fromEnvironment('FIREBASE_APP_ID_ANDROID', defaultValue: '');
  static const String firebaseAppIdIos =
      String.fromEnvironment('FIREBASE_APP_ID_IOS', defaultValue: '');
  static const String firebaseSenderId =
      String.fromEnvironment('FIREBASE_SENDER_ID', defaultValue: '');
  static const String firebaseProjectId =
      String.fromEnvironment('FIREBASE_PROJECT_ID', defaultValue: '');

  static bool get hasFirebase =>
      firebaseApiKey.trim().isNotEmpty &&
      firebaseSenderId.trim().isNotEmpty &&
      firebaseProjectId.trim().isNotEmpty &&
      (firebaseAppIdAndroid.trim().isNotEmpty ||
          firebaseAppIdIos.trim().isNotEmpty);

  static bool get hasNtfyTransport =>
      ntfyBaseUrl.trim().isNotEmpty && ntfyWsBaseUrl.trim().isNotEmpty;

  static const String roleTeacher = 'teacher';
  static const String roleParent = 'parent';

  static const Duration shortAnimation = Duration(milliseconds: 200);
  static const Duration mediumAnimation = Duration(milliseconds: 350);
  static const Duration longAnimation = Duration(milliseconds: 500);

  static const int joinCodeLength = 6;
}
