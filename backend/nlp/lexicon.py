"""Words the rule-based reader knows, in French, Arabic and Tunisian darija (Arabic or Latin
letters). Written as people type them: ``normalize`` is applied to every entry when the
module loads, exactly as to the sentences, so accents, hamza forms, ta marbuta and darija
digit-letters (3, 7, 9...) need not be spelled out twice.

The only file of the package written in Arabic script (with the tests and the evaluation
set): see ALLOWED_ARABIC in tests/test_private_data.py.
"""

from solver.models import Day

# --- characters (used by normalize; not normalized themselves) -------------------------

ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
ARABIC_LETTERS = str.maketrans(
    {
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ٱ": "ا",
        "ى": "ي",
        "ئ": "ي",
        "ؤ": "و",
        "ة": "ه",
        "ـ": None,  # tatweel
        "،": ",",
        "؛": ";",
        "؟": "?",
    }
)
# Article and leading particles of an Arabic word, longest first.
ARABIC_PREFIXES = ("وال", "بال", "فال", "لل", "ال", "و", "ب", "ف")
# Darija in Latin letters: a digit inside a word is a letter.
DIGIT_LETTERS = {"2": "ء", "3": "ع", "5": "خ", "7": "ح", "8": "غ", "9": "ق"}

# Arabic letters to a Latin consonant skeleton, for matching names across scripts
# ("بن صالح" and "Ben Salah" both give "bn slh"). Close sounds share a letter on purpose.
SKELETON = str.maketrans(
    {
        "ا": "",
        "ب": "b",
        "ت": "t",
        "ث": "t",
        "ج": "j",
        "ح": "h",
        "خ": "kh",
        "د": "d",
        "ذ": "d",
        "ر": "r",
        "ز": "z",
        "س": "s",
        "ش": "sh",
        "ص": "s",
        "ض": "d",
        "ط": "t",
        "ظ": "d",
        "ع": "",
        "غ": "gh",
        "ف": "f",
        "ق": "k",
        "ك": "k",
        "ل": "l",
        "م": "m",
        "ن": "n",
        "ه": "h",
        "و": "",
        "ي": "",
        "ء": "",
        "پ": "b",
        "ڨ": "k",
        "ڤ": "f",
    }
)

# --- words (normalized at load by nlp.normalize) ----------------------------------------

DAYS: dict[Day, tuple[str, ...]] = {
    Day.MON: (
        "lundi",
        "الاثنين",
        "اثنين",
        "الاتنين",
        "ثنين",
        "تنين",
        "thnin",
        "tnin",
        "ethnin",
        "etnin",
        "ethnine",
        "thnine",
        "lethnin",
        "lithnin",
        "itnin",
    ),
    Day.TUE: (
        "mardi",
        "الثلاثاء",
        "الثلاثا",
        "ثلاثاء",
        "الثلاث",
        "التلات",
        "thleth",
        "tleth",
        "thlatha",
        "tlatha",
        "ethleth",
        "ettleth",
        "ethlatha",
        "thletha",
    ),
    Day.WED: (
        "mercredi",
        "الاربعاء",
        "اربعاء",
        "الاربعا",
        "لاربعاء",
        "لربعاء",
        "arb3a",
        "larb3a",
        "lerb3a",
        "erb3a",
        "lorb3a",
    ),
    Day.THU: ("jeudi", "الخميس", "خميس", "khmis", "5mis", "lekhmis", "l5mis", "lkhmis", "el5mis"),
    Day.FRI: (
        "vendredi",
        "الجمعه",
        "جمعه",
        "jem3a",
        "jom3a",
        "ljem3a",
        "ljom3a",
        "joum3a",
        "jm3a",
        "ejjem3a",
    ),
    Day.SAT: ("samedi", "السبت", "سبت", "sebt", "essebt", "sabt", "ssebt"),
    Day.SUN: ("dimanche", "الاحد", "احد", "a7ad", "l7ad", "la7ad", "el7ad"),
}
EVERY_DAY = (
    "tous les jours",
    "chaque jour",
    "toute la semaine",
    "semaine entiere",
    "كل يوم",
    "كل الايام",
    "كل نهار",
    "كل الاسبوع",
    "الاسبوع كامل",
    "طول الاسبوع",
    "kol nhar",
    "kol youm",
)

MORNING = (
    "matin",
    "matinee",
    "matins",
    "صباح",
    "الصباح",
    "صباحا",
    "الصبح",
    "صبح",
    "sbe7",
    "sba7",
    "sbah",
    "sbeh",
    "essbe7",
    "essba7",
    "fessbe7",
)
AFTERNOON = (
    "apres midi",
    "apresmidi",
    "aprem",
    "مساء",
    "المساء",
    "مساءا",
    "العشيه",
    "عشيه",
    "لعشيه",
    "بعد الظهر",
    "بعد الزوال",
    "3chiya",
    "l3chiya",
    "la3chiya",
    "3chia",
    "l3chia",
    "3echia",
    "la3chia",
    "3chiyya",
)
WHOLE_DAY = (
    "toute la journee",
    "journee entiere",
    "la journee",
    "toute la journe",
    "كامل اليوم",
    "اليوم كامل",
    "طول اليوم",
    "nhar kamel",
    "nhar kemel",
    "lnhar lkol",
    "kamel",
    "kemel",
)

# Intents. Checked in this order: avoid before unavailable ("préfère ne pas venir").
AVOID = (
    "prefere eviter",
    "preferait eviter",
    "prefererait eviter",
    "prefere ne pas",
    "prefererait ne pas",
    "prefere pas",
    "aime pas",
    "evite",
    "eviter",
    "si possible pas",
    "plutot pas",
    "pas trop",
    "يفضل عدم",
    "يفضل تجنب",
    "تفضل عدم",
    "تفضل تجنب",
    "يحبذ عدم",
    "تجنب",
    "ما يحبش",
    "ما تحبش",
    "may7ebch",
    "ma y7ebch",
    "ma t7ebch",
    "mat7ebch",
    "ykhayer ma",
    "y5ayer ma",
    "t5ayer ma",
    "tkhayer ma",
    "yfadhel ma",
    "ifadhel ma",
    "ken jet 3la 5atrou",
)
UNAVAILABLE = (
    "absent",
    "absente",
    "absents",
    "absentes",
    "indisponible",
    "indisponibles",
    "pas disponible",
    "non disponible",
    "pas dispo",
    "ne peut pas",
    "ne pourra pas",
    "ne peut plus",
    "ne vient pas",
    "ne viendra pas",
    "empeche",
    "empechee",
    "en conge",
    "conge",
    "malade",
    "en deplacement",
    "غير متاح",
    "غير متاحه",
    "غير متوفر",
    "غير متوفره",
    "غائب",
    "غائبه",
    "غايب",
    "غايبه",
    "لا يستطيع",
    "لا تستطيع",
    "لا يمكنه",
    "لا يمكنها",
    "ما يجيش",
    "ما تجيش",
    "ما ينجمش",
    "ما تنجمش",
    "مسافر",
    "مسافره",
    "عطله",
    "mayjich",
    "ma yjich",
    "ma tjich",
    "matjich",
    "ma ynajemch",
    "ma ynajjemch",
    "ma ynajamch",
    "ma tnajemch",
    "ma tnajjemch",
    "manajjemch",
    "mouch disponible",
    "mch disponible",
    "mech disponible",
    "mouch dispo",
    "mch dispo",
    "ghayeb",
    "ghayba",
    "msafer",
    "msafra",
    "3andou conge",
    "3andha conge",
    # Not teaching = unavailable (on a teachers' timetable there is nothing else to do).
    "n enseigne pas",
    "لا يدرس",
    "لا تدرس",
    "لن يدرس",
    "لن تدرس",
    "ما يقريش",
    "ما تقريش",
    "ما يقراش",
    "ما تقراش",
    "مايقريش",
    "ماتقريش",
    "ما يدرسش",
    "ما تدرسش",
    "ma y9rich",
    "ma t9rich",
    "may9rich",
    "mat9rich",
    "ma y9arich",
    "ma t9arich",
    "ma y9rach",
    "ma t9rach",
    "ma ya9rich",
    "ma ydarrech",
    "ma tdarrech",
    "ma ydarresch",
    "ma tdarresch",
    "ma ydarrsch",
)
CLOSE = (
    "ferme",
    "fermee",
    "fermer",
    "fermeture",
    "pas de cours",
    "aucun cours",
    "pas cours",
    "ferie",
    "مغلق",
    "مغلقه",
    "غلق",
    "اغلاق",
    "لا دروس",
    "لا قرايه",
    "ما فماش قرايه",
    "ما فماش دروس",
    "mafamech 9raya",
    "ma famech 9raya",
    "mafamach 9raya",
    "msakker",
    "مسكر",
    "مسكره",
    "msakra",
    "sakker",
    "nsakrou",
    "ma9foul",
    "maqfoul",
)
OPEN = (
    "ouvrir",
    "ouvert",
    "ouverte",
    "ouverture",
    "rouvrir",
    "فتح",
    "افتح",
    "نفتحو",
    "مفتوح",
    "مفتوحه",
    "n7ellou",
    "n7elou",
    "7ell",
    "ma7loul",
    "m7loul",
)
REMOVE_ROOM = (
    "sans",
    "retirer",
    "supprimer",
    "enlever",
    "en travaux",
    "travaux",
    "hors service",
    "بدون",
    "دون",
    "سحب",
    "حذف",
    "اشغال",
    "في الاشغال",
    "معطله",
    "na77i",
    "n7i",
    "bla",
    "fiha 5edma",
    "fiha khedma",
    "فيها خدمه",
)
# The feminine ending (taa marbuta, normalized), unwritten in Latin names: dropped from a
# name's skeleton, except in names ending in "Allah".
FEMININE = "ه"
FEMININE_KEPT = "لله"

# A kind of room, in each script: "القاعه 2" names the room "Salle 2".
# A weight of the score is named ("le poids des trous", "le critère du samedi"): without one
# of these words, a model's set_weight is a guess.
WEIGHT_WORDS = (
    "poids",
    "critere",
    "criteres",
    "ponderation",
    "coefficient",
    "penalite",
    "وزن",
    "الوزن",
    "معيار",
    "المعيار",
    "معايير",
    "wazn",
    "el wazn",
)

ROOM_KINDS = {
    "salle": ("salle", "قاعه", "القاعه"),
    "labo": ("labo", "laboratoire", "مخبر", "المخبر"),
    "amphi": ("amphi", "amphitheatre", "مدرج", "المدرج"),
}
ROOM_WORDS = tuple(w for words in ROOM_KINDS.values() for w in words)

# Before a name: dropped when matching, and a sign of a person's name if nothing matches.
TITLES = (
    "m",
    "mr",
    "monsieur",
    "mme",
    "madame",
    "mlle",
    "mademoiselle",
    "prof",
    "professeur",
    "professeure",
    "enseignant",
    "enseignante",
    "si",
    "الاستاذ",
    "الاستاذه",
    "استاذ",
    "استاذه",
    "الاستاذ",
    "سي",
    "مدام",
    "السيد",
    "السيده",
    "ostedh",
    "ostedha",
    "lostedh",
    "lostedha",
    "sidi",
)

# The n-th period of the day ("la deuxième séance", "الحصة الثانية", "l7essa loula").
PERIOD_WORDS = (
    "seance",
    "seances",
    "creneau",
    "creneaux",
    "cours",
    "حصه",
    "الحصه",
    "7essa",
    "l7essa",
)
ORDINALS: dict[int, tuple[str, ...]] = {
    0: ("premier", "premiere", "1er", "1ere", "الاولى", "اول", "الاول", "loula", "lowla", "louwla"),
    1: ("deuxieme", "second", "seconde", "2e", "2eme", "الثانيه", "ثاني", "thenya", "ethenya"),
    2: ("troisieme", "3e", "3eme", "الثالثه", "ثالث", "theltha", "ethaltha"),
    3: ("quatrieme", "4e", "4eme", "الرابعه", "rab3a", "erab3a"),
    4: ("cinquieme", "5e", "5eme", "الخامسه"),
    5: ("sixieme", "6e", "6eme", "السادسه"),
    -1: ("dernier", "derniere", "الاخيره", "الاخير", "lekhra", "le5ra", "lekhrania"),
}

# Hours: "après 14h", "ba3d 9h", "بعد الساعة 14", "de 8h30 à 10h", "mel 8h l 10h".
AFTER = (
    "apres",
    "a partir de",
    "a partir",
    "des",
    "depuis",
    "بعد",
    "ابتداء من",
    "ba3d",
    "men ba3d",
    "mba3d",
)
BEFORE = ("avant", "jusqu a", "jusqu", "قبل", "حتى", "9bal", "qbal", "7atta")
FROM = ("de", "entre", "mel", "men", "من", "بين")
TO = ("a", "au", "et", "l", "ila", "الى", "حتى", "و", "7atta", "lel")
HOUR_WORDS = ("h", "heure", "heures", "الساعه", "ساعه", "sa3a", "essa3a")

# Words that change what the rules would read: the sentence goes to a model instead.
DEFER = (
    "mais",
    "sinon",
    "semaine",
    "semaines",
    "demain",
    "aujourd hui",
    "prochain",
    "prochaine",
    "dernier mois",
    "fois",
    "لكن",
    "اما",
    "اسبوع",
    "الاسبوع",
    "غدوه",
    "غدا",
    "ama",
    "jeya",
    "jeyya",
    "ghodwa",
)

# "Except" ("absent toute la semaine sauf lundi"): the days before it, but those after.
EXCEPT = (
    "sauf",
    "excepte",
    "hormis",
    "a part",
    "a l exception de",
    "ما عدا",
    "ماعدا",
    "باستثناء",
    "الا",
    "ma 3ada",
    "ma3ada",
    "ella",
    "illa",
)
# A choice ("lundi ou mardi", "walla"): only the admin knows, the rules ask.
CHOICE = ("ou", "ou bien", "او", "walla", "wala", "wella", "ولا", "والا")

# A precise date: only the typical week is handled, the rules say so (nlp.rules.one_off).
# Read before DEFER, which names some of these words too.
ONE_OFF = (
    "demain",
    "apres demain",
    "aujourd hui",
    "ce soir",
    "cette semaine",
    "ce mois",
    "ce mois ci",
    "غدوه",
    "غدا",
    "بعد غدوه",
    "بعد غد",
    "اليوم هذا",
    "هذا الاسبوع",
    "هذا الشهر",
    "هالجمعه",
    "ghodwa",
    "ghadwa",
    "8odwa",
    "ba3d ghodwa",
    "lyoum",
    "lioum",
    "hal jem3a",
    "hal jom3a",
    "hal chhar",
)
# "Next" and "last", after a day, a week or a month ("lundi prochain", "الاثنين الجاي").
NEXT = (
    "prochain",
    "prochaine",
    "prochains",
    "prochaines",
    "passe",
    "passee",
    "الجاي",
    "الجايه",
    "القادم",
    "القادمه",
    "المقبل",
    "المقبله",
    "الماضي",
    "الماضيه",
    "اللي جاي",
    "اللي جايه",
    "jey",
    "jeya",
    "jeyya",
    "ejjey",
    "ejjeya",
    "ejjeyya",
    "eli jey",
    "elli jey",
    "eli jeya",
    "elli jeya",
    "lfeyet",
    "elfeyet",
)
# Only these "next" words may come first ("prochain lundi"); in Arabic the word "coming"
# before a day says someone comes ("jeya nhar letnin": she comes on Monday).
NEXT_FIRST = ("prochain", "prochaine")
WEEKS = (
    "semaine",
    "semaines",
    "mois",
    "اسبوع",
    "الاسبوع",
    "جمعه",
    "الجمعه",
    "شهر",
    "الشهر",
    "jem3a",
    "jom3a",
    "ejjem3a",
    "ejjom3a",
    "chhar",
    "echhar",
)
MONTHS = (
    "janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre "
    "جانفي فيفري مارس افريل ماي جوان جويليه اوت سبتمبر اكتوبر نوفمبر ديسمبر "
    "يناير فبراير ابريل مايو يونيو يوليو اغسطس"
)

# "Only" before or after days: available only then, unavailable the other days of the grid.
ONLY = (
    "seulement",
    "uniquement",
    "exclusivement",
    "ken nhar",
    "ken el",
    "ken fi",
    "ken l",
    "y9ra ken",
    "t9ra ken",
    "yji ken",
    "tji ken",
    "ydarres ken",
    "tdarres ken",
    "كان نهار",
    "كان يوم",
    "كان في",
    "يقري كان",
    "تقري كان",
    "يقرا كان",
    "تقرا كان",
    "يجي كان",
    "تجي كان",
    "يدرس كان",
    "تدرس كان",
    "فقط",
    "برك",
    "bark",
    "berk",
)
# "Ne ... que" ("n'enseigne que le mardi"): "que" says "only" when a "ne" comes before it.
ONLY_NE = ("ne", "n")
ONLY_QUE = ("que", "qu")
# With "only", a wish rather than a rule ("préfère venir seulement le lundi"): avoid.
PREFER = (
    "prefere",
    "preferait",
    "prefererait",
    "aimerait",
    "souhaite",
    "souhaiterait",
    "يفضل",
    "تفضل",
    "يحبذ",
    "يحب",
    "تحب",
    "y7eb",
    "t7eb",
    "ykhayer",
    "tkhayer",
    "y5ayer",
    "t5ayer",
    "yfadhel",
    "ifadhel",
)

# Common words: never part of a name on their own, never "an unknown name".
STOPWORDS = (
    "le la les l de du des d un une et est sont a au aux en pour par sur dans ne n pas plus "
    "il elle ils elles on nous vous je j que qu qui ce cet cette ces son sa ses leur leurs y "
    "avec chez tout toute tous toutes peut veut doit possible jour jours journee cours "
    "seance seances creneau creneaux heure heures midi centre etablissement ecole salle "
    "disponible dispo venir vient viendra travailler enseigner donner faire etre avoir "
    "في من على الى عن مع هو هي هم يوم نهار كل لا ما الحصص حصص دروس الدروس يكون تكون "
    "nhar fi fel f mel men w el l li eli elli howa hiya houma 3la 3al ma mouch mch yji tji "
    "ykoun tkoun yo9ra t9ari y9ari 9raya l9raya fih fiha kol "
    "enseigne enseignent يقري تقري يقرا تقرا يقريو يدرس تدرس يدرسو 9ra y9ra t9ra y9rou "
    "ydarres tdarres ydarress"
)

# For a model's prompt (nlp.model.SYSTEM): what the teaching verbs mean.
TEACHING = (
    "- Teaching verbs in darija: يقري / يقرا / y9ra / t9ra and يدرّس / ydarres mean "
    '"teaches"; negated (ما يقريش, ma y9rich, ما يدرّسش, لا يدرّس) they mean "does not '
    'teach": teacher_unavailable. كان / ken / فقط before a day means "only": unavailable on '
    "the other days of the grid."
)
