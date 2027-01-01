"""
Date-dependent calendar data, computed for any year: Romanian legal holidays,
moon phases, equinoxes and solstices.

Astronomical formulas are from Jean Meeus, "Astronomical Algorithms"
(chapters 27 and 49). They are accurate to about a minute or two, and dates
are given in Romanian local time.
"""
from calendar import monthrange
from datetime import date, datetime, timedelta
from functools import lru_cache
from math import cos, floor, radians, sin

# Holidays that fall on the same date every year: (month, day, name)
FIXED_HOLIDAYS = [
    (1, 1, "New Year's Day"),
    (1, 2, "Second day of New Year"),
    (1, 6, "Epiphany"),
    (1, 7, "Saint John the Baptist"),
    (1, 24, "Unification Day"),
    (5, 1, "Labour Day"),
    (6, 1, "Children's Day"),
    (8, 15, "Assumption of Mary"),
    (11, 30, "Saint Andrew's Day"),
    (12, 1, "National Day"),
    (12, 25, "Christmas Day"),
    (12, 26, "Second day of Christmas"),
]

# Holidays relative to Orthodox Easter Sunday: (offset in days, name)
EASTER_HOLIDAYS = [
    (-2, "Good Friday"),
    (0, "Easter Sunday"),
    (1, "Easter Monday"),
    (49, "Pentecost Sunday"),
    (50, "Pentecost Monday"),
]


ROMANIAN_HOLIDAY_NAMES = {
    "New Year's Day": "Anul Nou",
    "Second day of New Year": "A doua zi de Anul Nou",
    "Epiphany": "Boboteaza",
    "Saint John the Baptist": "Sfântul Ioan",
    "Unification Day": "Ziua Unirii",
    "Labour Day": "Ziua Muncii",
    "Children's Day": "Ziua Copilului",
    "Assumption of Mary": "Adormirea Maicii Domnului",
    "Saint Andrew's Day": "Sfântul Andrei",
    "National Day": "Ziua Națională",
    "Christmas Day": "Crăciunul",
    "Second day of Christmas": "A doua zi de Crăciun",
    "Good Friday": "Vinerea Mare",
    "Easter Sunday": "Paștele",
    "Easter Monday": "A doua zi de Paște",
    "Pentecost Sunday": "Rusaliile",
    "Pentecost Monday": "A doua zi de Rusalii",
}


def orthodox_easter(year):
    """Return the Gregorian date of Orthodox Easter Sunday."""
    a, b, c = year % 4, year % 7, year % 19
    d = (19 * c + 15) % 30
    e = (2 * a + 4 * b - d + 34) % 7
    month, day = divmod(d + e + 114, 31)
    # The Julian and Gregorian calendars are 13 days apart until March 2100
    offset = 13 if year < 2100 else 14
    return date(year, month, day + 1) + timedelta(days=offset)


def holidays_for_year(year):
    """
    Return the Romanian legal holidays as {month: {day: [names]}}.

    The current list of holidays is applied to every year.
    """
    dates = [(date(year, month, day), name) for month, day, name in FIXED_HOLIDAYS]
    easter = orthodox_easter(year)
    dates += [(easter + timedelta(days=offset), name) for offset, name in EASTER_HOLIDAYS]

    result = {month: {} for month in range(1, 13)}
    for day, name in sorted(dates):
        result[day.month].setdefault(day.day, []).append(name)
    return result


def _romanian_date(jde):
    """Convert a Julian Ephemeris Day to a calendar date in Romania."""
    # Terrestrial Time runs about 70 seconds ahead of UTC
    utc = datetime(2000, 1, 1, 12) + timedelta(days=jde - 2451545.0, seconds=-70)

    def last_sunday(month):
        last = datetime(utc.year, month, monthrange(utc.year, month)[1], 1)
        return last - timedelta(days=(last.weekday() + 1) % 7)

    # Computed here because zoneinfo has no time zone database on Windows
    summer_time = last_sunday(3) <= utc < last_sunday(10)
    return (utc + timedelta(hours=3 if summer_time else 2)).date()


_SEASON_MEANS = {
    3: (2451623.80984, 365242.37404, 0.05169, -0.00411, -0.00057),
    6: (2451716.56767, 365241.62603, 0.00325, 0.00888, -0.00030),
    9: (2451810.21715, 365242.01767, -0.11575, 0.00337, 0.00078),
    12: (2451900.05952, 365242.74049, -0.06223, -0.00823, 0.00032),
}

_SEASON_TERMS = [
    (485, 324.96, 1934.136), (203, 337.23, 32964.467), (199, 342.08, 20.186),
    (182, 27.85, 445267.112), (156, 73.14, 45036.886), (136, 171.52, 22518.443),
    (77, 222.54, 65928.934), (74, 296.72, 3034.906), (70, 243.58, 9037.513),
    (58, 119.81, 33718.147), (52, 297.17, 150.678), (50, 21.02, 2281.226),
    (45, 247.54, 29929.562), (44, 325.15, 31555.956), (29, 60.93, 4443.417),
    (18, 155.12, 67555.328), (17, 288.79, 4562.452), (16, 198.04, 62894.029),
    (14, 199.76, 31436.921), (12, 95.39, 14577.848), (12, 287.11, 31931.756),
    (12, 320.81, 34777.259), (9, 227.73, 1222.114), (8, 15.45, 16859.074),
]


@lru_cache(maxsize=None)
def equinoxes_solstices_for_year(year):
    """Return the equinoxes and solstices as {month: [day]}."""
    result = {}
    y = (year - 2000) / 1000
    for month, coefficients in _SEASON_MEANS.items():
        jde = sum(k * y ** power for power, k in enumerate(coefficients))
        t = (jde - 2451545.0) / 36525
        w = radians(35999.373 * t - 2.47)
        correction = sum(a * cos(radians(b + c * t)) for a, b, c in _SEASON_TERMS)
        jde += 0.00001 * correction / (1 + 0.0334 * cos(w) + 0.0007 * cos(2 * w))
        result[month] = [_romanian_date(jde).day]
    return result


def _moon_phase_jde(k):
    """Julian Ephemeris Day of a phase; k is whole for new moons, +0.25 per phase."""
    t = k / 1236.85
    jde = (2451550.09766 + 29.530588861 * k + 0.00015437 * t ** 2
           - 0.000000150 * t ** 3 + 0.00000000073 * t ** 4)
    e = 1 - 0.002516 * t - 0.0000074 * t ** 2
    # Sun's anomaly, Moon's anomaly, Moon's latitude argument, ascending node
    m = radians(2.5534 + 29.10535670 * k - 0.0000014 * t ** 2)
    n = radians(201.5643 + 385.81693528 * k + 0.0107582 * t ** 2 + 0.00001238 * t ** 3)
    f = radians(160.7108 + 390.67050284 * k - 0.0016118 * t ** 2 - 0.00000227 * t ** 3)
    node = radians(124.7746 - 1.56375588 * k + 0.0020672 * t ** 2)

    phase = round((k % 1) * 4)
    if phase in (0, 2):  # New and full moon
        if phase == 0:
            c = (-0.40720, 0.17241, 0.01608, 0.01039, 0.00739, -0.00514, 0.00208)
        else:
            c = (-0.40614, 0.17302, 0.01614, 0.01043, 0.00734, -0.00515, 0.00209)
        return jde + (
            c[0] * sin(n) + c[1] * e * sin(m) + c[2] * sin(2 * n) + c[3] * sin(2 * f)
            + c[4] * e * sin(n - m) + c[5] * e * sin(n + m) + c[6] * e * e * sin(2 * m)
            - 0.00111 * sin(n - 2 * f) - 0.00057 * sin(n + 2 * f)
            + 0.00056 * e * sin(2 * n + m) - 0.00042 * sin(3 * n)
            + 0.00042 * e * sin(m + 2 * f) + 0.00038 * e * sin(m - 2 * f)
            - 0.00024 * e * sin(2 * n - m) - 0.00017 * sin(node))

    # First and last quarter
    w = (0.00306 - 0.00038 * e * cos(m) + 0.00026 * cos(n) - 0.00002 * cos(n - m)
         + 0.00002 * cos(n + m) + 0.00002 * cos(2 * f))
    return jde + (w if phase == 1 else -w) + (
        -0.62801 * sin(n) + 0.17172 * e * sin(m) - 0.01183 * e * sin(n + m)
        + 0.00862 * sin(2 * n) + 0.00804 * sin(2 * f) + 0.00454 * e * sin(n - m)
        + 0.00204 * e * e * sin(2 * m) - 0.00180 * sin(n - 2 * f)
        - 0.00070 * sin(n + 2 * f) - 0.00040 * sin(3 * n)
        - 0.00034 * e * sin(2 * n - m) + 0.00032 * e * sin(m + 2 * f)
        + 0.00032 * e * sin(m - 2 * f) - 0.00028 * e * e * sin(n + 2 * m)
        + 0.00027 * e * sin(2 * n + m) - 0.00017 * sin(node))


@lru_cache(maxsize=None)
def moon_phases_for_year(year):
    """Return the main moon phases as {month: {day: phase}}."""
    names = ("new", "first", "full", "last")
    result = {month: {} for month in range(1, 13)}
    start = floor((year - 2000) * 12.3685) - 2
    for quarter in range(start * 4, (start + 17) * 4):
        day = _romanian_date(_moon_phase_jde(quarter / 4))
        if day.year == year:
            result[day.month][day.day] = names[quarter % 4]
    return result
