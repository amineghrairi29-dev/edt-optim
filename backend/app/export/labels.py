"""Words printed on the exports, in French and Arabic (same terms as the web interface,
``frontend/messages``). Digits stay Western in Arabic, as on screen."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from solver.models import Day, Week

Locale = Literal["fr", "ar"]
ViewKind = Literal["group", "teacher", "room"]


@dataclass(frozen=True)
class Labels:
    direction: Literal["ltr", "rtl"]
    title: str  # "Emploi du temps"
    kinds: dict[ViewKind, str]  # "Groupe"
    kinds_plural: dict[ViewKind, str]  # "Groupes"
    days: dict[Day, str]
    break_: str
    generated: str  # "{date}"
    score: str
    score_hint: str
    optimal: str
    subjects: str
    page: str  # CSS content: page numbers are inserted around it
    of: str
    room_pending: str
    weeks: dict[Week, str]  # "Q · sem. A": a session held every other week
    per_week: str  # after the score of a two-week cycle

    def generated_on(self, when: datetime) -> str:
        # The date is isolated left to right (LRI ... PDI): in Arabic, "12/12/2026 14:30"
        # would otherwise be shown with the time first.
        return self.generated.format(date=f"\u2066{when.strftime('%d/%m/%Y %H:%M')}\u2069")


LABELS: dict[Locale, Labels] = {
    "fr": Labels(
        direction="ltr",
        title="Emploi du temps",
        kinds={"group": "Groupe", "teacher": "Enseignant", "room": "Salle"},
        kinds_plural={"group": "Groupes", "teacher": "Enseignants", "room": "Salles"},
        days={
            Day.MON: "Lundi",
            Day.TUE: "Mardi",
            Day.WED: "Mercredi",
            Day.THU: "Jeudi",
            Day.FRI: "Vendredi",
            Day.SAT: "Samedi",
            Day.SUN: "Dimanche",
        },
        break_="Pause",
        generated="Généré le {date}",
        score="Score",
        score_hint="total des pénalités, plus il est bas, mieux c'est",
        optimal="Optimal",
        subjects="Matières",
        page="Page",
        of="sur",
        room_pending="salle en attente",
        weeks={Week.A: "Q · sem. A", Week.B: "Q · sem. B"},
        per_week="par semaine",
    ),
    "ar": Labels(
        direction="rtl",
        title="جدول الأوقات",
        kinds={"group": "الفوج", "teacher": "الأستاذ", "room": "القاعة"},
        kinds_plural={"group": "الأفواج", "teacher": "الأساتذة", "room": "القاعات"},
        days={
            Day.MON: "الإثنين",
            Day.TUE: "الثلاثاء",
            Day.WED: "الأربعاء",
            Day.THU: "الخميس",
            Day.FRI: "الجمعة",
            Day.SAT: "السبت",
            Day.SUN: "الأحد",
        },
        break_="استراحة",
        generated="أُعدّ في {date}",
        score="النتيجة",
        score_hint="مجموع العقوبات، كلّما انخفض كان أفضل",
        optimal="أمثل",
        subjects="المواد",
        page="صفحة",
        of="من",
        room_pending="القاعة قيد الانتظار",
        weeks={Week.A: "Q · أسبوع أ", Week.B: "Q · أسبوع ب"},
        per_week="في الأسبوع",
    ),
}
