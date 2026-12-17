import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/app_drawer.dart';
import '../../../../core/widgets/child_switcher_bar.dart';
import '../../../../core/widgets/shimmer_loading.dart';
import '../../../../features/auth/presentation/providers/auth_provider.dart';
import '../../../../features/auth/presentation/providers/children_provider.dart';
import '../../../../features/class/data/models/class_model.dart';
import '../../../../features/class/data/repositories/admin_repository.dart';
import '../../../../features/class/presentation/providers/class_provider.dart';
import '../../data/models/schedule_model.dart';
import '../providers/schedule_provider.dart';

class _SlotPalette {
  final String key;
  final Color accent;
  final Color bg;
  final Color border;
  final Color text;

  const _SlotPalette({
    required this.key,
    required this.accent,
    required this.bg,
    required this.border,
    required this.text,
  });
}

const List<_SlotPalette> _slotPalettes = [
  _SlotPalette(
    key: 'teal',
    accent: Color(0xFF0D655D),
    bg: Color(0xFFE6F4F1),
    border: Color(0xFF99D5C9),
    text: Color(0xFF09453F),
  ),
  _SlotPalette(
    key: 'indigo',
    accent: Color(0xFF4338CA),
    bg: Color(0xFFEEF0FF),
    border: Color(0xFFB8C0F7),
    text: Color(0xFF2B2487),
  ),
  _SlotPalette(
    key: 'amber',
    accent: Color(0xFFB45309),
    bg: Color(0xFFFEF5E3),
    border: Color(0xFFF3CB83),
    text: Color(0xFF78350F),
  ),
  _SlotPalette(
    key: 'rose',
    accent: Color(0xFFBE123C),
    bg: Color(0xFFFFF0F3),
    border: Color(0xFFF5B5C5),
    text: Color(0xFF881337),
  ),
  _SlotPalette(
    key: 'emerald',
    accent: Color(0xFF047857),
    bg: Color(0xFFE8F7F0),
    border: Color(0xFF9EDBBF),
    text: Color(0xFF064E3B),
  ),
  _SlotPalette(
    key: 'sky',
    accent: Color(0xFF0369A1),
    bg: Color(0xFFEBF6FE),
    border: Color(0xFF9FD3F4),
    text: Color(0xFF0C4A6E),
  ),
  _SlotPalette(
    key: 'violet',
    accent: Color(0xFF6D28D9),
    bg: Color(0xFFF4EEFF),
    border: Color(0xFFCBB5F7),
    text: Color(0xFF4C1D95),
  ),
  _SlotPalette(
    key: 'orange',
    accent: Color(0xFFC2410C),
    bg: Color(0xFFFFF2EB),
    border: Color(0xFFF7C2A3),
    text: Color(0xFF7C2D12),
  ),
  _SlotPalette(
    key: 'cyan',
    accent: Color(0xFF0E7490),
    bg: Color(0xFFE8F8FB),
    border: Color(0xFF9CDCE8),
    text: Color(0xFF164E63),
  ),
  _SlotPalette(
    key: 'slate',
    accent: Color(0xFF334155),
    bg: Color(0xFFF1F5F9),
    border: Color(0xFFCBD5E1),
    text: Color(0xFF1E293B),
  ),
];

_SlotPalette _resolvePalette(String courseName, String? explicitColor) {
  final cleaned = explicitColor?.trim().toLowerCase();
  if (cleaned != null && cleaned.isNotEmpty) {
    for (final p in _slotPalettes) {
      if (p.key == cleaned) return p;
    }
    if (RegExp(r'^#[0-9a-f]{6}$').hasMatch(cleaned)) {
      final value = int.parse(cleaned.substring(1), radix: 16);
      final accent = Color(0xFF000000 | value);
      return _SlotPalette(
        key: cleaned,
        accent: accent,
        bg: accent.withValues(alpha: 0.12),
        border: accent.withValues(alpha: 0.38),
        text: const Color(0xFF18302E),
      );
    }
  }
  var hash = 0;
  final normalized = courseName.trim().toLowerCase();
  for (var i = 0; i < normalized.length; i++) {
    hash = (hash * 31 + normalized.codeUnitAt(i)) & 0x7FFFFFFF;
  }
  return _slotPalettes[hash % _slotPalettes.length];
}

int _timeToMinutes(String hhmm) {
  final parts = hhmm.split(':');
  if (parts.length != 2) return 8 * 60;
  final h = int.tryParse(parts[0]) ?? 8;
  final m = int.tryParse(parts[1]) ?? 0;
  return h * 60 + m;
}

int _weekdayFromDate(DateTime dt) => (dt.weekday + 6) % 7;

enum _WeekPreset { sunThu, monFri, monSat }

enum _ScheduleViewMode { day, week, template }

class _DayColumn {
  final int dayOfWeek;
  final DateTime date;
  final String dateIso;

  const _DayColumn({
    required this.dayOfWeek,
    required this.date,
    required this.dateIso,
  });
}

class ScheduleScreen extends ConsumerStatefulWidget {
  final String? classId;
  final String? className;

  const ScheduleScreen({
    super.key,
    this.classId,
    this.className,
  });

  @override
  ConsumerState<ScheduleScreen> createState() => _ScheduleScreenState();
}

class _ScheduleScreenState extends ConsumerState<ScheduleScreen> {
  static const _daysShort = ['Lun', 'Mar', 'Mer', 'Jeu', 'Ven', 'Sam', 'Dim'];
  static const _daysFull = [
    'Lundi',
    'Mardi',
    'Mercredi',
    'Jeudi',
    'Vendredi',
    'Samedi',
    'Dimanche',
  ];

  _ScheduleViewMode _viewMode = _ScheduleViewMode.week;
  bool _viewModeInitialized = false;
  DateTime _anchorDate = DateTime.now();
  _WeekPreset? _presetOverride;
  String? _manualClassId;

  bool get _usesDates => _viewMode != _ScheduleViewMode.template;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (!_viewModeInitialized) {
      _viewModeInitialized = true;
      if (MediaQuery.sizeOf(context).width < 600) {
        _viewMode = _ScheduleViewMode.day;
      }
    }
  }

  final ScrollController _vTimeCtrl = ScrollController();
  final ScrollController _vGridCtrl = ScrollController();
  bool _syncingScroll = false;

  @override
  void initState() {
    super.initState();
    _vGridCtrl.addListener(() {
      if (_syncingScroll) return;
      _syncingScroll = true;
      if (_vTimeCtrl.hasClients) {
        _vTimeCtrl.jumpTo(_vGridCtrl.offset);
      }
      _syncingScroll = false;
    });
    _vTimeCtrl.addListener(() {
      if (_syncingScroll) return;
      _syncingScroll = true;
      if (_vGridCtrl.hasClients) {
        _vGridCtrl.jumpTo(_vTimeCtrl.offset);
      }
      _syncingScroll = false;
    });
  }

  @override
  void dispose() {
    _vTimeCtrl.dispose();
    _vGridCtrl.dispose();
    super.dispose();
  }

  _WeekPreset _inferPreset(List<ScheduleSlotModel> slots) {
    final days = slots.map((s) => s.dayOfWeek).toSet();
    if (days.contains(6) && !days.contains(4)) return _WeekPreset.sunThu;
    if (days.contains(5)) return _WeekPreset.monSat;
    return _WeekPreset.sunThu;
  }

  List<_DayColumn> _buildColumns(
    List<ScheduleSlotModel> slots,
    _WeekPreset preset,
  ) {
    final startsOnSunday = preset == _WeekPreset.sunThu;
    final startWeekday = startsOnSunday ? 6 : 0;
    final anchorWeekday = _weekdayFromDate(_anchorDate);
    final diff = (anchorWeekday - startWeekday + 7) % 7;
    final weekStart = DateTime(
      _anchorDate.year,
      _anchorDate.month,
      _anchorDate.day,
    ).subtract(Duration(days: diff));

    final daySet = <int>{
      if (preset == _WeekPreset.sunThu) ...[6, 0, 1, 2, 3],
      if (preset == _WeekPreset.monFri) ...[0, 1, 2, 3, 4],
      if (preset == _WeekPreset.monSat) ...[0, 1, 2, 3, 4, 5],
      for (final s in slots) s.dayOfWeek,
      if (_usesDates)
        for (final s in slots)
          for (final c in s.cancellations)
            if (c.replacementDate != null && c.replacementDate!.isNotEmpty)
              _weekdayFromDate(DateTime.parse(c.replacementDate!)),
    };

    final ordered = startsOnSunday
        ? [6, 0, 1, 2, 3, 4, 5]
        : [0, 1, 2, 3, 4, 5, 6];

    return ordered.where(daySet.contains).map((day) {
      final offset = (day - startWeekday + 7) % 7;
      final dt = weekStart.add(Duration(days: offset));
      return _DayColumn(
        dayOfWeek: day,
        date: dt,
        dateIso: DateFormat('yyyy-MM-dd').format(dt),
      );
    }).toList();
  }

  ClassModel? _resolveSelectedClass(
    List<ClassModel> classes,
    String? selectedChildId,
  ) {
    if (classes.isEmpty) return null;
    if (_manualClassId != null) {
      for (final c in classes) {
        if (c.id == _manualClassId) return c;
      }
    }
    if (selectedChildId != null) {
      for (final c in classes) {
        if (c.members.any((m) => m.id == selectedChildId)) {
          return c;
        }
      }
    }
    return classes.first;
  }

  @override
  Widget build(BuildContext context) {
    final user = ref.watch(authNotifierProvider).valueOrNull;
    final role = user?.role ?? '';
    final userId = user?.id ?? '';
    final isTopLevel = widget.classId == null;
    final isTeacherUnified = isTopLevel && role == 'teacher';
    final canManage =
        !isTeacherUnified && (role == 'principal' || role == 'secretary');
    final isTeacher = role == 'teacher';
    final colors = context.appColors;

    final selectedChild =
        role == 'parent' ? ref.watch(selectedChildProvider) : null;
    final classesAsync = (isTopLevel && !isTeacherUnified)
        ? ref.watch(userClassesProvider)
        : null;
    final parentClasses = classesAsync?.valueOrNull ?? const <ClassModel>[];
    final resolvedClass = (isTopLevel && !isTeacherUnified)
        ? _resolveSelectedClass(parentClasses, selectedChild?.id)
        : null;

    final String? effectiveKey = widget.classId ??
        (isTeacherUnified ? kTeacherMyScheduleKey : resolvedClass?.id);
    final String subtitle = widget.className ??
        (isTeacherUnified
            ? 'Mon emploi du temps'
            : selectedChild != null && resolvedClass != null
                ? '${selectedChild.fullName} · ${resolvedClass.name}'
                : resolvedClass?.name ?? 'Emploi du temps');

    final ScheduleState state = effectiveKey != null
        ? ref.watch(scheduleProvider(effectiveKey))
        : ScheduleState(
            isLoading: classesAsync?.isLoading ?? false,
            error: classesAsync?.hasError == true
                ? classesAsync!.error.toString()
                : null,
          );

    if (effectiveKey != null) {
      ref.listen(scheduleProvider(effectiveKey), (prev, next) {
        if (next.successMessage != null &&
            next.successMessage != prev?.successMessage) {
          ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text(next.successMessage!),
            backgroundColor: colors.successGreen,
          ));
        }
        if (next.error != null && next.error != prev?.error) {
          ScaffoldMessenger.of(context).showSnackBar(SnackBar(
            content: Text(next.error!),
            backgroundColor: colors.dangerRed,
          ));
        }
      });
    }

    final visibleSlots = (isTeacher && userId.isNotEmpty)
        ? state.slots.where((s) => s.teacherId == userId).toList()
        : state.slots;

    return Scaffold(
      backgroundColor: Theme.of(context).scaffoldBackgroundColor,
      drawer: isTopLevel && user != null ? AppDrawer(user: user) : null,
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('Planning',
                style: TextStyle(fontWeight: FontWeight.w700)),
            Text(subtitle,
                style: TextStyle(fontSize: 12, color: colors.mutedText)),
          ],
        ),
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh),
            tooltip: 'Actualiser',
            onPressed: () {
              if (effectiveKey != null) {
                ref.read(scheduleProvider(effectiveKey).notifier).load();
              } else {
                ref.invalidate(userClassesProvider);
              }
            },
          ),
          if (canManage && effectiveKey != null)
            IconButton(
              icon: const Icon(Icons.add_circle_outline),
              tooltip: 'Ajouter un créneau',
              onPressed: () => _showSlotDialog(context, ref, effectiveKey),
            ),
        ],
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 1000),
          child: Column(
            children: [
              if (role == 'parent') const ChildSwitcherBar(),
              if (isTopLevel && !isTeacherUnified && parentClasses.length > 1)
                Container(
                  width: double.infinity,
                  color: colors.cardBg,
                  padding:
                      const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                  child: SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                      children: parentClasses.map((cls) {
                        final isSelected = cls.id == resolvedClass?.id;
                        return Padding(
                          padding: const EdgeInsetsDirectional.only(end: 8),
                          child: ChoiceChip(
                            label: Text(cls.name),
                            selected: isSelected,
                            onSelected: (_) =>
                                setState(() => _manualClassId = cls.id),
                          ),
                        );
                      }).toList(),
                    ),
                  ),
                ),
              Expanded(
                child: state.isLoading
                    ? const ShimmerList(showAvatar: false)
                    : effectiveKey == null
                        ? _emptyState(
                            title: 'Aucune classe associée',
                            subtitle: role == 'parent'
                                ? 'Liez votre enfant à une classe pour consulter son planning.'
                                : 'Aucune classe disponible pour le moment.',
                          )
                        : visibleSlots.isEmpty
                            ? _emptyState(
                                subtitle: isTeacher
                                    ? 'Aucun cours ne vous est encore attribué dans ce planning.'
                                    : canManage
                                        ? 'La direction peut ajouter des créneaux via le bouton +'
                                        : 'Le planning de cette classe n\'a pas encore été publié.',
                              )
                            : _buildScheduleContent(
                                context,
                                ref,
                                effectiveKey: effectiveKey,
                                slots: visibleSlots,
                                canManage: canManage,
                                isTeacher: isTeacher,
                                isTeacherUnified: isTeacherUnified,
                                userId: userId,
                              ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _emptyState({
    String title = 'Aucun créneau défini',
    String subtitle = 'La direction peut ajouter des créneaux via le bouton +',
  }) {
    final colors = context.appColors;
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(Icons.calendar_today_outlined,
                size: 64, color: colors.mutedText.withValues(alpha: 0.35)),
            const SizedBox(height: 16),
            Text(title,
                style: TextStyle(fontSize: 16, color: colors.mutedText)),
            const SizedBox(height: 8),
            Text(
              subtitle,
              style: TextStyle(fontSize: 13, color: colors.mutedText),
              textAlign: TextAlign.center,
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildScheduleContent(
    BuildContext context,
    WidgetRef ref, {
    required String effectiveKey,
    required List<ScheduleSlotModel> slots,
    required bool canManage,
    required bool isTeacher,
    required bool isTeacherUnified,
    required String userId,
  }) {
    final colors = context.appColors;
    final screenWidth = MediaQuery.sizeOf(context).width;
    final isCompactPhone = screenWidth < 600;
    final preset = _presetOverride ?? _inferPreset(slots);
    final columns = _buildColumns(slots, preset);
    final todayIso = DateFormat('yyyy-MM-dd').format(DateTime.now());

    int minHour = 8;
    int maxHour = 16;
    for (final s in slots) {
      final sh = _timeToMinutes(s.startTime) ~/ 60;
      final eh = (_timeToMinutes(s.endTime) + 59) ~/ 60;
      if (sh < minHour) minHour = sh;
      if (eh > maxHour) maxHour = eh;
      for (final c in s.cancellations) {
        if (c.replacementStartTime != null && c.replacementEndTime != null) {
          final rsh = _timeToMinutes(c.replacementStartTime!) ~/ 60;
          final reh = (_timeToMinutes(c.replacementEndTime!) + 59) ~/ 60;
          if (rsh < minHour) minHour = rsh;
          if (reh > maxHour) maxHour = reh;
        }
      }
    }
    minHour = minHour.clamp(6, 20);
    maxHour = maxHour.clamp(minHour + 4, 22);
    final double hourHeight = isCompactPhone ? 54.0 : 72.0;
    final double timeColWidth = isCompactPhone ? 38.0 : 56.0;
    final double availableForDays =
        (screenWidth.clamp(320.0, 1000.0) - timeColWidth);
    final double dayColWidth = isCompactPhone && columns.isNotEmpty
        ? (availableForDays / columns.length).clamp(64.0, 148.0)
        : 148.0;
    final totalHeight = (maxHour - minHour) * hourHeight;

    final semesterName = slots
        .map((s) => s.semesterName)
        .firstWhere((n) => n != null && n.isNotEmpty, orElse: () => null);

    // Upcoming cancellations/replacements
    final upcomingChanges = <({ScheduleSlotModel slot, CancellationModel c})>[];
    for (final s in slots) {
      for (final c in s.cancellations) {
        if (c.cancelledDate.compareTo(todayIso) >= 0 ||
            (c.replacementDate != null &&
                c.replacementDate!.compareTo(todayIso) >= 0)) {
          upcomingChanges.add((slot: s, c: c));
        }
      }
    }
    upcomingChanges
        .sort((a, b) => a.c.cancelledDate.compareTo(b.c.cancelledDate));

    final weekRangeText = columns.isEmpty
        ? ''
        : '${DateFormat('d MMM', 'fr').format(columns.first.date)} – ${DateFormat('d MMM', 'fr').format(columns.last.date)}';

    // Distinct subject colors for legend
    final legendEntries = <String, _SlotPalette>{};
    for (final s in slots) {
      legendEntries.putIfAbsent(
        s.courseName,
        () => _resolvePalette(s.courseName, s.color),
      );
    }

    return Column(
      children: [
        // Trimester fixed banner + controls
        Container(
          color: colors.cardBg,
          padding: EdgeInsets.fromLTRB(
            isCompactPhone ? 10 : 12,
            isCompactPhone ? 6 : 10,
            isCompactPhone ? 10 : 12,
            isCompactPhone ? 6 : 10,
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (!isCompactPhone) ...[
                Container(
                  width: double.infinity,
                  padding:
                      const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                  decoration: BoxDecoration(
                    color: colors.tealDark.withValues(alpha: 0.09),
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(
                        color: colors.tealDark.withValues(alpha: 0.2)),
                  ),
                  child: Row(
                    children: [
                      Icon(Icons.event_repeat,
                          size: 16, color: colors.tealDark),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          semesterName != null
                              ? 'Planning fixe — $semesterName (identique chaque semaine)'
                              : 'Planning fixe — Toute l\'année (identique chaque semaine)',
                          style: TextStyle(
                            fontSize: 12,
                            fontWeight: FontWeight.w700,
                            color: colors.tealDark,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 8),
              ],
              SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                child: Row(
                  children: [
                    SegmentedButton<_ScheduleViewMode>(
                      segments: const [
                        ButtonSegment(
                          value: _ScheduleViewMode.day,
                          label: Text('Jour'),
                        ),
                        ButtonSegment(
                          value: _ScheduleViewMode.week,
                          label: Text('Semaine'),
                        ),
                        ButtonSegment(
                          value: _ScheduleViewMode.template,
                          label: Text('Fixe'),
                        ),
                      ],
                      selected: {_viewMode},
                      onSelectionChanged: (sel) =>
                          setState(() => _viewMode = sel.first),
                      style: ButtonStyle(
                        visualDensity: VisualDensity.compact,
                        textStyle: WidgetStateProperty.all(
                          const TextStyle(
                              fontSize: 12, fontWeight: FontWeight.w600),
                        ),
                      ),
                    ),
                    if (_viewMode == _ScheduleViewMode.day) ...[
                      const SizedBox(width: 8),
                      IconButton(
                        visualDensity: VisualDensity.compact,
                        icon: const Icon(Icons.chevron_left),
                        onPressed: () => setState(() => _anchorDate =
                            _anchorDate.subtract(const Duration(days: 1))),
                      ),
                      TextButton(
                        onPressed: () =>
                            setState(() => _anchorDate = DateTime.now()),
                        child: Text(
                          '${_daysShort[_weekdayFromDate(_anchorDate)]} ${DateFormat('d MMM', 'fr').format(_anchorDate)}',
                          style: const TextStyle(
                              fontSize: 12, fontWeight: FontWeight.w700),
                        ),
                      ),
                      IconButton(
                        visualDensity: VisualDensity.compact,
                        icon: const Icon(Icons.chevron_right),
                        onPressed: () => setState(() => _anchorDate =
                            _anchorDate.add(const Duration(days: 1))),
                      ),
                    ] else if (_viewMode == _ScheduleViewMode.week) ...[
                      const SizedBox(width: 8),
                      IconButton(
                        visualDensity: VisualDensity.compact,
                        icon: const Icon(Icons.chevron_left),
                        onPressed: () => setState(() => _anchorDate =
                            _anchorDate.subtract(const Duration(days: 7))),
                      ),
                      TextButton(
                        onPressed: () =>
                            setState(() => _anchorDate = DateTime.now()),
                        child: Text(
                          weekRangeText,
                          style: const TextStyle(
                              fontSize: 12, fontWeight: FontWeight.w700),
                        ),
                      ),
                      IconButton(
                        visualDensity: VisualDensity.compact,
                        icon: const Icon(Icons.chevron_right),
                        onPressed: () => setState(() => _anchorDate =
                            _anchorDate.add(const Duration(days: 7))),
                      ),
                    ],
                    const SizedBox(width: 8),
                    DropdownButton<_WeekPreset>(
                      value: preset,
                      underline: const SizedBox.shrink(),
                      isDense: true,
                      items: const [
                        DropdownMenuItem(
                            value: _WeekPreset.sunThu,
                            child: Text('Dim–Jeu',
                                style: TextStyle(fontSize: 12))),
                        DropdownMenuItem(
                            value: _WeekPreset.monFri,
                            child: Text('Lun–Ven',
                                style: TextStyle(fontSize: 12))),
                        DropdownMenuItem(
                            value: _WeekPreset.monSat,
                            child: Text('Lun–Sam',
                                style: TextStyle(fontSize: 12))),
                      ],
                      onChanged: (v) {
                        if (v != null) setState(() => _presetOverride = v);
                      },
                    ),
                  ],
                ),
              ),
              if (!isCompactPhone && legendEntries.isNotEmpty) ...[
                const SizedBox(height: 8),
                SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: Row(
                    children: legendEntries.entries.map((entry) {
                      final p = entry.value;
                      return Container(
                        margin: const EdgeInsetsDirectional.only(end: 6),
                        padding: const EdgeInsets.symmetric(
                            horizontal: 8, vertical: 4),
                        decoration: BoxDecoration(
                          color: p.bg,
                          borderRadius: BorderRadius.circular(20),
                          border: Border.all(color: p.border),
                        ),
                        child: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Container(
                              width: 8,
                              height: 8,
                              decoration: BoxDecoration(
                                  color: p.accent, shape: BoxShape.circle),
                            ),
                            const SizedBox(width: 5),
                            Text(
                              entry.key,
                              style: TextStyle(
                                fontSize: 11,
                                fontWeight: FontWeight.w700,
                                color: p.text,
                              ),
                            ),
                          ],
                        ),
                      );
                    }).toList(),
                  ),
                ),
              ],
              if (upcomingChanges.isNotEmpty) ...[
                const SizedBox(height: 8),
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(10),
                  decoration: BoxDecoration(
                    color: colors.dangerRed.withValues(alpha: 0.06),
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(
                        color: colors.dangerRed.withValues(alpha: 0.25)),
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        'Absences & remplacements à venir (${upcomingChanges.length})',
                        style: TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w700,
                          color: colors.dangerRed,
                        ),
                      ),
                      const SizedBox(height: 4),
                      ...upcomingChanges.take(3).map((item) {
                        final rep = item.c.hasReplacement
                            ? ' → Remplacé le ${DateFormat('dd/MM').format(DateTime.parse(item.c.replacementDate!))} (${item.c.replacementStartTime ?? item.slot.startTime})'
                            : ' (sans remplacement)';
                        return Padding(
                          padding: const EdgeInsets.only(top: 2),
                          child: Text(
                            '• ${item.slot.courseName} le ${DateFormat('dd/MM').format(DateTime.parse(item.c.cancelledDate))}$rep',
                            style: const TextStyle(fontSize: 11.5),
                          ),
                        );
                      }),
                    ],
                  ),
                ),
              ],
            ],
          ),
        ),
        const Divider(height: 1),

        // Day view or Weekly Grid
        Expanded(
          child: _viewMode == _ScheduleViewMode.day
              ? _buildDayView(
                  context,
                  ref,
                  effectiveKey: effectiveKey,
                  columns: columns,
                  slots: slots,
                  todayIso: todayIso,
                  canManage: canManage,
                  isTeacher: isTeacher,
                  isTeacherUnified: isTeacherUnified,
                  userId: userId,
                )
              : Row(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // Fixed Hour Column
              SizedBox(
                width: timeColWidth,
                child: Column(
                  children: [
                    Container(
                      height: 46,
                      alignment: Alignment.center,
                      decoration: BoxDecoration(
                        color: colors.cardBg,
                        border: Border(
                          bottom: BorderSide(color: colors.cardBorder),
                          right: BorderSide(color: colors.cardBorder),
                        ),
                      ),
                      child: Text(
                        isCompactPhone ? 'H' : 'Heure',
                        style: TextStyle(
                          fontSize: isCompactPhone ? 10 : 11,
                          fontWeight: FontWeight.w700,
                          color: colors.mutedText,
                        ),
                      ),
                    ),
                    Expanded(
                      child: SingleChildScrollView(
                        controller: _vTimeCtrl,
                        child: Column(
                          children: List.generate(maxHour - minHour, (idx) {
                            final h = minHour + idx;
                            return Container(
                              height: hourHeight,
                              alignment: Alignment.topCenter,
                              padding: const EdgeInsets.only(top: 4),
                              decoration: BoxDecoration(
                                color: colors.cardBg,
                                border: Border(
                                  bottom: BorderSide(color: colors.cardBorder),
                                  right: BorderSide(color: colors.cardBorder),
                                ),
                              ),
                              child: Text(
                                isCompactPhone
                                    ? '${h.toString().padLeft(2, '0')}h'
                                    : '${h.toString().padLeft(2, '0')}:00',
                                style: TextStyle(
                                  fontSize: isCompactPhone ? 10 : 11,
                                  fontWeight: FontWeight.w700,
                                  color: colors.mutedText,
                                ),
                              ),
                            );
                          }),
                        ),
                      ),
                    ),
                  ],
                ),
              ),

              // Horizontally Scrollable Day Columns
              Expanded(
                child: SingleChildScrollView(
                  scrollDirection: Axis.horizontal,
                  child: SizedBox(
                    width: columns.length * dayColWidth,
                    child: Column(
                      children: [
                        // Day Column Headers
                        SizedBox(
                          height: 46,
                          child: Row(
                            children: columns.map((col) {
                              final isToday =
                                  _usesDates && col.dateIso == todayIso;
                              return Container(
                                width: dayColWidth,
                                alignment: Alignment.center,
                                decoration: BoxDecoration(
                                  color: isToday
                                      ? colors.tealDark.withValues(alpha: 0.12)
                                      : colors.cardBg,
                                  border: Border(
                                    bottom: BorderSide(
                                      color: isToday
                                          ? colors.tealDark
                                          : colors.cardBorder,
                                      width: isToday ? 2 : 1,
                                    ),
                                    right: BorderSide(color: colors.cardBorder),
                                  ),
                                ),
                                child: Column(
                                  mainAxisAlignment: MainAxisAlignment.center,
                                  children: [
                                    Text(
                                      _daysShort[col.dayOfWeek],
                                      style: TextStyle(
                                        fontSize: 12.5,
                                        fontWeight: FontWeight.w800,
                                        color:
                                            isToday ? colors.tealDark : null,
                                      ),
                                    ),
                                    if (_usesDates)
                                      Text(
                                        DateFormat('dd/MM').format(col.date),
                                        style: TextStyle(
                                          fontSize: 10.5,
                                          color: colors.mutedText,
                                        ),
                                      ),
                                  ],
                                ),
                              );
                            }).toList(),
                          ),
                        ),

                        // Day Columns Body (vertical scroll synced with time axis)
                        Expanded(
                          child: SingleChildScrollView(
                            controller: _vGridCtrl,
                            child: SizedBox(
                              height: totalHeight,
                              child: Row(
                                children: columns.map((col) {
                                  final isToday =
                                      _usesDates && col.dateIso == todayIso;
                                  return _buildDayColumnBody(
                                    context,
                                    ref,
                                    effectiveKey: effectiveKey,
                                    col: col,
                                    slots: slots,
                                    minHour: minHour,
                                    maxHour: maxHour,
                                    hourHeight: hourHeight,
                                    colWidth: dayColWidth,
                                    isToday: isToday,
                                    canManage: canManage,
                                    isTeacher: isTeacher,
                                    isTeacherUnified: isTeacherUnified,
                                    userId: userId,
                                  );
                                }).toList(),
                              ),
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }

  Widget _buildDayView(
    BuildContext context,
    WidgetRef ref, {
    required String effectiveKey,
    required List<_DayColumn> columns,
    required List<ScheduleSlotModel> slots,
    required String todayIso,
    required bool canManage,
    required bool isTeacher,
    required bool isTeacherUnified,
    required String userId,
  }) {
    final colors = context.appColors;
    final selectedDayOfWeek = _weekdayFromDate(_anchorDate);
    final selectedDateIso = DateFormat('yyyy-MM-dd').format(_anchorDate);

    final dayEntries = <({
      ScheduleSlotModel slot,
      CancellationModel? cancellation,
      bool isReplacement,
      String sortTime,
    })>[];

    for (final slot in slots) {
      if (slot.dayOfWeek == selectedDayOfWeek) {
        dayEntries.add((
          slot: slot,
          cancellation: slot.cancellationOn(selectedDateIso),
          isReplacement: false,
          sortTime: slot.startTime,
        ));
      }
      for (final c in slot.cancellations) {
        if (c.replacementDate == selectedDateIso) {
          dayEntries.add((
            slot: slot,
            cancellation: c,
            isReplacement: true,
            sortTime: c.replacementStartTime ?? slot.startTime,
          ));
        }
      }
    }
    dayEntries.sort((a, b) => a.sortTime.compareTo(b.sortTime));

    return Column(
      children: [
        Container(
          width: double.infinity,
          color: colors.cardBg,
          padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
          child: SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: columns.map((col) {
                final isSelected = col.dateIso == selectedDateIso;
                final isToday = col.dateIso == todayIso;
                return Padding(
                  padding: const EdgeInsetsDirectional.only(end: 8),
                  child: ChoiceChip(
                    label: Text(
                      '${_daysShort[col.dayOfWeek]} ${DateFormat('dd/MM').format(col.date)}',
                      style: TextStyle(
                        fontSize: 12,
                        fontWeight:
                            isSelected || isToday ? FontWeight.w700 : null,
                      ),
                    ),
                    selected: isSelected,
                    onSelected: (_) => setState(() => _anchorDate = col.date),
                  ),
                );
              }).toList(),
            ),
          ),
        ),
        const Divider(height: 1),
        Expanded(
          child: dayEntries.isEmpty
              ? Center(
                  child: Padding(
                    padding: const EdgeInsets.all(24),
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Icon(
                          Icons.event_available_outlined,
                          size: 48,
                          color: colors.mutedText.withValues(alpha: 0.45),
                        ),
                        const SizedBox(height: 12),
                        Text(
                          'Aucun cours prévu le ${_daysFull[selectedDayOfWeek]} ${DateFormat('d MMM', 'fr').format(_anchorDate)}',
                          style: TextStyle(
                            fontSize: 14,
                            color: colors.mutedText,
                          ),
                          textAlign: TextAlign.center,
                        ),
                      ],
                    ),
                  ),
                )
              : ListView.separated(
                  padding: const EdgeInsets.all(14),
                  itemCount: dayEntries.length,
                  separatorBuilder: (_, __) => const SizedBox(height: 10),
                  itemBuilder: (context, idx) {
                    final entry = dayEntries[idx];
                    final slot = entry.slot;
                    final cancellation = entry.cancellation;
                    final isReplacement = entry.isReplacement;
                    final isCancelled = !isReplacement && cancellation != null;
                    final palette = _resolvePalette(slot.courseName, slot.color);

                    final startStr = isReplacement
                        ? (cancellation?.replacementStartTime ?? slot.startTime)
                        : slot.startTime;
                    final endStr = isReplacement
                        ? (cancellation?.replacementEndTime ?? slot.endTime)
                        : slot.endTime;
                    final roomStr = isReplacement
                        ? (cancellation?.replacementRoom ?? slot.room)
                        : slot.room;
                    final metaParts = [
                      if (isTeacherUnified &&
                          slot.className != null &&
                          slot.className!.isNotEmpty)
                        slot.className!,
                      if (!isTeacherUnified &&
                          slot.teacherName != null &&
                          slot.teacherName!.isNotEmpty)
                        slot.teacherName!,
                      if (roomStr != null && roomStr.isNotEmpty) roomStr,
                    ];

                    final canCancelThis =
                        canManage || (isTeacher && slot.teacherId == userId);

                    return Material(
                      color: isCancelled
                          ? colors.dangerRed.withValues(alpha: 0.08)
                          : palette.bg,
                      borderRadius: BorderRadius.circular(14),
                      child: InkWell(
                        borderRadius: BorderRadius.circular(14),
                        onTap: () {
                          if (isReplacement) {
                            if (canCancelThis) {
                              _showCancelDialog(
                                context,
                                ref,
                                effectiveKey,
                                slot,
                                existingCancellation: cancellation,
                              );
                            } else {
                              _showReadOnlyDetails(context, slot, cancellation);
                            }
                          } else if (canManage) {
                            _showSlotOptions(
                              context,
                              ref,
                              effectiveKey,
                              slot,
                              cancellation,
                              selectedDateIso,
                            );
                          } else if (canCancelThis) {
                            _showCancelDialog(
                              context,
                              ref,
                              effectiveKey,
                              slot,
                              existingCancellation: cancellation,
                              initialDate: _anchorDate,
                            );
                          } else {
                            _showReadOnlyDetails(context, slot, cancellation);
                          }
                        },
                        child: Container(
                          padding: const EdgeInsets.all(14),
                          decoration: BoxDecoration(
                            borderRadius: BorderRadius.circular(14),
                            border: Border.all(
                              color: isCancelled
                                  ? colors.dangerRed
                                  : palette.border,
                              width: isReplacement ? 1.5 : 1,
                            ),
                          ),
                          child: Row(
                            children: [
                              Container(
                                width: 4,
                                height: 52,
                                decoration: BoxDecoration(
                                  color: isCancelled
                                      ? colors.dangerRed
                                      : palette.accent,
                                  borderRadius: BorderRadius.circular(4),
                                ),
                              ),
                              const SizedBox(width: 12),
                              SizedBox(
                                width: 58,
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(
                                      startStr,
                                      style: TextStyle(
                                        fontSize: 14,
                                        fontWeight: FontWeight.w800,
                                        color: isCancelled
                                            ? colors.dangerRed
                                            : palette.text,
                                      ),
                                    ),
                                    Text(
                                      endStr,
                                      style: TextStyle(
                                        fontSize: 12,
                                        color: (isCancelled
                                                ? colors.dangerRed
                                                : palette.text)
                                            .withValues(alpha: 0.72),
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                              const SizedBox(width: 10),
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Row(
                                      children: [
                                        Expanded(
                                          child: Text(
                                            slot.courseName,
                                            style: TextStyle(
                                              fontSize: 15,
                                              fontWeight: FontWeight.w800,
                                              color: isCancelled
                                                  ? colors.dangerRed
                                                  : palette.text,
                                              decoration: isCancelled
                                                  ? TextDecoration.lineThrough
                                                  : null,
                                            ),
                                          ),
                                        ),
                                        if (isCancelled || isReplacement)
                                          Container(
                                            padding: const EdgeInsets.symmetric(
                                                horizontal: 6, vertical: 2),
                                            decoration: BoxDecoration(
                                              color: isCancelled
                                                  ? colors.dangerRed
                                                  : palette.accent,
                                              borderRadius:
                                                  BorderRadius.circular(6),
                                            ),
                                            child: Text(
                                              isReplacement
                                                  ? 'REMPL.'
                                                  : 'ABSENT',
                                              style: const TextStyle(
                                                color: Colors.white,
                                                fontSize: 10,
                                                fontWeight: FontWeight.w800,
                                              ),
                                            ),
                                          ),
                                      ],
                                    ),
                                    if (metaParts.isNotEmpty) ...[
                                      const SizedBox(height: 4),
                                      Text(
                                        metaParts.join(' · '),
                                        style: TextStyle(
                                          fontSize: 12.5,
                                          color: (isCancelled
                                                  ? colors.dangerRed
                                                  : palette.text)
                                              .withValues(alpha: 0.8),
                                        ),
                                      ),
                                    ],
                                    if (isCancelled &&
                                        cancellation.hasReplacement) ...[
                                      const SizedBox(height: 4),
                                      Text(
                                        'Remplacé le ${cancellation.replacementDate} (${cancellation.replacementStartTime ?? slot.startTime})',
                                        style: TextStyle(
                                          fontSize: 11.5,
                                          fontWeight: FontWeight.w700,
                                          color: colors.successGreen,
                                        ),
                                      ),
                                    ],
                                  ],
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    );
                  },
                ),
        ),
      ],
    );
  }

  Widget _buildDayColumnBody(
    BuildContext context,
    WidgetRef ref, {
    required String effectiveKey,
    required _DayColumn col,
    required List<ScheduleSlotModel> slots,
    required int minHour,
    required int maxHour,
    required double hourHeight,
    required double colWidth,
    required bool isToday,
    required bool canManage,
    required bool isTeacher,
    required bool isTeacherUnified,
    required String userId,
  }) {
    final colors = context.appColors;
    final daySlots =
        slots.where((s) => s.dayOfWeek == col.dayOfWeek).toList();
    final replacements = <({ScheduleSlotModel slot, CancellationModel c})>[];
    if (_usesDates) {
      for (final s in slots) {
        for (final c in s.cancellations) {
          if (c.replacementDate == col.dateIso) {
            replacements.add((slot: s, c: c));
          }
        }
      }
    }

    return Container(
      width: colWidth,
      decoration: BoxDecoration(
        color: isToday ? colors.tealDark.withValues(alpha: 0.03) : null,
        border: Border(right: BorderSide(color: colors.cardBorder)),
      ),
      child: Stack(
        children: [
          Column(
            children: List.generate(maxHour - minHour, (_) {
              return Container(
                height: hourHeight,
                decoration: BoxDecoration(
                  border: Border(bottom: BorderSide(color: colors.cardBorder)),
                ),
              );
            }),
          ),
          ...daySlots.map((slot) {
            final startMin = _timeToMinutes(slot.startTime);
            final endMin = _timeToMinutes(slot.endTime);
            final top = ((startMin - minHour * 60) / 60.0) * hourHeight + 2;
            final height =
                (((endMin - startMin) / 60.0) * hourHeight - 4).clamp(44.0, 600.0);

            final cancellation =
                _usesDates ? slot.cancellationOn(col.dateIso) : null;
            final canCancelThis =
                canManage || (isTeacher && slot.teacherId == userId);

            return Positioned(
              top: top,
              left: 3,
              right: 3,
              height: height,
              child: _GridSlotCard(
                slot: slot,
                cancellation: cancellation,
                isReplacement: false,
                showClassName: isTeacherUnified,
                compact: colWidth < 95,
                onTap: () {
                  if (canManage) {
                    _showSlotOptions(
                      context,
                      ref,
                      effectiveKey,
                      slot,
                      cancellation,
                      col.dateIso,
                    );
                  } else if (canCancelThis) {
                    _showCancelDialog(
                      context,
                      ref,
                      effectiveKey,
                      slot,
                      existingCancellation: cancellation,
                      initialDate: col.date,
                    );
                  } else {
                    _showReadOnlyDetails(context, slot, cancellation);
                  }
                },
              ),
            );
          }),
          ...replacements.map((entry) {
            final repStart = entry.c.replacementStartTime ?? entry.slot.startTime;
            final repEnd = entry.c.replacementEndTime ?? entry.slot.endTime;
            final startMin = _timeToMinutes(repStart);
            final endMin = _timeToMinutes(repEnd);
            final top = ((startMin - minHour * 60) / 60.0) * hourHeight + 2;
            final height =
                (((endMin - startMin) / 60.0) * hourHeight - 4).clamp(44.0, 600.0);
            final canEditThis =
                canManage || (isTeacher && entry.slot.teacherId == userId);

            return Positioned(
              top: top,
              left: 3,
              right: 3,
              height: height,
              child: _GridSlotCard(
                slot: entry.slot,
                cancellation: entry.c,
                isReplacement: true,
                showClassName: isTeacherUnified,
                compact: colWidth < 95,
                onTap: () {
                  if (canEditThis) {
                    _showCancelDialog(
                      context,
                      ref,
                      effectiveKey,
                      entry.slot,
                      existingCancellation: entry.c,
                    );
                  } else {
                    _showReadOnlyDetails(context, entry.slot, entry.c);
                  }
                },
              ),
            );
          }),
        ],
      ),
    );
  }

  void _showSlotOptions(
    BuildContext context,
    WidgetRef ref,
    String effectiveKey,
    ScheduleSlotModel slot,
    CancellationModel? cancellation,
    String dateIso,
  ) {
    final colors = context.appColors;
    showModalBottomSheet(
      context: context,
      useSafeArea: true,
      shape: const RoundedRectangleBorder(
          borderRadius: BorderRadius.vertical(top: Radius.circular(20))),
      builder: (_) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            ListTile(
              leading: Icon(Icons.edit, color: colors.tealDark),
              title: const Text('Modifier le créneau'),
              onTap: () {
                Navigator.pop(context);
                _showSlotDialog(context, ref, effectiveKey, existing: slot);
              },
            ),
            ListTile(
              leading: Icon(Icons.event_busy, color: colors.warningAmber),
              title: Text(cancellation != null
                  ? 'Modifier l\'absence / le remplacement'
                  : 'Signaler une absence / remplacer'),
              onTap: () {
                Navigator.pop(context);
                _showCancelDialog(
                  context,
                  ref,
                  effectiveKey,
                  slot,
                  existingCancellation: cancellation,
                  initialDate: DateTime.tryParse(dateIso),
                );
              },
            ),
            ListTile(
              leading: Icon(Icons.delete, color: colors.dangerRed),
              title: const Text('Supprimer définitivement'),
              onTap: () {
                Navigator.pop(context);
                _confirmDelete(context, ref, effectiveKey, slot);
              },
            ),
          ],
        ),
      ),
    );
  }

  void _showReadOnlyDetails(
    BuildContext context,
    ScheduleSlotModel slot,
    CancellationModel? cancellation,
  ) {
    final palette = _resolvePalette(slot.courseName, slot.color);
    showModalBottomSheet(
      context: context,
      useSafeArea: true,
      shape: const RoundedRectangleBorder(
          borderRadius: BorderRadius.vertical(top: Radius.circular(20))),
      builder: (_) => Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Container(
                  width: 12,
                  height: 12,
                  decoration: BoxDecoration(
                      color: palette.accent, shape: BoxShape.circle),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    slot.courseName,
                    style: const TextStyle(
                        fontSize: 18, fontWeight: FontWeight.w800),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Text(
                '${_daysFull[slot.dayOfWeek]} · ${slot.startTime} – ${slot.endTime}'),
            if (slot.teacherName != null) Text('Professeur : ${slot.teacherName}'),
            if (slot.room != null) Text('Salle : ${slot.room}'),
            if (cancellation != null) ...[
              const SizedBox(height: 12),
              Text(
                'Séance du ${cancellation.cancelledDate} annulée'
                '${cancellation.reason != null ? " (${cancellation.reason})" : ""}',
                style: TextStyle(
                  color: context.appColors.dangerRed,
                  fontWeight: FontWeight.w700,
                ),
              ),
              if (cancellation.hasReplacement)
                Text(
                  'Remplacée le ${cancellation.replacementDate} de '
                  '${cancellation.replacementStartTime ?? slot.startTime} à '
                  '${cancellation.replacementEndTime ?? slot.endTime}'
                  '${cancellation.replacementRoom != null ? " (${cancellation.replacementRoom})" : ""}',
                  style: TextStyle(
                    color: context.appColors.successGreen,
                    fontWeight: FontWeight.w700,
                  ),
                ),
            ],
          ],
        ),
      ),
    );
  }

  void _showSlotDialog(
    BuildContext context,
    WidgetRef ref,
    String effectiveKey, {
    ScheduleSlotModel? existing,
  }) {
    showModalBottomSheet(
      context: context,
      useSafeArea: true,
      isScrollControlled: true,
      backgroundColor: Theme.of(context).colorScheme.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (_) => _SlotFormSheet(
        classId: effectiveKey,
        existing: existing,
      ),
    );
  }

  void _confirmDelete(
    BuildContext context,
    WidgetRef ref,
    String effectiveKey,
    ScheduleSlotModel slot,
  ) {
    final colors = context.appColors;
    showDialog(
      context: context,
      builder: (_) => AlertDialog(
        title: const Text('Supprimer ce créneau ?'),
        content: Text(
          'Le cours de ${slot.courseName} le ${slot.dayName} '
          '${slot.startTime}–${slot.endTime} sera supprimé.\n\n'
          'Les parents seront notifiés.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('Annuler'),
          ),
          TextButton(
            style: TextButton.styleFrom(foregroundColor: colors.dangerRed),
            onPressed: () {
              Navigator.pop(context);
              ref
                  .read(scheduleProvider(effectiveKey).notifier)
                  .deleteSlot(slot.id);
            },
            child: const Text('Supprimer'),
          ),
        ],
      ),
    );
  }

  void _showCancelDialog(
    BuildContext context,
    WidgetRef ref,
    String effectiveKey,
    ScheduleSlotModel slot, {
    CancellationModel? existingCancellation,
    DateTime? initialDate,
  }) {
    showModalBottomSheet(
      context: context,
      useSafeArea: true,
      isScrollControlled: true,
      backgroundColor: Theme.of(context).colorScheme.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (_) => _CancelSessionSheet(
        slot: slot,
        classId: effectiveKey,
        existingCancellation: existingCancellation,
        initialDate: initialDate,
      ),
    );
  }
}

class _GridSlotCard extends StatelessWidget {
  final ScheduleSlotModel slot;
  final CancellationModel? cancellation;
  final bool isReplacement;
  final bool showClassName;
  final bool compact;
  final VoidCallback onTap;

  const _GridSlotCard({
    required this.slot,
    required this.cancellation,
    required this.isReplacement,
    this.showClassName = false,
    this.compact = false,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final palette = _resolvePalette(slot.courseName, slot.color);
    final isCancelled = !isReplacement && cancellation != null;

    final startStr = isReplacement
        ? (cancellation?.replacementStartTime ?? slot.startTime)
        : slot.startTime;
    final endStr = isReplacement
        ? (cancellation?.replacementEndTime ?? slot.endTime)
        : slot.endTime;
    final roomStr = isReplacement
        ? (cancellation?.replacementRoom ?? slot.room)
        : slot.room;

    final bg = isCancelled
        ? colors.dangerRed.withValues(alpha: 0.08)
        : palette.bg;
    final border = isCancelled ? colors.dangerRed : palette.border;
    final accent = isCancelled ? colors.dangerRed : palette.accent;
    final textColor = isCancelled ? colors.dangerRed : palette.text;

    return Material(
      color: bg,
      borderRadius: BorderRadius.circular(8),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(8),
        child: Container(
          padding: EdgeInsets.symmetric(
            horizontal: compact ? 3 : 6,
            vertical: compact ? 2 : 5,
          ),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(compact ? 6 : 8),
            border: Border.all(color: border, width: isReplacement ? 1.5 : 1),
          ),
          child: Row(
            children: [
              Container(
                width: compact ? 2.5 : 3.5,
                decoration: BoxDecoration(
                  color: accent,
                  borderRadius: BorderRadius.circular(2),
                ),
              ),
              SizedBox(width: compact ? 3 : 5),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Row(
                      children: [
                        Expanded(
                          child: Text(
                            compact ? startStr : '$startStr–$endStr',
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: TextStyle(
                              fontSize: compact ? 8.5 : 10,
                              fontWeight: FontWeight.w700,
                              color: textColor.withValues(alpha: 0.85),
                            ),
                          ),
                        ),
                        if (isCancelled || isReplacement)
                          Container(
                            padding: const EdgeInsets.symmetric(
                                horizontal: 3, vertical: 1),
                            decoration: BoxDecoration(
                              color: accent,
                              borderRadius: BorderRadius.circular(4),
                            ),
                            child: Text(
                              compact
                                  ? (isReplacement ? 'R' : 'A')
                                  : (isReplacement ? 'REMPL.' : 'ABSENT'),
                              style: const TextStyle(
                                color: Colors.white,
                                fontSize: 8,
                                fontWeight: FontWeight.w800,
                              ),
                            ),
                          ),
                      ],
                    ),
                    Text(
                      slot.courseName,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        fontSize: compact ? 9.5 : 11.5,
                        fontWeight: FontWeight.w800,
                        color: textColor,
                        height: compact ? 1.1 : null,
                        decoration:
                            isCancelled ? TextDecoration.lineThrough : null,
                      ),
                    ),
                    if (isCancelled && (cancellation?.hasReplacement ?? false))
                      Text(
                        '→ ${cancellation!.replacementDate}',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                          fontSize: compact ? 8.5 : 10,
                          fontWeight: FontWeight.w700,
                          color: colors.successGreen,
                        ),
                      )
                    else if (isReplacement && cancellation != null)
                      Text(
                        'Rempl. ${cancellation!.cancelledDate}',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                          fontSize: compact ? 8.5 : 10,
                          color: textColor.withValues(alpha: 0.85),
                        ),
                      )
                    else if (roomStr != null ||
                        (showClassName ? slot.className : slot.teacherName) !=
                            null)
                      Text(
                        [
                          showClassName ? slot.className : slot.teacherName,
                          roomStr,
                        ]
                            .where((e) => e != null && e.isNotEmpty)
                            .join(' · '),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                          fontSize: compact ? 8.5 : 10,
                          color: textColor.withValues(alpha: 0.8),
                        ),
                      ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

// ── Absence & Replacement Bottom Sheet ────────────────────────────────────────

class _CancelSessionSheet extends ConsumerStatefulWidget {
  final ScheduleSlotModel slot;
  final String classId;
  final CancellationModel? existingCancellation;
  final DateTime? initialDate;

  const _CancelSessionSheet({
    required this.slot,
    required this.classId,
    this.existingCancellation,
    this.initialDate,
  });

  @override
  ConsumerState<_CancelSessionSheet> createState() =>
      _CancelSessionSheetState();
}

class _CancelSessionSheetState extends ConsumerState<_CancelSessionSheet> {
  final _reasonCtrl = TextEditingController();
  final _repRoomCtrl = TextEditingController();
  late DateTime _selectedDate;
  late bool _hasReplacement;
  DateTime? _replacementDate;
  late TimeOfDay _repStart;
  late TimeOfDay _repEnd;
  bool _isSending = false;

  TimeOfDay _parseTod(String hhmm) {
    final p = hhmm.split(':');
    return TimeOfDay(
      hour: int.tryParse(p[0]) ?? 8,
      minute: int.tryParse(p.length > 1 ? p[1] : '0') ?? 0,
    );
  }

  String _fmtTod(TimeOfDay t) =>
      '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';

  @override
  void initState() {
    super.initState();
    final existing = widget.existingCancellation;
    if (existing != null) {
      _selectedDate = DateTime.tryParse(existing.cancelledDate) ?? DateTime.now();
      _reasonCtrl.text = existing.reason ?? '';
      _hasReplacement = existing.hasReplacement;
      _replacementDate = existing.replacementDate != null
          ? DateTime.tryParse(existing.replacementDate!)
          : null;
      _repStart =
          _parseTod(existing.replacementStartTime ?? widget.slot.startTime);
      _repEnd = _parseTod(existing.replacementEndTime ?? widget.slot.endTime);
      _repRoomCtrl.text = existing.replacementRoom ?? widget.slot.room ?? '';
    } else {
      final now = DateTime.now();
      final delta = (widget.slot.dayOfWeek - _weekdayFromDate(now) + 7) % 7;
      _selectedDate = widget.initialDate ?? now.add(Duration(days: delta));
      _hasReplacement = true;
      _replacementDate = _selectedDate.add(const Duration(days: 2));
      _repStart = _parseTod(widget.slot.startTime);
      _repEnd = _parseTod(widget.slot.endTime);
      _repRoomCtrl.text = widget.slot.room ?? '';
    }
  }

  @override
  void dispose() {
    _reasonCtrl.dispose();
    _repRoomCtrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    final colorScheme = Theme.of(context).colorScheme;
    final isEdit = widget.existingCancellation != null;
    final locale = Localizations.localeOf(context);

    return Padding(
      padding: EdgeInsetsDirectional.only(
        start: 20,
        end: 20,
        top: 20,
        bottom: MediaQuery.of(context).viewInsets.bottom + 20,
      ),
      child: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              isEdit
                  ? 'Modifier l\'absence / remplacement'
                  : 'Signaler une absence / remplacer',
              style:
                  const TextStyle(fontSize: 18, fontWeight: FontWeight.w700),
            ),
            Text(
              '${widget.slot.courseName} — ${widget.slot.dayName} '
              '${widget.slot.startTime}–${widget.slot.endTime}',
              style: TextStyle(color: colors.mutedText, fontSize: 13),
            ),
            const SizedBox(height: 16),

            // Absence date picker
            InkWell(
              borderRadius: BorderRadius.circular(12),
              onTap: isEdit ? null : _pickAbsenceDate,
              child: Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                decoration: BoxDecoration(
                  border: Border.all(color: colors.cardBorder),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Row(
                  children: [
                    Icon(Icons.calendar_today, size: 18, color: colors.tealDark),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Text(
                        DateFormat('EEEE d MMMM yyyy', locale.toLanguageTag())
                            .format(_selectedDate),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: const TextStyle(fontWeight: FontWeight.w500),
                      ),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 12),

            TextField(
              controller: _reasonCtrl,
              maxLines: 2,
              decoration: InputDecoration(
                hintText: 'Motif (optionnel : maladie, formation...)',
                border:
                    OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
                contentPadding:
                    const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
              ),
            ),
            const SizedBox(height: 12),

            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              title: const Text(
                'Choisir une date de remplacement',
                style: TextStyle(fontWeight: FontWeight.w600, fontSize: 14),
              ),
              subtitle: const Text(
                'Affiche une séance de rattrapage dans le planning',
                style: TextStyle(fontSize: 12),
              ),
              value: _hasReplacement,
              onChanged: (v) => setState(() => _hasReplacement = v),
            ),

            if (_hasReplacement) ...[
              InkWell(
                borderRadius: BorderRadius.circular(12),
                onTap: _pickReplacementDate,
                child: Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                  decoration: BoxDecoration(
                    border: Border.all(color: colors.cardBorder),
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: Row(
                    children: [
                      Icon(Icons.event_available,
                          size: 18, color: colors.tealDark),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Text(
                          _replacementDate != null
                              ? 'Remplacement : ${DateFormat('EEEE d MMM yyyy', locale.toLanguageTag()).format(_replacementDate!)}'
                              : 'Choisir la date de remplacement',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(fontWeight: FontWeight.w600),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 10),
              Row(
                children: [
                  Expanded(
                    child: OutlinedButton.icon(
                      icon: const Icon(Icons.access_time, size: 16),
                      label: Text('Début ${_fmtTod(_repStart)}'),
                      onPressed: () async {
                        final picked = await showTimePicker(
                            context: context, initialTime: _repStart);
                        if (picked != null) setState(() => _repStart = picked);
                      },
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: OutlinedButton.icon(
                      icon: const Icon(Icons.access_time, size: 16),
                      label: Text('Fin ${_fmtTod(_repEnd)}'),
                      onPressed: () async {
                        final picked = await showTimePicker(
                            context: context, initialTime: _repEnd);
                        if (picked != null) setState(() => _repEnd = picked);
                      },
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 10),
              TextField(
                controller: _repRoomCtrl,
                decoration: InputDecoration(
                  hintText: 'Salle de remplacement (optionnel)',
                  border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(12)),
                  contentPadding:
                      const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                ),
              ),
            ],

            const SizedBox(height: 16),
            if (isEdit) ...[
              SizedBox(
                width: double.infinity,
                child: OutlinedButton.icon(
                  icon: const Icon(Icons.restore),
                  label: const Text('Rétablir la séance'),
                  onPressed: _isSending ? null : _restore,
                ),
              ),
              const SizedBox(height: 8),
            ],
            SizedBox(
              width: double.infinity,
              height: 48,
              child: ElevatedButton(
                style: ElevatedButton.styleFrom(
                  backgroundColor:
                      _hasReplacement ? colors.tealDark : colors.dangerRed,
                  shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(12)),
                ),
                onPressed: _isSending ? null : _submit,
                child: _isSending
                    ? SizedBox(
                        width: 20,
                        height: 20,
                        child: CircularProgressIndicator(
                            color: colorScheme.onPrimary, strokeWidth: 2),
                      )
                    : Text(
                        isEdit
                            ? 'Enregistrer les modifications'
                            : _hasReplacement
                                ? 'Enregistrer absence & remplacement'
                                : 'Annuler cette séance',
                        style: TextStyle(
                            color: colorScheme.onPrimary,
                            fontWeight: FontWeight.w600),
                      ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _pickAbsenceDate() async {
    final picked = await showDatePicker(
      context: context,
      initialDate: _selectedDate,
      firstDate: DateTime.now().subtract(const Duration(days: 30)),
      lastDate: DateTime.now().add(const Duration(days: 120)),
      locale: Localizations.localeOf(context),
    );
    if (picked != null) setState(() => _selectedDate = picked);
  }

  Future<void> _pickReplacementDate() async {
    final picked = await showDatePicker(
      context: context,
      initialDate: _replacementDate ?? _selectedDate.add(const Duration(days: 2)),
      firstDate: DateTime.now().subtract(const Duration(days: 7)),
      lastDate: DateTime.now().add(const Duration(days: 180)),
      locale: Localizations.localeOf(context),
    );
    if (picked != null) setState(() => _replacementDate = picked);
  }

  Future<void> _restore() async {
    final existing = widget.existingCancellation;
    if (existing == null) return;
    setState(() => _isSending = true);
    final ok = await ref
        .read(scheduleProvider(widget.classId).notifier)
        .deleteCancellation(
          slotId: widget.slot.id,
          cancellationId: existing.id,
        );
    setState(() => _isSending = false);
    if (mounted && ok) Navigator.pop(context);
  }

  Future<void> _submit() async {
    if (_hasReplacement && _replacementDate == null) return;
    setState(() => _isSending = true);
    final notifier = ref.read(scheduleProvider(widget.classId).notifier);
    final dateStr = DateFormat('yyyy-MM-dd').format(_selectedDate);
    final repDateStr = _hasReplacement && _replacementDate != null
        ? DateFormat('yyyy-MM-dd').format(_replacementDate!)
        : null;
    final reason =
        _reasonCtrl.text.trim().isEmpty ? null : _reasonCtrl.text.trim();
    final repRoom =
        _repRoomCtrl.text.trim().isEmpty ? null : _repRoomCtrl.text.trim();

    bool ok;
    if (widget.existingCancellation != null) {
      ok = await notifier.updateCancellation(
        slotId: widget.slot.id,
        cancellationId: widget.existingCancellation!.id,
        reason: reason,
        replacementDate: repDateStr,
        replacementStartTime: _hasReplacement ? _fmtTod(_repStart) : null,
        replacementEndTime: _hasReplacement ? _fmtTod(_repEnd) : null,
        replacementRoom: _hasReplacement ? repRoom : null,
        clearReplacement: !_hasReplacement,
      );
    } else {
      ok = await notifier.cancelSession(
        slotId: widget.slot.id,
        cancelledDate: dateStr,
        reason: reason,
        replacementDate: repDateStr,
        replacementStartTime: _hasReplacement ? _fmtTod(_repStart) : null,
        replacementEndTime: _hasReplacement ? _fmtTod(_repEnd) : null,
        replacementRoom: _hasReplacement ? repRoom : null,
      );
    }

    setState(() => _isSending = false);
    if (mounted && ok) Navigator.pop(context);
  }
}

// ── Slot Form Sheet (create / edit) ──────────────────────────────────────────

class _SlotFormSheet extends ConsumerStatefulWidget {
  final String classId;
  final ScheduleSlotModel? existing;
  const _SlotFormSheet({required this.classId, this.existing});

  @override
  ConsumerState<_SlotFormSheet> createState() => _SlotFormSheetState();
}

class _SlotFormSheetState extends ConsumerState<_SlotFormSheet> {
  final _roomCtrl = TextEditingController();
  String? _selectedCourseName;
  String? _selectedTeacherId;
  String _selectedColor = 'teal';
  int _day = 6;
  TimeOfDay _start = const TimeOfDay(hour: 8, minute: 0);
  TimeOfDay _end = const TimeOfDay(hour: 9, minute: 0);
  bool _isSending = false;

  static const _days = [
    'Lundi',
    'Mardi',
    'Mercredi',
    'Jeudi',
    'Vendredi',
    'Samedi',
    'Dimanche',
  ];

  @override
  void initState() {
    super.initState();
    final s = widget.existing;
    if (s != null) {
      _selectedCourseName = s.courseName;
      _selectedTeacherId = s.teacherId;
      _selectedColor = s.color ?? _resolvePalette(s.courseName, null).key;
      _roomCtrl.text = s.room ?? '';
      _day = s.dayOfWeek;
      final sp = s.startTime.split(':');
      final ep = s.endTime.split(':');
      _start = TimeOfDay(hour: int.parse(sp[0]), minute: int.parse(sp[1]));
      _end = TimeOfDay(hour: int.parse(ep[0]), minute: int.parse(ep[1]));
    }
  }

  @override
  void dispose() {
    _roomCtrl.dispose();
    super.dispose();
  }

  String _fmt(TimeOfDay t) =>
      '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';

  @override
  Widget build(BuildContext context) {
    final isEdit = widget.existing != null;
    final coursesAsync = ref.watch(schoolCoursesProvider);
    final teachersAsync = ref.watch(schoolTeachersProvider);
    final colors = context.appColors;
    final colorScheme = Theme.of(context).colorScheme;

    return Padding(
      padding: EdgeInsetsDirectional.only(
        start: 20,
        end: 20,
        top: 24,
        bottom: MediaQuery.of(context).viewInsets.bottom + 24,
      ),
      child: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Container(
                  padding: const EdgeInsets.all(8),
                  decoration: BoxDecoration(
                      color: colors.tealDark.withValues(alpha: 0.1),
                      borderRadius: BorderRadius.circular(10)),
                  child: Icon(Icons.schedule, color: colors.tealDark, size: 20),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Text(
                    isEdit ? 'Modifier le créneau' : 'Nouveau créneau',
                    style: const TextStyle(
                        fontSize: 18, fontWeight: FontWeight.w700),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 20),

            coursesAsync.when(
              loading: () => const LinearProgressIndicator(),
              error: (_, __) => const Text('Erreur matières'),
              data: (courses) => DropdownButtonFormField<String>(
                initialValue: _selectedCourseName,
                isExpanded: true,
                decoration: InputDecoration(
                  labelText: 'Matière *',
                  prefixIcon: const Icon(Icons.menu_book_outlined),
                  border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(12)),
                  contentPadding:
                      const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
                ),
                items: courses
                    .map((c) => DropdownMenuItem(
                        value: c.name,
                        child: Text(c.name, overflow: TextOverflow.ellipsis)))
                    .toList(),
                onChanged: (v) => setState(() {
                  _selectedCourseName = v;
                  if (v != null && widget.existing == null) {
                    _selectedColor = _resolvePalette(v, null).key;
                  }
                }),
              ),
            ),
            const SizedBox(height: 12),

            teachersAsync.when(
              loading: () => const LinearProgressIndicator(),
              error: (_, __) => const Text('Erreur professeurs'),
              data: (teachers) => teachers.isEmpty
                  ? Container(
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        color: colors.warningAmber.withValues(alpha: 0.10),
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(
                          color: colors.warningAmber.withValues(alpha: 0.30),
                        ),
                      ),
                      child: Row(children: [
                        Icon(Icons.warning_amber,
                            color: colors.warningAmber, size: 18),
                        const SizedBox(width: 8),
                        Expanded(
                            child: Text(
                                'Aucun professeur. Créez-en un d\'abord.',
                                style: TextStyle(
                                    color: colors.warningAmber, fontSize: 13))),
                      ]),
                    )
                  : DropdownButtonFormField<String>(
                      initialValue: _selectedTeacherId,
                      isExpanded: true,
                      decoration: InputDecoration(
                        labelText: 'Professeur *',
                        prefixIcon: const Icon(Icons.person_outlined),
                        border: OutlineInputBorder(
                            borderRadius: BorderRadius.circular(12)),
                        contentPadding: const EdgeInsets.symmetric(
                            horizontal: 14, vertical: 12),
                      ),
                      items: teachers
                          .map((t) => DropdownMenuItem(
                              value: t.id,
                              child: Text(t.fullName,
                                  overflow: TextOverflow.ellipsis)))
                          .toList(),
                      onChanged: (v) => setState(() => _selectedTeacherId = v),
                    ),
            ),
            const SizedBox(height: 12),

            TextField(
              controller: _roomCtrl,
              decoration: InputDecoration(
                hintText: 'Salle (optionnel)',
                prefixIcon: const Icon(Icons.room_outlined, size: 20),
                border:
                    OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
                contentPadding:
                    const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
              ),
            ),
            const SizedBox(height: 12),

            DropdownButtonFormField<int>(
              initialValue: _day,
              decoration: InputDecoration(
                labelText: 'Jour *',
                prefixIcon: const Icon(Icons.calendar_today_outlined),
                border:
                    OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
                contentPadding:
                    const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
              ),
              items: [6, 0, 1, 2, 3, 4, 5]
                  .map((i) => DropdownMenuItem(value: i, child: Text(_days[i])))
                  .toList(),
              onChanged: (v) => setState(() => _day = v ?? 6),
            ),
            const SizedBox(height: 12),

            Row(
              children: [
                Expanded(
                    child: _timeTile(
                        'Début', _start, (t) => setState(() => _start = t))),
                const SizedBox(width: 10),
                Expanded(
                    child: _timeTile(
                        'Fin', _end, (t) => setState(() => _end = t))),
              ],
            ),
            const SizedBox(height: 14),

            const Text('Couleur',
                style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: _slotPalettes.map((palette) {
                final active = _selectedColor == palette.key;
                return GestureDetector(
                  onTap: () => setState(() => _selectedColor = palette.key),
                  child: Container(
                    width: 28,
                    height: 28,
                    decoration: BoxDecoration(
                      color: palette.accent,
                      shape: BoxShape.circle,
                      border: Border.all(
                        color: active ? Colors.black : Colors.white,
                        width: active ? 2.5 : 1.5,
                      ),
                    ),
                  ),
                );
              }).toList(),
            ),

            const SizedBox(height: 18),
            SizedBox(
              width: double.infinity,
              height: 50,
              child: FilledButton.icon(
                style: FilledButton.styleFrom(
                  backgroundColor: colors.tealDark,
                  shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(12)),
                ),
                onPressed: (_isSending ||
                        _selectedCourseName == null ||
                        _selectedTeacherId == null)
                    ? null
                    : _submit,
                icon: _isSending
                    ? SizedBox(
                        width: 18,
                        height: 18,
                        child: CircularProgressIndicator(
                            color: colorScheme.onPrimary, strokeWidth: 2))
                    : Icon(isEdit
                        ? Icons.save_outlined
                        : Icons.add_circle_outline),
                label: Text(
                  isEdit ? 'Enregistrer' : 'Ajouter ce créneau',
                  style: const TextStyle(fontWeight: FontWeight.w600),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _timeTile(
      String label, TimeOfDay time, ValueChanged<TimeOfDay> onPick) {
    final colors = context.appColors;
    return InkWell(
      borderRadius: BorderRadius.circular(12),
      onTap: () async {
        final picked =
            await showTimePicker(context: context, initialTime: time);
        if (picked != null) onPick(picked);
      },
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 14),
        decoration: BoxDecoration(
          border: Border.all(color: colors.cardBorder),
          borderRadius: BorderRadius.circular(12),
        ),
        child: Row(
          children: [
            Icon(Icons.access_time, size: 18, color: colors.tealDark),
            const SizedBox(width: 8),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(label,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(fontSize: 11, color: colors.mutedText)),
                  Text(_fmt(time),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                          fontWeight: FontWeight.w700, fontSize: 15)),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _submit() async {
    if (_selectedCourseName == null || _selectedTeacherId == null) return;
    setState(() => _isSending = true);
    bool ok;
    final notifier = ref.read(scheduleProvider(widget.classId).notifier);
    if (widget.existing != null) {
      ok = await notifier.updateSlot(
        widget.existing!.id,
        courseName: _selectedCourseName!,
        teacherId: _selectedTeacherId!,
        dayOfWeek: _day,
        startTime: _fmt(_start),
        endTime: _fmt(_end),
        room: _roomCtrl.text.trim().isEmpty ? null : _roomCtrl.text.trim(),
        color: _selectedColor,
      );
    } else {
      ok = await notifier.createSlot(
        courseName: _selectedCourseName!,
        teacherId: _selectedTeacherId!,
        dayOfWeek: _day,
        startTime: _fmt(_start),
        endTime: _fmt(_end),
        room: _roomCtrl.text.trim().isEmpty ? null : _roomCtrl.text.trim(),
        color: _selectedColor,
      );
    }
    setState(() => _isSending = false);
    if (mounted && ok) Navigator.pop(context);
  }
}
