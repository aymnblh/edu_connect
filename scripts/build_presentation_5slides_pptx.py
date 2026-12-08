"""Generate the 5-slide executive PowerPoint deck for WaselEdu (10 min pitch + 10 min Q&A)."""
from pathlib import Path
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path("d:/Aymen/edu")
LOGO_PATH = ROOT / "edu_connect/assets/images/wasel_edu_logo.png"
OUT_PATH = ROOT / "Presentation_WaselEdu_Directeurs_5_Diapos.pptx"

# WaselEdu Brand Palette
DEEP = RGBColor(0x12, 0x3B, 0x36)       # #123b36
DEEP_DARK = RGBColor(0x0C, 0x2B, 0x27)  # #0c2b27
PRIMARY = RGBColor(0x0D, 0x65, 0x5D)    # #0d655d
PRIMARY_SOFT = RGBColor(0xE5, 0xEE, 0xEA)
GOLD = RGBColor(0xD7, 0xB1, 0x74)       # #d7b174
GOLD_DARK = RGBColor(0xA9, 0x6F, 0x24)  # #a96f24
GOLD_SOFT = RGBColor(0xFB, 0xF5, 0xEA)
PAPER = RGBColor(0xF3, 0xF1, 0xEB)      # #f3f1eb
SURFACE = RGBColor(0xFF, 0xFD, 0xF8)    # #fffdf8
BORDER = RGBColor(0xD8, 0xDD, 0xD6)     # #d8ddd6
INK = RGBColor(0x18, 0x30, 0x2E)        # #18302e
MUTED = RGBColor(0x55, 0x66, 0x61)      # #556661
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
CREAM = RGBColor(0xF7, 0xF4, 0xEB)
DANGER = RGBColor(0xB4, 0x3C, 0x2F)
DANGER_BG = RGBColor(0xFD, 0xEE, 0xED)

FONT_MAIN = "Segoe UI"


def set_bg(slide, color):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_rect(slide, left, top, width, height, fill_color, border_color=None, border_pt=1.0, rounded=False, radius=0.05):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(shape_type, left, top, width, height)
    if rounded:
        shape.adjustments[0] = radius
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    if border_color is not None:
        shape.line.color.rgb = border_color
        shape.line.width = Pt(border_pt)
    else:
        shape.line.fill.background()
    return shape


def add_textbox(slide, left, top, width, height, text="", font_size=14, bold=False,
                color=INK, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, line_spacing=1.18):
    tb = slide.shapes.add_textbox(left, top, width, height)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = Inches(0.04)
    tf.margin_right = Inches(0.04)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    p.alignment = align
    p.line_spacing = line_spacing
    if text:
        run = p.add_run()
        run.text = text
        run.font.name = FONT_MAIN
        run.font.size = Pt(font_size)
        run.font.bold = bold
        run.font.color.rgb = color
    return tb


def add_bullets(slide, left, top, width, height, items, font_size=13.5, color=INK,
                bullet_color=PRIMARY, space_after=10):
    tb = slide.shapes.add_textbox(left, top, width, height)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.04)
    tf.margin_right = Inches(0.04)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)

    for idx, item in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        p.line_spacing = 1.22

        r_bul = p.add_run()
        r_bul.text = "▸ "
        r_bul.font.name = FONT_MAIN
        r_bul.font.size = Pt(font_size)
        r_bul.font.bold = True
        r_bul.font.color.rgb = bullet_color

        if isinstance(item, tuple):
            lead, rest = item
            r1 = p.add_run()
            r1.text = lead
            r1.font.name = FONT_MAIN
            r1.font.size = Pt(font_size)
            r1.font.bold = True
            r1.font.color.rgb = color

            r2 = p.add_run()
            r2.text = rest
            r2.font.name = FONT_MAIN
            r2.font.size = Pt(font_size)
            r2.font.bold = False
            r2.font.color.rgb = MUTED if color == INK else CREAM
        else:
            r1 = p.add_run()
            r1.text = item
            r1.font.name = FONT_MAIN
            r1.font.size = Pt(font_size)
            r1.font.color.rgb = color
    return tb


def add_pill(slide, left, top, width, height, text, fill_color, text_color, border_color=None, font_size=10):
    shape = add_rect(slide, left, top, width, height, fill_color, border_color=border_color, border_pt=1.0, rounded=True, radius=0.45)
    tf = shape.text_frame
    tf.word_wrap = False
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = text
    r.font.name = FONT_MAIN
    r.font.size = Pt(font_size)
    r.font.bold = True
    r.font.color.rgb = text_color
    return shape


def add_header_footer(slide, kicker, title, slide_num, total=5, badge=None):
    set_bg(slide, PAPER)
    add_rect(slide, Inches(0), Inches(0), Inches(13.333), Inches(1.48), SURFACE)
    add_rect(slide, Inches(0), Inches(1.48), Inches(13.333), Inches(0.02), BORDER)
    add_rect(slide, Inches(0), Inches(0), Inches(13.333), Inches(0.07), DEEP)

    add_textbox(slide, Inches(0.6), Inches(0.14), Inches(9.2), Inches(0.26),
                kicker.upper(), font_size=10, bold=True, color=GOLD_DARK)
    add_textbox(slide, Inches(0.6), Inches(0.48), Inches(11.3), Inches(0.92),
                title, font_size=20.5, bold=True, color=DEEP, line_spacing=1.14)

    if badge:
        add_pill(slide, Inches(10.0), Inches(0.12), Inches(2.0), Inches(0.30),
                 badge, PRIMARY_SOFT, PRIMARY, font_size=9.5)

    if LOGO_PATH.exists():
        slide.shapes.add_picture(str(LOGO_PATH), Inches(12.22), Inches(0.34), width=Inches(0.64))

    add_rect(slide, Inches(0), Inches(7.08), Inches(13.333), Inches(0.42), SURFACE)
    add_rect(slide, Inches(0), Inches(7.06), Inches(13.333), Inches(0.02), BORDER)
    add_textbox(slide, Inches(0.6), Inches(7.14), Inches(9.5), Inches(0.28),
                "WaselEdu  ·  Présentation Directeurs (10 min pitch + 10 min questions)",
                font_size=9.5, color=MUTED)
    add_textbox(slide, Inches(11.5), Inches(7.14), Inches(1.25), Inches(0.28),
                f"{slide_num} / {total}", font_size=10, bold=True, color=DEEP, align=PP_ALIGN.RIGHT)


def set_notes(slide, text):
    notes_slide = slide.notes_slide
    tf = notes_slide.notes_text_frame
    tf.text = text.strip()


def build_deck():
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # =========================================================================
    # SLIDE 1 : ACCROCHE & ENJEU / PROBLEME
    # =========================================================================
    s1 = prs.slides.add_slide(blank)
    add_header_footer(
        s1,
        "01 · Accroche & Constat Terrain (0:00 – 1:45)",
        "Dès 80 élèves, WhatsApp et Excel vous coûtent chaque mois du temps, de l'image et de la trésorerie.",
        1,
        badge="Diagnostic École"
    )

    # Left card: 4 concise points
    add_rect(s1, Inches(0.6), Inches(1.78), Inches(6.25), Inches(4.95), SURFACE, border_color=BORDER, rounded=True, radius=0.03)
    add_rect(s1, Inches(0.6), Inches(1.78), Inches(6.25), Inches(0.07), PRIMARY)
    add_textbox(s1, Inches(0.9), Inches(2.0), Inches(5.6), Inches(0.38),
                "Les 4 sources de fatigue du quotidien", font_size=16, bold=True, color=DEEP)
    add_bullets(s1, Inches(0.9), Inches(2.55), Inches(5.65), Inches(3.85), [
        ("Communication exposée : ", "numéros personnels des enseignants visibles et groupes parents incontrôlables."),
        ("Bulletins fragiles : ", "ressaisies Excel longues, erreurs de calcul et documents papier falsifiables."),
        ("Écolage inconfortable : ", "carnets papier et relances téléphoniques gênantes pour le secrétariat."),
        ("Risques opérationnels : ", "repas préparés pour des absents, aucun suivi bus et fuite d'accès au départ d'un salarié."),
    ], font_size=13.5, space_after=14)

    # Right visual: Funnel / 4 sources -> 3 red impacts
    add_rect(s1, Inches(7.15), Inches(1.78), Inches(5.58), Inches(4.95), SURFACE, border_color=BORDER, rounded=True, radius=0.03)
    add_textbox(s1, Inches(7.42), Inches(1.98), Inches(5.0), Inches(0.35),
                "L'effet entonnoir sur votre établissement", font_size=15, bold=True, color=DEEP, align=PP_ALIGN.CENTER)

    sources = [
        ("WhatsApp", "Messages tardifs & hors cadre"),
        ("Excel", "Saisies manuelles & erreurs"),
        ("Carnets papier", "Retards d'écolage non suivis"),
        ("Bus & Cantine", "Angles morts & gaspillage"),
    ]
    for i, (label, sub) in enumerate(sources):
        y = Inches(2.48 + i * 0.62)
        add_rect(s1, Inches(7.5), y, Inches(4.88), Inches(0.5), PAPER, border_color=BORDER, rounded=True, radius=0.12)
        add_textbox(s1, Inches(7.68), y + Inches(0.08), Inches(1.75), Inches(0.34),
                    label, font_size=12, bold=True, color=DEEP)
        add_textbox(s1, Inches(9.45), y + Inches(0.09), Inches(2.8), Inches(0.32),
                    sub, font_size=11, color=MUTED)

    add_textbox(s1, Inches(7.42), Inches(4.96), Inches(5.04), Inches(0.3),
                "▼   Impact direct pour la direction   ▼", font_size=11, bold=True, color=DANGER, align=PP_ALIGN.CENTER)

    impacts = ["Heures perdues", "Image dégradée", "Trésorerie freinée"]
    for idx, imp in enumerate(impacts):
        x = Inches(7.45 + idx * 1.7)
        add_rect(s1, x, Inches(5.36), Inches(1.58), Inches(1.1), DANGER_BG, border_color=DANGER, border_pt=1.2, rounded=True, radius=0.08)
        add_textbox(s1, x + Inches(0.08), Inches(5.58), Inches(1.42), Inches(0.68),
                    imp, font_size=12.5, bold=True, color=DANGER, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

    set_notes(s1, """MINUTAGE : 0:00 – 1:45 (~1 min 45)
POSTURE : Sourire calme, regard franc. Valorisez le directeur dès la première phrase.

« Bonjour Monsieur le Directeur / Madame la Directrice, merci pour votre accueil. Mon objectif aujourd'hui n'est pas de vous présenter un logiciel complexe de plus, mais de vous montrer comment sécuriser votre établissement et alléger la charge de vos équipes en moins de 10 minutes.

Dans presque toutes les écoles privées que nous rencontrons, dès qu'on dépasse 80 élèves, quatre mêmes irritants reviennent chaque semaine : les groupes WhatsApp qui exposent vos enseignants, les bulletins sur Excel longs à vérifier, les relances d'écolage toujours gênantes au téléphone, et les angles morts sur la cantine, le transport ou le départ d'un professeur.

[PAUSE — regard direct]
Avant d'aller plus loin : parmi ces quatre points, lequel vous prend le plus d'énergie cette année ? »""")

    # =========================================================================
    # SLIDE 2 : SOLUTION & PROPOSITIONS
    # =========================================================================
    s2 = prs.slides.add_slide(blank)
    add_header_footer(
        s2,
        "02 · Solution & Propositions (1:45 – 4:00)",
        "Une seule application algérienne, 7 rôles cloisonnés et 0 % de commission.",
        2,
        badge="Écosystème Unifié"
    )

    # Left: 4 concise points
    add_rect(s2, Inches(0.6), Inches(1.78), Inches(5.6), Inches(4.95), SURFACE, border_color=BORDER, rounded=True, radius=0.03)
    add_rect(s2, Inches(0.6), Inches(1.78), Inches(5.6), Inches(0.07), GOLD_DARK)
    add_textbox(s2, Inches(0.88), Inches(2.0), Inches(5.05), Inches(0.38),
                "Ce que WaselEdu unifie sans tout mélanger", font_size=15.5, bold=True, color=DEEP)
    add_bullets(s2, Inches(0.88), Inches(2.55), Inches(5.05), Inches(3.9), [
        ("Pensé pour notre système : ", "arabe, français, anglais, semaine dimanche–jeudi, 3 trimestres et barème sur 20."),
        ("7 espaces étanches : ", "Direction, Secrétariat, Enseignants, Parents, Infirmerie, Cantine et Chauffeurs."),
        ("Pédagogie maîtrisée : ", "appel en 20 secondes et aucune note publiée sans validation de la direction."),
        ("Trésorerie au guichet : ", "espèces, CCP/BaridiMob, chèque ou virement — reçu PDF en 5s et rappels polis auto."),
    ], font_size=13, space_after=14)

    # Right visual: Hub & Spoke diagram (Director at center + 6 isolated roles)
    add_rect(s2, Inches(6.45), Inches(1.78), Inches(6.28), Inches(4.95), SURFACE, border_color=BORDER, rounded=True, radius=0.03)
    add_textbox(s2, Inches(6.65), Inches(1.96), Inches(5.88), Inches(0.34),
                "Architecture cloisonnée : chacun voit uniquement son périmètre",
                font_size=13.5, bold=True, color=DEEP, align=PP_ALIGN.CENTER)

    # Center Director box
    add_rect(s2, Inches(8.34), Inches(3.55), Inches(2.5), Inches(1.05), DEEP, border_color=GOLD, border_pt=2.0, rounded=True, radius=0.12)
    add_textbox(s2, Inches(8.42), Inches(3.64), Inches(2.34), Inches(0.86),
                "DIRECTION\nTour de contrôle\n& validation 100 %", font_size=12, bold=True, color=WHITE, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

    roles = [
        (Inches(6.72), Inches(2.48), "Secrétariat", "Inscriptions & reçus", PRIMARY_SOFT, PRIMARY),
        (Inches(10.22), Inches(2.48), "Enseignants", "Appel 20s & notes", PRIMARY_SOFT, PRIMARY),
        (Inches(6.72), Inches(3.72), "Parents", "Leurs enfants seuls", GOLD_SOFT, GOLD_DARK),
        (Inches(10.22), Inches(3.72), "Infirmerie", "Fiches santé isolées", PRIMARY_SOFT, PRIMARY),
        (Inches(6.72), Inches(4.96), "Cantine (option)", "Repas & allergies", GOLD_SOFT, GOLD_DARK),
        (Inches(10.22), Inches(4.96), "Chauffeur (option)", "Bus & anti-oubli", GOLD_SOFT, GOLD_DARK),
    ]
    for rx, ry, rtitle, rsub, rbg, rcol in roles:
        add_rect(s2, rx, ry, Inches(1.96), Inches(0.85), rbg, border_color=rcol, border_pt=1.1, rounded=True, radius=0.12)
        add_textbox(s2, rx + Inches(0.06), ry + Inches(0.08), Inches(1.84), Inches(0.32),
                    rtitle, font_size=11.5, bold=True, color=DEEP, align=PP_ALIGN.CENTER)
        add_textbox(s2, rx + Inches(0.06), ry + Inches(0.42), Inches(1.84), Inches(0.32),
                    rsub, font_size=10, color=MUTED, align=PP_ALIGN.CENTER)

    # Bottom badges inside right card
    add_pill(s2, Inches(6.72), Inches(6.1), Inches(1.82), Inches(0.38), "AR · FR · EN", DEEP, GOLD, font_size=9.5)
    add_pill(s2, Inches(8.68), Inches(6.1), Inches(1.82), Inches(0.38), "Dim – Jeu · /20", PRIMARY, WHITE, font_size=9.5)
    add_pill(s2, Inches(10.64), Inches(6.1), Inches(1.82), Inches(0.38), "0 % Commission", GOLD_DARK, WHITE, font_size=9.5)

    set_notes(s2, """MINUTAGE : 1:45 – 4:00 (~2 min 15)
CONSEIL : Insistez davantage sur le pilier correspondant à la réponse donnée par le directeur à la diapo 1.

« Pour répondre à ces irritants sans alourdir le quotidien, nous avons conçu WaselEdu autour d'une règle simple : une seule application sur ordinateur et smartphone (Android/iOS), mais avec 7 rôles strictement cloisonnés.

Vous, à la direction, gardez la tour de contrôle : aucune note n'est publiée sans votre validation et vous suivez les élèves à risque via l'écran Vigilance. Chaque enseignant ne voit que ses classes et fait l'appel en 20 secondes. Chaque parent ne voit que ses enfants, sans jamais accéder aux contacts des autres familles.

Côté finance, vous ne changez rien à vos habitudes : les parents règlent toujours au guichet en dinars — espèces, CCP, BaridiMob ou chèque — avec 0 % de commission. En 5 secondes, la secrétaire édite le reçu PDF avec votre logo sur le téléphone du parent, et nos rappels automatiques courtois relancent les retards entre 8h et 20h à votre place. Et si vous avez un bus ou une cantine, ces modules s'activent en un clic : effectif repas ajusté dès l'appel du matin et pointage bus avec verrou anti-oubli d'enfant, même sans 4G. »""")

    # =========================================================================
    # SLIDE 3 : PREUVES (DONNEES, EXEMPLE & SECURITE)
    # =========================================================================
    s3 = prs.slides.add_slide(blank)
    add_header_footer(
        s3,
        "03 · Preuves & Confiance (4:00 – 6:15)",
        "Des bulletins infalsifiables par QR code et des données isolées sous votre contrôle total.",
        3,
        badge="Preuves & Sécurité"
    )

    # Left: 4 proof points
    add_rect(s3, Inches(0.6), Inches(1.78), Inches(6.0), Inches(4.95), SURFACE, border_color=BORDER, rounded=True, radius=0.03)
    add_rect(s3, Inches(0.6), Inches(1.78), Inches(6.0), Inches(0.07), DEEP)
    add_textbox(s3, Inches(0.88), Inches(2.0), Inches(5.4), Inches(0.38),
                "Des preuves vérifiables dès aujourd'hui", font_size=15.5, bold=True, color=DEEP)
    add_bullets(s3, Inches(0.88), Inches(2.55), Inches(5.4), Inches(3.9), [
        ("Preuve immédiate : ", "bulletin trimestriel figé au logo de l'école, mentions algériennes et QR code vérifiable en ligne."),
        ("Pilotage chiffré : ", "Bilan Mensuel PDF le 1er du mois et alerte précoce (moyenne < 10, chute de 2 points, absences)."),
        ("Cloisonnement strict : ", "base de données isolée par école, fiches santé chiffrées (Loi 18-07) et zéro publicité."),
        ("Réaction en 1 clic : ", "accès uniquement sur code école et déconnexion instantanée de tous les appareils d'un sortant."),
    ], font_size=13, space_after=14)

    # Right top: Bulletin QR mockup card
    add_rect(s3, Inches(6.85), Inches(1.78), Inches(5.88), Inches(2.95), DEEP, border_color=GOLD, border_pt=1.5, rounded=True, radius=0.04)
    add_textbox(s3, Inches(7.15), Inches(1.98), Inches(3.8), Inches(0.3),
                "DÉMO PAPIER EN DIRECT", font_size=10, bold=True, color=GOLD)
    add_textbox(s3, Inches(7.15), Inches(2.3), Inches(3.75), Inches(0.65),
                "Bulletin Trimestriel Certifié\nLogo École · Mentions · Rang", font_size=16, bold=True, color=WHITE, line_spacing=1.2)
    add_textbox(s3, Inches(7.15), Inches(3.05), Inches(3.75), Inches(1.4),
                "• Document figé à la publication\n• Tableau d'honneur / Encouragements / Félicitations\n• Vérifiable par n'importe quel téléphone via QR code",
                font_size=11.5, color=CREAM, line_spacing=1.3)

    # Simulated QR code badge on the right of the dark card
    add_rect(s3, Inches(11.08), Inches(2.22), Inches(1.38), Inches(1.38), WHITE, border_color=GOLD, border_pt=2, rounded=True, radius=0.08)
    add_textbox(s3, Inches(11.12), Inches(2.38), Inches(1.3), Inches(1.06),
                "SCAN\nQR CODE\nVÉRIFIÉ", font_size=12, bold=True, color=DEEP, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    add_pill(s3, Inches(11.02), Inches(3.75), Inches(1.5), Inches(0.34), "Anti-Falsification", GOLD, DEEP_DARK, font_size=9)

    # Right bottom: 3 proof stat boxes
    stats = [
        ("20 sec", "Pour faire l'appel\n& alerter les parents"),
        ("5 sec", "Pour éditer un reçu\nécolage PDF officiel"),
        ("1 clic", "Déconnexion globale\n& audit Loi 18-07"),
    ]
    for idx, (big, desc) in enumerate(stats):
        sx = Inches(6.85 + idx * 2.0)
        add_rect(s3, sx, Inches(4.92), Inches(1.88), Inches(1.81), SURFACE, border_color=BORDER, rounded=True, radius=0.06)
        add_rect(s3, sx, Inches(4.92), Inches(1.88), Inches(0.06), PRIMARY if idx != 1 else GOLD_DARK)
        add_textbox(s3, sx + Inches(0.1), Inches(5.15), Inches(1.68), Inches(0.55),
                    big, font_size=24, bold=True, color=PRIMARY if idx != 1 else GOLD_DARK, align=PP_ALIGN.CENTER)
        add_textbox(s3, sx + Inches(0.1), Inches(5.75), Inches(1.68), Inches(0.8),
                    desc, font_size=11, color=MUTED, align=PP_ALIGN.CENTER, line_spacing=1.2)

    set_notes(s3, """MINUTAGE : 4:00 – 6:15 (~2 min 15)
GESTE FORT : Tendez le bulletin papier imprimé au directeur et invitez-le à scanner le QR code avec son propre téléphone !

« Un directeur ne décide pas sur des promesses, mais sur des preuves concrètes. Voici ce qui fait immédiatement la différence auprès de vos parents.

[Tendez le bulletin imprimé] Je vous invite à scanner ce QR code avec votre téléphone : vous voyez s'afficher la vérification officielle du bulletin. Une fois publié avec votre logo et les mentions algériennes — Tableau d'honneur, Encouragements, Félicitations — le document est figé : personne ne peut falsifier une moyenne sur papier.

En parallèle, chaque 1er du mois, vous recevez automatiquement votre Bilan Mensuel PDF avec les taux de présence et les encaissements comparés au mois précédent.

Et côté confidentialité : personne ne peut s'inscrire seul de l'extérieur ; tout part d'un code généré par votre administration. Vos données sont isolées techniquement des autres écoles, vos fiches santé sont chiffrées avec consentement parental conforme à la Loi 18-07, et si un enseignant quitte l'établissement, un seul clic coupe immédiatement toutes ses sessions sur tous ses appareils. »""")

    # =========================================================================
    # SLIDE 4 : BENEFICES & RENTABILITE (ROI)
    # =========================================================================
    s4 = prs.slides.add_slide(blank)
    add_header_footer(
        s4,
        "04 · Bénéfices & Rentabilité (6:15 – 8:15)",
        "Opérationnel en 24 heures et rentabilisé dès 2 à 3 retards d'écolage récupérés.",
        4,
        badge="Déploiement 24h & ROI"
    )

    # Top row: 4 concise points in clean horizontal card
    add_rect(s4, Inches(0.6), Inches(1.74), Inches(12.13), Inches(2.28), SURFACE, border_color=BORDER, rounded=True, radius=0.03)
    add_rect(s4, Inches(0.6), Inches(1.74), Inches(0.08), Inches(2.28), PRIMARY)
    add_bullets(s4, Inches(0.88), Inches(1.88), Inches(11.6), Inches(2.05), [
        ("Mise en route express : ", "création avec votre logo, import de votre fichier Excel et cartes QR parents prêtes le lendemain."),
        ("Tarif transparent tout inclus : ", "2 000 DA (1–150 élèves), 1 700 DA (151–400), 1 400 DA (> 400) HT/élève/an (forfait min. 180 000 DA HT)."),
        ("Exemple concret (200 élèves) : ", "385 000 DA HT/an (~160 DA/élève/mois), ramené à 308 000 DA HT avec l'offre Écoles Pionnières (−20 %)."),
        ("Effet levier immédiat : ", "représente moins de 2 % d'une mensualité et inclut +2 mois offerts par parrainage."),
    ], font_size=12.5, space_after=6)

    # Bottom left visual: 24h Deployment timeline
    add_rect(s4, Inches(0.6), Inches(4.22), Inches(6.05), Inches(2.58), SURFACE, border_color=BORDER, rounded=True, radius=0.04)
    add_textbox(s4, Inches(0.85), Inches(4.36), Inches(5.55), Inches(0.32),
                "Déploiement sans informaticien en 24 heures", font_size=14, bold=True, color=DEEP)

    steps_24h = [
        ("1. Matin", "Import Excel\nélèves & profs", PRIMARY_SOFT, PRIMARY),
        ("2. Jour 1", "Impression des\ncartes QR parents", GOLD_SOFT, GOLD_DARK),
        ("3. Jour 2", "École active\nen temps réel", PRIMARY_SOFT, DEEP),
    ]
    for idx, (st_t, st_d, st_bg, st_c) in enumerate(steps_24h):
        sx = Inches(0.85 + idx * 1.92)
        add_rect(s4, sx, Inches(4.84), Inches(1.76), Inches(1.68), st_bg, border_color=st_c, border_pt=1.2, rounded=True, radius=0.08)
        add_textbox(s4, sx + Inches(0.08), Inches(4.98), Inches(1.6), Inches(0.34),
                    st_t, font_size=12, bold=True, color=st_c, align=PP_ALIGN.CENTER)
        add_textbox(s4, sx + Inches(0.08), Inches(5.38), Inches(1.6), Inches(0.95),
                    st_d, font_size=11.5, bold=True, color=INK, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)

    # Bottom right visual: ROI Comparison & Pioneer Offer box
    add_rect(s4, Inches(6.88), Inches(4.22), Inches(5.85), Inches(2.58), DEEP, border_color=GOLD, border_pt=1.5, rounded=True, radius=0.04)
    add_textbox(s4, Inches(7.15), Inches(4.38), Inches(5.3), Inches(0.3),
                "EXEMPLE CONCRET : ÉCOLE DE 200 ÉLÈVES", font_size=10.5, bold=True, color=GOLD)

    add_rect(s4, Inches(7.15), Inches(4.8), Inches(2.52), Inches(1.22), DEEP_DARK, border_color=BORDER, rounded=True, radius=0.08)
    add_textbox(s4, Inches(7.25), Inches(4.9), Inches(2.32), Inches(0.3),
                "Tarif catalogue HT", font_size=10.5, color=CREAM, align=PP_ALIGN.CENTER)
    add_textbox(s4, Inches(7.25), Inches(5.22), Inches(2.32), Inches(0.45),
                "385 000 DA/an", font_size=17, bold=True, color=WHITE, align=PP_ALIGN.CENTER)
    add_textbox(s4, Inches(7.25), Inches(5.68), Inches(2.32), Inches(0.28),
                "~160 DA / élève / mois", font_size=10, color=GOLD, align=PP_ALIGN.CENTER)

    add_rect(s4, Inches(9.88), Inches(4.8), Inches(2.58), Inches(1.22), GOLD_SOFT, border_color=GOLD, border_pt=1.5, rounded=True, radius=0.08)
    add_textbox(s4, Inches(9.96), Inches(4.9), Inches(2.42), Inches(0.3),
                "10 Écoles Pionnières (−20 %)", font_size=10, bold=True, color=GOLD_DARK, align=PP_ALIGN.CENTER)
    add_textbox(s4, Inches(9.96), Inches(5.22), Inches(2.42), Inches(0.45),
                "308 000 DA/an", font_size=17, bold=True, color=DEEP, align=PP_ALIGN.CENTER)
    add_textbox(s4, Inches(9.96), Inches(5.68), Inches(2.42), Inches(0.28),
                "1re année · Accès IA prioritaire", font_size=9.5, bold=True, color=PRIMARY, align=PP_ALIGN.CENTER)

    add_textbox(s4, Inches(7.15), Inches(6.18), Inches(5.32), Inches(0.45),
                "✓ Moins de 2 % d'une mensualité  ·  ✓ Rentabilisé dès 2–3 retards récupérés",
                font_size=11, bold=True, color=GOLD, align=PP_ALIGN.CENTER)

    set_notes(s4, """MINUTAGE : 6:15 – 8:15 (~2 min)
ACTION LIVE : Demandez le nombre d'élèves exact de son école pour personnaliser le calcul à voix haute.

« Deux freins légitimes arrêtent souvent les écoles : la peur d'une mise en place compliquée et le coût.

Sur le déploiement : aucun matériel à acheter, aucun besoin d'attendre septembre. En 24 heures, nous importons ensemble votre fichier Excel d'élèves et d'enseignants, vous imprimez les cartes QR parents par classe — un parent l'active en 30 secondes dans sa langue — et dès le lendemain matin l'école tourne.

Sur le budget : une seule formule tout inclus par tranches progressives. Pour une école de 200 élèves, cela revient au tarif catalogue à 385 000 DA HT par an, soit environ 160 DA par élève et par mois — moins de 2 % d'une mensualité. Avec notre programme des 10 Écoles Pionnières (−20 % la première année), cela descend à 308 000 DA HT. Concrètement, il suffit que les rappels automatiques vous fassent rentrer 2 ou 3 retards d'écolage dans l'année pour que la solution soit entièrement autofinancée. »""")

    # =========================================================================
    # SLIDE 5 : PROCHAINES ETAPES & CONCLUSION / CALL TO ACTION
    # =========================================================================
    s5 = prs.slides.add_slide(blank)
    set_bg(s5, DEEP)
    add_rect(s5, Inches(0), Inches(0), Inches(13.333), Inches(0.08), GOLD)

    if LOGO_PATH.exists():
        s5.shapes.add_picture(str(LOGO_PATH), Inches(0.6), Inches(0.42), width=Inches(0.68))

    add_textbox(s5, Inches(1.42), Inches(0.42), Inches(5.5), Inches(0.32),
                "WaselEdu  ·  05 · Prochaines étapes & Appel à l'action", font_size=11.5, bold=True, color=GOLD)
    add_textbox(s5, Inches(1.42), Inches(0.75), Inches(5.5), Inches(0.3),
                "Offre de lancement sans risque (8:15 – 10:00)", font_size=11, color=CREAM)

    add_pill(s5, Inches(9.55), Inches(0.48), Inches(3.18), Inches(0.44),
             "1er Trimestre 100 % Offert", GOLD, DEEP_DARK, font_size=11.5)

    # Key message title
    add_textbox(s5, Inches(0.6), Inches(1.42), Inches(12.1), Inches(1.05),
                "Testez WaselEdu dans votre école pendant tout un trimestre avant de payer un seul dinar.",
                font_size=28, bold=True, color=WHITE, line_spacing=1.15)

    add_textbox(s5, Inches(0.6), Inches(2.58), Inches(11.5), Inches(0.45),
                "À l'activation, toute la plateforme est offerte jusqu'à la fin du trimestre en cours (plus le trimestre suivant complet s'il reste moins de 30 jours).",
                font_size=13, color=CREAM)

    # 3 step cards
    next_steps = [
        ("ÉTAPE 1 · MAINTENANT (3 MIN)", "Démo live sur écran",
         "• Encaissement reçu PDF en 5s\n• Appel en classe + alerte parent\n• Tableau de vigilance & QR code", False),
        ("ÉTAPE 2 · SOUS 24–48H", "Ouverture & Import Excel",
         "• Création de votre espace + logo\n• Import accompagné de votre Excel\n• Zéro saisie manuelle requise", False),
        ("ÉTAPE 3 · TOUT LE TRIMESTRE", "Décision sur preuves réelles",
         "• Test avec équipe, parents et bus\n• 0 DA à l'activation, sans engagement\n• Poursuite validée par vos résultats", True),
    ]
    for idx, (k, t, b, highlight) in enumerate(next_steps):
        cx = Inches(0.6 + idx * 4.12)
        bg = GOLD_SOFT if highlight else DEEP_DARK
        brd = GOLD
        add_rect(s5, cx, Inches(3.32), Inches(3.88), Inches(2.65), bg, border_color=brd, border_pt=1.5 if highlight else 1.0, rounded=True, radius=0.05)
        add_textbox(s5, cx + Inches(0.22), Inches(3.52), Inches(3.44), Inches(0.28),
                    k, font_size=10, bold=True, color=GOLD_DARK if highlight else GOLD)
        add_textbox(s5, cx + Inches(0.22), Inches(3.86), Inches(3.44), Inches(0.42),
                    t, font_size=16.5, bold=True, color=DEEP if highlight else WHITE)
        add_textbox(s5, cx + Inches(0.22), Inches(4.42), Inches(3.44), Inches(1.35),
                    b, font_size=12, color=INK if highlight else CREAM, line_spacing=1.42)

    # Bottom CTA bar
    add_rect(s5, Inches(0), Inches(6.48), Inches(13.333), Inches(1.02), DEEP_DARK)
    add_rect(s5, Inches(0), Inches(6.46), Inches(13.333), Inches(0.02), GOLD)
    add_textbox(s5, Inches(0.6), Inches(6.62), Inches(8.6), Inches(0.7),
                "Prochaine action : « Préférez-vous voir 3 minutes de démo maintenant, ou ouvrir votre espace et caler l'import Excel demain ? »",
                font_size=13.5, bold=True, color=GOLD, anchor=MSO_ANCHOR.MIDDLE)
    add_textbox(s5, Inches(11.3), Inches(6.72), Inches(1.45), Inches(0.42),
                "5 / 5", font_size=11, bold=True, color=CREAM, align=PP_ALIGN.RIGHT)

    set_notes(s5, """MINUTAGE : 8:15 – 10:00 (~1 min 45)
POSTURE : Ton calme et confiant. Laissez 2 secondes de silence après l'annonce du trimestre offert, puis posez le choix alternatif.

« Vous n'avez pas à me croire sur parole : vous pouvez le vérifier dans votre propre établissement sans prendre le moindre risque financier.

À l'ouverture de votre compte, votre premier trimestre est 100 % offert — et s'il reste moins de 30 jours dans le trimestre en cours, nous vous offrons également le trimestre suivant complet. Vous testez avec votre secrétariat, vos professeurs et vos parents avant de payer un seul dinar.

Pour passer à l'action simplement, je vous propose deux options dès maintenant : soit nous regardons 3 minutes en direct sur mon écran comment sort un reçu PDF et un appel en classe, soit nous ouvrons immédiatement votre espace et calons un créneau de 20 minutes demain avec votre secrétariat pour importer votre liste Excel.

Par quoi préférez-vous commencer, et quelles sont vos questions ? »""")

    prs.save(str(OUT_PATH))
    print(f"Saved: {OUT_PATH}")


if __name__ == "__main__":
    build_deck()
