"""Sri Lankan Personal & Family Name Word Segmenter and OCR Spell-Corrector.

Because Chinese/English CTC OCR models (like RapidOCR / PaddleOCR) frequently:
1. Omit ASCII space tokens between uppercase English words on ID cards
   (e.g. 'DAYANANDAPATHIRANAGE', 'KAMALPERERA', 'ASHOKRUMARANANITHA'), and
2. Misread visually similar uppercase letters on blurry photos
   (e.g. 'K' <-> 'R' in 'RUMARAN' -> 'KUMARAN', '0' <-> 'O', '1' <-> 'I'),

this module combines:
- An expanded Sri Lankan Name Lexicon (Sinhala, Tamil, Muslim, Burgher given names & surnames)
- OCR-Confusion-Aware Dynamic Programming Segmentation (exact match + 1-character OCR confusion correction)
- Morphological Vasagama suffix splitting (-PATHIRANAGE, -MUDIYANSELAGE, -KANKANAMLAGE, etc.)
"""

from __future__ import annotations

import re

# Comprehensive dictionary of common Sri Lankan surnames, family names (vasagama), and given names
SRI_LANKAN_NAME_WORDS: set[str] = {
    # Common Surnames & Family Name Roots
    "PERERA", "SILVA", "FERNANDO", "DE", "FONSEKA", "DIAS", "RODRIGO", "PEIRIS",
    "MENDIS", "COORAY", "ALWIS", "SOYSA", "ZOYSA", "GUNAWARDENA", "GUNAWARDHANA",
    "GUNASEKARA", "GUNASEKERA", "GUNARATNE", "GUNARATHNA", "GUNARATHNE", "GUNATILAKE",
    "JAYAWARDENA", "JAYAWARDHANA", "JAYAWARDENE", "JAYASEKARA", "JAYASEKERA", "JAYARATNE",
    "JAYARATHNA", "JAYARATHNE", "JAYASINGHE", "JAYASURIYA", "JAYAKODY", "JAYALATH",
    "JAYATILAKE", "JAYATHILAKA", "JAYATHILAKE", "JAYASUNDARA", "JAYAMANNE", "JAYAWICKRAMA",
    "WICKRAMASINGHE", "WICKREMESINGHE", "WICKRAMARATNE", "WICKRAMANAYAKE", "WICKRAMASEKARA",
    "DISSANAYAKE", "DISSANAYAKA", "SENANAYAKE", "SENANAYAKA", "BANDARANAYAKE", "BANDARANAYAKA",
    "EKANAYAKE", "EKANAYAKA", "SAMARANAYAKE", "SAMARANAYAKA", "BASNAYAKE", "BASNAYAKA",
    "RATHNAYAKE", "RATNAYAKE", "RATHNAYAKA", "WANIGASEKARA", "WANIGASURIYA", "WEERASINGHE",
    "WEERASEKARA", "WEERASEKERA", "WEERARATNE", "WEERARATHNA", "WEERAKOON", "WEERASOORIYA",
    "WEERAWARDENA", "AMARASINGHE", "AMARASEKARA", "AMARASEKERA", "AMARASURIYA", "AMARATUNGA",
    "KARUNARATNE", "KARUNARATHNA", "KARUNARATHNE", "KARUNANAYAKE", "KARUNATILAKE", "KARUNASENA",
    "RAJAPAKSHA", "RAJAPAKSE", "RAJAPAKSA", "RAJAKARUNA", "RAJASINGHE", "RAJAGURU",
    "LIYANAGE", "LIYANARACHCHI", "GAMAGE", "PATHIRANA", "PATHIRANAGE", "WITHANAGE", "VITHANAGE",
    "HEWAGE", "HEWAWASAM", "KUMARASINGHE", "KUMARASIRI", "KUMARATUNGA", "KUMARA", "KUMARI",
    "RANASINGHE", "RANATUNGA", "RANAWAKA", "RANAWANA", "RANADHEERA", "RANAWEERA",
    "SAMARASINGHE", "SAMARASEKARA", "SAMARAWEERA", "SAMARAKOON", "SAMARATUNGA", "SAMARAWICKRAMA",
    "HERATH", "BANDARA", "KONARA", "MUDIYANSELAGE", "MUDIYANSE", "ARACHCHIGE", "ARACHCHI",
    "ARACHCHILAGE", "LEKAMGE", "KANKANAMGE", "KANKANAMALAGE", "KANKANAMLAGE", "MANCHANAYAKE", "ABEYSEKARA",
    "ABEYSINGHE", "ABEYWARDENA", "ABEYRATNE", "ABEYKOON", "ABEYWICKRAMA", "OBEYSEKARA",
    "OBEYSEKERA", "SUBASINGHE", "SURAWEERA", "SURASINGHE", "SENEVIRATNE", "SENEVIRATHNA",
    "SENEVIRATHNE", "SENARATNE", "SENARATHNA", "SENARATH", "SENADEERA", "NANAYAKKARA",
    "KODITHUWAKKU", "KODITUWAKKU", "KALUPAHANA", "KARIYAWASAM", "WELAGEDARA", "THENNAKOON",
    "TENNAKOON", "ILLANGAKOON", "ILANGAKOON", "ATAPATTU", "ATHAPATHTHU", "BOPAGE",
    "DODANGODA", "EDIRISINGHE", "EDIRIWEERA", "GALAPPATHTHI", "GODAGE", "HAPUARACHCHI",
    "HETTIARACHCHI", "HETTIARACHCHIGE", "IDDAMALGODA", "KALUARACHCHI", "KANNANGARA",
    "KULATUNGA", "KULATHUNGA", "KULASEKARA", "LOKUGE", "MADANAYAKE", "MAHANAMA",
    "MALLAWARACHCHI", "MARASINGHE", "MATARAARACHCHI", "MUNASINGHE", "MUTHUBANDA",
    "NAVARATNE", "NAWARATHNA", "PALIHAKKARA", "PANABOKKE", "PARANAVITHANA", "PREMARATNE",
    "PREMADASA", "PREMACHANDRA", "PREMASIRI", "PUNCHIHEWA", "MALALGODA", "RUBASINGHE",
    "RUPASINGHE", "SIRISENA", "SIRIWARDENA", "SIRIWARDHANA", "SOMARATNE", "SOMAPALA",
    "SUGATHAPALA", "THILAKARATNE", "TILAKARATNE", "THILAKARATHNA", "UDUGAMA", "UPASENA",
    "WARNAKULASURIYA", "KURUKULASURIYA", "MIHINDUKULASURIYA", "WATTEGAMA", "WEDAGE",
    "WELIWITA", "WETTASINGHE", "WIJERATNE", "WIJERATHNA", "WIJESINGHE", "WIJESEKARA",
    "WIJESURIYA", "WIJETUNGA", "WIJETHUNGA", "WIJEWARDENA", "WIJEWARDHANA", "WIJEKOON",
    "WIJENAYAKE", "WIJESOORIYA", "WIJEWICKRAMA", "WITHANA", "VITHANA", "YAPA",
    "ARAMBEPOLA", "RATHANASARA", "HIMI", "THUNNAKOON", "DHARMASIRI",
    # Common Sinhala Given Names
    "DAYANANDA", "KAMAL", "KASUN", "CHAMARA", "NADEESHA", "SEWWANDI", "DINESH", "PRADEEP",
    "NUWAN", "THARINDU", "CHATHURA", "CHATHURANGA", "LAHIRU", "SAMPATH", "SANJEEWA",
    "SANJAYA", "ROSHAN", "CHAMINDA", "PRASANNA", "PRABATH", "PRADEEPA", "CHAMUDI", "PRAMODYA",
    "MAHESH", "MALITH", "MANOJ", "MILINDA", "NALIN", "NAMAL", "NIMAL", "SUNIL", "ANIL",
    "AJITH", "AMILA", "ASANKA", "ASHAN", "ASIRI", "BUDDHIKA", "CHARITH", "CHANAKA",
    "CHANDANA", "CHANDIMA", "CHINTHAKA", "DAMITH", "DANUSHKA", "DHANUSHKA", "DARSHANA",
    "DASUN", "DESHAN", "DILAN", "DILSHAN", "DIMUTHU", "DULAN", "DUMINDA", "ERANGA",
    "GAYAN", "GIHAN", "HARSHA", "HARSHANA", "HASITHA", "HEMANTHA", "ESHAN", "INDRACHAPA",
    "INDRASIRI", "INDUNIL", "ISURU", "JANAKA", "JAGATH", "JAYANTHA", "JEEWAN",
    "KALANA", "KANISHKA", "KAPILA", "KAVINDU", "KAVINDA", "KELUM", "KUSHAN", "LAKMAL",
    "LAKSHAN", "LAKSHMAN", "LALITH", "LASANTHA", "LASITH", "MADHUSHANKA", "MADUSHANKA",
    "MADURA", "MADURANGA", "MAHINDA", "MANJULA", "MUDITHA", "NADEEKA", "NADEESHANI",
    "NAVEEN", "NIHAL", "NILANTHA", "NILUKA", "NIMESH", "NIMESHA", "NIRANJAN", "NIRMAL",
    "NIRMALA", "NISHANTHA", "NISHAN", "OSANDA", "PASINDU", "PATHUM", "PAVITHRA",
    "PIYUMI", "PRIYANTHA", "PRIYANKARA", "PUBUDU", "UPUL", "RAJITHA", "RAKITHA",
    "RAMESH", "RANDIMA", "RANGA", "RANGANA", "RASIKA", "RAVINDU", "RAVINDRA", "ROHAN",
    "RUWAN", "SACHIN", "SACHITH", "SACHITHRA", "SAHAN", "SAJITH", "SAMEERA", "SAMAN",
    "SAMANTHA", "SANDUN", "SARATH", "SASANKA", "SHANAKA", "SHASHIKA", "SHEHAN",
    "SISIRA", "SUDATH", "SUJEEWA", "SUMITH", "SUPUN", "SURANGA", "SURESH", "THARAKA",
    "THILINA", "THILINI", "THUSHARA", "UDARA", "UDAYA", "UDITHA", "VASANTHA",
    "WASANTHA", "VIRAJ", "VISHWA", "YASIRU", "YOHAN",
    "ANOMA", "ANUSHA", "AYESHA", "BHAGYA", "CHAMARI", "CHANDRANI", "CHATURI", "CHATHURI",
    "CHITRA", "DAMAYANTHI", "DEEPIKA", "DILANI", "DILINI", "DILRUKSHI", "DINUSHA",
    "DULANI", "GAYANI", "GEETHA", "HANSANI", "HARSHANI", "HIRUNI", "IMASHA", "INOKA",
    "IRESH", "IRESHA", "ISHARA", "JAYANI", "KANCHANA", "KAUSHALYA", "KAVINDI", "KUMUDU",
    "KUSUM", "LAKMINI", "LALANI", "MADHAVI", "MADUSHA", "MADUSHANI", "MALANI", "MALSHA",
    "MANEL", "MENAKA", "MIHIRANI", "NADEERA", "NAYANA", "NELUM", "NILMINI", "NILUSHA",
    "NIROSHA", "NIROSHANI", "NISANSALA", "OSHADHI", "PABODA", "POORNIMA", "PRADEEPIKA",
    "PRIYANGIKA", "PRIYADARSHANI", "RAMANI", "RANDIKA", "RASANGIKA", "RENUKA", "ROHINI",
    "RUWANI", "SACHINI", "SADUNI", "SANDUNI", "SAMADHI", "SANDAMALI", "SANJEEWANI",
    "SHALIKA", "SHAMALI", "SHANIKA", "SHASHIKALA", "SHIRANI", "SUBASHINI", "SUJATHA",
    "SUMUDU", "SUNETHRA", "SURANGI", "THARUSHI", "THILANKA", "UDARI", "UMESH", "UMESHA",
    "VINDYA", "WAJIRA", "YAMUNA", "YASHODHA",
    # Common Tamil & Muslim Sri Lankan Names
    "ASHOK", "KUMARAN", "ANITHA", "KUMAR", "KUMARI", "ANAND", "ANANDAN", "ARUN", "ARUNAN",
    "BALA", "BALAN", "BALAKUMAR", "BALASINGHAM", "CHANDRAN", "CHANDRA", "DEVAN", "DEVI",
    "DINESHKUMAR", "GANESH", "GANESHAN", "GOWRI", "HARINI", "INDRAN", "JANANI", "JEYA",
    "JEYARAJ", "JEYAKUMAR", "KALA", "KALAI", "KAMALA", "KANAGARATNAM", "KANNAN", "KARTHIK",
    "KARTHIKA", "KAVITHA", "KIRUBA", "KRISHNA", "KRISHNAN", "LATHA", "LAXMI", "LAKSHMI",
    "LOGANATHAN", "MADHAN", "MAHENDRAN", "MALA", "MALAR", "MANI", "MANIAM", "MEENA",
    "MOHAN", "MOHANA", "MURUGAN", "MURUGESU", "NADARAJAH", "NATARAJAH", "NAVARATNAM",
    "NITHYA", "PARAMESWARAN", "PONNAMBALAM", "PRABHA", "PRABHAKARAN", "PRIYA", "PRIYADHARSHINI",
    "RADHA", "RAGHU", "RAJA", "RAJAN", "RAJARATNAM", "RAJENDRAN", "RAJESH", "RAMAN",
    "RAMANATHAN", "RANI", "RANJITH", "RATHI", "RAVI", "RAVICHANDRAN", "REVATHI", "RUBAN",
    "SARAVANAN", "SAROJA", "SASIKALA", "SATHYA", "SELVAM", "SELVARAJAH", "SELVARATNAM",
    "SENTHIL", "SHANTHI", "SHANMUGAM", "SINNATHAMBY", "SIVA", "SIVAKUMAR", "SIVARASA",
    "SRIDHAR", "SRIDHARAN", "SUBRAMANIAM", "SUGANYA", "SUMATHI", "SUNDAR", "SUNDARAM",
    "SURESHKUMAR", "THANGARAJAH", "THARMALINGAM", "THILAGA", "VASANTHI", "VELAUTHAM",
    "VELU", "VIDYA", "VIGNESH", "VIGNESWARAN", "VIJAY", "VIJAYA", "VIJAYAKUMAR", "VIMAL",
    "VIMALA", "VINOTH", "YOGAN", "YOGARATNAM",
    "MOHAMED", "MOHAMMED", "MUHAMMAD", "ABDUL", "AHAMED", "AHMED", "FAZAL", "FAROOQ",
    "FAUZI", "IMRAN", "IRFAN", "ISMATH", "JALEEL", "KAREEM", "LATHEEF", "MAJEED",
    "MANSOOR", "MARIKKAR", "NAZEER", "NIYAZ", "RAHEEM", "RAHMAN", "RAUF", "RAZAK",
    "RIZWAN", "RIYAZ", "SADIQ", "SALEEM", "SHAFEEK", "SHAHUL", "HAMEED",
    "SHERIFF", "SIDDEEQ", "THAHEER", "ZAHIR", "ZAIN", "FATHIMA", "AYISHA", "ZULFA",
}

SRI_LANKAN_NAME_WORDS = {w.upper() for w in SRI_LANKAN_NAME_WORDS}

# Group dictionary words by length for fast 1-character OCR confusion correction
_WORDS_BY_LEN: dict[int, list[str]] = {}
for _w in SRI_LANKAN_NAME_WORDS:
    _WORDS_BY_LEN.setdefault(len(_w), []).append(_w)

# Common visual OCR confusions on uppercase Latin characters on Sri Lankan ID cards
OCR_CONFUSIONS: set[tuple[str, str]] = {
    ("R", "K"), ("K", "R"),  # e.g. RUMARAN -> KUMARAN
    ("C", "O"), ("O", "C"),  # e.g. ASHCK -> ASHOK
    ("O", "Q"), ("Q", "O"),
    ("O", "D"), ("D", "O"),  # e.g. DAONANDA -> DAYANANDA
    ("O", "Y"), ("Y", "O"),
    ("I", "L"), ("L", "I"),
    ("I", "T"), ("T", "I"),
    ("M", "N"), ("N", "M"),
    ("U", "V"), ("V", "U"),
    ("B", "R"), ("R", "B"),
    ("P", "R"), ("R", "P"),
    ("C", "G"), ("G", "C"),
    ("S", "Z"), ("Z", "S"),
    ("E", "F"), ("F", "E"),
    ("A", "H"), ("H", "A"),
}

VASAGAMA_SUFFIXES = (
    "MUDIYANSELAGE",
    "ARACHCHILAGE",
    "ARACHCHIGE",
    "PATHIRANAGE",
    "KANKANAMGE",
    "KANKANAMALAGE",
    "KANKANAMLAGE",
    "WITHANAGE",
    "VITHANAGE",
    "LIYANAGE",
    "GAMAGE",
    "HEWAGE",
    "GODAGE",
    "WEDAGE",
    "BOPAGE",
    "LOKUGE",
    "LEKAMGE",
)


def _match_or_spell_correct_piece(piece: str) -> tuple[str | None, float]:
    """Return (corrected_word, cost) if `piece` is an exact dictionary word or within 1 OCR confusion."""
    if piece in SRI_LANKAN_NAME_WORDS:
        return piece, 1.0
    if piece in VASAGAMA_SUFFIXES:
        return piece, 1.15

    plen = len(piece)
    if plen < 5:
        return None, 1e9

    # Check if piece differs by exactly 1 character from a known Sri Lankan name of the same length
    candidates = _WORDS_BY_LEN.get(plen, [])
    best_cand: str | None = None
    best_cost = 1e9
    for cand in candidates:
        diffs = [(piece[idx], cand[idx]) for idx in range(plen) if piece[idx] != cand[idx]]
        if len(diffs) == 1:
            c_from, c_to = diffs[0]
            if (c_from, c_to) in OCR_CONFUSIONS:
                cost = 1.45  # High confidence visual OCR confusion (like R -> K in RUMARAN -> KUMARAN)
            else:
                cost = 2.10
            if cost < best_cost:
                best_cost = cost
                best_cand = cand

    return best_cand, best_cost


def segment_concatenated_name_token(token: str) -> str:
    """Split a single concatenated uppercase token (e.g. 'ASHOKRUMARANANITHA' or 'DAYANANDAPATHIRANAGE')
    into space-separated, spell-checked Sri Lankan name words.
    """
    word = token.strip().upper()
    if len(word) <= 4 or not word.isalpha():
        return word
    if word in SRI_LANKAN_NAME_WORDS:
        return word

    # First check if a standalone word has a 1-char OCR typo (e.g. "RUMARAN" -> "KUMARAN")
    direct_corr, direct_cost = _match_or_spell_correct_piece(word)
    if direct_corr and direct_cost <= 1.5:
        return direct_corr

    n = len(word)
    dp: list[tuple[float, list[str]]] = [(0.0, [])] + [(1e9, []) for _ in range(n)]

    for i in range(1, n + 1):
        best_cost = 1e9
        best_seq: list[str] = []
        for j in range(0, i):
            piece = word[j:i]
            plen = i - j
            prev_cost, prev_seq = dp[j]

            matched_word, match_cost = _match_or_spell_correct_piece(piece)
            if matched_word is not None:
                step_cost = match_cost
                out_piece = matched_word
            elif plen >= 5 and piece.endswith(VASAGAMA_SUFFIXES):
                continue
            elif plen < 3:
                step_cost = 15.0
                out_piece = piece
            else:
                step_cost = 3.2 + plen * 0.55
                out_piece = piece

            total = prev_cost + step_cost
            if total < best_cost:
                best_cost = total
                best_seq = prev_seq + [out_piece]

        dp[i] = (best_cost, best_seq)

    _, segmented = dp[n]
    if len(segmented) > 1:
        return " ".join(segmented)

    for suf in VASAGAMA_SUFFIXES:
        if word.endswith(suf) and len(word) > len(suf) + 3:
            prefix = word[: -len(suf)]
            return f"{segment_concatenated_name_token(prefix)} {suf}"

    return word


def normalize_sri_lankan_full_name(raw_name: str | None) -> str:
    """Ensure every token in a Sri Lankan full name has proper word spacing and OCR typo correction."""
    if not raw_name:
        return ""
    tokens = raw_name.strip().split()
    expanded = [segment_concatenated_name_token(tok) for tok in tokens]
    return re.sub(r"\s+", " ", " ".join(expanded)).strip()
