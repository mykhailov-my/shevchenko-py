"""shevchenko — Ukrainian declension of names, military ranks, and appointments.

A minimal, dependency-free Python port of shevchenko-js and its military
extension (https://github.com/tooleks/shevchenko-js, MIT).

    >>> import shevchenko
    >>> shevchenko.in_genitive(
    ...     gender="masculine",
    ...     given_name="Тарас",
    ...     patronymic_name="Григорович",
    ...     family_name="Шевченко",
    ...     military_rank="старший солдат",
    ... )
    {'given_name': 'Тараса', 'patronymic_name': 'Григоровича',
     'family_name': 'Шевченка', 'military_rank': 'старшого солдата'}

When ``gender`` is omitted it is auto-detected from the patronymic or given
name; an undetectable gender raises :class:`InputValidationError`.
"""

import unicodedata

from . import _gender, _inverse, _military, _names
from ._language import (  # noqa: F401  (re-exported constants)
    ABLATIVE,
    ACCUSATIVE,
    CASES,
    DATIVE,
    FEMININE,
    GENDERS,
    GENITIVE,
    LOCATIVE,
    MASCULINE,
    NOMINATIVE,
    VOCATIVE,
)

__all__ = [
    "InputValidationError",
    "detect_gender",
    "to_nominative",
    "in_case",
    "in_nominative",
    "in_genitive",
    "in_dative",
    "in_accusative",
    "in_ablative",
    "in_locative",
    "in_vocative",
    "CASES",
    "GENDERS",
    "MASCULINE",
    "FEMININE",
    "NOMINATIVE",
    "GENITIVE",
    "DATIVE",
    "ACCUSATIVE",
    "ABLATIVE",
    "LOCATIVE",
    "VOCATIVE",
]

__version__ = "0.8.0"


class InputValidationError(ValueError):
    pass


_NAME_FIELDS = ("given_name", "patronymic_name", "family_name")
_FIELDS = _NAME_FIELDS + ("military_rank", "military_appointment")

_INFLECTORS = {
    "given_name": _names.inflect_given_name,
    "patronymic_name": _names.inflect_patronymic_name,
    "family_name": _names.inflect_family_name,
}


def _normalize_input(source, kwargs, allowed_fields):
    merged = {**(source or {}), **kwargs}
    unknown = set(merged) - set(allowed_fields) - {"gender"}
    if unknown:
        raise InputValidationError(f"Unknown parameters: {sorted(unknown)}.")
    normalized = {}
    for field in allowed_fields:
        value = merged.get(field)
        if value is None:
            continue
        if not isinstance(value, str):
            raise InputValidationError(f'The "{field}" parameter must be a string.')
        normalized[field] = unicodedata.normalize("NFC", value)
    if not normalized:
        raise InputValidationError(
            f"At least one of the following parameters must present: {allowed_fields}."
        )
    return merged.get("gender"), normalized


def _resolve_gender(gender, fields):
    if gender in GENDERS:
        return gender
    if gender is not None:
        raise InputValidationError(
            f'The "gender" parameter must be one of {GENDERS}, got {gender!r}.'
        )
    detected = _gender.detect_gender(
        given_name=fields.get("given_name"),
        patronymic_name=fields.get("patronymic_name"),
    )
    if detected is None:
        raise InputValidationError(
            'The grammatical gender could not be detected; pass gender="masculine"'
            ' or gender="feminine" explicitly.'
        )
    return detected


def in_case(case, input=None, **kwargs):
    """Inflect the given fields in ``case`` and return them as a dict.

    Fields: given_name, patronymic_name, family_name, military_rank,
    military_appointment. ``gender`` applies to the name fields and is
    auto-detected when omitted.
    """
    if case not in CASES:
        raise InputValidationError(f'The "case" parameter must be one of {CASES}.')
    gender, fields = _normalize_input(input, kwargs, _FIELDS)
    if any(field in fields for field in _NAME_FIELDS):
        gender = _resolve_gender(gender, fields)

    result = {}
    for field, value in fields.items():
        if field in _INFLECTORS:
            result[field] = _INFLECTORS[field](value, gender, case)
        elif field == "military_rank":
            result[field] = _military.inflect_military(value, case, _military.RANK)
        else:
            result[field] = _military.inflect_military(
                value, case, _military.APPOINTMENT
            )
    return result


def in_nominative(input=None, **kwargs):
    return in_case(NOMINATIVE, input, **kwargs)


def in_genitive(input=None, **kwargs):
    return in_case(GENITIVE, input, **kwargs)


def in_dative(input=None, **kwargs):
    return in_case(DATIVE, input, **kwargs)


def in_accusative(input=None, **kwargs):
    return in_case(ACCUSATIVE, input, **kwargs)


def in_ablative(input=None, **kwargs):
    return in_case(ABLATIVE, input, **kwargs)


def in_locative(input=None, **kwargs):
    return in_case(LOCATIVE, input, **kwargs)


def in_vocative(input=None, **kwargs):
    return in_case(VOCATIVE, input, **kwargs)


def detect_gender(input=None, **kwargs):
    """Return "masculine"/"feminine" from the patronymic or given name, else None."""
    _, fields = _normalize_input(input, kwargs, _NAME_FIELDS)
    return _gender.detect_gender(
        given_name=fields.get("given_name"),
        patronymic_name=fields.get("patronymic_name"),
    )


def to_nominative(input=None, case=None, **kwargs):
    """Recover nominative forms from fields given in any grammatical case.

    The inverse of the ``in_<case>`` functions: candidates are generated by
    inverting the declension rules and verified against any valid ending of
    the selected forward rule. The public forward functions return only one
    preferred form, which may differ from the input ending. Pass ``case`` when
    the source case is known (narrows ambiguity); otherwise all name fields
    are assumed to share one case, which is resolved jointly.

    Returns a dict with the inflected fields in nominative, plus:

    - ``"gender"``: the resolved grammatical gender (or None for military-only
      input);
    - ``"alternatives"``: other valid readings per field — present only when a
      field is genuinely ambiguous. The true nominative is always either the
      returned value or listed there.

    ``gender`` may be passed explicitly; otherwise it is derived from the
    patronymic (whose suffix survives all cases), then from the given name via
    the bundled dictionary of real names ("Івана" -> Іван -> masculine), and
    as a last resort both genders are tried — if they disagree,
    :class:`InputValidationError` asks for an explicit gender.
    """
    if case is not None and case not in CASES:
        raise InputValidationError(f'The "case" parameter must be one of {CASES}.')
    gender, fields = _normalize_input(input, kwargs, _FIELDS)
    if gender is not None and gender not in GENDERS:
        raise InputValidationError(
            f'The "gender" parameter must be one of {GENDERS}, got {gender!r}.'
        )

    name_fields = {f: v for f, v in fields.items() if f in _NAME_FIELDS}
    result, alternatives = {}, {}

    if name_fields:
        if gender is None and "patronymic_name" in name_fields:
            gender = _inverse.detect_gender_any_case(name_fields["patronymic_name"])
        if gender is None and "given_name" in name_fields:
            gender = _inverse.detect_gender_from_given(name_fields["given_name"], case)
        if gender is None:
            attempts = {
                g: _inverse.resolve_nominatives(name_fields, g, case) for g in GENDERS
            }
            bests = {g: {f: r[0] for f, r in a.items()} for g, a in attempts.items()}
            if bests[MASCULINE] == bests[FEMININE]:
                resolved = attempts[MASCULINE]  # genders agree; stays None in output
            else:
                raise InputValidationError(
                    "The grammatical gender could not be resolved from the input;"
                    ' pass gender="masculine" or gender="feminine" explicitly.'
                )
        else:
            resolved = _inverse.resolve_nominatives(name_fields, gender, case)
        for field, (best, others) in resolved.items():
            result[field] = best
            if others:
                alternatives[field] = others

    for field, use_case in (
        ("military_rank", _military.RANK),
        ("military_appointment", _military.APPOINTMENT),
    ):
        if field in fields:
            best, others = _inverse.military_nominatives(fields[field], case, use_case)
            result[field] = best
            if others:
                alternatives[field] = others

    result["gender"] = gender
    if alternatives:
        result["alternatives"] = alternatives
    return result
