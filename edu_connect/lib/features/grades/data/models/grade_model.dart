class GradeModel {
  final String id;
  final String classId;
  final String studentId;
  final String studentName;
  final String? courseId;
  final String subject;
  final String? gradeType;
  final double value;
  final double maxValue;
  final double coefficient;
  final double? normalizedScore;
  final DateTime date;
  final String? comment;
  final bool isApproved;
  final String? approvedBy;
  final DateTime? approvedAt;

  const GradeModel({
    required this.id,
    required this.classId,
    required this.studentId,
    required this.studentName,
    this.courseId,
    required this.subject,
    this.gradeType,
    required this.value,
    this.maxValue = 20.0,
    this.coefficient = 1.0,
    this.normalizedScore,
    required this.date,
    this.comment,
    this.isApproved = false,
    this.approvedBy,
    this.approvedAt,
  });

  factory GradeModel.fromJson(Map<String, dynamic> json) {
    return GradeModel(
      id: json['id'] as String? ?? '',
      classId: json['class_id'] as String? ?? '',
      studentId: json['student_id'] as String? ?? '',
      studentName: json['student_name'] as String? ?? '',
      courseId: json['course_id'] as String?,
      subject: json['subject'] as String? ?? '',
      gradeType: json['grade_type'] as String?,
      value: (json['score'] as num?)?.toDouble() ?? 0.0,
      maxValue: (json['max_score'] as num? ?? 20).toDouble(),
      coefficient: (json['coefficient'] as num? ?? 1).toDouble(),
      normalizedScore: (json['normalized_score'] as num?)?.toDouble(),
      date: DateTime.tryParse(json['date'] as String? ?? '') ?? DateTime.now(),
      comment: json['comment'] as String?,
      isApproved: json['is_approved'] as bool? ?? false,
      approvedBy: json['approved_by'] as String?,
      approvedAt: json['approved_at'] == null
          ? null
          : DateTime.tryParse(json['approved_at'] as String),
    );
  }

  String get formattedValue => value == value.floor()
      ? value.toInt().toString()
      : value.toStringAsFixed(1);

  double get scoreOnTwenty {
    if (normalizedScore != null) return normalizedScore!;
    if (maxValue <= 0) return value;
    return (value / maxValue) * 20;
  }

  /// Resolves a clear human label such as "Devoir 1", "Devoir 2", "Examen",
  /// "TP / Oral", or "Contrôle continu".
  String? resolveAssessmentLabel(
    List<GradeModel> contextGrades,
    String langCode,
  ) {
    String pick(String ar, String fr, String en) {
      if (langCode == 'ar') return ar;
      if (langCode == 'en') return en;
      return fr;
    }

    final type = gradeType?.trim().toLowerCase();
    final rawComment = (comment ?? '').trim();
    final lowerComment = rawComment.toLowerCase();

    if (type == 'examen') return pick('الاختبار', 'Examen', 'Exam');
    if (type == 'tp') return pick('أعمال تطبيقية / شفوي', 'TP / Oral', 'TP / Oral');
    if (type == 'controle') {
      return pick('التقييم المستمر', 'Contrôle continu', 'Continuous');
    }

    if (type == 'devoir') {
      final explicitNum = _extractDevoirNumber(lowerComment);
      if (explicitNum != null) {
        return pick('الفرض $explicitNum', 'Devoir $explicitNum', 'Test $explicitNum');
      }
      final peers = contextGrades
          .where((g) =>
              g.studentId == studentId &&
              g.subject.toLowerCase() == subject.toLowerCase() &&
              (g.gradeType?.trim().toLowerCase() == 'devoir'))
          .toList()
        ..sort((a, b) {
          final cmp = a.date.compareTo(b.date);
          return cmp != 0 ? cmp : a.id.compareTo(b.id);
        });
      final idx = peers.indexWhere((g) => g.id == id);
      final num = idx >= 0 ? idx + 1 : 1;
      return pick('الفرض $num', 'Devoir $num', 'Test $num');
    }

    // Legacy untyped grade: try inferring from comment if present
    final explicitNum = _extractDevoirNumber(lowerComment);
    if (explicitNum != null) {
      return pick('الفرض $explicitNum', 'Devoir $explicitNum', 'Test $explicitNum');
    }
    if (lowerComment.contains('examen') ||
        lowerComment.contains('composition') ||
        lowerComment.contains('الاختبار')) {
      return pick('الاختبار', 'Examen', 'Exam');
    }
    if (lowerComment.contains('devoir') || lowerComment.contains('الفرض')) {
      return pick('فرض', 'Devoir', 'Test');
    }
    if (lowerComment.contains('tp') || lowerComment.contains('oral')) {
      return pick('أعمال تطبيقية / شفوي', 'TP / Oral', 'TP / Oral');
    }
    return null;
  }

  /// Comment text with redundant "Devoir 1 — " tag stripped for clean display.
  String? get cleanedComment {
    final raw = comment?.trim();
    if (raw == null || raw.isEmpty) return null;
    final stripped = raw
        .replaceFirst(
          RegExp(
            r'^(devoir\s*[12]|test\s*[12]|الفرض\s*[12])(\s*[-—:·]\s*|\s*$)',
            caseSensitive: false,
          ),
          '',
        )
        .trim();
    return stripped.isEmpty ? null : stripped;
  }

  GradeAssessmentOption get initialAssessmentOption {
    final type = gradeType?.trim().toLowerCase();
    final lowerComment = (comment ?? '').toLowerCase();
    if (type == 'examen') return GradeAssessmentOption.examen;
    if (type == 'tp') return GradeAssessmentOption.tp;
    if (type == 'controle') return GradeAssessmentOption.controle;
    if (type == 'devoir') {
      if (_extractDevoirNumber(lowerComment) == 2) {
        return GradeAssessmentOption.devoir2;
      }
      return GradeAssessmentOption.devoir1;
    }
    return GradeAssessmentOption.devoir1;
  }

  static int? _extractDevoirNumber(String lowerText) {
    final match = RegExp(r'(?:devoir|test|الفرض)\s*([1-9])').firstMatch(lowerText);
    if (match == null) return null;
    return int.tryParse(match.group(1) ?? '');
  }
}

enum GradeAssessmentOption {
  devoir1,
  devoir2,
  examen,
  controle,
  tp;

  String get apiGradeType {
    switch (this) {
      case GradeAssessmentOption.devoir1:
      case GradeAssessmentOption.devoir2:
        return 'devoir';
      case GradeAssessmentOption.examen:
        return 'examen';
      case GradeAssessmentOption.controle:
        return 'controle';
      case GradeAssessmentOption.tp:
        return 'tp';
    }
  }

  String label(String langCode) {
    String pick(String ar, String fr, String en) {
      if (langCode == 'ar') return ar;
      if (langCode == 'en') return en;
      return fr;
    }

    switch (this) {
      case GradeAssessmentOption.devoir1:
        return pick('الفرض 1', 'Devoir 1', 'Test 1');
      case GradeAssessmentOption.devoir2:
        return pick('الفرض 2', 'Devoir 2', 'Test 2');
      case GradeAssessmentOption.examen:
        return pick('الاختبار', 'Examen', 'Exam');
      case GradeAssessmentOption.controle:
        return pick('التقييم المستمر', 'Contrôle continu', 'Continuous');
      case GradeAssessmentOption.tp:
        return pick('أعمال تطبيقية / شفوي', 'TP / Oral', 'TP / Oral');
    }
  }

  String? formatCommentForSave(String? rawComment) {
    final clean = (rawComment ?? '')
        .trim()
        .replaceFirst(
          RegExp(
            r'^(devoir\s*[12]|test\s*[12]|الفرض\s*[12])(\s*[-—:·]\s*|\s*$)',
            caseSensitive: false,
          ),
          '',
        )
        .trim();
    if (this == GradeAssessmentOption.devoir1) {
      return clean.isEmpty ? 'Devoir 1' : 'Devoir 1 — $clean';
    }
    if (this == GradeAssessmentOption.devoir2) {
      return clean.isEmpty ? 'Devoir 2' : 'Devoir 2 — $clean';
    }
    return clean.isEmpty ? null : clean;
  }
}
