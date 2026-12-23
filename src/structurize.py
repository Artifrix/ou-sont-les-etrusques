# -*- coding: utf-8 -*-
"""
Classification des catalogues de ventes d'œuvres d'art.

À partir du texte d'un catalogue (issu de l'OCR), découpe le contenu en *entrées*
et produit les champs structurels suivants :

    numero       — le numéro de l'entrée (ex. « 4 », « 26-27 »)
    section      — section principale du catalogue
    sous_section — sous-section ou rubrique courante
    description  — le texte descriptif de l'objet (multi-lignes recollées)

Deux mises en page sont gérées automatiquement :

  • Format « en ligne »  :  ``4 — Grande hydrie à tableau. ...``
        (numéro, tiret, description sur la même ligne)
        Le numéro peut être précédé d'un marqueur « n° » : ``n° 4 — ...``,
        ``N. 4 — ...`` (certains catalogues le composent ainsi).
  • Format « numéro seul »:  ``148``  puis  ``(Pl. 136). — Hercule italique. ...``
        (le numéro est seul sur sa ligne, la description suit aux lignes suivantes)

La numérotation séquentielle du catalogue sert de garde-fou : une ligne n'est
acceptée comme début d'entrée que si son numéro est cohérent avec l'entrée
précédente (ce qui élimine les faux positifs : numéros de page, dimensions,
dates, références de planches, etc.).
"""
import collections
import math
import re

# Variantes OCR du tiret cadratin (— – - -- __ = · •) et du point.
_SEP = r'[—–\-_=·•.]{1,3}'
# Numéro simple (4) ou plage (26-27, 48-50).
_RANGE = r'\d{1,4}(?:\s*[-—–]\s*\d{1,4})?'
# Préfixe de ligne toléré : espaces et marqueurs Markdown (# * | >) issus de l'OCR.
_PFX = r'[\s>#*|]*'
# Marqueur « numéro » facultatif devant le chiffre : n° / N. / nº / no
# (certains catalogues impriment « n° 4 — … » au lieu de « 4 — … »).
# Le chiffre seul reste conservé comme numéro d'entrée.
_NUMMARK = r'(?:[nN][°ºoO.\s]{0,2})?'

# Ligne débutant par un numéro. Cas couverts par un seul motif :
#   « 4 — description »            (tiret puis texte)
#   « n° 4 — description »         (marqueur « n° » puis tiret : autre catalogue)
#   « 142 (Pl. 130). — Titre »     (numéro, espace, texte : cas Dutuit)
#   « 148 »                         (numéro seul, description aux lignes suivantes)
_LEAD = re.compile(r'^' + _PFX + _NUMMARK + r'(' + _RANGE + r')\s*(' + _SEP + r')?\s*(.*)$')
_ROMAN = re.compile(r'^\s*[IVXLC]{1,6}\s*[.)]?\s*$')
_SECTION_HEADING = re.compile(
    r'^\s*(?P<level>[IVXLCDMivxlcdm]+|[A-C])'
    r'(?:\s*[.)]\s*|\s*[—–-]\s*)(?P<title>\S.*)$',
)
_PART_HEADING = re.compile(
    r'^\s*(?:partie|section)\s+(?P<title>.+?)\s*$',
    re.IGNORECASE,
)
_ROMAN_HEADING_START = re.compile(
    r'^\s*(?P<level>[IVXLCDM]+)\s*[.)]?\s*$',
    re.IGNORECASE,
)
_ROMAN_LEVELS = {
    "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X",
    "XI", "XII", "XIII", "XIV", "XV", "XVI", "XVII", "XVIII",
    "XIX", "XX",
}

# Pour le repérage des en-têtes de section et la compatibilité des tests.
_INLINE = re.compile(r'^\s*(' + _RANGE + r')\s*' + _SEP + r'\s*(\S.*)$')
_STANDALONE = re.compile(r'^\s*(' + _RANGE + r')\s*$')
_WEAK_LEAD = re.compile(
    r'^\s*(?:[~oO?]\s*)?[-—–=·•]{1,3}\s*(?P<description>\S.*)$'
)
_BIS_ENTRY = re.compile(
    r'^\s*(?P<number>\d{1,4})\s+(?P<suffix>bis|ter)\b',
    re.IGNORECASE,
)


def _first_last(numraw):
    parts = re.split(r'[-—–]', numraw)
    return int(parts[0]), int(parts[-1])


# En-tête de page candidat : surtout des MAJUSCULES, au moins deux mots.
_HEADER_LINE = re.compile(r'^[A-ZÀ-Ÿ0-9][A-ZÀ-Ÿ0-9 .\'’\-]+$')

# 2) Nettoyage du texte trouvé après ocr
def denoise(text, min_repeat=3):
    """Retire les artefacts de numérisation que l'OCR insère dans le texte :

      • marqueurs d'image Markdown  ``![img-3.jpeg](img-3.jpeg)`` ;
      • tampons d'archive            ``DECLASSIFIED Authority RF 74365`` ;
      • artefacts de formule vides   ``^{}[]`` ;
      • mentions ``blank`` isolées ;
      • **en-têtes de page répétés** (titre courant de l'ouvrage et de la section,
        ex. ``COLLECTION AUGUSTE DUTUIT``, ``BRONZES GRECS ET ROMAINS``) qui se
        glissent au milieu des paragraphes — repérés parce qu'ils reviennent au
        moins `min_repeat` fois, et supprimés avec leur éventuel numéro de page.

    Les légendes en capitales propres à une notice (ex. une légende de monnaie
    ``VICTORIA AVGVSTORVM``) n'apparaissent qu'une ou deux fois : elles sont
    conservées.
    """
    # 2.1) marqueurs d'image Markdown
    text = re.sub(r'!\[[^\]]*\]\([^)]*\)', ' ', text)
    # 2.2) tampon de déclassification (deux graphies : « DECLASSIFIED » et
    #    « Declassification »), avec son numéro RF.
    text = re.sub(r'(?i)declassif\w*\s+authority\s+rf\s*\d+', ' ', text)
    # 2.3) artefacts ^{...}[...]
    text = re.sub(r'\^\{[^}]*\}\s*\[[^\]]*\]', ' ', text)
    # 2.4) mentions « blank » / « blank page » (page vierge signalée par l'OCR).
    #    On reste sur une seule ligne pour ne pas fusionner deux entrées.
    text = re.sub(r'(?im)^[ \t]*\[?[ \t]*blank([ \t]+page)?[ \t]*\]?[ \t]*$', '', text)
    text = re.sub(r'(?i)\bblank[ \t]+page\b', ' ', text)
    # 2.5) en-têtes de page répétés. On normalise en retirant le numéro de page
    #    accolé (« BRONZES GRECS ET ROMAINS 117 » -> « BRONZES GRECS ET ROMAINS »)
    #    pour que les variantes comptent ensemble.
    def _core(s):
        return re.sub(r'^\d+\s*|\s*\d+$', '', s).strip()

    counts = collections.Counter()
    for ln in text.split('\n'):
        s = _core(ln.strip())
        if (2 <= len(s.split()) <= 6 and len(s) <= 45
                and _HEADER_LINE.match(s) and any(c.isalpha() for c in s)):
            counts[s] += 1
    for header in sorted((h for h, c in counts.items() if c >= min_repeat),
                         key=len, reverse=True):
        # le titre + un éventuel numéro de page accolé sur la MÊME ligne
        # ([ \t] et non \s, pour ne pas dévorer le numéro de l'entrée suivante).
        text = re.sub(r'[ \t]*\d{0,4}[ \t]*' + re.escape(header) + r'[ \t]*\d{0,4}',
                      ' ', text)
    return text

# 3) nettoie les descriptions recolle les mots coupés, normalise les espaces
def _clean(text):
    """Nettoie une description : recolle les mots coupés, normalise les espaces."""
    text = re.sub(r'(\w)[-¬]\s+(\w)', r'\1\2', text)   # coupures de fin de ligne
    text = re.sub(r'\s+', ' ', text)
    text = re.sub(r'\s+([;:,.])', r'\1', text)
    return text.strip()

# 4) découpe le texte en entrées de catalogue
def _candidates(lines):
    """Repère toutes les lignes pouvant débuter une entrée (format en ligne ou
    numéro seul). Renvoie une liste de tuples (index_ligne, first, last, numraw,
    description_en_ligne)."""
    cands = []
    for idx, ln in enumerate(lines):
        m = _LEAD.match(ln)
        if not m:
            continue
        numraw = re.sub(r'\s+', '', m.group(1))
        first, last = _first_last(numraw)
        if first == 0 or first > 9999:
            continue
        inline = (m.group(3) or '').strip()
        # Écarte les clauses de la notice Gallica (« 1/ Les contenus… ») dont le
        # texte commence par « / » : ce ne sont pas des entrées de catalogue.
        if inline.startswith('/'):
            continue
        quality = 0.1 if m.group(2) or not inline else 0.0
        is_bis_entry = bool(_BIS_ENTRY.match(ln))
        cands.append((idx, first, last, numraw, inline, quality, is_bis_entry))

    regular_positions = collections.defaultdict(list)
    for candidate in cands:
        if not candidate[6]:
            regular_positions[candidate[1]].append(candidate[0])
    for index, candidate in enumerate(cands):
        if candidate[6] and any(
                abs(position - candidate[0]) <= 30
                for position in regular_positions[candidate[1]]):
            cands[index] = (*candidate[:5], candidate[5] - 1.0, True)

    return cands


def _best_chain(cands, gap, max_line_gap=None, span_penalty=1 / 1500.0):
    """Retient la chaîne croissante la plus plausible et pénalise les grands sauts."""
    if not cands:
        return []
    n = len(cands)
    score = [1.0 + (cands[i][5] if len(cands[i]) > 5 else 0.0)
             for i in range(n)]
    parent = [-1] * n
    for i in range(n):
        first_i, line_i = cands[i][1], cands[i][0]
        for j in range(i):
            step = first_i - cands[j][2]
            line_gap = line_i - cands[j][0]
            if step < 1 or step > gap:
                continue
            if max_line_gap is not None and line_gap > max_line_gap:
                continue
            number_gap_penalty = 0.2 * math.log(step)
            quality = cands[i][5] if len(cands[i]) > 5 else 0.0
            candidate = (
                score[j] + 1.0 + quality - span_penalty * line_gap
                - number_gap_penalty
            )
            if candidate > score[i]:
                score[i] = candidate
                parent[i] = j
    best = max(range(n), key=lambda i: (score[i], -cands[i][1]))
    chain = []
    k = best
    while k != -1:
        chain.append(k)
        k = parent[k]
    return chain[::-1]


def _recover_single_missing_numbers(lines, cands, chain):
    """Infère un seul numéro illisible si un marqueur d'entrée le délimite."""
    recovered = []
    for left_index, right_index in zip(chain, chain[1:]):
        left = cands[left_index]
        right = cands[right_index]
        if right[1] - left[2] != 2:
            continue

        number = left[2] + 1
        if any(candidate[1] == number
               and left[0] < candidate[0] < right[0]
               for candidate in cands):
            continue

        weak_lines = []
        for line_index in range(left[0] + 1, right[0]):
            match = _WEAK_LEAD.match(lines[line_index])
            if match:
                weak_lines.append((line_index, match.group("description").strip()))
        if len(weak_lines) == 1:
            line_index, description = weak_lines[0]
            recovered.append(
                (line_index, number, number, str(number), description, 0.1, False)
            )

    return sorted(cands + recovered, key=lambda candidate: candidate[0])


def _median_line_gap(cands, chain):
    if len(chain) < 2:
        return 0
    line_indexes = [cands[k][0] for k in chain]
    gaps = sorted(
        line_indexes[i + 1] - line_indexes[i]
        for i in range(len(line_indexes) - 1)
    )
    return gaps[len(gaps) // 2]


def _trim_tail(cands, chain):
    if len(chain) < 4:
        return chain
    line_indexes = [cands[k][0] for k in chain]
    gaps = sorted(
        line_indexes[i + 1] - line_indexes[i]
        for i in range(len(line_indexes) - 1)
    )
    median = gaps[len(gaps) // 2] or 1
    threshold = max(250, 8 * median)
    out = list(chain)
    while len(out) >= 2:
        if cands[out[-1]][0] - cands[out[-2]][0] > threshold:
            out.pop()
        else:
            break
    return out


def _is_heading_style(line):
    line = line.strip()
    if len(line) < 2 or len(line) > 70 or len(line.split()) > 8:
        return False
    letters = [character for character in line if character.isalpha()]
    if not letters:
        return False
    if len(letters) < 2:
        return False
    if line != line.upper() and not re.fullmatch(
            r"[A-ZÀ-Ÿ][A-ZÀ-Ÿ'’\-]+(?:\s+\([A-Za-zÀ-Ÿ.'’\- ]{1,10}\))?",
            line):
        return False
    if re.fullmatch(r"[IVXLCDM]{1,6}[.,)]?", line):
        return False
    if re.fullmatch(r"[A-ZÀ-Ÿ][A-ZÀ-Ÿ'’\-]*\.", line):
        return False
    if _LEAD.match(line):
        return False
    if re.search(r"[;:]$", line):
        return False
    return bool(re.search(r"[A-ZÀ-Ÿ]", line))


def _is_title_line(line):
    stripped = line.strip()
    if not stripped:
        return False
    if _is_heading_style(stripped):
        return True
    if _LEAD.match(stripped) or _SECTION_HEADING.match(stripped):
        return False
    if len(stripped) > 100 or len(stripped.split()) > 12:
        return False
    if stripped[-1:] in ".!?;:":
        return False
    return stripped[0].isupper()


def _is_roman_level(level):
    return level in _ROMAN_LEVELS and not (
        len(level) == 1 and level in {"C", "D", "L", "M"}
    )


def _numbered_section_headings(lines, starts):
    """Repère un titre numéroté répété par le premier lot, avant une rubrique."""
    candidates = _candidates(lines)
    headings = {}
    used_candidates = set()

    for entry_line in sorted(starts):
        entry_number = starts[entry_line][1]
        for candidate in reversed(candidates):
            heading_line, first, last, _, title = candidate[:5]
            if (heading_line >= entry_line or heading_line in used_candidates
                    or first != entry_number or last != entry_number or not title
                    or entry_line - heading_line > 12):
                continue
            match = _LEAD.match(lines[heading_line])
            if not match or not match.group(2):
                continue

            between = [
                line.strip() for line in lines[heading_line + 1:entry_line]
                if line.strip()
            ]
            if (not between or len(between) > 3
                    or not all(_is_heading_style(line) for line in between)):
                continue

            headings[heading_line] = re.sub(
                r'^[—–\-_.=·•]+\s*', '', title
            ).strip()
            used_candidates.add(heading_line)
            break

    selected_lines = sorted(starts)
    for heading_line, line in enumerate(lines):
        if heading_line in starts or heading_line in headings:
            continue
        match = _LEAD.match(line)
        if not match or not match.group(2) or not match.group(3).strip():
            continue
        first, last = _first_last(re.sub(r'\s+', '', match.group(1)))
        previous = [
            line_index for line_index in selected_lines
            if line_index < heading_line
        ]
        following = [
            line_index for line_index in selected_lines
            if line_index > heading_line
        ]
        if not previous or not following:
            continue
        left = starts[previous[-1]]
        right = starts[following[0]]
        if (right[1] - left[2] not in {1, 2}
                or left[2] < first <= right[1]):
            continue

        between_titles = []
        for line_index in range(heading_line + 1, following[0]):
            stripped = lines[line_index].strip()
            if not stripped:
                continue
            if _is_heading_style(stripped):
                between_titles.append(stripped)
                continue
            if _LEAD.match(stripped):
                break
            between_titles = []
            break
        title = re.sub(r'^[—–\-_.=·•]+\s*', '', match.group(3)).strip()
        simple_title = (
            len(title.split()) <= 5
            and not re.search(r"[.;:,!?]", title)
            and title[:1].isupper()
        )
        if between_titles or simple_title:
            headings[heading_line] = re.sub(
                r'^[—–\-_.=·•]+\s*', '', match.group(3)
            ).strip()

    return headings


def _numbered_heading_children(lines, numbered_sections):
    """Associe aux titres numérotés les lignes de titre immédiatement dessous."""
    children = {}
    child_lines = set()
    for heading_line, title in numbered_sections.items():
        following = []
        i = heading_line + 1
        while i < len(lines) and not lines[i].strip():
            i += 1
        while i < len(lines) and _is_heading_style(lines[i].strip()):
            following.append(lines[i].strip())
            child_lines.add(i)
            i += 1
        children[heading_line] = (
            title,
            ' '.join(following),
        )
    return children, child_lines


def _initial_multiword_heading(lines, starts, numbered_sections):
    """Returns a final multiword title when it directly precedes the first lot."""
    if not starts or numbered_sections:
        return None
    first_start = min(starts)
    headings = []
    for i in range(max(0, first_start - 15), first_start):
        line = lines[i].strip()
        if _is_heading_style(line):
            headings.append(i)
    if not headings:
        return None

    nearest = headings[-1]
    line = lines[nearest].strip()
    if (line == line.upper()
            and len(re.findall(r"[A-ZÀ-Ÿ]+", line)) >= 3):
        return nearest
    return None


def _flat_heading_sections(lines, starts, numbered_sections):
    """Repère les catégories autonomes d'une liste initialement organisée par auteur."""
    if not starts or numbered_sections:
        return {}, set()
    first_start = min(starts)
    nearby = [
        i for i in range(max(0, first_start - 15), first_start)
        if _is_heading_style(lines[i].strip())
    ]
    if len(nearby) < 2:
        return {}, set()
    author_heading = lines[nearby[-1]].strip()
    parent_heading = lines[nearby[-2]].strip()
    if (not re.search(r"\([^)]+\)", author_heading)
            or '(' in parent_heading or ')' in parent_heading
            or parent_heading != parent_heading.upper()):
        return {}, set()

    candidates = {candidate[0]: candidate for candidate in _candidates(lines)}
    sections = {}
    section_heading_lines = set()
    selected_lines = sorted(starts)
    for entry_line in selected_lines:
        previous = [line for line in selected_lines if line < entry_line]
        if not previous:
            continue
        previous_line = previous[-1]
        preceding_candidates = [
            line for line in candidates
            if previous_line < line < entry_line and line not in starts
        ]
        scan_line = entry_line
        if preceding_candidates:
            candidate_line = preceding_candidates[-1]
            has_heading_after_candidate = any(
                _is_heading_style(lines[line].strip())
                for line in range(candidate_line + 1, entry_line)
            )
            if has_heading_after_candidate:
                pass
            elif not candidates[candidate_line][4]:
                continue
            else:
                scan_line = candidate_line

        i = scan_line - 1
        while i > previous_line and not lines[i].strip():
            i -= 1
        block = []
        while i > previous_line and _is_heading_style(lines[i].strip()):
            block.append(i)
            i -= 1
            while i > previous_line and not lines[i].strip():
                i -= 1
        if not block:
            continue

        block.reverse()
        titles = [lines[index].strip() for index in block]
        joined_title = ' '.join(titles)
        if ('(' in joined_title or ')' in joined_title
                or len(re.findall(r"[A-ZÀ-Ÿ]+", joined_title)) < 2):
            continue

        sections[block[0]] = (joined_title, tuple(block))
        section_heading_lines.update(block)
    return sections, section_heading_lines


# 6) decection de la structure du catalogue (sections et sous-sections) utilise les methodes au dedessus pour detecter les titres et sous titres
def _structure_at(lines, starts):
    """Repère les lignes de titres et associe une structure à chaque lot."""
    structure = {}
    heading_lines = set()
    numbered_sections = _numbered_section_headings(lines, starts)
    numbered_children, numbered_child_lines = _numbered_heading_children(
        lines, numbered_sections
    )
    initial_heading = _initial_multiword_heading(
        lines, starts, numbered_sections
    )
    major_sections, major_heading_lines = _flat_heading_sections(
        lines, starts, numbered_sections
    )
    heading_lines.update(major_heading_lines)
    section = ""
    subsection = ""
    in_part = False
    unnumbered_parent = False
    first_start = min(starts) if starts else len(lines)
    i = 0

    while i < len(lines):
        if i in starts:
            structure[i] = (section, subsection)
            i += 1
            continue

        stripped = lines[i].strip()
        if not stripped:
            i += 1
            continue

        if i in numbered_sections:
            section, subsection = numbered_children[i]
            heading_lines.update(numbered_child_lines)
            in_part = False
            unnumbered_parent = False
            heading_lines.add(i)
            i += 1
            continue
        if i in major_sections:
            section, block_lines = major_sections[i]
            subsection = ""
            unnumbered_parent = False
            heading_lines.update(block_lines)
            i += 1
            continue
        if i in major_heading_lines:
            i += 1
            continue
        if i in numbered_child_lines:
            i += 1
            continue
        if i == initial_heading:
            section = lines[i].strip()
            subsection = ""
            unnumbered_parent = False
            heading_lines.add(i)
            i += 1
            continue

        part_match = _PART_HEADING.match(stripped)
        if part_match:
            title = part_match.group("title").strip()
            if not _is_title_line(title):
                i += 1
                continue
            if i < first_start - 15:
                i += 1
                continue
            section = title
            subsection = ""
            in_part = True
            unnumbered_parent = True
            heading_lines.add(i)
            i += 1
            continue

        numbered_match = _SECTION_HEADING.match(stripped)
        if numbered_match:
            if i < first_start - 30:
                i += 1
                continue
            level = numbered_match.group("level").upper()
            if not (_is_roman_level(level) or level in {"A", "B", "C"}):
                i += 1
                continue
            title = numbered_match.group("title").strip()
            title = re.sub(r"^[—–\-]\s*", "", title).strip()
            if _is_roman_level(level):
                if in_part or unnumbered_parent:
                    subsection = title
                else:
                    section = title
                    subsection = ""
                in_part = False
            else:
                subsection = title
            heading_lines.add(i)
            i += 1
            continue

        roman_match = _ROMAN_HEADING_START.match(stripped)
        if (roman_match and _is_roman_level(roman_match.group("level").upper())
                and i + 1 < len(lines)):
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            following = lines[j].strip() if j < len(lines) else ""
            if (following and j not in starts and _is_title_line(following)
                    and (j >= first_start or first_start - j <= 15)):
                if in_part or unnumbered_parent:
                    subsection = following
                else:
                    section = following
                    subsection = ""
                in_part = False
                heading_lines.update((i, j))
                i = j + 1
                continue

        if (_is_heading_style(stripped)
                and stripped != section
                and initial_heading is None
                and (i >= first_start or first_start - i <= 6)):
            if not section:
                section = stripped
                subsection = ""
                unnumbered_parent = True
            else:
                subsection = stripped
            heading_lines.add(i)

        i += 1

    return structure, heading_lines



# 7) regroupe les lignes de texte en entrées de catalogue, avec numéro, section, sous-section et description
def parse_entries(text, gap=9999):
    """Découpe `text` en entrées de catalogue.

    Renvoie les clés numero, section, sous_section et description. Un numéro
    illisible n'est inféré que si un marqueur d'entrée unique comble un trou
    d'une seule unité entre deux entrées retenues.
    """
    text = denoise(text)
    lines = text.split('\n')
    cands = _candidates(lines)
    rough = _best_chain(cands, gap)
    cands = _recover_single_missing_numbers(lines, cands, rough)
    rough = _best_chain(cands, gap)
    median = _median_line_gap(cands, rough)
    cap = max(80, 10 * median) if median else None
    chain = _best_chain(cands, gap, max_line_gap=cap)
    chain = _trim_tail(cands, chain)
    starts = {cands[k][0]: cands[k] for k in chain}
    structure, heading_lines = _structure_at(lines, starts)

    entries = []
    section = ""
    subsection = ""
    number_to_entry = {}
    pending_bis = collections.defaultdict(list)

    for idx, line in enumerate(lines):
        if idx in structure:
            section, subsection = structure[idx]
        if idx in starts:
            _, _, _, numraw, inline = starts[idx][:5]
            is_bis_entry = len(starts[idx]) > 6 and starts[idx][6]
            if is_bis_entry:
                inline = line.strip()
            entries.append({
                'numero': numraw,
                'section': section,
                'sous_section': subsection,
                '_parts': [inline] if inline else [],
            })
            first, last = _first_last(numraw)
            for number in range(first, last + 1):
                number_to_entry[number] = entries[-1]
            continue
        bis_match = _BIS_ENTRY.match(line)
        if bis_match:
            number = int(bis_match.group("number"))
            if number in number_to_entry:
                number_to_entry[number]['_parts'].append(line.strip())
            else:
                pending_bis.setdefault(number, []).append(line.strip())
            continue
        if idx in heading_lines:
            continue
        stripped = line.strip()
        if stripped and entries:
            entries[-1]['_parts'].append(stripped)

    for number, parts in pending_bis.items():
        target = number_to_entry.get(number)
        if target is not None:
            target['_parts'].extend(parts)
        elif entries:
            entries[-1]['_parts'].extend(parts)

    return [{
        'numero': entry['numero'],
        'section': entry['section'],
        'sous_section': entry['sous_section'],
        'description': _clean(' '.join(entry['_parts'])),
    } for entry in entries]

# 8) calcule les numéros absents dans l'intervalle détecté
def coverage(entries):
    """Calcule les numéros absents dans l'intervalle détecté."""
    seen = set()
    for entry in entries:
        first, last = _first_last(entry['numero'])
        seen.update(range(first, last + 1))
    if not seen:
        return {'entries': 0, 'start': 0, 'max': 0, 'covered': 0, 'missing': []}
    minimum, maximum = min(seen), max(seen)
    missing = [number for number in range(minimum, maximum + 1)
               if number not in seen]
    return {
        'entries': len(entries),
        'start': minimum,
        'max': maximum,
        'covered': len(seen),
        'missing': missing,
    }


