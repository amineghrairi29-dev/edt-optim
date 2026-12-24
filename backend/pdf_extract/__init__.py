"""Real timetable of a public university institution, read back from its published PDF (phase B).

- ``extract``: PDF -> raw sessions, one per cell item of each group's page;
- ``build``: raw sessions -> ``Instance`` and the current timetable as assignments;
- ``anonymize``: stable pseudonyms for teachers and rooms (table kept out of the repository);
- ``compare``: diagnosis of the current timetable, metrics, comparison report;
- ``cli``: ``python -m pdf_extract``.

Real data never enters the repository: see ``docs/decisions.md`` (phase B) and
``tests/test_private_data.py``. Needs the ``pdf`` extra (pdfplumber).
"""
