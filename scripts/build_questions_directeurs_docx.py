"""Generate the executive Word Q&A & Delivery Prep document for WaselEdu (Directors pitch)."""
from pathlib import Path
from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path("d:/Aymen/edu")
LOGO_PATH = ROOT / "edu_connect/assets/images/wasel_edu_logo.png"
OUT_PATH = ROOT / "Questions_Reponses_Directeurs_WaselEdu.docx"

# WaselEdu Brand Palette
DEEP = RGBColor(0x12, 0x3B, 0x36)       # #123b36
PRIMARY = RGBColor(0x0D, 0x65, 0x5D)    # #0d655d
GOLD_DARK = RGBColor(0xA9, 0x6F, 0x24)  # #a96f24
INK = RGBColor(0x18, 0x30, 0x2E)        # #18302e
MUTED = RGBColor(0x55, 0x66, 0x61)      # #556661
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

HEX_DEEP = "123B36"
HEX_PRIMARY_SOFT = "E5EEEA"
HEX_GOLD_SOFT = "FBF5EA"
HEX_PAPER = "F3F1EB"
HEX_BORDER = "D8DDD6"
HEX_DANGER_SOFT = "FDEEED"

FONT_NAME = "Segoe UI"


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_borders(cell, color=HEX_BORDER, size="6"):
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.first_child_found_in("w:tcBorders")
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "left", "bottom", "right"):
        el = borders.find(qn(f"w:{edge}"))
        if el is None:
            el = OxmlElement(f"w:{edge}")
            borders.append(el)
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), size)
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), color)


def set_table_margins(table, top=90, start=140, bottom=90, end=140):
    tbl_pr = table._tbl.tblPr
    margins = tbl_pr.first_child_found_in("w:tblCellMar")
    if margins is None:
        margins = OxmlElement("w:tblCellMar")
        tbl_pr.append(margins)
    for side, val in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = margins.find(qn(f"w:{side}"))
        if node is None:
            node = OxmlElement(f"w:{side}")
            margins.append(node)
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")


def prevent_row_split(row):
    tr_pr = row._tr.get_or_add_trPr()
    if tr_pr.find(qn("w:cantSplit")) is None:
        tr_pr.append(OxmlElement("w:cantSplit"))


def set_col_widths(table, widths_inches):
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    widths_dxa = [int(w * 1440) for w in widths_inches]
    tbl_pr = table._tbl.tblPr
    tbl_w = tbl_pr.first_child_found_in("w:tblW")
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:type"), "dxa")
    tbl_w.set(qn("w:w"), str(sum(widths_dxa)))

    for row in table.rows:
        for idx, w_in in enumerate(widths_inches):
            cell = row.cells[idx]
            cell.width = Inches(w_in)
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.first_child_found_in("w:tcW")
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:type"), "dxa")
            tc_w.set(qn("w:w"), str(int(w_in * 1440)))


def fmt_run(run, size=10.5, color=INK, bold=False, italic=False):
    run.font.name = FONT_NAME
    r_pr = run._element.get_or_add_rPr()
    r_fonts = r_pr.find(qn("w:rFonts"))
    if r_fonts is None:
        r_fonts = OxmlElement("w:rFonts")
        r_pr.insert(0, r_fonts)
    r_fonts.set(qn("w:ascii"), FONT_NAME)
    r_fonts.set(qn("w:hAnsi"), FONT_NAME)
    run.font.size = Pt(size)
    run.font.color.rgb = color
    run.bold = bold
    run.italic = italic


def add_p(doc, text="", size=10.5, color=INK, bold=False, italic=False, before=0, after=6, line=1.22, align=None):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(before)
    p.paragraph_format.space_after = Pt(after)
    p.paragraph_format.line_spacing = line
    if align is not None:
        p.alignment = align
    if text:
        r = p.add_run(text)
        fmt_run(r, size=size, color=color, bold=bold, italic=italic)
    return p


def add_section_title(doc, kicker, title):
    p_k = add_p(doc, kicker.upper(), size=9, color=GOLD_DARK, bold=True, before=14, after=2)
    p_k.paragraph_format.keep_with_next = True
    p_t = add_p(doc, title, size=15, color=DEEP, bold=True, before=0, after=8)
    p_t.paragraph_format.keep_with_next = True
    p_pr = p_t._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "10")
    bottom.set(qn("w:space"), "4")
    bottom.set(qn("w:color"), "D7B174")
    p_bdr.append(bottom)
    p_pr.append(p_bdr)


def add_qa_block(doc, num, category_tag, question, answer, advice, relaunch, tag_fill=HEX_PRIMARY_SOFT):
    tbl = doc.add_table(rows=4, cols=1)
    set_table_margins(tbl, top=80, start=140, bottom=80, end=140)
    set_col_widths(tbl, [6.7])

    # Row 0: Question header
    r0 = tbl.rows[0]
    prevent_row_split(r0)
    c0 = r0.cells[0]
    set_cell_shading(c0, HEX_DEEP)
    set_cell_borders(c0, HEX_DEEP, "6")
    p0 = c0.paragraphs[0]
    p0.paragraph_format.space_before = Pt(2)
    p0.paragraph_format.space_after = Pt(2)
    p0.paragraph_format.keep_with_next = True
    rt = p0.add_run(f"Q{num}  ·  {category_tag}\n")
    fmt_run(rt, size=8.5, color=RGBColor(0xD7, 0xB1, 0x74), bold=True)
    rq = p0.add_run(f"« {question} »")
    fmt_run(rq, size=11, color=WHITE, bold=True)

    # Row 1: Factual answer
    r1 = tbl.rows[1]
    prevent_row_split(r1)
    c1 = r1.cells[0]
    set_cell_shading(c1, "FFFFFF")
    set_cell_borders(c1, HEX_BORDER, "6")
    p1 = c1.paragraphs[0]
    p1.paragraph_format.space_before = Pt(2)
    p1.paragraph_format.space_after = Pt(2)
    p1.paragraph_format.line_spacing = 1.24
    r1a = p1.add_run("Réponse factuelle : ")
    fmt_run(r1a, size=10, color=PRIMARY, bold=True)
    r1b = p1.add_run(answer)
    fmt_run(r1b, size=10, color=INK)

    # Row 2: Tone & posture advice
    r2 = tbl.rows[2]
    prevent_row_split(r2)
    c2 = r2.cells[0]
    set_cell_shading(c2, tag_fill)
    set_cell_borders(c2, HEX_BORDER, "6")
    p2 = c2.paragraphs[0]
    p2.paragraph_format.space_before = Pt(2)
    p2.paragraph_format.space_after = Pt(2)
    p2.paragraph_format.line_spacing = 1.2
    r2a = p2.add_run("Ton & posture : ")
    fmt_run(r2a, size=9.5, color=DEEP, bold=True)
    r2b = p2.add_run(advice)
    fmt_run(r2b, size=9.5, color=MUTED)

    # Row 3: Relaunch
    r3 = tbl.rows[3]
    prevent_row_split(r3)
    c3 = r3.cells[0]
    set_cell_shading(c3, HEX_GOLD_SOFT)
    set_cell_borders(c3, HEX_BORDER, "6")
    p3 = c3.paragraphs[0]
    p3.paragraph_format.space_before = Pt(2)
    p3.paragraph_format.space_after = Pt(2)
    p3.paragraph_format.line_spacing = 1.2
    r3a = p3.add_run("Relance pour reprendre la main : ")
    fmt_run(r3a, size=9.5, color=GOLD_DARK, bold=True)
    r3b = p3.add_run(f"« {relaunch} »")
    fmt_run(r3b, size=9.5, color=INK, italic=True)

    add_p(doc, "", after=6, before=0)


def add_callout_card(doc, title, bullets, fill=HEX_PRIMARY_SOFT, title_color=DEEP):
    tbl = doc.add_table(rows=1, cols=1)
    set_table_margins(tbl, top=100, start=160, bottom=100, end=160)
    set_col_widths(tbl, [6.7])
    row = tbl.rows[0]
    prevent_row_split(row)
    cell = row.cells[0]
    set_cell_shading(cell, fill)
    set_cell_borders(cell, HEX_BORDER, "8")
    p0 = cell.paragraphs[0]
    p0.paragraph_format.space_before = Pt(0)
    p0.paragraph_format.space_after = Pt(6)
    rt = p0.add_run(title)
    fmt_run(rt, size=11.5, color=title_color, bold=True)

    for idx, item in enumerate(bullets, start=1):
        p = cell.add_paragraph()
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.line_spacing = 1.22
        if isinstance(item, tuple):
            lead, body = item
            r1 = p.add_run(f"{idx}. {lead} ")
            fmt_run(r1, size=10, color=DEEP, bold=True)
            r2 = p.add_run(body)
            fmt_run(r2, size=10, color=INK)
        else:
            r1 = p.add_run(f"• {item}")
            fmt_run(r1, size=10, color=INK)

    add_p(doc, "", after=6, before=0)


def build_doc():
    doc = Document()

    for section in doc.sections:
        section.top_margin = Inches(0.7)
        section.bottom_margin = Inches(0.7)
        section.left_margin = Inches(0.88)
        section.right_margin = Inches(0.88)

        # Running header & footer
        section.different_first_page_header_footer = True
        hdr = section.header.paragraphs[0]
        hdr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        rh = hdr.add_run("WaselEdu  ·  Préparation Directeurs : Questions-Réponses & Conseils d'Oral")
        fmt_run(rh, size=8.5, color=MUTED)

        ftr = section.footer.paragraphs[0]
        ftr.alignment = WD_ALIGN_PARAGRAPH.CENTER
        rf = ftr.add_run("Document de préparation interne  ·  Présentation 10 min + Q&A 10 min")
        fmt_run(rf, size=8.5, color=MUTED)

    # =========================================================================
    # HERO BANNER
    # =========================================================================
    banner = doc.add_table(rows=1, cols=2 if LOGO_PATH.exists() else 1)
    set_table_margins(banner, top=140, start=180, bottom=140, end=180)
    if LOGO_PATH.exists():
        set_col_widths(banner, [5.5, 1.2])
    else:
        set_col_widths(banner, [6.7])

    c_txt = banner.rows[0].cells[0]
    set_cell_shading(c_txt, HEX_DEEP)
    set_cell_borders(c_txt, HEX_DEEP, "6")
    c_txt.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    p = c_txt.paragraphs[0]
    p.paragraph_format.space_after = Pt(4)
    r_k = p.add_run("WASELEDU  ·  DOSSIER DE PRÉPARATION DIRECTEURS\n")
    fmt_run(r_k, size=9, color=RGBColor(0xD7, 0xB1, 0x74), bold=True)
    r_t = p.add_run("15 Questions-Réponses & Conseils de Délivrance\n")
    fmt_run(r_t, size=18, color=WHITE, bold=True)
    r_s = p.add_run("Objectif : Convaincre un(e) directeur/directrice  |  Format : 20 min (10 min pitch + 10 min Q&A)")
    fmt_run(r_s, size=10, color=RGBColor(0xE5, 0xEE, 0xEA))

    if LOGO_PATH.exists():
        c_img = banner.rows[0].cells[1]
        set_cell_shading(c_img, HEX_DEEP)
        set_cell_borders(c_img, HEX_DEEP, "6")
        c_img.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p_img = c_img.paragraphs[0]
        p_img.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p_img.add_run().add_picture(str(LOGO_PATH), width=Inches(0.82))

    add_p(doc, "", after=6)

    # =========================================================================
    # RECAP TABLE: 5 SLIDES STRUCTURE
    # =========================================================================
    add_section_title(doc, "Rappel du déroulé", "Plan minute des 5 diapositives (10 minutes)")

    plan_rows = [
        ("Diapo 1", "0:00 – 1:45", "Accroche & Problème", "WhatsApp, bulletins Excel, relances écolage et angles morts bus/cantine + question de diagnostic."),
        ("Diapo 2", "1:45 – 4:00", "Solution & 7 Rôles", "Application trilingue (AR/FR/EN), semaine Dim–Jeu, /20, 7 espaces cloisonnés, paiement guichet 0 % commission."),
        ("Diapo 3", "4:00 – 6:15", "Preuves & Sécurité", "Scan en direct du bulletin QR code, Bilan Mensuel PDF, isolation par école, déconnexion 1 clic, Loi 18-07."),
        ("Diapo 4", "6:15 – 8:15", "Bénéfices & ROI", "Mise en route en 24h via Excel, grille dégressive (ex. 200 élèves = 385k DA, ou 308k DA Pionniers −20 %)."),
        ("Diapo 5", "8:15 – 10:00", "Prochaines étapes", "1er trimestre 100 % offert + choix alternatif (démo 3 min maintenant ou ouverture espace & import 24h)."),
    ]
    ptbl = doc.add_table(rows=len(plan_rows) + 1, cols=4)
    set_table_margins(ptbl, top=70, start=100, bottom=70, end=100)
    set_col_widths(ptbl, [0.85, 1.05, 1.65, 3.15])

    headers = ["Slide", "Minutage", "Étape", "Message clé & Action"]
    for i, h in enumerate(headers):
        cell = ptbl.rows[0].cells[i]
        set_cell_shading(cell, HEX_DEEP)
        set_cell_borders(cell, HEX_DEEP, "6")
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(2)
        fmt_run(p.add_run(h), size=9.5, color=WHITE, bold=True)

    for r_idx, row_data in enumerate(plan_rows, start=1):
        row = ptbl.rows[r_idx]
        prevent_row_split(row)
        bg = HEX_PAPER if r_idx % 2 == 0 else "FFFFFF"
        for c_idx, val in enumerate(row_data):
            cell = row.cells[c_idx]
            set_cell_shading(cell, bg)
            set_cell_borders(cell, HEX_BORDER, "6")
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(2)
            fmt_run(p.add_run(val), size=9.5, color=DEEP if c_idx in (0, 2) else INK, bold=(c_idx in (0, 2)))

    # =========================================================================
    # LIVRABLE 2 : 15 QUESTIONS-REPONSES
    # =========================================================================
    add_section_title(doc, "Livrable 2 · Partie A", "Questions simples de compréhension (Q1 à Q3)")

    add_qa_block(
        doc, 1, "Compréhension · Matériel",
        "Faut-il acheter des ordinateurs, des tablettes ou installer un serveur dans l'école ?",
        "Non, aucun matériel ni serveur local n'est requis. WaselEdu fonctionne sur les navigateurs Web de vos ordinateurs existants et sur des applications mobiles dédiées pour Android et iOS. Vos équipes et vos parents utilisent simplement leurs téléphones ou les postes actuels du secrétariat. L'hébergement et les sauvegardes sont entièrement inclus dans l'abonnement.",
        "Ton léger et rassurant, paumes ouvertes pour dissiper d'emblée la peur de la lourdeur technique.",
        "De combien de postes dispose votre secrétariat aujourd'hui pour la gestion des élèves ?"
    )

    add_qa_block(
        doc, 2, "Compréhension · Langues",
        "Mes enseignants et mes parents ne parlent pas tous français : comment gèrent-ils la langue ?",
        "L'application est intégralement disponible en arabe, en français et en anglais. Chaque utilisateur choisit sa langue dès la première connexion, en moins de 30 secondes, depuis son propre téléphone. Votre secrétariat peut travailler en français pendant qu'un parent consulte les absences ou les bulletins de son enfant en arabe, sur les mêmes données.",
        "Parlez avec assurance et naturel ; montrez que le trilinguisme est natif et non une option ajoutée.",
        "Dans votre établissement, quelle langue utilisent majoritairement vos familles pour les échanges écrits ?"
    )

    add_qa_block(
        doc, 3, "Compréhension · Modules",
        "Est-ce que tout est inclus si nous n'utilisons pas encore la cantine ou le transport scolaire ?",
        "Oui, la formule est unique et tout inclus, sans surcoût caché si vous décidez d'activer ces modules plus tard. Depuis votre espace Direction, vous activez ou désactivez la cantine et le transport en un seul clic. Tant qu'un module est désactivé, les écrans correspondants restent totalement invisibles pour votre personnel et pour les parents afin de ne pas encombrer l'interface.",
        "Ton pragmatique et structuré, montrant que l'outil s'adapte à la taille de l'école sans la compliquer.",
        "Proposez-vous actuellement une cantine ou des lignes de bus que vous aimeriez sécuriser ?"
    )

    add_section_title(doc, "Livrable 2 · Partie B", "Questions critiques ou sceptiques : coût, risques, délais, limites (Q4 à Q9)")

    add_qa_block(
        doc, 4, "Sceptique · Budget",
        "C'est un budget en plus cette année, alors que nos charges augmentent déjà.",
        "Au tarif catalogue, WaselEdu revient entre 117 et 167 DA HT par élève et par mois selon votre effectif, soit moins de 2 % d'une mensualité moyenne. Surtout, vous ne payez rien pendant tout le premier trimestre d'essai pour constater l'impact réel sur votre école. Concrètement, récupérer seulement 2 ou 3 retards d'écolage grâce aux rappels automatiques ou éviter quelques repas gaspillés chaque matin rembourse l'abonnement annuel.",
        "Ton de dirigeant à dirigeant : posez les chiffres calmement sans être sur la défensive.",
        "Combien d'élèves comptez-vous exactement cette année ? Je peux vous calculer le montant exact et le seuil de rentabilité en 10 secondes."
    )

    add_qa_block(
        doc, 5, "Sceptique · Adoption Parents",
        "Et si mes parents âgés ou peu habitués au numérique n'arrivent pas à créer leur compte ?",
        "Nous avons supprimé toute inscription manuelle compliquée : personne ne remplit de long formulaire. Votre secrétariat imprime des cartes individuelles par classe contenant un QR code et un code PIN à 6 chiffres. Le parent scanne simplement la carte, choisit son mot de passe et sa langue en 30 secondes. Pour les familles vraiment réfractaires, la secrétaire ou l'accueil peut activer le compte devant elles au guichet lors du retrait du carnet.",
        "Ton concret et empathique ; mimez le geste simple de glisser une petite carte dans le carnet de correspondance.",
        "Est-ce que la majorité de vos parents utilisent déjà WhatsApp sur smartphone aujourd'hui ?"
    )

    add_qa_block(
        doc, 6, "Sceptique · Résistance Équipe",
        "Mes enseignants vont résister et dire que cela fait du travail en plus.",
        "C'est l'inverse qui se produit dès la première semaine pour deux raisons très concrètes. D'abord, l'appel prend 20 secondes en classe et les notes saisies évitent les longues ressaisies de fin de trimestre sur Excel. Ensuite et surtout, ils récupèrent leur vie privée : ils n'ont plus à donner leur numéro personnel ni à répondre sur WhatsApp à 22 heures.",
        "Insistez chaleureusement sur la protection de la vie privée des professeurs, argument décisif en salle des profs.",
        "Avez-vous déjà eu des enseignants qui se plaignent des messages tardifs de parents sur leur téléphone personnel ?"
    )

    add_qa_block(
        doc, 7, "Sceptique · Délai",
        "On préfère attendre septembre / la prochaine rentrée pour ne pas perturber l'année.",
        "Démarrer en cours d'année est justement le moment le moins risqué. Comme le déploiement prend 24 heures à partir de votre fichier Excel actuel et que le trimestre en cours est 100 % offert, vous rodez votre secrétariat sans aucune pression financière. Vous arrivez ainsi à la rentrée de septembre avec une équipe déjà formée, des parents habitués et des bulletins QR prêts pour convaincre les nouveaux inscrits lors des visites.",
        "Ton posé, logique et orienté anticipation ; ne forcez pas, montrez l'avantage stratégique de roder avant septembre.",
        "À quelle période ouvrez-vous habituellement vos réinscriptions et les visites pour les nouveaux parents ?"
    )

    add_qa_block(
        doc, 8, "Limite technique · Réseau",
        "Que se passe-t-il dans le bus ou en classe si la connexion 4G ou le Wi-Fi coupe ?",
        "Pour le transport scolaire, l'application chauffeur fonctionne en mode hors-ligne : il continue de pointer la montée et la descente des élèves en un geste, et les données se synchronisent automatiquement dès que le réseau revient. En classe ou au secrétariat, les saisies sont légères et enregistrées sur nos serveurs dès la validation, ce qui évite de perdre des fichiers locaux si un ordinateur tombe en panne. En revanche, l'envoi des alertes instantanées aux parents nécessite bien sûr le retour d'une connexion réseau.",
        "Soyez transparent sur ce qui fonctionne hors-ligne (pointage chauffeur) et ce qui requiert du réseau (push parent). La franchise crée la confiance.",
        "Vos salles de classe et votre secrétariat sont-ils déjà couverts par le Wi-Fi ou la 4G ?"
    )

    add_qa_block(
        doc, 9, "Limite contractuelle · Sortie",
        "Quelle est la limite si nous voulons quitter WaselEdu après un an ? Récupérons-nous nos données ?",
        "Vous restez propriétaire à 100 % des données de votre établissement, sans aucun blocage contractuel abusif. La direction peut exporter les dossiers scolaires, les notes, les présences et le journal d'audit en CSV à tout moment, et les parents conservent l'export des relevés de leurs enfants. Notre modèle repose sur votre satisfaction trimestrielle, pas sur la rétention forcée de vos fichiers.",
        "Posture droite, regard direct, ton ferme et respectueux pour lever toute peur d'enfermement fournisseur.",
        "Avez-vous déjà connu une mauvaise expérience avec un prestataire informatique qui bloquait vos exports ?"
    )

    add_section_title(doc, "Livrable 2 · Partie C", "Questions piège ou difficiles (Q10 à Q13)")

    add_qa_block(
        doc, 10, "Difficile · Cybersécurité",
        "Comment me prouver qu'une école concurrente ou un pirate ne peut pas voir notre liste d'élèves ou notre comptabilité ?",
        "La protection repose sur trois verrous techniques cumulatifs, pas sur une simple promesse. Premièrement, personne ne peut créer un compte de l'extérieur : chaque accès démarre d'un code généré par votre école (valable 72h pour le personnel, ou carte QR/PIN unique par élève pour les parents). Deuxièmement, notre base de données PostgreSQL isole strictement chaque établissement au niveau même des lignes de données, rendant impossible toute lecture croisée entre deux écoles. Troisièmement, toutes les actions sensibles sont tracées dans un journal d'audit consultable par vous, et vous pouvez révoquer les sessions d'un appareil en un clic.",
        "Restez calme et pédagogique, sans jargon superflu : traduisez les mécanismes techniques en garanties concrètes de contrôle.",
        "Souhaitez-vous que je vous montre comment fonctionne la coupure instantanée d'un compte enseignant depuis l'écran Direction ?",
        tag_fill=HEX_GOLD_SOFT
    )

    add_qa_block(
        doc, 11, "Difficile · Loi 18-07 & Santé",
        "Les fiches médicales des élèves sont très sensibles : êtes-vous en règle avec la loi algérienne (Loi 18-07) ?",
        "Oui, les fiches santé ont été conçues dès le départ comme des données sensibles encadrées par la Loi 18-07. Elles ne sont créées qu'avec un consentement parental enregistré (dans l'application ou via formulaire papier signé), et le parent peut retirer son consentement et supprimer la fiche à tout moment. Ces informations sont chiffrées séparément en base, accessibles uniquement à l'infirmerie, à la direction et aux parents, tandis que les professeurs et chauffeurs ne voient qu'une alerte courte d'urgence. Chaque consultation d'une fiche santé est enregistrée dans le journal d'audit.",
        "Ton très sérieux, rigoureux et rassurant : montrez que la conformité est intégrée dans le fonctionnement quotidien du produit.",
        "Disposez-vous aujourd'hui d'une infirmerie ou de fiches allergies papier que vous aimeriez sécuriser ?",
        tag_fill=HEX_GOLD_SOFT
    )

    add_qa_block(
        doc, 12, "Piège · Fraude interne",
        "Si un enseignant modifie une note par erreur — ou volontairement — ou si ma secrétaire supprime un encaissement, comment le sais-je ?",
        "Aucune modification silencieuse n'est possible dans WaselEdu. Côté pédagogie, chaque note saisie par un enseignant passe d'abord par votre validation de direction avant d'être publiée, et un bulletin émis est définitivement figé. Côté finances, chaque paiement génère un reçu numéroté, et toute annulation exige obligatoirement un motif écrit qui reste gravé dans le journal d'audit avec l'auteur, l'heure et l'appareil utilisé. Vous gardez une traçabilité comptable et pédagogique totale.",
        "Appuyez légèrement sur le fait que cela protège autant le directeur que l'équipe honnête contre les malentendus.",
        "Comment contrôlez-vous aujourd'hui les modifications de notes ou les annulations de reçus au secrétariat ?",
        tag_fill=HEX_GOLD_SOFT
    )

    add_qa_block(
        doc, 13, "Piège · Décideur absent",
        "Je dois d'abord en parler avec mon associé / le fondateur de l'école, je ne décide pas seul aujourd'hui.",
        "C'est tout à fait normal pour une décision qui engage l'image et l'organisation de l'établissement. Pour vous éviter d'avoir à tout lui réexpliquer, je peux vous faire cette même présentation de 10 minutes à tous les deux cette semaine, en présentiel ou en visio. Je peux aussi vous laisser notre brochure et un bulletin QR témoin pour qu'il le scanne lui-même dès ce soir.",
        "Ne contestez jamais son processus de décision ; facilitez-lui le rôle d'ambassadeur auprès de son associé.",
        "Quelles sont les deux questions principales que votre associé risque de nous poser, et quel créneau de 15 minutes vous arrange tous les deux cette semaine ?",
        tag_fill=HEX_GOLD_SOFT
    )

    add_section_title(doc, "Livrable 2 · Partie D", "Questions hors sujet possibles (Q14 à Q15)")

    add_qa_block(
        doc, 14, "Hors sujet · Paie & CNAS",
        "Est-ce que WaselEdu fait aussi la comptabilité générale, les déclarations CNAS et les fiches de paie de mes salariés ?",
        "Non, WaselEdu se concentre volontairement sur la gestion scolaire, la relation familles-école et le suivi des frais d'écolage, de cantine et de transport. Nous ne remplaçons pas votre logiciel de comptabilité générale ni la paie sociale. En revanche, votre secrétariat exporte clairement l'état mensuel des encaissements et des restes à payer pour transmettre des chiffres propres à votre comptable en quelques secondes.",
        "Réponse franche, souriante et sans détour : assumer ce qu'on ne fait pas renforce la crédibilité sur ce qu'on fait très bien.",
        "Côté suivi des familles, ce qui vous manque le plus aujourd'hui, c'est bien de savoir en temps réel qui a réglé et qui doit être relancé ?",
        tag_fill=HEX_DANGER_SOFT
    )

    add_qa_block(
        doc, 15, "Hors sujet · Caméras & GPS",
        "Proposez-vous aussi des caméras dans les bus ou une géolocalisation GPS permanente des élèves ?",
        "Non, et c'est un choix volontaire de sécurité et de protection des mineurs : WaselEdu ne collecte ni ne stocke aucune géolocalisation GPS continue des enfants ou des véhicules. En revanche, nous apportons l'information dont les parents ont réellement besoin : la notification exacte au moment où l'enfant monte et descend du bus, un bouton « Retard +15 min » en cas d'embouteillage, et surtout le verrou anti-oubli qui bloque la clôture du trajet s'il reste un élève à bord. Cela rassure les familles sans exposer la localisation permanente des mineurs.",
        "Ton ferme et protecteur : transformez l'absence de traceur GPS en argument positif de sécurité et de vie privée des enfants.",
        "Pour vos parents qui utilisent le ramassage scolaire, le vrai stress quotidien concerne bien l'heure d'arrivée et la certitude que l'enfant est bien descendu ?",
        tag_fill=HEX_DANGER_SOFT
    )

    # =========================================================================
    # LIVRABLE 3 : CONSEILS DE DELIVRANCE
    # =========================================================================
    add_section_title(doc, "Livrable 3", "Conseils de délivrance face à un(e) directeur/directrice")

    add_callout_card(
        doc,
        "5 conseils clés adaptés à un chef d'établissement privé",
        [
            ("Parlez image, trésorerie et sécurité des enfants — jamais technique.",
             "Un directeur n'achète pas une base de données ou une application ; il achète des parents rassurés, des professeurs sereins, des écolages encaissés à l'heure et des bulletins qui valorisent son école."),
            ("Faites agir le directeur dès les 5 premières minutes.",
             "Posez la question de diagnostic en Diapo 1 pour adapter la suite à sa douleur n° 1, et tendez-lui un bulletin papier à scanner en Diapo 3 : ce qu'il vérifie sur son téléphone vaut dix minutes de discours."),
            ("Respectez son autorité sur l'établissement.",
             "Répétez que rien ne sort sans sa validation (notes, bulletins, accès du personnel) et que les paiements restent 100 % au guichet sans bouleverser les habitudes."),
            ("Maîtrisez le silence après les chiffres clés.",
             "Après avoir annoncé le tarif ou le 1er trimestre offert, laissez 2 à 3 secondes de silence pour le laisser assimiler plutôt que de sur-justifier le prix."),
            ("Terminez toujours par un choix alternatif concret.",
             "Évitez « je vous laisse réfléchir » : proposez soit 3 minutes de démo immédiate, soit l'ouverture gratuite de l'espace et un créneau d'import Excel le lendemain."),
        ],
        fill=HEX_PRIMARY_SOFT,
        title_color=DEEP
    )

    add_callout_card(
        doc,
        "Comment répondre quand vous ne connaissez pas la réponse",
        [
            "Ne devinez jamais et n'improvisez aucune promesse technique ou réglementaire : un directeur repère immédiatement le flou.",
            "Valorisez la question et fixez un délai précis : « C'est une excellente question sur votre organisation. Je préfère vérifier le détail exact avec notre équipe plutôt que de vous répondre approximativement : je vous confirme cela par écrit avant demain 14h. »",
            "Notez immédiatement la question devant lui, puis enchaînez avec calme sur le point suivant.",
        ],
        fill=HEX_GOLD_SOFT,
        title_color=GOLD_DARK
    )

    add_callout_card(
        doc,
        "Comment gérer une question agressive ou un hors-sujet",
        [
            ("Question agressive ou sceptique (ex. « Tous ces logiciels finissent abandonnés au bout de 2 mois ! ») :",
             "1) Absorbez sans contre-attaquer (« Vous avez raison d'être vigilant, beaucoup d'outils sont trop lourds sur le terrain. ») ; 2) Ramenez sur la preuve sans risque (« C'est pour cela que l'import Excel prend 24h et que le 1er trimestre est 100 % offert : si vos équipes ne l'adoptent pas, vous arrêtez sans rien payer. »)."),
            ("Hors-sujet (ex. paie, matériel ou critique générale du ministère) :",
             "1) Reconnaissez brièvement l'importance du sujet ; 2) Recadrez poliment sur le créneau (« WaselEdu n'intervient pas sur ce volet ; gardons nos dernières minutes pour vérifier ce qui vous fera gagner du temps dès ce trimestre sur l'écolage et les bulletins. »)."),
        ],
        fill=HEX_DANGER_SOFT,
        title_color=RGBColor(0x9E, 0x2F, 0x24)
    )

    doc.save(str(OUT_PATH))
    print(f"Saved: {OUT_PATH}")


if __name__ == "__main__":
    build_doc()
