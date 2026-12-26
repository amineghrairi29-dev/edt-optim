"""Constraints written in natural language, translated into typed scenario changes (phase D).

The translator never decides: a sentence (French, Arabic, or Tunisian darija in Arabic or
Latin letters) becomes a list of existing ``solver.scenario`` changes, or questions for the
admin, who confirms every change. Never a timetable.

Like ``solver``, this package depends neither on FastAPI nor on the database: plain Python
objects in, plain objects out, testable alone. Names never leave it as names: they are
replaced by ids before any model sees the sentence (``names.pseudonymize``).
"""
