import type { TranslationMap } from './types';

export const administrationTranslations: TranslationMap = {
  'nav.officialDocuments': {
    fr: 'Attestations & PDF',
    ar: 'الشهادات الرسمية وPDF',
    en: 'Official Certificates',
  },
  'nav.vacations': {
    fr: 'Vacations enseignants',
    ar: 'ساعات التدريس المؤقت',
    en: 'Teacher Vacations',
  },
  'director.tab.documents': {
    fr: 'Attestations (QR)',
    ar: 'الشهادات الرسمية',
    en: 'Certificates (QR)',
  },
  'director.tab.vacations': {
    fr: 'Vacations (DA)',
    ar: 'ساعات التدريس (دج)',
    en: 'Vacations (DZD)',
  },
  'nav.group.steering': {
    fr: 'Pilotage',
    ar: 'القيادة والتسيير',
    en: 'Steering',
  },
  'nav.group.academics': {
    fr: 'Scolarité',
    ar: 'التمدرس',
    en: 'Academics',
  },
  'nav.group.financeHr': {
    fr: 'Finances & RH',
    ar: 'المالية والأساتذة',
    en: 'Finance & HR',
  },
  'nav.group.life': {
    fr: 'Vie & Échanges',
    ar: 'الحياة والتواصل',
    en: 'Campus & Comms',
  },
  'header.quick.label': {
    fr: 'Actions',
    ar: 'إجراءات',
    en: 'Actions',
  },
  'header.quick.issueDocument': {
    fr: 'Émettre une attestation (QR)',
    ar: 'إصدار شهادة رسمية (QR)',
    en: 'Issue official certificate (QR)',
  },
  'header.quick.collectFees': {
    fr: "Encaisser l'écolage",
    ar: 'تحصيل مستحقات التمدرس',
    en: 'Collect tuition fees',
  },
  'header.quick.syncVacations': {
    fr: 'Calculer les vacations (DA)',
    ar: 'حساب ساعات التدريس (دج)',
    en: 'Calculate vacations (DZD)',
  },
  'header.quick.parentCodes': {
    fr: "Fiches codes d'accès parents",
    ar: 'بطاقات رموز الأولياء',
    en: 'Parent access code sheets',
  },
  'header.quick.newAnnouncement': {
    fr: 'Publier une annonce',
    ar: 'نشر إعلان جديد',
    en: 'Post an announcement',
  },
  'director.overview.modeToday': {
    fr: "Aujourd'hui",
    ar: 'اليوم',
    en: 'Today',
  },
  'director.overview.modeInsights': {
    fr: 'Vigilance & Analytique',
    ar: 'المتابعة والتحليلات',
    en: 'Early Warning & Analytics',
  },
  'sidebar.accountMenu': {
    fr: 'Paramètres du compte',
    ar: 'إعدادات الحساب',
    en: 'Account settings',
  },
  'command.title': {
    fr: 'Recherche et accès rapide',
    ar: 'البحث والوصول السريع',
    en: 'Quick search and navigation',
  },
  'command.placeholder': {
    fr: 'Rechercher un étudiant, un enseignant ou une section...',
    ar: 'ابحث عن طالب أو أستاذ أو قسم...',
    en: 'Search a student, teacher, or section...',
  },
  'command.triggerLabel': {
    fr: 'Rechercher...',
    ar: 'بحث سريع...',
    en: 'Search...',
  },
  'command.openAria': {
    fr: 'Ouvrir la recherche rapide (Ctrl+K)',
    ar: 'فتح البحث السريع (Ctrl+K)',
    en: 'Open quick search (Ctrl+K)',
  },
  'command.sectionPages': {
    fr: 'Navigation',
    ar: 'الأقسام',
    en: 'Navigation',
  },
  'command.sectionStudents': {
    fr: 'Étudiants / Élèves',
    ar: 'الطلبة / التلاميذ',
    en: 'Students',
  },
  'command.sectionTeachers': {
    fr: 'Enseignants',
    ar: 'الأساتذة',
    en: 'Teachers',
  },
  'command.studentFile': {
    fr: 'Dossier étudiant',
    ar: 'ملف الطالب',
    en: 'Student file',
  },
  'command.openFile': {
    fr: 'Dossier',
    ar: 'الملف',
    en: 'File',
  },
  'command.issueQr': {
    fr: 'Attestation QR',
    ar: 'شهادة QR',
    en: 'QR Certificate',
  },
  'command.empty': {
    fr: 'Aucun résultat pour cette recherche.',
    ar: 'لا توجد نتائج مطابقة لهذا البحث.',
    en: 'No matching results.',
  },
  'command.footerHint': {
    fr: 'Utilisez ↑ ↓ pour naviguer, Entrée pour ouvrir, Échap pour fermer.',
    ar: 'استخدم ↑ ↓ للتنقل، Enter للفتح، وEsc للإغلاق.',
    en: 'Use ↑ ↓ to navigate, Enter to open, Esc to close.',
  },
  'inbox.aria': {
    fr: 'Actions prioritaires en attente',
    ar: 'إجراءات عاجلة قيد الانتظار',
    en: 'Pending priority actions',
  },
  'inbox.pendingDocs': {
    fr: "{count} demande(s) d'attestation en attente",
    ar: '{count} طلب شهادة قيد الانتظار',
    en: '{count} pending certificate request(s)',
  },
  'inbox.pendingDocsAction': {
    fr: 'Générer le PDF officiel en 1 clic',
    ar: 'توليد ملف PDF الرسمي بنقرة واحدة',
    en: 'Generate official PDF in 1 click',
  },
  'inbox.pendingVacations': {
    fr: '{count} séance(s) de vacation à valider',
    ar: '{count} حصة تدريس بانتظار المصادقة',
    en: '{count} vacation session(s) to validate',
  },
  'inbox.pendingVacationsAction': {
    fr: 'Vérifier et valider le récapitulatif mensuel',
    ar: 'مراجعة والمصادقة على الملخص الشهري',
    en: 'Review and validate monthly summary',
  },

  // Official Documents — Common & Sheet
  'docs.downloadPdf': {
    fr: 'Télécharger PDF',
    ar: 'تحميل PDF',
    en: 'Download PDF',
  },
  'docs.printPdf': {
    fr: 'Imprimer / PDF',
    ar: 'طباعة / PDF',
    en: 'Print / PDF',
  },
  'docs.downloadError': {
    fr: 'Impossible de télécharger le PDF officiel.',
    ar: 'تعذر تحميل ملف PDF الرسمي.',
    en: 'Could not download the official PDF.',
  },
  'docs.copyVerifyLink': {
    fr: 'Copier lien QR',
    ar: 'نسخ رابط التحقق',
    en: 'Copy QR link',
  },
  'docs.verifyLinkCopied': {
    fr: 'Lien de vérification copié',
    ar: 'تم نسخ رابط التحقق',
    en: 'Verification link copied',
  },
  'docs.referenceLabel': {
    fr: 'Référence',
    ar: 'المرجع',
    en: 'Reference',
  },
  'docs.academicYear': {
    fr: 'Année académique',
    ar: 'السنة الدراسية / الجامعية',
    en: 'Academic year',
  },
  'docs.title.attestation_inscription': {
    fr: "ATTESTATION D'INSCRIPTION",
    ar: 'شهادة تسجيل',
    en: 'CERTIFICATE OF ENROLLMENT',
  },
  'docs.title.attestation_scolarite': {
    fr: 'ATTESTATION DE SCOLARITÉ',
    ar: 'شهادة مدرسية',
    en: 'CERTIFICATE OF SCHOOLING',
  },
  'docs.title.recu_paiement': {
    fr: 'REÇU DE PAIEMENT OFFICIEL',
    ar: 'وصل دفع رسمي',
    en: 'OFFICIAL PAYMENT RECEIPT',
  },
  'docs.type.attestation_inscription': {
    fr: "Attestation d'inscription",
    ar: 'شهادة تسجيل',
    en: 'Enrollment certificate',
  },
  'docs.type.attestation_scolarite': {
    fr: 'Attestation de scolarité',
    ar: 'شهادة مدرسية',
    en: 'Schooling certificate',
  },
  'docs.type.recu_paiement': {
    fr: 'Reçu de paiement officiel',
    ar: 'وصل دفع رسمي',
    en: 'Official payment receipt',
  },
  'docs.typeDesc.attestation_inscription': {
    fr: "Confirme l'inscription administrative pour l'année en cours.",
    ar: 'تؤكد التسجيل الإداري للسنة الحالية.',
    en: 'Confirms administrative enrollment for the current year.',
  },
  'docs.typeDesc.attestation_scolarite': {
    fr: 'Certifie la poursuite régulière des études avec QR officiel.',
    ar: 'تثبت مزاولة الدراسة بانتظام مع رمز QR رسمي.',
    en: 'Certifies active schooling with an official QR code.',
  },
  'docs.typeDesc.recu_paiement': {
    fr: 'Reçu certifié lié à un paiement enregistré en caisse.',
    ar: 'وصل رسمي موثق مرتبط بدفعة مسجلة في الصندوق.',
    en: 'Certified receipt linked to a recorded fee payment.',
  },
  'docs.status.requested': {
    fr: 'En attente',
    ar: 'قيد الانتظار',
    en: 'Pending',
  },
  'docs.status.issued': {
    fr: 'Délivrée',
    ar: 'صادرة',
    en: 'Issued',
  },
  'docs.status.rejected': {
    fr: 'Refusée',
    ar: 'مرفوضة',
    en: 'Rejected',
  },
  'docs.status.revoked': {
    fr: 'Révoquée',
    ar: 'ملغاة',
    en: 'Revoked',
  },
  'docs.sheet.introInscription': {
    fr: "Le Directeur de {school} soussigné certifie que l'étudiant(e) désigné(e) ci-dessous est régulièrement inscrit(e) au sein de notre établissement pour l'année {year}.",
    ar: 'يشهد مدير {school} الموقع أدناه أن الطالب(ة) المذكور(ة) أسفله مسجل(ة) بصفة منتظمة في مؤسستنا للسنة {year}.',
    en: 'The Director of {school} hereby certifies that the student named below is regularly enrolled at our institution for the {year} academic year.',
  },
  'docs.sheet.introScolarite': {
    fr: "Le Directeur de {school} soussigné certifie que l'étudiant(e) désigné(e) ci-dessous poursuit régulièrement sa scolarité au sein de notre établissement pour l'année {year}.",
    ar: 'يشهد مدير {school} الموقع أدناه أن الطالب(ة) المذكور(ة) أسفله يزاول(تزاول) دراسته(ا) بصفة منتظمة في مؤسستنا للسنة {year}.',
    en: 'The Director of {school} hereby certifies that the student named below is actively attending classes at our institution for the {year} academic year.',
  },
  'docs.sheet.introReceipt': {
    fr: "La Direction de {school} atteste avoir reçu le règlement ci-dessous au titre des frais de scolarité pour l'année {year}.",
    ar: 'تشهد إدارة {school} بتلقي الدفع المبين أدناه بعنوان حقوق التمدرس للسنة {year}.',
    en: 'The administration of {school} acknowledges receipt of the payment detailed below toward tuition fees for the {year} academic year.',
  },
  'docs.sheet.clauseAttestation': {
    fr: "La présente attestation est délivrée à l'intéressé(e) pour servir et valoir ce que de droit.",
    ar: 'سلمت هذه الشهادة للمعني(ة) بالأمر قصد استعمالها في حدود ما يسمح به القانون.',
    en: 'This certificate is issued to the concerned student for all lawful administrative purposes.',
  },
  'docs.sheet.clauseReceipt': {
    fr: "Ce reçu officiel fait foi du paiement effectué auprès du secrétariat de l'établissement.",
    ar: 'يعتبر هذا الوصل الرسمي إثباتا للدفع المنجز لدى أمانة المؤسسة.',
    en: 'This official receipt serves as proof of payment made to the school administration.',
  },
  'docs.sheet.doneAt': {
    fr: 'Fait à {city}, le {date}',
    ar: 'حرر بـ {city}، في {date}',
    en: 'Issued in {city}, on {date}',
  },
  'docs.sheet.directorDefault': {
    fr: 'Le Directeur',
    ar: 'المدير',
    en: 'The Director',
  },
  'docs.sheet.stampAndSignature': {
    fr: 'Cachet et signature',
    ar: 'الختم والإمضاء',
    en: 'Official stamp & signature',
  },
  'docs.field.studentName': {
    fr: 'Nom et Prénom',
    ar: 'الاسم واللقب',
    en: 'Full name',
  },
  'docs.field.matricule': {
    fr: 'Matricule',
    ar: 'رقم التسجيل',
    en: 'Student ID',
  },
  'docs.field.classProgram': {
    fr: 'Classe / Filière',
    ar: 'القسم / التخصص',
    en: 'Class / Program',
  },
  'docs.field.enrolledAt': {
    fr: "Date d'inscription",
    ar: 'تاريخ التسجيل',
    en: 'Enrollment date',
  },
  'docs.field.purpose': {
    fr: 'Motif / Usage',
    ar: 'الغرض / السبب',
    en: 'Purpose',
  },
  'docs.field.type': {
    fr: 'Document',
    ar: 'نوع الوثيقة',
    en: 'Document',
  },
  'docs.field.status': {
    fr: 'Statut',
    ar: 'الحالة',
    en: 'Status',
  },
  'docs.field.requestedAt': {
    fr: 'Demandé le',
    ar: 'تاريخ الطلب',
    en: 'Requested on',
  },
  'docs.field.issuedAt': {
    fr: 'Délivré le',
    ar: 'تاريخ الإصدار',
    en: 'Issued on',
  },
  'docs.qrVerifiedBadge': {
    fr: 'Authenticité vérifiée par QR',
    ar: 'وثيقة موثقة برمز QR',
    en: 'QR-verified authenticity',
  },
  'docs.qrHint': {
    fr: 'Scannez ce QR code pour vérifier ce document en ligne sans compte.',
    ar: 'امسح رمز QR للتحقق من صحة هذه الوثيقة عبر الإنترنت دون حساب.',
    en: 'Scan this QR code to verify this document online without an account.',
  },

  // Official Documents — Admin Workspace
  'docs.admin.title': {
    fr: 'Attestations officielles en 1 clic (avec QR)',
    ar: 'إصدار الشهادات الرسمية بنقرة واحدة (مع QR)',
    en: '1-Click Official Certificates (with QR)',
  },
  'docs.admin.copy': {
    fr: "Générez en 2 secondes une attestation d'inscription, de scolarité ou un reçu officiel PDF vérifiable par QR — fini Word.",
    ar: 'أصدر خلال ثانيتين شهادة تسجيل أو شهادة مدرسية أو وصل دفع رسمي بصيغة PDF موثق برمز QR.',
    en: 'Generate an official enrollment certificate, schooling certificate, or QR-verified payment receipt PDF in 2 seconds.',
  },
  'docs.admin.quickIssueBtn': {
    fr: 'Émettre en 1 clic',
    ar: 'إصدار بنقرة واحدة',
    en: '1-Click Issue',
  },
  'docs.kpi.pending': {
    fr: 'Demandes en attente',
    ar: 'طلبات قيد الانتظار',
    en: 'Pending requests',
  },
  'docs.kpi.pendingHint': {
    fr: 'Prêtes à générer en 1 clic',
    ar: 'جاهزة للإصدار بنقرة واحدة',
    en: 'Ready to issue in 1 click',
  },
  'docs.kpi.issuedMonth': {
    fr: 'Délivrées ce mois',
    ar: 'صادرة هذا الشهر',
    en: 'Issued this month',
  },
  'docs.kpi.issuedMonthHint': {
    fr: 'PDF officiels générés',
    ar: 'وثائق PDF رسمية صادرة',
    en: 'Official PDFs generated',
  },
  'docs.kpi.totalIssued': {
    fr: 'Total délivrées',
    ar: 'إجمالي الوثائق الصادرة',
    en: 'Total issued',
  },
  'docs.kpi.totalIssuedHint': {
    fr: 'Archivées au registre',
    ar: 'محفوظة في السجل الرسمي',
    en: 'Archived in register',
  },
  'docs.kpi.qrSecurity': {
    fr: 'Vérification QR',
    ar: 'التحقق عبر QR',
    en: 'QR verification',
  },
  'docs.kpi.qrSecurityHint': {
    fr: 'Code unique anti-falsification',
    ar: 'رمز فريد مضاد للتزوير',
    en: 'Unique anti-tamper code',
  },
  'docs.tab.pending': {
    fr: 'Demandes en attente',
    ar: 'الطلبات المعلقة',
    en: 'Pending requests',
  },
  'docs.tab.direct': {
    fr: 'Émission directe (1 clic)',
    ar: 'إصدار مباشر (نقرة واحدة)',
    en: 'Direct 1-click issue',
  },
  'docs.tab.register': {
    fr: 'Registre des attestations',
    ar: 'سجل الشهادات',
    en: 'Document register',
  },
  'docs.tab.parent': {
    fr: 'Attestations',
    ar: 'الشهادات الرسمية',
    en: 'Certificates',
  },
  'docs.pending.emptyTitle': {
    fr: 'Aucune demande en attente',
    ar: 'لا توجد طلبات معلقة',
    en: 'No pending requests',
  },
  'docs.pending.emptyCopy': {
    fr: "Toutes les demandes ont été traitées. Vous pouvez aussi émettre directement une attestation depuis l'onglet « Émission directe ».",
    ar: 'تمت معالجة جميع الطلبات. يمكنك أيضا إصدار شهادة مباشرة من تبويب «إصدار مباشر».',
    en: 'All requests have been handled. You can also issue a certificate directly from the Direct Issue tab.',
  },
  'docs.action.generateOneClick': {
    fr: 'Générer PDF (1 clic)',
    ar: 'توليد PDF (نقرة واحدة)',
    en: 'Generate PDF (1 click)',
  },
  'docs.action.reject': {
    fr: 'Refuser',
    ar: 'رفض',
    en: 'Reject',
  },
  'docs.action.rejectTitle': {
    fr: 'Refuser la demande',
    ar: 'رفض الطلب',
    en: 'Reject request',
  },
  'docs.action.revoke': {
    fr: 'Révoquer',
    ar: 'إلغاء الوثيقة',
    en: 'Revoke',
  },
  'docs.action.revokeTitle': {
    fr: 'Révoquer ce document officiel',
    ar: 'إلغاء هذه الوثيقة الرسمية',
    en: 'Revoke this official document',
  },
  'docs.action.preview': {
    fr: 'Voir / Imprimer',
    ar: 'معاينة / طباعة',
    en: 'Preview / Print',
  },
  'docs.direct.title': {
    fr: 'Générer une attestation officielle en 2 secondes',
    ar: 'إصدار شهادة رسمية خلال ثانيتين',
    en: 'Generate an official certificate in 2 seconds',
  },
  'docs.direct.copy': {
    fr: "Choisissez le type de document et l'étudiant : la référence officielle et le QR code d'authenticité sont générés automatiquement.",
    ar: 'اختر نوع الوثيقة والطالب: يتم إنشاء المرجع الرسمي ورمز التحقق QR تلقائيا.',
    en: 'Pick the document type and student: the official reference number and verification QR code are created automatically.',
  },
  'docs.direct.searchStudent': {
    fr: 'Rechercher un étudiant / élève',
    ar: 'البحث عن طالب / تلميذ',
    en: 'Search student',
  },
  'docs.direct.searchPlaceholder': {
    fr: 'Nom ou matricule...',
    ar: 'الاسم أو رقم التسجيل...',
    en: 'Name or student ID...',
  },
  'docs.direct.chooseStudent': {
    fr: '-- Sélectionner un étudiant --',
    ar: '-- اختر طالبا --',
    en: '-- Select a student --',
  },
  'docs.direct.choosePayment': {
    fr: 'Paiement associé au reçu',
    ar: 'الدفعة المرتبطة بالوصل',
    en: 'Associated payment',
  },
  'docs.direct.choosePaymentPlaceholder': {
    fr: '-- Choisir le paiement encaissé --',
    ar: '-- اختر الدفعة المسجلة --',
    en: '-- Select recorded payment --',
  },
  'docs.direct.noPaymentsForStudent': {
    fr: 'Aucun paiement enregistré pour cet étudiant dans Frais / Écolage.',
    ar: 'لا توجد دفعات مسجلة لهذا الطالب في قسم المستحقات.',
    en: 'No recorded payment found for this student in Tuition Fees.',
  },
  'docs.direct.submitBtn': {
    fr: 'Générer le PDF officiel (avec QR)',
    ar: 'توليد ملف PDF الرسمي (مع QR)',
    en: 'Generate Official PDF (with QR)',
  },
  'docs.purposePlaceholder': {
    fr: 'Ex. Dossier bourse, CNAS, visa, banque...',
    ar: 'مثال: ملف المنحة، الضمان الاجتماعي، البنك...',
    en: 'e.g. Scholarship file, CNAS, visa, bank...',
  },
  'docs.selectStudentRequired': {
    fr: 'Veuillez sélectionner un étudiant.',
    ar: 'يرجى اختيار طالب.',
    en: 'Please select a student.',
  },
  'docs.selectPaymentRequired': {
    fr: 'Veuillez sélectionner un paiement pour générer le reçu officiel.',
    ar: 'يرجى اختيار دفعة لإصدار الوصل الرسمي.',
    en: 'Please select a payment to issue an official receipt.',
  },
  'docs.register.searchPlaceholder': {
    fr: 'Rechercher par nom, matricule ou référence...',
    ar: 'بحث بالاسم أو الرقم أو المرجع...',
    en: 'Search by name, ID, or reference...',
  },
  'docs.register.empty': {
    fr: 'Aucun document trouvé pour ces critères.',
    ar: 'لم يتم العثور على أي وثيقة مطابقة.',
    en: 'No documents match these filters.',
  },
  'docs.filter.allTypes': {
    fr: 'Tous les types',
    ar: 'كل الأنواع',
    en: 'All types',
  },
  'docs.filter.allStatuses': {
    fr: 'Tous les statuts',
    ar: 'كل الحالات',
    en: 'All statuses',
  },
  'docs.reasonLabel': {
    fr: 'Motif',
    ar: 'السبب',
    en: 'Reason',
  },
  'docs.reasonPlaceholder': {
    fr: 'Précisez le motif...',
    ar: 'اذكر السبب...',
    en: 'Specify the reason...',
  },
  'docs.toast.issued': {
    fr: 'Document officiel généré ({ref}) avec QR code !',
    ar: 'تم إصدار الوثيقة الرسمية ({ref}) برمز QR!',
    en: 'Official document issued ({ref}) with QR code!',
  },
  'docs.toast.rejected': {
    fr: 'Demande refusée et demandeur notifié.',
    ar: 'تم رفض الطلب وإشعار صاحب الطلب.',
    en: 'Request rejected and requester notified.',
  },
  'docs.toast.revoked': {
    fr: 'Document révoqué : le QR code affichera désormais le statut révoqué.',
    ar: 'تم إلغاء الوثيقة: سيظهر رمز QR حالة الإلغاء فورا.',
    en: 'Document revoked: scanning the QR code now flags it as revoked.',
  },
  'docs.settings.openBtn': {
    fr: 'En-tête officiel',
    ar: 'ترويسة الوثائق',
    en: 'Official header',
  },
  'docs.settings.title': {
    fr: "Paramètres d'en-tête des attestations PDF",
    ar: 'إعدادات ترويسة الشهادات الرسمية',
    en: 'Official PDF Header Settings',
  },
  'docs.settings.saved': {
    fr: "Paramètres d'en-tête enregistrés.",
    ar: 'تم حفظ إعدادات الترويسة بنجاح.',
    en: 'Header settings saved.',
  },
  'docs.settings.ministry': {
    fr: 'Ministère de tutelle',
    ar: 'الوزارة الوصية',
    en: 'Ministry',
  },
  'docs.settings.ministryPlaceholder': {
    fr: "Ministère de l'Éducation Nationale",
    ar: 'وزارة التربية الوطنية',
    en: 'Ministry of National Education',
  },
  'docs.settings.directorate': {
    fr: "Direction de l'Éducation (Wilaya)",
    ar: 'مديرية التربية لولاية',
    en: 'Directorate of Education (Wilaya)',
  },
  'docs.settings.directoratePlaceholder': {
    fr: "Ex. Direction de l'Éducation d'Alger Centre",
    ar: 'مثال: الجزائر وسط',
    en: 'e.g. Algiers Center',
  },
  'docs.settings.subtitle': {
    fr: 'Tutelle / Sous-titre institutionnel',
    ar: 'الوصاية / العنوان الفرعي للمؤسسة',
    en: 'Institutional subtitle / accreditation',
  },
  'docs.settings.subtitlePlaceholder': {
    fr: "Ex. Institut Supérieur Privé agréé par l'État",
    ar: 'مثال: معهد عال خاص معتمد من طرف الدولة',
    en: 'e.g. State-Accredited Private Higher Institute',
  },
  'docs.settings.city': {
    fr: 'Ville / Wilaya (« Fait à ... »)',
    ar: 'المدينة / الولاية («حرر بـ ...»)',
    en: 'City / Wilaya ("Issued in ...")',
  },
  'docs.settings.registration': {
    fr: "N° d'agrément",
    ar: 'رقم الاعتماد',
    en: 'Accreditation number',
  },
  'docs.settings.registrationPlaceholder': {
    fr: 'Ex. Agrément n° 142/MESRS',
    ar: 'مثال: اعتماد رقم 142',
    en: 'e.g. License No. 142',
  },
  'docs.settings.address': {
    fr: 'Adresse',
    ar: 'العنوان',
    en: 'Address',
  },
  'docs.settings.phone': {
    fr: 'Téléphone',
    ar: 'الهاتف',
    en: 'Phone',
  },
  'docs.settings.directorTitle': {
    fr: 'Fonction du signataire',
    ar: 'صفة الموقع',
    en: 'Signatory title',
  },
  'docs.settings.directorName': {
    fr: 'Nom du signataire (optionnel)',
    ar: 'اسم الموقع (اختياري)',
    en: 'Signatory name (optional)',
  },

  // Official Documents — Parent Self-Service
  'docs.parent.requestTitle': {
    fr: 'Demander une attestation officielle',
    ar: 'طلب شهادة رسمية',
    en: 'Request an official certificate',
  },
  'docs.parent.requestCopy': {
    fr: 'Envoyez votre demande au secrétariat et récupérez votre PDF officiel avec QR code dès validation.',
    ar: 'أرسل طلبك إلى الأمانة وحمل ملف PDF الرسمي المزود برمز QR فور المصادقة عليه.',
    en: 'Send your request to the secretariat and download your QR-verified official PDF as soon as it is issued.',
  },
  'docs.parent.anyPayment': {
    fr: 'Dernier paiement / à préciser par le secrétariat',
    ar: 'آخر دفعة / تحدد من طرف الأمانة',
    en: 'Latest payment / selected by secretariat',
  },
  'docs.parent.noteLabel': {
    fr: 'Précision (optionnel)',
    ar: 'ملاحظة إضافية (اختياري)',
    en: 'Note (optional)',
  },
  'docs.parent.notePlaceholder': {
    fr: 'Ex. Besoin urgent pour demain...',
    ar: 'مثال: حاجة مستعجلة للغد...',
    en: 'e.g. Needed for tomorrow...',
  },
  'docs.parent.submitBtn': {
    fr: 'Envoyer la demande',
    ar: 'إرسال الطلب',
    en: 'Submit request',
  },
  'docs.parent.requestSent': {
    fr: 'Demande envoyée au secrétariat. Vous recevrez une notification dès que le PDF sera prêt.',
    ar: 'تم إرسال الطلب إلى الأمانة. ستتلقى إشعارا فور جاهزية ملف PDF.',
    en: 'Request sent to the secretariat. You will be notified as soon as the PDF is ready.',
  },
  'docs.parent.historyTitle': {
    fr: 'Mes demandes et attestations délivrées',
    ar: 'طلباتي والشهادات الصادرة',
    en: 'My requests & issued certificates',
  },
  'docs.parent.empty': {
    fr: "Aucune demande d'attestation pour le moment.",
    ar: 'لا توجد طلبات شهادات حاليا.',
    en: 'No certificate requests yet.',
  },

  // Official Documents — Public QR Verification Page
  'docs.verify.authentic': {
    fr: 'Document officiel authentique',
    ar: 'وثيقة رسمية أصلية وموثقة',
    en: 'Authentic official document',
  },
  'docs.verify.authenticCopy': {
    fr: "Ce document a bien été délivré par l'établissement ci-dessous et n'a pas été révoqué.",
    ar: 'صدرت هذه الوثيقة رسميا من طرف المؤسسة المذكورة أدناه ولم يتم إلغاؤها.',
    en: 'This document was officially issued by the institution below and has not been revoked.',
  },
  'docs.verify.revoked': {
    fr: 'Document révoqué',
    ar: 'وثيقة ملغاة',
    en: 'Revoked document',
  },
  'docs.verify.revokedCopy': {
    fr: "Attention : ce document a été annulé ou révoqué par l'établissement et n'est plus valable.",
    ar: 'تنبيه: تم إلغاء هذه الوثيقة من طرف المؤسسة ولم تعد صالحة.',
    en: 'Warning: this document has been revoked by the institution and is no longer valid.',
  },
  'docs.verify.revokedReason': {
    fr: 'Motif de révocation',
    ar: 'سبب الإلغاء',
    en: 'Revocation reason',
  },
  'docs.verify.revokedAt': {
    fr: 'Révoqué le',
    ar: 'تاريخ الإلغاء',
    en: 'Revoked on',
  },
  'docs.verify.notFound': {
    fr: 'Document introuvable',
    ar: 'الوثيقة غير موجودة',
    en: 'Document not found',
  },
  'docs.verify.notFoundCopy': {
    fr: 'Ce code QR ne correspond à aucun document officiel actif.',
    ar: 'لا يطابق رمز QR هذا أي وثيقة رسمية صالحة.',
    en: 'This QR code does not match any active official document.',
  },

  // Teacher Vacations — Admin & Teacher
  'vacations.admin.title': {
    fr: 'Calcul automatique des heures de vacation (DA)',
    ar: 'الحساب التلقائي لساعات التدريس المؤقت (دج)',
    en: 'Automatic Teacher Vacation Hours & Payroll (DZD)',
  },
  'vacations.admin.copy': {
    fr: 'Reliez directement les séances pointées (appel & emploi du temps) au récapitulatif mensuel heures × tarif horaire (DA).',
    ar: 'اربط الحصص المسجلة (الحضور وجدول التوقيت) مباشرة بالملخص الشهري: الساعات × الأجر الساعي (دج).',
    en: 'Link pointed teaching sessions (attendance & timetable) directly to monthly hours × hourly rate (DZD) summaries.',
  },
  'vacations.monthLabel': {
    fr: 'Mois de vacation',
    ar: 'شهر التدريس',
    en: 'Vacation month',
  },
  'vacations.action.syncMonth': {
    fr: 'Synchroniser les séances pointées',
    ar: 'مزامنة الحصص المسجلة',
    en: 'Sync pointed sessions',
  },
  'vacations.action.validateAll': {
    fr: 'Tout valider',
    ar: 'المصادقة على الكل',
    en: 'Validate all',
  },
  'vacations.action.exportCsv': {
    fr: 'Exporter CSV',
    ar: 'تصدير CSV',
    en: 'Export CSV',
  },
  'vacations.action.printStatement': {
    fr: 'Imprimer état',
    ar: 'طباعة الكشف',
    en: 'Print statement',
  },
  'vacations.action.validateTeacher': {
    fr: 'Valider les séances de cet enseignant',
    ar: 'المصادقة على حصص هذا الأستاذ',
    en: "Validate this teacher's sessions",
  },
  'vacations.action.details': {
    fr: 'Séances',
    ar: 'الحصص',
    en: 'Sessions',
  },
  'vacations.action.slipPdf': {
    fr: 'Fiche PDF',
    ar: 'بطاقة PDF',
    en: 'PDF Slip',
  },
  'vacations.action.settle': {
    fr: 'Clôturer',
    ar: 'إغلاق / دفع',
    en: 'Settle',
  },
  'vacations.action.addSession': {
    fr: 'Pointer une séance',
    ar: 'تسجيل حصة',
    en: 'Log a session',
  },
  'vacations.action.validate': {
    fr: 'Valider',
    ar: 'مصادقة',
    en: 'Validate',
  },
  'vacations.action.reject': {
    fr: 'Refuser',
    ar: 'رفض',
    en: 'Reject',
  },
  'vacations.action.rejectTitle': {
    fr: 'Refuser cette séance pointée',
    ar: 'رفض هذه الحصة المسجلة',
    en: 'Reject this pointed session',
  },
  'vacations.action.configure': {
    fr: 'Configurer tarif',
    ar: 'ضبط التعريفة',
    en: 'Configure rate',
  },
  'vacations.kpi.validatedHours': {
    fr: 'Heures validées',
    ar: 'الساعات المصادق عليها',
    en: 'Validated hours',
  },
  'vacations.kpi.sessionsCount': {
    fr: '{count} séance(s)',
    ar: '{count} حصة',
    en: '{count} session(s)',
  },
  'vacations.kpi.pending': {
    fr: 'À valider',
    ar: 'بانتظار المصادقة',
    en: 'Pending validation',
  },
  'vacations.kpi.gross': {
    fr: 'Total Brut (DA)',
    ar: 'المبلغ الخام (دج)',
    en: 'Gross total (DZD)',
  },
  'vacations.kpi.vacatairesCount': {
    fr: '{count} vacataire(s)',
    ar: '{count} أستاذ(ة) مؤقت',
    en: '{count} hourly lecturer(s)',
  },
  'vacations.kpi.net': {
    fr: 'Net à payer (DA)',
    ar: 'الصافي للدفع (دج)',
    en: 'Net payable (DZD)',
  },
  'vacations.kpi.afterIrg': {
    fr: 'Après IRG ({tax})',
    ar: 'بعد اقتطاع IRG ({tax})',
    en: 'After tax ({tax})',
  },
  'vacations.kpi.noIrg': {
    fr: 'Aucune retenue IRG configurée',
    ar: 'دون اقتطاع ضريبي',
    en: 'No tax withholding configured',
  },
  'vacations.tab.summary': {
    fr: 'Récapitulatif mensuel',
    ar: 'الملخص الشهري',
    en: 'Monthly summary',
  },
  'vacations.tab.sessions': {
    fr: 'Séances pointées',
    ar: 'سجل الحصص',
    en: 'Pointed sessions',
  },
  'vacations.tab.rates': {
    fr: 'Tarifs horaires (DA/h)',
    ar: 'التعريفات الساعية (دج/سا)',
    en: 'Hourly rates (DZD/h)',
  },
  'vacations.print.statementTitle': {
    fr: 'État récapitulatif mensuel des vacations — {month}',
    ar: 'الكشف الشهري الإجمالي لساعات التدريس المؤقت — {month}',
    en: 'Monthly Teacher Vacation Statement — {month}',
  },
  'vacations.summary.empty': {
    fr: 'Aucun enseignant actif trouvé dans cet établissement.',
    ar: 'لا يوجد أساتذة نشطون في هذه المؤسسة.',
    en: 'No active teachers found in this institution.',
  },
  'vacations.sessions.empty': {
    fr: 'Aucune séance pointée pour ce mois.',
    ar: 'لا توجد حصص مسجلة لهذا الشهر.',
    en: 'No pointed sessions for this month.',
  },
  'vacations.col.teacher': {
    fr: 'Enseignant',
    ar: 'الأستاذ(ة)',
    en: 'Teacher',
  },
  'vacations.col.rate': {
    fr: 'Tarif (DA/h)',
    ar: 'التعريفة (دج/سا)',
    en: 'Rate (DZD/h)',
  },
  'vacations.col.sessions': {
    fr: 'Séances',
    ar: 'الحصص',
    en: 'Sessions',
  },
  'vacations.col.hours': {
    fr: 'Heures',
    ar: 'الساعات',
    en: 'Hours',
  },
  'vacations.col.gross': {
    fr: 'Brut (DA)',
    ar: 'الخام (دج)',
    en: 'Gross (DZD)',
  },
  'vacations.col.irg': {
    fr: 'IRG',
    ar: 'الضريبة IRG',
    en: 'Tax',
  },
  'vacations.col.net': {
    fr: 'Net à payer',
    ar: 'الصافي للدفع',
    en: 'Net payable',
  },
  'vacations.col.status': {
    fr: 'Statut',
    ar: 'الحالة',
    en: 'Status',
  },
  'vacations.col.dateTime': {
    fr: 'Date & Horaire',
    ar: 'التاريخ والتوقيت',
    en: 'Date & Time',
  },
  'vacations.col.moduleClass': {
    fr: 'Module / Matière',
    ar: 'المقياس / المادة',
    en: 'Module / Subject',
  },
  'vacations.col.type': {
    fr: 'Type',
    ar: 'النوع',
    en: 'Type',
  },
  'vacations.col.amount': {
    fr: 'Montant (DA)',
    ar: 'المبلغ (دج)',
    en: 'Amount (DZD)',
  },
  'vacations.col.contract': {
    fr: 'Statut contractuel',
    ar: 'الصفة التعاقدية',
    en: 'Contract type',
  },
  'vacations.col.defaultRate': {
    fr: 'Tarif horaire par défaut (DA/h)',
    ar: 'التعريفة الساعية الافتراضية (دج/سا)',
    en: 'Default hourly rate (DZD/h)',
  },
  'vacations.contract.vacataire': {
    fr: 'Vacataire',
    ar: 'أستاذ مؤقت',
    en: 'Hourly lecturer',
  },
  'vacations.contract.permanent': {
    fr: 'Permanent',
    ar: 'أستاذ دائم',
    en: 'Permanent staff',
  },
  'vacations.proofShort': {
    fr: 'appel vérifié',
    ar: 'بحضور موثق',
    en: 'attendance verified',
  },
  'vacations.rateNotSet': {
    fr: 'Tarif non défini',
    ar: 'غير محدد',
    en: 'Rate not set',
  },
  'vacations.validatedShort': {
    fr: 'validées',
    ar: 'مصادق عليها',
    en: 'validated',
  },
  'vacations.pendingShort': {
    fr: 'en attente',
    ar: 'معلقة',
    en: 'pending',
  },
  'vacations.attendanceVerified': {
    fr: 'Appel vérifié',
    ar: 'الحضور موثق',
    en: 'Attendance verified',
  },
  'vacations.closure.open': {
    fr: 'En cours',
    ar: 'قيد المتابعة',
    en: 'Open',
  },
  'vacations.closure.approved': {
    fr: 'Approuvé',
    ar: 'مصادق عليه',
    en: 'Approved',
  },
  'vacations.closure.paid': {
    fr: 'Payé',
    ar: 'مدفوع',
    en: 'Paid',
  },
  'vacations.closure.modalTitle': {
    fr: 'Clôturer le mois de vacation',
    ar: 'إغلاق شهر التدريس',
    en: 'Settle vacation month',
  },
  'vacations.closure.summaryLine': {
    fr: 'Mois {month} · {hours} h validées · Net à payer : {net}',
    ar: 'الشهر {month} · {hours} سا مصادق عليها · الصافي للدفع: {net}',
    en: 'Month {month} · {hours} validated hrs · Net payable: {net}',
  },
  'vacations.closure.paymentRef': {
    fr: 'Référence de paiement / virement (optionnel)',
    ar: 'مرجع الدفع / التحويل (اختياري)',
    en: 'Payment / transfer reference (optional)',
  },
  'vacations.filter.allTeachers': {
    fr: 'Tous les enseignants',
    ar: 'كل الأساتذة',
    en: 'All teachers',
  },
  'vacations.filter.allStatuses': {
    fr: 'Tous les statuts',
    ar: 'كل الحالات',
    en: 'All statuses',
  },
  'vacations.filter.allTypes': {
    fr: 'Tous les types',
    ar: 'كل الأنواع',
    en: 'All types',
  },
  'vacations.sessionStatus.pointed': {
    fr: 'Pointée',
    ar: 'مسجلة',
    en: 'Pointed',
  },
  'vacations.sessionStatus.validated': {
    fr: 'Validée',
    ar: 'مصادق عليها',
    en: 'Validated',
  },
  'vacations.sessionStatus.rejected': {
    fr: 'Refusée',
    ar: 'مرفوضة',
    en: 'Rejected',
  },
  'vacations.sessionType.CM': {
    fr: 'Cours (CM)',
    ar: 'محاضرة (CM)',
    en: 'Lecture (CM)',
  },
  'vacations.sessionType.TD': {
    fr: 'TD',
    ar: 'أعمال موجهة (TD)',
    en: 'Tutorial (TD)',
  },
  'vacations.sessionType.TP': {
    fr: 'TP',
    ar: 'أعمال تطبيقية (TP)',
    en: 'Lab (TP)',
  },
  'vacations.sessionType.makeup': {
    fr: 'Rattrapage',
    ar: 'حصة استدراكية',
    en: 'Makeup',
  },
  'vacations.sessionType.exam': {
    fr: 'Examen / Surveillance',
    ar: 'امتحان / حراسة',
    en: 'Exam / Proctoring',
  },
  'vacations.rates.title': {
    fr: 'Grille des tarifs horaires des vacataires (DA/h)',
    ar: 'جدول التعريفات الساعية للأساتذة المؤقتين (دج/سا)',
    en: 'Teacher Hourly Rate Grid (DZD/h)',
  },
  'vacations.rates.copy': {
    fr: 'Définissez le tarif horaire par défaut (et optionnellement CM / TD / TP et IRG %) de chaque enseignant.',
    ar: 'حدد التعريفة الساعية الافتراضية (واختياريا تعريفة المحاضرة/الأعمال الموجهة/التطبيقية ونسبة الضريبة) لكل أستاذ.',
    en: 'Set each teacher’s default hourly rate (and optional CM / TD / TP rates and IRG withholding %).',
  },
  'vacations.rates.modalTitle': {
    fr: 'Tarif horaire',
    ar: 'التعريفة الساعية',
    en: 'Hourly rate',
  },
  'vacations.rates.irgLabel': {
    fr: 'Retenue IRG (%) — ex. 0 ou 10',
    ar: 'نسبة الضريبة IRG (%) — مثال 0 أو 10',
    en: 'Tax withholding (%) — e.g. 0 or 10',
  },
  'vacations.optional': {
    fr: 'Optionnel',
    ar: 'اختياري',
    en: 'Optional',
  },
  'vacations.modulePlaceholder': {
    fr: 'Ex. Algorithmique, Droit commercial...',
    ar: 'مثال: الخوارزميات، القانون التجاري...',
    en: 'e.g. Algorithms, Commercial Law...',
  },
  'vacations.customRateOptional': {
    fr: 'Tarif spécifique (DA/h, optionnel)',
    ar: 'تعريفة خاصة (دج/سا، اختياري)',
    en: 'Custom rate (DZD/h, optional)',
  },
  'vacations.profileRateDefault': {
    fr: 'Par défaut : tarif du profil',
    ar: 'الافتراضي: تعريفة الملف',
    en: 'Default: profile rate',
  },
  'vacations.autoValidateNow': {
    fr: 'Valider immédiatement cette séance',
    ar: 'المصادقة فورا على هذه الحصة',
    en: 'Validate this session immediately',
  },
  'vacations.confirm.bulkValidate': {
    fr: 'Valider les {count} séance(s) pointée(s) en attente pour ce mois ?',
    ar: 'هل تريد المصادقة على {count} حصة معلقة لهذا الشهر؟',
    en: 'Validate all {count} pending pointed session(s) for this month?',
  },
  'vacations.confirm.deleteSession': {
    fr: 'Supprimer définitivement cette séance pointée ?',
    ar: 'هل تريد حذف هذه الحصة المسجلة نهائيا؟',
    en: 'Permanently delete this pointed session?',
  },
  'vacations.toast.synced': {
    fr: 'Synchronisation terminée : {created} séance(s) importée(s) ({linked} avec preuve d’appel, {skipped} déjà présentes).',
    ar: 'تمت المزامنة: استيراد {created} حصة ({linked} موثقة بالحضور، {skipped} مسجلة مسبقا).',
    en: 'Sync complete: {created} session(s) imported ({linked} attendance-verified, {skipped} already present).',
  },
  'vacations.toast.bulkValidated': {
    fr: '{count} séance(s) validée(s) !',
    ar: 'تمت المصادقة على {count} حصة!',
    en: '{count} session(s) validated!',
  },
  'vacations.toast.sessionValidated': {
    fr: 'Séance validée et ajoutée au récapitulatif.',
    ar: 'تمت المصادقة على الحصة وإدراجها في الملخص.',
    en: 'Session validated and included in summary.',
  },
  'vacations.toast.sessionRejected': {
    fr: 'Séance refusée et enseignant notifié.',
    ar: 'تم رفض الحصة وإشعار الأستاذ.',
    en: 'Session rejected and teacher notified.',
  },
  'vacations.toast.sessionDeleted': {
    fr: 'Séance supprimée.',
    ar: 'تم حذف الحصة.',
    en: 'Session deleted.',
  },
  'vacations.toast.rateSaved': {
    fr: 'Tarif horaire enregistré.',
    ar: 'تم حفظ التعريفة الساعية.',
    en: 'Hourly rate saved.',
  },
  'vacations.toast.sessionAdded': {
    fr: 'Séance ajoutée au journal des vacations.',
    ar: 'تمت إضافة الحصة إلى سجل ساعات التدريس.',
    en: 'Session added to vacation log.',
  },
  'vacations.toast.closureSaved': {
    fr: 'Statut mensuel enregistré et enseignant notifié.',
    ar: 'تم تحديث حالة الشهر وإشعار الأستاذ.',
    en: 'Monthly status saved and teacher notified.',
  },
  'vacations.toast.sessionPointed': {
    fr: 'Séance pointée avec succès !',
    ar: 'تم تسجيل الحصة بنجاح!',
    en: 'Session pointed successfully!',
  },

  // Teacher Vacations Tab
  'vacations.teacher.tab': {
    fr: 'Mes vacations',
    ar: 'ساعاتي (التدريس المؤقت)',
    en: 'My vacations',
  },
  'vacations.teacher.title': {
    fr: 'Pointage des séances & Récapitulatif de mes vacations',
    ar: 'تسجيل الحصص والملخص الشهري لساعاتي',
    en: 'Session Check-in & My Monthly Vacations',
  },
  'vacations.teacher.copy': {
    fr: 'Pointez vos séances en 1 clic et suivez en temps réel vos heures validées et le montant calculé en DA.',
    ar: 'سجل حصصك بنقرة واحدة وتابع مباشرة ساعاتك المصادق عليها والمبلغ المحسوب بالدينار.',
    en: 'Point your sessions in 1 click and track validated hours and calculated DZD payout in real time.',
  },
  'vacations.teacher.estimated': {
    fr: 'Estimé avec en attente : {amount}',
    ar: 'التقدير مع الحصص المعلقة: {amount}',
    en: 'Estimated with pending: {amount}',
  },
  'vacations.teacher.todayTitle': {
    fr: "Séances prévues aujourd'hui — Pointage en 1 clic",
    ar: 'حصص اليوم المبرمجة — تسجيل بنقرة واحدة',
    en: "Today's Scheduled Sessions — 1-Click Check-in",
  },
  'vacations.teacher.noSlotsToday': {
    fr: "Aucun créneau programmé aujourd'hui dans votre emploi du temps. Vous pouvez déclarer une séance ci-dessous.",
    ar: 'لا توجد حصص مبرمجة اليوم في جدول التوقيت. يمكنك التصريح بحصة أدناه.',
    en: 'No timetable slot scheduled for today. You can declare a session below.',
  },
  'vacations.teacher.alreadyPointed': {
    fr: 'Déjà pointée',
    ar: 'مسجلة',
    en: 'Pointed',
  },
  'vacations.teacher.pointNow': {
    fr: 'Pointer ma séance',
    ar: 'تسجيل حصتي',
    en: 'Point session',
  },
  'vacations.teacher.declareTitle': {
    fr: 'Déclarer une séance (TD / TP / Rattrapage)',
    ar: 'التصريح بحصة (TD / TP / استدراك)',
    en: 'Declare a session (TD / TP / Makeup)',
  },
  'vacations.teacher.declareBtn': {
    fr: 'Enregistrer la séance',
    ar: 'تسجيل الحصة',
    en: 'Record session',
  },
  'vacations.teacher.monthLogTitle': {
    fr: 'Mes séances du mois ({month})',
    ar: 'حصصي لشهر ({month})',
    en: 'My sessions for ({month})',
  },
};
