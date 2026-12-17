import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../../../../core/theme/app_theme.dart';
import '../../../../core/widgets/app_drawer.dart';
import '../../../auth/presentation/providers/auth_provider.dart';
import '../../../class/data/models/class_model.dart';
import '../../../class/data/repositories/class_repository.dart';
import '../../data/models/schedule_slot_model.dart';
import '../../data/repositories/schedule_repository.dart';

enum _ScheduleViewMode { day, week }

class ScheduleScreen extends ConsumerStatefulWidget {
  final String? classId;
  final String? className;

  const ScheduleScreen({super.key, this.classId, this.className});

  @override
  ConsumerState<ScheduleScreen> createState() => _ScheduleScreenState();
}

class _ScheduleScreenState extends ConsumerState<ScheduleScreen> {
  _ScheduleViewMode _viewMode = _ScheduleViewMode.day;
  int _selectedDay = DateTime.now().weekday % 7;
  bool _loading = true;
  String? _error;
  List<ScheduleSlotModel> _slots = [];
  List<ClassModel> _parentClasses = [];
  String? _selectedClassId;

  @override
  void initState() {
    super.initState();
    Future.microtask(_load);
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final user = ref.read(authNotifierProvider).valueOrNull;
      if (user == null) {
        setState(() => _loading = false);
        return;
      }

      if (widget.classId != null) {
        _selectedClassId = widget.classId;
        final slots = await ref
            .read(scheduleRepositoryProvider)
            .getClassSchedule(widget.classId!);
        if (!mounted) return;
        setState(() {
          _slots = slots;
          _loading = false;
        });
      } else if (user.isTeacher) {
        final slots =
            await ref.read(scheduleRepositoryProvider).getMyTeacherSchedule();
        if (!mounted) return;
        setState(() {
          _slots = slots;
          _loading = false;
        });
      } else {
        final classes =
            await ref.read(classRepositoryProvider).getClassesForUser().first;
        if (!mounted) return;
        _parentClasses = classes;
        if (classes.isEmpty) {
          setState(() {
            _slots = [];
            _loading = false;
          });
          return;
        }
        _selectedClassId ??= classes.first.id;
        final slots = await ref
            .read(scheduleRepositoryProvider)
            .getClassSchedule(_selectedClassId!);
        if (!mounted) return;
        setState(() {
          _slots = slots;
          _loading = false;
        });
      }
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e.toString();
        _loading = false;
      });
    }
  }

  Future<void> _selectClass(String classId) async {
    setState(() {
      _selectedClassId = classId;
      _loading = true;
      _error = null;
    });
    try {
      final slots =
          await ref.read(scheduleRepositoryProvider).getClassSchedule(classId);
      if (!mounted) return;
      setState(() {
        _slots = slots;
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e.toString();
        _loading = false;
      });
    }
  }

  String _dayLabel(BuildContext context, int day) {
    final lang = Localizations.localeOf(context).languageCode;
    const ar = [
      'الأحد',
      'الإثنين',
      'الثلاثاء',
      'الأربعاء',
      'الخميس',
      'الجمعة',
      'السبت'
    ];
    const fr = [
      'Dimanche',
      'Lundi',
      'Mardi',
      'Mercredi',
      'Jeudi',
      'Vendredi',
      'Samedi'
    ];
    const en = [
      'Sunday',
      'Monday',
      'Tuesday',
      'Wednesday',
      'Thursday',
      'Friday',
      'Saturday'
    ];
    final idx = day.clamp(0, 6);
    if (lang == 'ar') return ar[idx];
    if (lang == 'en') return en[idx];
    return fr[idx];
  }

  String _t(String ar, String fr, String en) {
    final lang = Localizations.localeOf(context).languageCode;
    if (lang == 'ar') return ar;
    if (lang == 'en') return en;
    return fr;
  }

  @override
  Widget build(BuildContext context) {
    final user = ref.watch(authNotifierProvider).valueOrNull;
    final colors = context.appColors;

    return Scaffold(
      drawer: user != null ? AppDrawer(user: user) : null,
      appBar: AppBar(
        title: Text(_t('الجدول الزمني', 'Planning', 'Schedule')),
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh),
            onPressed: _load,
          ),
        ],
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
            child: Row(
              children: [
                Expanded(
                  child: SegmentedButton<_ScheduleViewMode>(
                    segments: [
                      ButtonSegment(
                        value: _ScheduleViewMode.day,
                        label: Text(_t('يومي', 'Jour', 'Day')),
                        icon: const Icon(Icons.today_outlined),
                      ),
                      ButtonSegment(
                        value: _ScheduleViewMode.week,
                        label: Text(_t('أسبوعي', 'Semaine', 'Week')),
                        icon: const Icon(Icons.view_week_outlined),
                      ),
                    ],
                    selected: {_viewMode},
                    onSelectionChanged: (s) {
                      setState(() => _viewMode = s.first);
                    },
                  ),
                ),
              ],
            ),
          ),
          if (user != null && !user.isTeacher && _parentClasses.length > 1)
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
              child: DropdownButtonFormField<String>(
                value: _selectedClassId,
                decoration: InputDecoration(
                  labelText: _t('القسم', 'Classe', 'Class'),
                  border: const OutlineInputBorder(),
                  contentPadding:
                      const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
                ),
                items: _parentClasses
                    .map((c) => DropdownMenuItem(
                          value: c.id,
                          child: Text(c.name),
                        ))
                    .toList(),
                onChanged: (val) {
                  if (val != null) _selectClass(val);
                },
              ),
            ),
          if (_viewMode == _ScheduleViewMode.day)
            SizedBox(
              height: 46,
              child: ListView.separated(
                scrollDirection: Axis.horizontal,
                padding: const EdgeInsets.symmetric(horizontal: 16),
                itemCount: 7,
                separatorBuilder: (_, __) => const SizedBox(width: 8),
                itemBuilder: (context, idx) {
                  final selected = _selectedDay == idx;
                  return ChoiceChip(
                    label: Text(_dayLabel(context, idx)),
                    selected: selected,
                    onSelected: (_) => setState(() => _selectedDay = idx),
                  );
                },
              ),
            ),
          const SizedBox(height: 8),
          Expanded(
            child: _loading
                ? const Center(child: CircularProgressIndicator())
                : _error != null
                    ? Center(
                        child: Padding(
                          padding: const EdgeInsets.all(24),
                          child: Column(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Icon(Icons.error_outline,
                                  size: 42, color: colors.dangerRed),
                              const SizedBox(height: 12),
                              Text(_error!, textAlign: TextAlign.center),
                              const SizedBox(height: 12),
                              ElevatedButton(
                                onPressed: _load,
                                child: Text(
                                    _t('إعادة المحاولة', 'Réessayer', 'Retry')),
                              ),
                            ],
                          ),
                        ),
                      )
                    : _viewMode == _ScheduleViewMode.day
                        ? _buildDayView(context)
                        : _buildWeekView(context),
          ),
        ],
      ),
    );
  }

  Widget _buildDayView(BuildContext context) {
    final daySlots = _slots.where((s) => s.dayOfWeek == _selectedDay).toList()
      ..sort((a, b) => a.startTime.compareTo(b.startTime));

    if (daySlots.isEmpty) {
      return Center(
        child: Text(_t('لا توجد حصص لهذا اليوم',
            'Aucun cours prévu ce jour', 'No classes scheduled for this day')),
      );
    }

    return ListView.separated(
      padding: const EdgeInsets.all(16),
      itemCount: daySlots.length,
      separatorBuilder: (_, __) => const SizedBox(height: 10),
      itemBuilder: (context, i) => _SlotCard(slot: daySlots[i]),
    );
  }

  Widget _buildWeekView(BuildContext context) {
    if (_slots.isEmpty) {
      return Center(
        child: Text(_t('لا توجد حصص هذا الأسبوع',
            'Aucun cours prévu cette semaine', 'No classes scheduled this week')),
      );
    }

    final daysWithSlots = <int>[];
    for (int d = 0; d < 7; d++) {
      if (_slots.any((s) => s.dayOfWeek == d)) {
        daysWithSlots.add(d);
      }
    }

    return ListView.builder(
      padding: const EdgeInsets.all(16),
      itemCount: daysWithSlots.length,
      itemBuilder: (context, idx) {
        final day = daysWithSlots[idx];
        final daySlots = _slots.where((s) => s.dayOfWeek == day).toList()
          ..sort((a, b) => a.startTime.compareTo(b.startTime));
        return Padding(
          padding: const EdgeInsets.only(bottom: 16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                _dayLabel(context, day),
                style: Theme.of(context)
                    .textTheme
                    .titleMedium
                    ?.copyWith(fontWeight: FontWeight.w700),
              ),
              const SizedBox(height: 8),
              ...daySlots.map((s) => Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: _SlotCard(slot: s),
                  )),
            ],
          ),
        );
      },
    );
  }
}

class _SlotCard extends StatelessWidget {
  final ScheduleSlotModel slot;

  const _SlotCard({required this.slot});

  @override
  Widget build(BuildContext context) {
    final colors = context.appColors;
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: colors.cardBg,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: colors.cardBorder),
      ),
      child: Row(
        children: [
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
            decoration: BoxDecoration(
              color: colors.tealLight,
              borderRadius: BorderRadius.circular(10),
            ),
            child: Column(
              children: [
                Text(
                  slot.startTime,
                  style: TextStyle(
                    color: colors.tealAccent,
                    fontWeight: FontWeight.w700,
                    fontSize: 13,
                  ),
                ),
                Text(
                  slot.endTime,
                  style: TextStyle(
                    color: colors.subtitleText,
                    fontSize: 11,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  slot.courseName,
                  style: const TextStyle(
                    fontWeight: FontWeight.w700,
                    fontSize: 15,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  [
                    if (slot.className != null && slot.className!.isNotEmpty)
                      slot.className!,
                    if (slot.teacherName != null &&
                        slot.teacherName!.isNotEmpty)
                      slot.teacherName!,
                    if (slot.room != null && slot.room!.isNotEmpty)
                      slot.room!,
                  ].join(' • '),
                  style: TextStyle(
                    color: colors.subtitleText,
                    fontSize: 12,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
