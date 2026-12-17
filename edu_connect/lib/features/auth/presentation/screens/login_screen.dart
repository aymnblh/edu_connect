import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:flutter_animate/flutter_animate.dart';
import '../../../../core/services/api_service.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/utils/validators.dart';
import '../providers/auth_provider.dart';
import 'package:edu_connect/l10n/app_localizations.dart';

class LoginScreen extends ConsumerStatefulWidget {
  const LoginScreen({super.key});

  @override
  ConsumerState<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends ConsumerState<LoginScreen> {
  final _formKey = GlobalKey<FormState>();
  final _emailCtrl = TextEditingController();
  final _passwordCtrl = TextEditingController();
  bool _obscurePassword = true;
  bool _isLoading = false;

  @override
  void dispose() {
    _emailCtrl.dispose();
    _passwordCtrl.dispose();
    super.dispose();
  }

  Future<void> _login() async {
    if (_isLoading) return;
    final l10n = AppLocalizations.of(context)!;
    if (!_formKey.currentState!.validate()) return;
    FocusManager.instance.primaryFocus?.unfocus();
    ApiService.sessionExpiredNotice.value = false;
    setState(() => _isLoading = true);

    try {
      await ref.read(authNotifierProvider.notifier).login(
            email: _emailCtrl.text.trim(),
            password: _passwordCtrl.text,
          );
      TextInput.finishAutofillContext();
    } on DioException catch (e) {
      if (e.response?.statusCode == 403) {
        final data = e.response?.data;
        final detail = data is Map ? data['detail'] : null;
        if (detail is Map && detail['code'] == 'password_setup_required') {
          if (mounted) {
            context.push('/set-password', extra: _emailCtrl.text.trim());
          }
          return;
        }
      }
      if (mounted) _showError(_authErrorMessage(e, l10n));
    } catch (e) {
      if (mounted) _showError(l10n.error);
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  Future<void> _openDemo(String role) async {
    if (_isLoading) return;
    final l10n = AppLocalizations.of(context)!;
    // The router leaves this screen as soon as the session opens.
    final messenger = ScaffoldMessenger.of(context);
    final readOnly = _DText.of(context).readOnly;
    ApiService.sessionExpiredNotice.value = false;
    setState(() => _isLoading = true);
    try {
      await ref.read(authNotifierProvider.notifier).demoLogin(role);
      messenger.showSnackBar(SnackBar(
        content: Text(readOnly),
        behavior: SnackBarBehavior.floating,
      ));
    } on DioException catch (e) {
      if (mounted) _showError(_authErrorMessage(e, l10n));
    } catch (_) {
      if (mounted) _showError(l10n.error);
    } finally {
      if (mounted) setState(() => _isLoading = false);
    }
  }

  String _authErrorMessage(DioException error, AppLocalizations l10n) {
    if (error.type == DioExceptionType.connectionError ||
        error.type == DioExceptionType.connectionTimeout ||
        error.type == DioExceptionType.receiveTimeout ||
        error.type == DioExceptionType.sendTimeout ||
        error.response == null) {
      return l10n.serverUnavailable;
    }
    if (error.response?.statusCode == 401) {
      return l10n.invalidCredentials;
    }
    if (error.response?.statusCode == 403) {
      final data = error.response?.data;
      final detail = data is Map ? data['detail'] : null;
      if (detail is Map && detail['code'] == 'account_deactivated') {
        return detail['message'] as String? ?? l10n.accountForbidden;
      }
      return l10n.accountForbidden;
    }
    final data = error.response?.data;
    if (data is Map && data['detail'] != null) {
      final detail = data['detail'];
      if (detail is String) return detail;
      if (detail is Map && detail['message'] is String) {
        return detail['message'] as String;
      }
    }
    return l10n.serverErrorWithCode(
      error.response?.statusCode?.toString() ?? l10n.unknown,
    );
  }

  void _showError(String message) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(message),
        backgroundColor: Theme.of(context).colorScheme.error,
        behavior: SnackBarBehavior.floating,
      ),
    );
  }

  String _registerSchoolText(BuildContext context, AppLocalizations l10n) {
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    return isArabic
        ? '← ${l10n.registerSchoolCta}'
        : '${l10n.registerSchoolCta} →';
  }

  String _policiesText(BuildContext context) {
    switch (Localizations.localeOf(context).languageCode) {
      case 'ar':
        return 'سياسة الخصوصية والشروط';
      case 'en':
        return 'Privacy policy and terms';
      default:
        return 'Politique de confidentialité et conditions';
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final theme = Theme.of(context);
    final colorScheme = theme.colorScheme;
    final colors = context.appColors;
    final isDark = theme.brightness == Brightness.dark;
    final primaryColor = colorScheme.primary;
    final isArabic = Localizations.localeOf(context).languageCode == 'ar';
    final fontFamily = isArabic ? 'Cairo' : 'Inter';

    return Scaffold(
      body: Container(
        decoration: BoxDecoration(
          gradient: LinearGradient(
            colors: isDark
                ? [theme.scaffoldBackgroundColor, colors.glassSurface]
                : [theme.scaffoldBackgroundColor, colors.dividerColor],
            begin: Alignment.topCenter,
            end: Alignment.bottomCenter,
          ),
        ),
        child: Stack(
          children: [
            // Decorative Ambient Background Blob
            Positioned(
              top: -80,
              left: -40,
              child: Container(
                width: 200,
                height: 200,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  color: colors.tealAccent.withValues(
                    alpha: isDark ? 0.05 : 0.04,
                  ),
                ),
              )
                  .animate(
                      onPlay: (controller) => controller.repeat(reverse: true))
                  .moveY(
                      begin: 0,
                      end: 20,
                      duration: 5.seconds,
                      curve: Curves.easeInOut)
                  .scaleXY(
                      begin: 1.0,
                      end: 1.1,
                      duration: 5.seconds,
                      curve: Curves.easeInOut),
            ),

            SafeArea(
              child: Center(
                child: SingleChildScrollView(
                  keyboardDismissBehavior:
                      ScrollViewKeyboardDismissBehavior.onDrag,
                  padding:
                      const EdgeInsets.symmetric(horizontal: 24, vertical: 32),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Center(
                        child: Container(
                          width: 72,
                          height: 72,
                          decoration: BoxDecoration(
                            color: colors.cardBg.withValues(
                              alpha: isDark ? 0.9 : 1,
                            ),
                            borderRadius: BorderRadius.circular(24),
                            border: Border.all(color: colors.cardBorder),
                            boxShadow: [
                              BoxShadow(
                                color: primaryColor.withValues(alpha: 0.22),
                                blurRadius: 24,
                                offset: const Offset(0, 14),
                              ),
                            ],
                          ),
                          child: Padding(
                            padding: const EdgeInsets.all(6),
                            child: Image.asset(
                              'assets/images/wasel_edu_logo.png',
                              fit: BoxFit.contain,
                              semanticLabel: l10n.appTitle,
                            ),
                          ),
                        ),
                      )
                          .animate()
                          .scale(duration: 500.ms, curve: Curves.elasticOut),
                      const SizedBox(height: 24),

                      Text(
                        l10n.welcome,
                        textAlign: TextAlign.center,
                        style: TextStyle(
                            fontSize: 28,
                            fontFamily: fontFamily,
                            fontWeight: FontWeight.w700,
                            color: colorScheme.onSurface),
                      ).animate().fadeIn(delay: 100.ms).slideY(begin: 0.3),
                      const SizedBox(height: 8),
                      Text(
                        l10n.appTitle,
                        textAlign: TextAlign.center,
                        style: TextStyle(
                          fontSize: 15,
                          fontFamily: fontFamily,
                          color: colors.subtitleText,
                        ),
                      ).animate().fadeIn(delay: 150.ms),
                      const SizedBox(height: 24),
                      ValueListenableBuilder<bool>(
                        valueListenable: ApiService.sessionExpiredNotice,
                        builder: (context, expired, _) {
                          if (!expired) return const SizedBox(height: 16);
                          return Padding(
                            padding: const EdgeInsets.only(bottom: 20),
                            child: Container(
                              padding: const EdgeInsets.all(14),
                              decoration: BoxDecoration(
                                color: colors.warningAmber.withValues(alpha: 0.14),
                                borderRadius: BorderRadius.circular(14),
                                border: Border.all(
                                  color: colors.warningAmber.withValues(alpha: 0.45),
                                ),
                              ),
                              child: Row(
                                children: [
                                  Icon(
                                    Icons.timer_off_outlined,
                                    size: 20,
                                    color: colors.warningAmber,
                                  ),
                                  const SizedBox(width: 10),
                                  Expanded(
                                    child: Text(
                                      _DText.of(context).sessionExpired,
                                      style: TextStyle(
                                        fontSize: 13,
                                        fontWeight: FontWeight.w600,
                                        color: colorScheme.onSurface,
                                      ),
                                    ),
                                  ),
                                  IconButton(
                                    visualDensity: VisualDensity.compact,
                                    icon: Icon(
                                      Icons.close,
                                      size: 16,
                                      color: colors.subtitleText,
                                    ),
                                    onPressed: () =>
                                        ApiService.sessionExpiredNotice.value =
                                            false,
                                  ),
                                ],
                              ),
                            ),
                          );
                        },
                      ),

                      AutofillGroup(
                        child: Form(
                          key: _formKey,
                          child: Column(
                            children: [
                              TextFormField(
                                controller: _emailCtrl,
                                keyboardType: TextInputType.emailAddress,
                                textInputAction: TextInputAction.next,
                                autocorrect: false,
                                autofillHints: const [AutofillHints.email],
                                validator: Validators.email,
                                decoration: InputDecoration(
                                  labelText: l10n.email,
                                  prefixIcon: const Icon(Icons.email_outlined),
                                ),
                              )
                                  .animate()
                                  .fadeIn(delay: 200.ms)
                                  .slideY(begin: 0.3),
                              const SizedBox(height: 16),
                              TextFormField(
                                controller: _passwordCtrl,
                                obscureText: _obscurePassword,
                                textInputAction: TextInputAction.done,
                                autocorrect: false,
                                enableSuggestions: false,
                                autofillHints: const [AutofillHints.password],
                                onFieldSubmitted: (_) => _login(),
                                validator: Validators.password,
                                decoration: InputDecoration(
                                  labelText: l10n.password,
                                  prefixIcon: const Icon(Icons.lock_outline),
                                  suffixIcon: IconButton(
                                    icon: Icon(_obscurePassword
                                        ? Icons.visibility_outlined
                                        : Icons.visibility_off_outlined),
                                    tooltip:
                                        _passwordVisibilityTooltip(context),
                                    onPressed: () => setState(() =>
                                        _obscurePassword = !_obscurePassword),
                                  ),
                                ),
                              )
                                  .animate()
                                  .fadeIn(delay: 250.ms)
                                  .slideY(begin: 0.3),
                              const SizedBox(height: 28),
                              SizedBox(
                                width: double.infinity,
                                child: ElevatedButton(
                                  onPressed: _isLoading ? null : _login,
                                  child: _isLoading
                                      ? SizedBox(
                                          height: 20,
                                          width: 20,
                                          child: CircularProgressIndicator(
                                            strokeWidth: 2.5,
                                            valueColor:
                                                AlwaysStoppedAnimation<Color>(
                                                    colorScheme.onPrimary),
                                          ),
                                        )
                                      : Text(l10n.login),
                                ),
                              ).animate().fadeIn(delay: 300.ms),
                              const SizedBox(height: 16),
                              SizedBox(
                                width: double.infinity,
                                child: OutlinedButton.icon(
                                  onPressed: () => context.push('/login-code'),
                                  icon: Icon(Icons.qr_code_scanner,
                                      color: primaryColor),
                                  label: Text(
                                    l10n.loginWithCodeQr,
                                    style: TextStyle(
                                      color: primaryColor,
                                      fontWeight: FontWeight.w600,
                                    ),
                                  ),
                                  style: OutlinedButton.styleFrom(
                                    side: BorderSide(color: primaryColor),
                                  ),
                                ),
                              ).animate().fadeIn(delay: 350.ms),
                              ref.watch(publicDemoRolesProvider).when(
                                    loading: () => Padding(
                                      padding: const EdgeInsets.only(top: 16),
                                      child: Row(
                                        mainAxisAlignment:
                                            MainAxisAlignment.center,
                                        children: [
                                          const SizedBox(
                                            width: 14,
                                            height: 14,
                                            child: CircularProgressIndicator(
                                              strokeWidth: 2,
                                            ),
                                          ),
                                          const SizedBox(width: 8),
                                          Text(
                                            _DText.of(context).checkingDemo,
                                            style: Theme.of(context)
                                                .textTheme
                                                .bodySmall,
                                          ),
                                        ],
                                      ),
                                    ),
                                    error: (_, __) => Padding(
                                      padding: const EdgeInsets.only(top: 14),
                                      child: Row(
                                        mainAxisAlignment:
                                            MainAxisAlignment.center,
                                        children: [
                                          Icon(
                                            Icons.visibility_off_outlined,
                                            size: 16,
                                            color: colors.mutedText,
                                          ),
                                          const SizedBox(width: 6),
                                          Flexible(
                                            child: Text(
                                              _DText.of(context).demoUnavailable,
                                              style: Theme.of(context)
                                                  .textTheme
                                                  .bodySmall,
                                            ),
                                          ),
                                          TextButton(
                                            onPressed: () => ref.invalidate(
                                              publicDemoRolesProvider,
                                            ),
                                            child: Text(
                                              _DText.of(context).retryDemo,
                                            ),
                                          ),
                                        ],
                                      ),
                                    ),
                                    data: (roles) => roles.isEmpty
                                        ? const SizedBox.shrink()
                                        : Padding(
                                            padding:
                                                const EdgeInsets.only(top: 20),
                                            child: _DemoEntry(
                                              roles: roles,
                                              busy: _isLoading,
                                              onOpen: _openDemo,
                                            ),
                                          ),
                                  ),
                            ],
                          ),
                        ),
                      ),

                      const SizedBox(height: 32),

                      // ── Invite-only info banner ────────────────────────────────
                      Container(
                        padding: const EdgeInsets.all(16),
                        decoration: BoxDecoration(
                          color: colors.cardBg.withValues(
                            alpha: isDark ? 0.8 : 1,
                          ),
                          borderRadius: BorderRadius.circular(20),
                          border: Border.all(
                            color: colors.cardBorder,
                          ),
                          boxShadow: [
                            BoxShadow(
                              color: theme.shadowColor.withValues(
                                alpha: isDark ? 0.2 : 0.05,
                              ),
                              blurRadius: 20,
                              offset: const Offset(0, 10),
                            ),
                          ],
                        ),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Icon(Icons.info_outline,
                                size: 18, color: primaryColor),
                            const SizedBox(width: 10),
                            Expanded(
                              child: Text(
                                l10n.inviteOnlyInfo,
                                style: TextStyle(
                                    fontSize: 12,
                                    color: colors.subtitleText,
                                    height: 1.4),
                              ),
                            ),
                          ],
                        ),
                      ).animate().fadeIn(delay: 400.ms),

                      const SizedBox(height: 24),

                      // ── School onboarding info (B2B provisioned off-app) ───────
                      Center(
                        child: TextButton(
                          onPressed: () {
                            final lang =
                                Localizations.localeOf(context).languageCode;
                            final title = lang == 'ar'
                                ? 'مساحة المؤسسات المدرسية'
                                : lang == 'fr'
                                    ? 'Espace établissement scolaire'
                                    : 'School Workspace Onboarding';
                            final body = lang == 'ar'
                                ? 'يتم تفعيل مساحات المدارس الخاصة من قبل فريق WaselEdu. للتواصل: privacy@waseledu.dz'
                                : lang == 'fr'
                                    ? 'Les espaces établissements sont activés par l’équipe WaselEdu. Contactez votre conseiller ou écrivez à privacy@waseledu.dz.'
                                    : 'School workspaces are provisioned by the WaselEdu onboarding team. Please contact your school representative or email privacy@waseledu.dz.';
                            showDialog<void>(
                              context: context,
                              builder: (ctx) => AlertDialog(
                                title: Text(title),
                                content: Text(body),
                                actions: [
                                  TextButton(
                                    onPressed: () => Navigator.of(ctx).pop(),
                                    child: Text(
                                      MaterialLocalizations.of(ctx)
                                          .okButtonLabel,
                                    ),
                                  ),
                                ],
                              ),
                            );
                          },
                          child: Text(
                            _registerSchoolText(context, l10n),
                            style: TextStyle(
                              color: primaryColor,
                              fontWeight: FontWeight.w600,
                              fontSize: 13,
                              fontFamily: fontFamily,
                            ),
                          ),
                        ),
                      ).animate().fadeIn(delay: 450.ms),
                      const SizedBox(height: 8),
                      TextButton(
                        onPressed: () => context.push('/policies'),
                        child: Text(
                          _policiesText(context),
                          textAlign: TextAlign.center,
                          style: TextStyle(
                            fontSize: 12,
                            fontFamily: fontFamily,
                            color: colors.subtitleText,
                          ),
                        ),
                      ).animate().fadeIn(delay: 475.ms),
                    ],
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

String _passwordVisibilityTooltip(BuildContext context) {
  switch (Localizations.localeOf(context).languageCode) {
    case 'ar':
      return 'إظهار أو إخفاء كلمة المرور';
    case 'en':
      return 'Show or hide password';
    default:
      return 'Afficher ou masquer le mot de passe';
  }
}

/// Read-only visit of the demo school, offered when the server allows it.
class _DemoEntry extends StatelessWidget {
  final List<String> roles;
  final bool busy;
  final Future<void> Function(String role) onOpen;

  const _DemoEntry({
    required this.roles,
    required this.busy,
    required this.onOpen,
  });

  @override
  Widget build(BuildContext context) {
    final text = _DText.of(context);
    final theme = Theme.of(context);
    final hasParent = roles.contains('parent');
    final hasTeacher = roles.contains('teacher');
    final hasPrincipal = roles.contains('principal');

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(children: [
          Icon(Icons.visibility_outlined,
              size: 18, color: theme.colorScheme.primary),
          const SizedBox(width: 6),
          Expanded(child: Text(text.title, style: theme.textTheme.titleSmall)),
        ]),
        const SizedBox(height: 4),
        Text(text.copy, style: theme.textTheme.bodySmall),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          runSpacing: 4,
          alignment: WrapAlignment.spaceEvenly,
          children: [
            if (hasPrincipal)
              TextButton.icon(
                onPressed: busy ? null : () => onOpen('principal'),
                icon: const Icon(Icons.admin_panel_settings_outlined),
                label: Text(text.asPrincipal),
              ),
            if (hasTeacher)
              TextButton.icon(
                onPressed: busy ? null : () => onOpen('teacher'),
                icon: const Icon(Icons.co_present_outlined),
                label: Text(text.asTeacher),
              ),
            if (hasParent)
              TextButton.icon(
                onPressed: busy ? null : () => onOpen('parent'),
                icon: const Icon(Icons.family_restroom),
                label: Text(text.asParent),
              ),
          ],
        ),
      ],
    );
  }
}

class _DText {
  final String code;
  const _DText(this.code);

  static _DText of(BuildContext context) =>
      _DText(Localizations.localeOf(context).languageCode);

  String pick(String ar, String fr, String en) =>
      code == 'ar' ? ar : (code == 'fr' ? fr : en);

  String get title => pick(
      'اكتشف بدون حساب', 'Decouvrir sans compte', 'Explore without an account');
  String get copy => pick(
      'تصفح مدرسة تجريبية ببيانات وهمية، للاطلاع فقط.',
      'Visitez une ecole de demonstration remplie de donnees fictives, en consultation seulement.',
      'Visit a demo school filled with sample data, view only.');
  String get asPrincipal =>
      pick('كمدير', 'En directeur', 'As a principal');
  String get asParent => pick('كولي', 'En parent', 'As a parent');
  String get asTeacher => pick('كأستاذ', 'En enseignant', 'As a teacher');
  String get checkingDemo => pick(
      'جاري التحقق من العرض التجريبي...',
      'Vérification du mode démo...',
      'Checking demo mode...');
  String get demoUnavailable => pick(
      'العرض التجريبي غير متاح مؤقتاً',
      'Mode démo indisponible',
      'Demo mode unavailable');
  String get retryDemo => pick('إعادة المحاولة', 'Réessayer', 'Retry');
  String get readOnly => pick(
      'عرض تجريبي: يمكنك الاطلاع على كل شيء، ولا يُحفظ أي شيء.',
      "Demo : tout est consultable, rien n'est enregistre.",
      'Demo: you can look at everything; nothing is saved.');
  String get sessionExpired => pick(
      'انتهت صلاحية جلستك. يرجى تسجيل الدخول مرة أخرى للمتابعة.',
      'Votre session a expiré. Veuillez vous reconnecter pour continuer.',
      'Your session has expired. Please sign in again to continue.');
}
