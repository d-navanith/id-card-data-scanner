"""English-to-Sinhala Name Transliterator for Sri Lankan ID Cards.

Why this is needed:
When using the Built-in Local ONNX OCR (without a Gemini API key), the ONNX recognition dictionary
only contains Latin/English characters — so `name` is extracted in English (e.g. 'ASHOK KUMARAN ANITHA'
or 'DAYANANDA PATHIRANAGE KAMAL PERERA'), leaving `name_native` ('නම (Sinhala)') empty.

This module automatically converts Sri Lankan English names into accurate Sinhala Unicode script:
1. Direct lookup in a curated Sri Lankan Sinhala & Tamil personal/family name dictionary
   (covering common Sri Lankan surnames, vasagama names, and given names).
2. Phonetic syllable-by-syllable English -> Sinhala Unicode transliterator for any novel name word!
"""

from __future__ import annotations

import re

# Curated dictionary of common Sri Lankan names -> exact Sinhala Unicode spelling
EXACT_SINHALA_NAME_MAP: dict[str, str] = {
    # Specific names from user's cards & common Sri Lankan cards
    "ASHOK": "අශෝක්",
    "KUMARAN": "කුමාරන්",
    "ANITHA": "අනිතා",
    "DAYANANDA": "දයානන්ද",
    "PATHIRANAGE": "පතිරණගේ",
    "PATHIRANA": "පතිරණ",
    "KAMAL": "කමල්",
    "PERERA": "පෙරේරා",
    "KASUN": "කසුන්",
    "CHAMARA": "චාමර",
    "NADEESHA": "නදීෂා",
    "SEWWANDI": "සෙව්වන්දි",
    "SILVA": "සිල්වා",
    "DINESH": "දිනේෂ්",
    "PRADEEP": "ප්‍රදීප්",
    "JAYAWARDENA": "ජයවර්ධන",
    "JAYAWARDHANA": "ජයවර්ධන",
    "JAYASINGHE": "ජයසිංහ",
    "KANKANAMALAGE": "කංකානමලාගේ",
    "KANKANAMLAGE": "කංකානමලාගේ",
    "KANKANAMGE": "කංකානම්ගේ",
    "MANOJ": "මනෝජ්",
    "SAMEERA": "සමීර",
    "WIJERATHNA": "විජේරත්න",
    "WIJERATNE": "විජේරත්න",
    "ARAMBEPOLA": "අරඹේපොල",
    "RATHANASARA": "රතනසාර",
    "HIMI": "හිමි",
    "THENNAKOON": "තෙන්නකෝන්",
    "TENNAKOON": "තෙන්නකෝන්",
    "MUDIYANSELAGE": "මුදියන්සේලාගේ",
    "DHARMASIRI": "ධර්මසිරි",
    "CHAMUDI": "චමුදි",
    "PRAMODYA": "ප්‍රමෝද්‍යා",
    "OBEYSEKARA": "ඔබේසේකර",
    "OBEYSEKERA": "ඔබේසේකර",
    # Common Surnames & Vasagama
    "FERNANDO": "ප්‍රනාන්දු",
    "DE": "ද",
    "FONSEKA": "ෆොන්සේකා",
    "DIAS": "ඩයස්",
    "RODRIGO": "රොද්‍රිගෝ",
    "PEIRIS": "පීරිස්",
    "MENDIS": "මෙන්ඩිස්",
    "COORAY": "කුරේ",
    "ALWIS": "අල්විස්",
    "SOYSA": "සොයිසා",
    "ZOYSA": "සොයිසා",
    "GUNAWARDENA": "ගුණවර්ධන",
    "GUNAWARDHANA": "ගුණවර්ධන",
    "GUNASEKARA": "ගුණසේකර",
    "GUNARATNE": "ගුණරත්න",
    "GUNARATHNA": "ගුණරත්න",
    "JAYASEKARA": "ජයසේකර",
    "JAYARATNE": "ජයරත්න",
    "JAYARATHNA": "ජයරත්න",
    "JAYASURIYA": "ජයසූරිය",
    "JAYAKODY": "ජයකොඩි",
    "JAYALATH": "ජයලත්",
    "JAYATILAKE": "ජයතිලක",
    "JAYATHILAKA": "ජයතිලක",
    "WICKRAMASINGHE": "වික්‍රමසිංහ",
    "DISSANAYAKE": "දිසානායක",
    "DISSANAYAKA": "දිසානායක",
    "SENANAYAKE": "සේනානායක",
    "BANDARANAYAKE": "බණ්ඩාරනායක",
    "EKANAYAKE": "ඒකනායක",
    "SAMARANAYAKE": "සමරනායක",
    "RATHNAYAKE": "රත්නායක",
    "RATNAYAKE": "රත්නායක",
    "WEERASINGHE": "වීරසිංහ",
    "WEERASEKARA": "වීරසේකර",
    "WEERARATNE": "වීරරත්න",
    "WEERAKOON": "වීරකෝන්",
    "AMARASINGHE": "අමරසිංහ",
    "AMARASEKARA": "අමරසේකර",
    "KARUNARATNE": "කරුණාරත්න",
    "KARUNARATHNA": "කරුණාරත්න",
    "RAJAPAKSHA": "රාජපක්ෂ",
    "RAJAPAKSE": "රාජපක්ෂ",
    "LIYANAGE": "ලියනගේ",
    "GAMAGE": "ගමගේ",
    "WITHANAGE": "විතානගේ",
    "VITHANAGE": "විතානගේ",
    "HEWAGE": "හේවගේ",
    "KUMARASINGHE": "කුමාරසිංහ",
    "KUMARA": "කුමාර",
    "KUMARI": "කුමාරි",
    "RANASINGHE": "රණසිංහ",
    "RANATUNGA": "රණතුංග",
    "RANAWEERA": "රණවීර",
    "SAMARASINGHE": "සමරසිංහ",
    "SAMARASEKARA": "සමරසේකර",
    "SAMARAWEERA": "සමරවීර",
    "SAMARAKOON": "සමරකෝන්",
    "HERATH": "හේරත්",
    "BANDARA": "බණ්ඩාර",
    "ARACHCHIGE": "ආරච්චිගේ",
    "ARACHCHILAGE": "ආරච්චිලාගේ",
    "ABEYSEKARA": "අබේසේකර",
    "ABEYSINGHE": "අබේසිංහ",
    "ABEYWARDENA": "අබේවර්ධන",
    "SUBASINGHE": "සුබසිංහ",
    "SURAWEERA": "සුරවීර",
    "SENEVIRATNE": "සෙනෙවිරත්න",
    "SENEVIRATHNA": "සෙනෙවිරත්න",
    "SENARATNE": "සේනාරත්න",
    "NANAYAKKARA": "නානායක්කාර",
    "KODITHUWAKKU": "කොඩිතුවක්කු",
    "KARIYAWASAM": "කාරියවසම්",
    "ATAPATTU": "අතපත්තු",
    "EDIRISINGHE": "එදිරිසිංහ",
    "HETTIARACHCHI": "හෙට්ටිආරච්චි",
    "KANNANGARA": "කන්නන්ගර",
    "KULATUNGA": "කුලතුංග",
    "LOKUGE": "ලොකුගේ",
    "MUNASINGHE": "මුණසිංහ",
    "PREMARATNE": "ප්‍රේමරත්න",
    "PREMADASA": "ප්‍රේමදාස",
    "RUPASINGHE": "රූපසිංහ",
    "SIRISENA": "සිරිසේන",
    "SIRIWARDENA": "සිරිවර්ධන",
    "THILAKARATNE": "තිලකරත්න",
    "WIJESINGHE": "විජේසිංහ",
    "WIJESEKARA": "විජේසේකර",
    "WIJETUNGA": "විජේතුංග",
    "WIJEWARDENA": "විජේවර්ධන",
    "WIJEKOON": "විජේකෝන්",
    # Common Given Names
    "NUWAN": "නුවන්",
    "THARINDU": "තරිඳු",
    "CHATHURA": "චතුර",
    "CHATHURANGA": "චතුරංග",
    "LAHIRU": "ලහිරු",
    "SAMPATH": "සම්පත්",
    "SANJEEWA": "සංජීව",
    "SANJAYA": "සංජය",
    "ROSHAN": "රොෂාන්",
    "CHAMINDA": "චමින්ද",
    "PRASANNA": "ප්‍රසන්න",
    "PRABATH": "ප්‍රබාත්",
    "MAHESH": "මහේෂ්",
    "MALITH": "මලිත්",
    "MILINDA": "මිලින්ද",
    "NALIN": "නලින්",
    "NAMAL": "නාමල්",
    "NIMAL": "නිමල්",
    "SUNIL": "සුනිල්",
    "ANIL": "අනිල්",
    "AJITH": "අජිත්",
    "AMILA": "අමිල",
    "ASANKA": "අසංක",
    "ASHAN": "අෂාන්",
    "BUDDHIKA": "බුද්ධික",
    "CHARITH": "චරිත්",
    "CHANAKA": "චානක",
    "CHANDANA": "චන්දන",
    "CHINTHAKA": "චින්තක",
    "DAMITH": "දමිත්",
    "DANUSHKA": "ධනුෂ්ක",
    "DHANUSHKA": "ධනුෂ්ක",
    "DARSHANA": "දර්ශන",
    "DASUN": "දසුන්",
    "DILAN": "දිලාන්",
    "DILSHAN": "ඩිල්ෂාන්",
    "DIMUTHU": "දිමුතු",
    "DUMINDA": "දුමින්ද",
    "ERANGA": "එරංග",
    "GAYAN": "ගයාන්",
    "GIHAN": "ගිහාන්",
    "HARSHA": "හර්ෂ",
    "HARSHANA": "හර්ෂණ",
    "HASITHA": "හසිත",
    "HEMANTHA": "හේමන්ත",
    "ISURU": "ඉසුරු",
    "JANAKA": "ජනක",
    "JAGATH": "ජගත්",
    "JAYANTHA": "ජයන්ත",
    "KAPILA": "කපිල",
    "KAVINDU": "කවිඳු",
    "KELUM": "කැලුම්",
    "LAKMAL": "ලක්මාල්",
    "LAKSHAN": "ලක්ෂාන්",
    "LAKSHMAN": "ලක්ෂ්මන්",
    "LALITH": "ලලිත්",
    "LASANTHA": "ලසන්ත",
    "LASITH": "ලසිත්",
    "MADUSHANKA": "මධුෂංක",
    "MAHINDA": "මහින්ද",
    "MANJULA": "මංජුල",
    "NAVEEN": "නවීන්",
    "NIHAL": "නිහාල්",
    "NILANTHA": "නිලන්ත",
    "NIMESH": "නිමේෂ්",
    "NIRMAL": "නිර්මාල්",
    "NISHANTHA": "නිශාන්ත",
    "PASINDU": "පසිඳු",
    "PATHUM": "පැතුම්",
    "PRIYANTHA": "ප්‍රියන්ත",
    "PUBUDU": "පුබුදු",
    "UPUL": "උපුල්",
    "RAMESH": "රමේෂ්",
    "RANGA": "රංග",
    "RASIKA": "රසික",
    "RAVINDU": "රවිඳු",
    "ROHAN": "රොහාන්",
    "RUWAN": "රුවන්",
    "SAHAN": "සහන්",
    "SAJITH": "සජිත්",
    "SAMAN": "සමන්",
    "SANDUN": "සඳුන්",
    "SARATH": "සරත්",
    "SHASHIKA": "ශෂික",
    "SHEHAN": "ශෙහාන්",
    "SISIRA": "සිසිර",
    "SUDATH": "සුදත්",
    "SUMITH": "සුමිත්",
    "SUPUN": "සුපුන්",
    "SURANGA": "සුරංග",
    "SURESH": "සුරේෂ්",
    "THARAKA": "තාරක",
    "THILINA": "තිළිණ",
    "THILINI": "තිළිණි",
    "THUSHARA": "තුෂාර",
    "UDARA": "උදාර",
    "UDAYA": "උදය",
    "VASANTHA": "වසන්ත",
    "WASANTHA": "වසන්ත",
    "VIRAJ": "විරාජ්",
    "KUMAR": "කුමාර්",
    "MOHAMED": "මොහොමඩ්",
    "MOHAMMED": "මොහොමඩ්",
    "ABDUL": "අබ්දුල්",
    "AHAMED": "අහමඩ්",
    "FATHIMA": "ෆාතිමා",
}

# Phonetic rule-based fallback for words not in EXACT_SINHALA_NAME_MAP
_CONSONANTS: list[tuple[str, str]] = [
    ("CH", "ච"),
    ("SH", "ශ"),
    ("TH", "ත"),
    ("DH", "ධ"),
    ("PH", "ෆ"),
    ("BH", "භ"),
    ("GH", "ඝ"),
    ("KH", "ඛ"),
    ("NG", "ං"),
    ("ND", "න්ද"),
    ("MB", "ම්බ"),
    ("K", "ක"),
    ("G", "ග"),
    ("J", "ජ"),
    ("T", "ට"),
    ("D", "ඩ"),
    ("N", "න"),
    ("P", "ප"),
    ("B", "බ"),
    ("M", "ම"),
    ("Y", "ය"),
    ("R", "ර"),
    ("L", "ල"),
    ("V", "ව"),
    ("W", "ව"),
    ("S", "ස"),
    ("H", "හ"),
    ("F", "ෆ"),
    ("C", "ක"),
    ("Z", "ස"),
]

_INDEPENDENT_VOWELS: list[tuple[str, str]] = [
    ("AA", "ආ"),
    ("AE", "ඈ"),
    ("EE", "ඊ"),
    ("II", "ඊ"),
    ("OO", "ඌ"),
    ("UU", "ඌ"),
    ("AI", "ඓ"),
    ("AU", "ඖ"),
    ("A", "අ"),
    ("E", "එ"),
    ("I", "ඉ"),
    ("O", "ඔ"),
    ("U", "උ"),
]

_VOWEL_DIACRITICS: list[tuple[str, str]] = [
    ("AA", "ා"),
    ("AE", "ෑ"),
    ("EE", "ී"),
    ("II", "ී"),
    ("OO", "ූ"),
    ("UU", "ූ"),
    ("AI", "ෛ"),
    ("AU", "ෞ"),
    ("A", ""),
    ("E", "ෙ"),
    ("I", "ි"),
    ("O", "ො"),
    ("U", "ු"),
]


def _phonetic_word_to_sinhala(word: str) -> str:
    """Convert an uppercase English name token into phonetic Sinhala Unicode script."""
    w = re.sub(r"[^A-Z]", "", word.upper())
    if not w:
        return word

    if w in EXACT_SINHALA_NAME_MAP:
        return EXACT_SINHALA_NAME_MAP[w]

    out: list[str] = []
    i = 0
    n = len(w)

    while i < n:
        # 1. Check consonant match
        matched_cons = None
        cons_si = ""
        for pat, si in _CONSONANTS:
            if w.startswith(pat, i):
                matched_cons = pat
                cons_si = si
                break

        if matched_cons:
            i += len(matched_cons)
            # Check following vowel
            matched_vow = None
            vow_si = ""
            for vpat, vsi in _VOWEL_DIACRITICS:
                if w.startswith(vpat, i):
                    matched_vow = vpat
                    vow_si = vsi
                    break
            if matched_vow is not None:
                i += len(matched_vow)
                out.append(cons_si + vow_si)
            else:
                # Consonant without vowel gets al-lakuna (්) unless it already ends with al-lakuna or binduwa
                if cons_si.endswith(("්", "ං")):
                    out.append(cons_si)
                else:
                    out.append(cons_si + "්")
            continue

        # 2. Otherwise check independent vowel match
        matched_iv = None
        iv_si = ""
        for vpat, vsi in _INDEPENDENT_VOWELS:
            if w.startswith(vpat, i):
                matched_iv = vpat
                iv_si = vsi
                break
        if matched_iv:
            i += len(matched_iv)
            out.append(iv_si)
        else:
            i += 1

    return "".join(out)


def transliterate_english_name_to_sinhala(english_name: str | None) -> str:
    """Transliterate a space-separated English Sri Lankan full name into Sinhala Unicode."""
    if not english_name:
        return ""
    tokens = english_name.strip().split()
    si_tokens = [_phonetic_word_to_sinhala(tok) for tok in tokens if tok]
    return " ".join(si_tokens).strip()
