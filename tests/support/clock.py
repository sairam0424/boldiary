"""The fixed moment tests treat as "now": Saturday 28 Nov 2026, 14:30 in India."""

from datetime import datetime

from app.domain.dates import IST

NOW = datetime(2026, 11, 28, 14, 30, tzinfo=IST)
