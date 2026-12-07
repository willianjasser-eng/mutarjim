"""Language code helpers: Whisper (ISO 639-1) / MMS (ISO 639-3) -> NLLB-200 codes."""

# Whisper language codes -> ISO 639-3
WHISPER_TO_ISO3 = {
    "en": "eng", "zh": "zho", "de": "deu", "es": "spa", "ru": "rus", "ko": "kor",
    "fr": "fra", "ja": "jpn", "pt": "por", "tr": "tur", "pl": "pol", "ca": "cat",
    "nl": "nld", "ar": "ara", "sv": "swe", "it": "ita", "id": "ind", "hi": "hin",
    "fi": "fin", "vi": "vie", "he": "heb", "uk": "ukr", "el": "ell", "ms": "msa",
    "cs": "ces", "ro": "ron", "da": "dan", "hu": "hun", "ta": "tam", "no": "nob",
    "th": "tha", "ur": "urd", "hr": "hrv", "bg": "bul", "lt": "lit", "la": "lat",
    "mi": "mri", "ml": "mal", "cy": "cym", "sk": "slk", "te": "tel", "fa": "fas",
    "lv": "lav", "bn": "ben", "sr": "srp", "az": "aze", "sl": "slv", "kn": "kan",
    "et": "est", "mk": "mkd", "br": "bre", "eu": "eus", "is": "isl", "hy": "hye",
    "ne": "nep", "mn": "mon", "bs": "bos", "kk": "kaz", "sq": "sqi", "sw": "swa",
    "gl": "glg", "mr": "mar", "pa": "pan", "si": "sin", "km": "khm", "sn": "sna",
    "yo": "yor", "so": "som", "af": "afr", "oc": "oci", "ka": "kat", "be": "bel",
    "tg": "tgk", "sd": "snd", "gu": "guj", "am": "amh", "yi": "yid", "lo": "lao",
    "uz": "uzb", "fo": "fao", "ht": "hat", "ps": "pus", "tk": "tuk", "nn": "nno",
    "mt": "mlt", "sa": "san", "lb": "ltz", "my": "mya", "bo": "bod", "tl": "tgl",
    "mg": "mlg", "as": "asm", "tt": "tat", "haw": "haw", "ln": "lin", "ha": "hau",
    "ba": "bak", "jw": "jav", "su": "sun", "yue": "yue",
}

# Macro-language / alias codes -> the individual code NLLB uses
ALIASES = {
    "ara": "arb_Arab", "fas": "pes_Arab", "per": "pes_Arab", "msa": "zsm_Latn",
    "swa": "swh_Latn", "zho": "zho_Hans", "nep": "npi_Deva", "lav": "lvs_Latn",
    "mon": "khk_Cyrl", "uzb": "uzn_Latn", "sqi": "als_Latn", "orm": "gaz_Latn",
    "mlg": "plt_Latn", "pus": "pbt_Arab", "aze": "azj_Latn", "kur": "kmr_Latn",
    "que": "quy_Latn", "yid": "ydd_Hebr", "kau": "knc_Latn", "nor": "nob_Latn",
    "est": "est_Latn", "yue": "yue_Hant", "grn": "grn_Latn",
}

SCRIPT_PREFERENCE = ["Latn", "Arab", "Cyrl", "Hans", "Deva"]

# Target languages offered in the UI (label, NLLB code)
TARGETS = [
    ("العربية", "arb_Arab"), ("English", "eng_Latn"), ("Français", "fra_Latn"),
    ("Español", "spa_Latn"), ("Türkçe", "tur_Latn"), ("اردو", "urd_Arab"),
    ("हिन्दी", "hin_Deva"), ("Bahasa Indonesia", "ind_Latn"), ("Kiswahili", "swh_Latn"),
    ("Luganda", "lug_Latn"), ("فارسی", "pes_Arab"), ("Русский", "rus_Cyrl"),
    ("中文", "zho_Hans"), ("Deutsch", "deu_Latn"), ("Português", "por_Latn"),
    ("বাংলা", "ben_Beng"), ("Tagalog", "tgl_Latn"), ("Soomaali", "som_Latn"),
    ("አማርኛ", "amh_Ethi"), ("Hausa", "hau_Latn"),
]

# African languages (ISO 639-3) to pre-install as MMS adapters.
# The installer keeps only the codes that actually exist in the MMS repo.
AFRICAN_ISO3 = """
ara arb ary arz apd aeb ayl arq shu acm
swh swa lug ach teo nyn lgg xog kin run luo kik kam mer guz luy amh tir tig orm gaz som aar sid wal
hdy kln pko mas suk nyo ttj cgg kdj laj alz kdi bej dik din nus shk bfa anu fvr mls zag kzh
hau yor ibo fuv fub ffm ful wol twi aka ewe fon gaa dag mos bam dyu snk men tem kri vai kpe sus
mnk efi ibb tiv igl urh bin nup idu knc dje ses taq gux bba ajg gej nzi bci lia pcm wes
lin kon kng ktu lua lub sag lol fan ewo bum bas dua bax bbj zne nga
zul xho sot tsn nso ssw ven tso nbl nde sna nya bem toi loz kqn lun lue tum ngl vmw seh ndc tsc
umb kmb ndo kua afr plt mlg zdj swb wni
kab tzm shi rif zgh taq
crs mfe rcf kea pov
""".split()

# ISO 639-3 (as returned by MMS language ID) -> Whisper code, for languages Whisper handles well
ISO3_TO_WHISPER = {v: k for k, v in WHISPER_TO_ISO3.items()}
ISO3_TO_WHISPER.update({
    # Arabic dialects all go to Whisper's Arabic model
    "arb": "ar", "ary": "ar", "arz": "ar", "apd": "ar", "aeb": "ar", "ayl": "ar",
    "arq": "ar", "shu": "ar", "acm": "ar", "apc": "ar", "ajp": "ar", "acq": "ar", "ars": "ar",
    "swh": "sw", "zsm": "ms", "pes": "fa", "prs": "fa", "npi": "ne", "khk": "mn",
    "uzn": "uz", "als": "sq", "plt": "mg", "pbt": "ps", "azj": "az", "lvs": "lv",
    "nob": "no", "cmn": "zh", "ydd": "yi", "ekk": "et",
})

# Whisper languages it recognises reliably enough to trust automatically.
# Low-resource ones (e.g. sn, yo, ha, ln) are routed to MMS instead when MMS has them.
WHISPER_STRONG = set("""
en zh de es ru ko fr ja pt tr pl ca nl ar sv it id hi fi vi he uk el ms cs ro da hu ta no th ur
hr bg lt ml cy sk te fa lv bn sr az sl kn et mk eu is hy ne mn bs kk sq sw gl mr pa si km af ka
be tg gu am uz tl
""".split())

# Arabic dialect codes MMS-LID may return -> NLLB dialect code for better translation
ARABIC_DIALECT_NLLB = {
    "ary": "ary_Arab", "arz": "arz_Arab", "aeb": "aeb_Arab", "apc": "apc_Arab",
    "ajp": "ajp_Arab", "acm": "acm_Arab", "acq": "acq_Arab", "ars": "ars_Arab",
}

# Known Kreyol-MT tokens (the installer refreshes the full table from the model card)
KREYOL_FALLBACK = {
    "eng": "en_XX", "fra": "fr_XX", "ara": "cs_CZ", "crs": "fi_FI", "mfe": "ru_RU",
    "kea": "my_MM", "kri": "ne_NP", "hat": "ko_KR", "acf": "ar_AR", "deu": "de_DE",
}

LANG_NAMES_AR = {
    "ar": "العربية", "ara": "العربية", "arb": "العربية الفصحى", "ary": "الدارجة المغربية",
    "arz": "العربية المصرية", "apd": "العربية السودانية", "aeb": "العربية التونسية",
    "ayl": "العربية الليبية", "arq": "العربية الجزائرية", "shu": "العربية التشادية",
    "en": "الإنجليزية", "eng": "الإنجليزية", "fr": "الفرنسية", "fra": "الفرنسية",
    "pt": "البرتغالية", "es": "الإسبانية", "sw": "السواحيلية", "swh": "السواحيلية",
    "am": "الأمهرية", "amh": "الأمهرية", "so": "الصومالية", "som": "الصومالية",
    "ha": "الهوسا", "hau": "الهوسا", "yo": "اليوروبا", "yor": "اليوروبا", "ibo": "الإيبو",
    "lug": "اللوغندية", "ach": "الأشولية", "teo": "الأتيسو", "nyn": "الرونيانكولي",
    "kin": "الكينيارواندا", "run": "الكيروندي", "zul": "الزولو", "xho": "الخوسا",
    "af": "الأفريكانية", "afr": "الأفريكانية", "sn": "الشونا", "sna": "الشونا",
    "tir": "التغرينية", "orm": "الأورومو", "gaz": "الأورومو", "wol": "الولوف",
    "lin": "اللينغالا", "ln": "اللينغالا", "crs": "الكريول السيشيلي", "mfe": "الكريول الموريشي",
    "mg": "الملغاشية", "plt": "الملغاشية", "kab": "القبائلية", "tzm": "الأمازيغية",
    "ur": "الأردية", "hi": "الهندية", "fa": "الفارسية", "tr": "التركية", "zh": "الصينية",
    "de": "الألمانية", "ru": "الروسية", "id": "الإندونيسية", "it": "الإيطالية",
    "tl": "التاغالوغ", "bn": "البنغالية", "luo": "اللوو", "nya": "الشيشيوا", "bem": "البيمبا",
    "pcm": "البيدجن النيجيري", "kri": "الكريو", "twi": "التوي", "ewe": "الإيوي",
}


def lang_name(code: str) -> str:
    return LANG_NAMES_AR.get(code or "", code or "؟")


def to_nllb(lang: str, available: set) -> str | None:
    """Map a Whisper/ISO code (or an NLLB code) to an available NLLB code."""
    if not lang:
        return None
    if lang in available:
        return lang
    iso3 = WHISPER_TO_ISO3.get(lang, lang)
    alias = ALIASES.get(iso3)
    if alias and alias in available:
        return alias
    candidates = [c for c in available if c.startswith(iso3 + "_")]
    if not candidates:
        return None
    candidates.sort(key=lambda c: SCRIPT_PREFERENCE.index(c[4:]) if c[4:] in SCRIPT_PREFERENCE else 99)
    return candidates[0]
