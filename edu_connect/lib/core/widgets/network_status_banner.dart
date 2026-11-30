import 'package:flutter/material.dart';
import '../services/api_service.dart';
import '../theme/app_theme.dart';

/// Global banner strip above screens for No Internet, Slow Network, and Permission Denied states.
class NetworkStatusBanner extends StatelessWidget {
  final Widget child;

  const NetworkStatusBanner({super.key, required this.child});

  @override
  Widget build(BuildContext context) {
    final code = Localizations.localeOf(context).languageCode;
    String pick(String ar, String fr, String en) =>
        code == 'ar' ? ar : (code == 'fr' ? fr : en);
    final colors = Theme.of(context).extension<AppColors>()!;

    return AnimatedBuilder(
      animation: Listenable.merge([
        ApiService.isOffline,
        ApiService.isSlowNetwork,
        ApiService.permissionDeniedNotice,
      ]),
      builder: (context, _) {
        final offline = ApiService.isOffline.value;
        final slow = !offline && ApiService.isSlowNetwork.value;
        final permissionMsg = ApiService.permissionDeniedNotice.value;

        if (!offline && !slow && permissionMsg == null) {
          return child;
        }

        return Column(
          children: [
            if (offline)
              _BannerStrip(
                backgroundColor: colors.dangerRed,
                foregroundColor: Colors.white,
                icon: Icons.wifi_off_outlined,
                message: pick(
                  'لا يوجد اتصال بالإنترنت. تحقق من الشبكة.',
                  'Aucune connexion Internet. Vérifiez votre réseau.',
                  'No internet connection. Check your network.',
                ),
                onDismiss: () => ApiService.isOffline.value = false,
              ),
            if (slow)
              _BannerStrip(
                backgroundColor: colors.warningAmber,
                foregroundColor: Colors.white,
                icon: Icons.schedule_outlined,
                message: pick(
                  'تم رصد اتصال بطيء بالشبكة، جارٍ التحميل...',
                  'Connexion réseau lente détectée, chargement en cours...',
                  'Slow network connection detected, still loading...',
                ),
                removeTopPadding: offline,
              ),
            if (permissionMsg != null)
              _BannerStrip(
                backgroundColor: colors.warningAmber,
                foregroundColor: Colors.white,
                icon: Icons.gpp_bad_outlined,
                message: permissionMsg.isNotEmpty
                    ? permissionMsg
                    : pick(
                        'تم رفض الوصول: ليست لديك الصلاحيات اللازمة.',
                        'Accès refusé : autorisations insuffisantes.',
                        'Permission denied: insufficient permissions.',
                      ),
                removeTopPadding: offline || slow,
                onDismiss: () => ApiService.permissionDeniedNotice.value = null,
              ),
            Expanded(
              child: MediaQuery.removePadding(
                context: context,
                removeTop: true,
                child: child,
              ),
            ),
          ],
        );
      },
    );
  }
}

class _BannerStrip extends StatelessWidget {
  final Color backgroundColor;
  final Color foregroundColor;
  final IconData icon;
  final String message;
  final bool removeTopPadding;
  final VoidCallback? onDismiss;

  const _BannerStrip({
    required this.backgroundColor,
    required this.foregroundColor,
    required this.icon,
    required this.message,
    this.removeTopPadding = false,
    this.onDismiss,
  });

  @override
  Widget build(BuildContext context) {
    Widget content = Padding(
      padding: const EdgeInsetsDirectional.fromSTEB(12, 6, 4, 6),
      child: Row(
        children: [
          Icon(icon, size: 18, color: foregroundColor),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              message,
              style: TextStyle(
                color: foregroundColor,
                fontSize: 12.5,
                fontWeight: FontWeight.w600,
              ),
            ),
          ),
          if (onDismiss != null)
            IconButton(
              visualDensity: VisualDensity.compact,
              icon: Icon(Icons.close, size: 16, color: foregroundColor),
              onPressed: onDismiss,
            ),
        ],
      ),
    );

    if (!removeTopPadding) {
      content = SafeArea(bottom: false, child: content);
    }

    return Material(
      color: backgroundColor,
      child: content,
    );
  }
}
