"""Inverse declension: corpus-driven accuracy floors and API behavior.

The corpus assertions are aggregate thresholds, not per-item, because inverse
declension is legitimately ambiguous: distinct nominatives can share an
oblique form. The hard guarantee tested here is recall — the true nominative
is always the answer or among the alternatives.
"""

import json
from pathlib import Path

import pytest

import shevchenko
from shevchenko import to_nominative

NAMES = json.loads(
    (Path(__file__).parent / "data" / "anthroponyms.json").read_text(encoding="utf-8")
)
MILITARY = json.loads(
    (Path(__file__).parent / "data" / "military.json").read_text(encoding="utf-8")
)
FIELDS = {
    "given_name": "givenName",
    "patronymic_name": "patronymicName",
    "family_name": "familyName",
}
SWEEP_CASES = [case for case in shevchenko.CASES[1:] if case != "vocative"]


def test_names_corpus_recall_and_accuracy():
    stats = {field: {"top1": 0, "recall": 0, "total": 0} for field in FIELDS}
    for item in NAMES:
        nominative = item["grammaticalCases"]["nominative"]
        for case in SWEEP_CASES:
            observed_forms = item["grammaticalCases"][case]
            observed = {
                field: observed_forms[key]
                for field, key in FIELDS.items()
                if observed_forms.get(key)
            }
            if not observed:
                continue
            result = to_nominative(observed, gender=item["gender"])
            for field in observed:
                truth = nominative[FIELDS[field]]
                stats[field]["total"] += 1
                if result[field] == truth:
                    stats[field]["top1"] += 1
                elif truth in result.get("alternatives", {}).get(field, []):
                    stats[field]["recall"] += 1

    for field, s in stats.items():
        # The design guarantee: the truth is never lost.
        assert s["top1"] + s["recall"] == s["total"], field
    assert stats["patronymic_name"]["top1"] == stats["patronymic_name"]["total"]
    assert stats["given_name"]["top1"] / stats["given_name"]["total"] >= 0.98
    assert stats["family_name"]["top1"] / stats["family_name"]["total"] >= 0.92


def test_military_ranks_invert_exactly():
    for item in MILITARY["ranks"]:
        for case in SWEEP_CASES:
            result = to_nominative(military_rank=item[case])
            assert result["military_rank"] == item["nominative"], (
                f"{item[case]} ({case})"
            )


def test_military_appointments_thresholds():
    top1 = recall = total = 0
    for item in MILITARY["appointments"][::5]:
        for case in SWEEP_CASES:
            result = to_nominative(military_appointment=item[case])
            total += 1
            if result["military_appointment"] == item["nominative"]:
                top1 += 1
            elif item["nominative"] in result.get("alternatives", {}).get(
                "military_appointment", []
            ):
                recall += 1
    assert top1 / total >= 0.95
    assert (top1 + recall) / total >= 0.98


def test_round_trip_property():
    # The user-facing contract: case -> nominative -> case reproduces input.
    for gender, given, family in [
        ("masculine", "Тарас", "Шевченко"),
        ("feminine", "Оксана", "Балабуха"),
        ("masculine", "Батіг", None),
    ]:
        for case in SWEEP_CASES:
            declined = shevchenko.in_case(
                case, gender=gender, given_name=given, family_name=family
            )
            recovered = to_nominative(declined, case=case, gender=gender)
            redeclined = shevchenko.in_case(
                case,
                gender=gender,
                given_name=recovered.get("given_name"),
                family_name=recovered.get("family_name"),
            )
            assert redeclined == declined


def test_joint_case_resolution_disambiguates():
    result = to_nominative(given_name="Оксані", patronymic_name="Любомирівні")
    assert result["given_name"] == "Оксана"
    assert result["patronymic_name"] == "Любомирівна"
    assert result["gender"] == "feminine"


def test_mixed_case_input():
    # Surname already nominative, the rest genitive: each field resolves.
    result = to_nominative(
        family_name="Іванов", given_name="Івана", patronymic_name="Івановича"
    )
    assert result["family_name"] == "Іванов"
    assert result["given_name"] == "Іван"
    assert result["patronymic_name"] == "Іванович"


def test_three_way_mixed_case_input():
    # Ablative + nominative + genitive in one input: per-field fallback.
    result = to_nominative(
        family_name="Івановим", given_name="Іван", patronymic_name="Івановича"
    )
    assert result["family_name"] == "Іванов"
    assert result["given_name"] == "Іван"
    assert result["patronymic_name"] == "Іванович"


def test_mixed_case_fixed_point_field_still_inverts():
    # "Любомирівну" matches no forward rule (a fixed point), so its identity
    # reading vacuously explains any case; the active inversion must win even
    # though the fields are in different cases (dative + accusative).
    result = to_nominative(given_name="Оксані", patronymic_name="Любомирівну")
    assert result["given_name"] == "Оксана"
    assert result["patronymic_name"] == "Любомирівна"


def test_nominative_input_is_stable():
    result = to_nominative(
        given_name="Тарас", family_name="Шевченко", gender="masculine"
    )
    assert result["given_name"] == "Тарас"
    assert result["family_name"] == "Шевченко"


def test_military_head_and_attributes():
    result = to_nominative(military_appointment="заступника командира взводу")
    assert result["military_appointment"] == "заступник командира взводу"
    result = to_nominative(military_rank="старшого солдата")
    assert result["military_rank"] == "старший солдат"


def test_letter_case_preserved():
    result = to_nominative(family_name="ШЕВЧЕНКА", gender="masculine")
    assert result["family_name"] == "ШЕВЧЕНКО"


def test_vocative_requires_explicit_case():
    default = to_nominative(given_name="Тарасе", gender="masculine")
    explicit = to_nominative(given_name="Тарасе", gender="masculine", case="vocative")
    assert explicit["given_name"] == "Тарас"
    assert default["given_name"] == "Тарасе"  # vocative not in default sweep


def test_validation_errors():
    with pytest.raises(shevchenko.InputValidationError):
        to_nominative(given_name="Івана", case="ablativ")
    with pytest.raises(shevchenko.InputValidationError):
        to_nominative(family_name="Романа")  # gender unresolvable
    with pytest.raises(shevchenko.InputValidationError):
        to_nominative(givenName="Івана")


# Regression: consonant-stem surnames in oblique cases must invert to the bare
# stem, not a spurious -о hypocoristic (0.3.0 returned ДЖУЛИКО, МАТВІЙЧУКО, …
# with the correct form only in alternatives).
@pytest.mark.parametrize(
    "observed, expected",
    [
        ("ДЖУЛИКА", "ДЖУЛИК"),
        ("МАТВІЙЧУКА", "МАТВІЙЧУК"),  # the whole -ук/-юк class
        ("ЩУРА", "ЩУР"),
        ("ГУЦОЛА", "ГУЦОЛ"),
        ("ГЕНЦАРА", "ГЕНЦАР"),
        ("КАШПУРА", "КАШПУР"),
        ("ГОНЧАРА", "ГОНЧАР"),
    ],
)
def test_consonant_stem_over_spurious_o(observed, expected):
    result = to_nominative(family_name=observed, gender="masculine")
    assert result["family_name"] == expected


# ... while genuine -о surnames keep their -о: -енко always, and -ко after a
# consonant (whose bare-stem competitor would end in an impossible cluster).
@pytest.mark.parametrize(
    "observed, expected",
    [
        ("КРАВЧЕНКА", "КРАВЧЕНКО"),
        ("ШЕВЧЕНКА", "ШЕВЧЕНКО"),
        ("БОЙКА", "БОЙКО"),
        ("СІРКА", "СІРКО"),
        ("ГРИШКА", "ГРИШКО"),
    ],
)
def test_o_stem_preserved(observed, expected):
    result = to_nominative(family_name=observed, gender="masculine")
    assert result["family_name"] == expected


# Regression: -ій/-ай/-ей/-ой surnames in genitive got a vowel+ь primary
# ("ГАЙДАЬ"), impossible in Ukrainian orthography (0.3.0).
@pytest.mark.parametrize(
    "observed, expected",
    [
        ("ГАЙДАЯ", "ГАЙДАЙ"),
        ("БАБІЯ", "БАБІЙ"),
        ("НАДТОЧІЯ", "НАДТОЧІЙ"),
        ("ЦХАЯ", "ЦХАЙ"),
        ("ДОВГОШЕЯ", "ДОВГОШЕЙ"),
    ],
)
def test_vowel_stem_yields_yot_not_soft_sign(observed, expected):
    result = to_nominative(family_name=observed, gender="masculine")
    assert result["family_name"] == expected


def test_no_orthographically_impossible_candidates():
    # Neither the primary nor any alternative may contain sequences that
    # cannot occur in Ukrainian: vowel+ь, ьи/ьь, ь+hard vowel (ьа/ьу/ье —
    # spelled ья/ью/ьє when real), ьй outside -ьйо- (мільйон), consonant+й
    # outside -йо- clusters (Соловйов, курйоз), or a word-final -ьк.
    # (Word-final -оок is NOT here: Синьоок is a real name — it is demoted
    # by the shape priors instead.)
    import re

    impossible = re.compile(
        "[аеєиіїоуюя]ь|ь[иьауе]|ьй(?!о)|[гґджзклнстхцчшщ]й|[бвмпфр]й(?!о)"
        "|ьк$",
        re.IGNORECASE,
    )
    for observed in ["ГАЙДАЯ", "ВАЛЯ", "БАБІЯ", "Йоя", "Кисіля", "ЛЕВЕНЕЦЯ", "ШЕПІТЬКА", "ПРОРОКА", "Задорожньою", "СОЛОВЙОВА"]:
        result = to_nominative(family_name=observed, gender="masculine")
        for value in [result["family_name"], *result.get("alternatives", {}).get("family_name", [])]:
            if value.lower() == observed.lower():
                continue  # the identity reading is the input itself
            assert not impossible.search(value), (observed, value)


def test_soft_stem_over_rare_hypocoristic():
    result = to_nominative(family_name="ВАЛЯ", gender="masculine")
    assert result["family_name"] == "ВАЛЬ"


def test_accusative_family_rescued_by_patronymic():
    # Raw -у is ambiguous (dative of КОЦЮБ vs accusative of КОЦЮБА); the
    # patronymic's case ending disambiguates jointly.
    result = to_nominative(
        family_name="КОЦЮБУ",
        given_name="Олександра",
        patronymic_name="Олександровича",
    )
    assert result["family_name"] == "КОЦЮБА"
    result = to_nominative(
        family_name="ГОДОВАНЧУКУ",
        given_name="Олександру",
        patronymic_name="Олександровичу",
    )
    assert result["family_name"] == "ГОДОВАНЧУК"


def test_single_field_ranked_by_morphology_not_case_order():
    # Regression: single-field inputs used to anchor on the earliest sweep
    # case (dative), letting fem-style -а readings beat vowel-alternation
    # stems (Батозі -> Батога, Кривоносі -> Кривоноха).
    assert to_nominative(family_name="Батозі", gender="masculine")["family_name"] == "Батіг"
    assert (
        to_nominative(family_name="Кривоносі", gender="masculine")["family_name"]
        == "Кривоніс"
    )


def test_dative_locative_i_prefers_a_stem():
    # Plain -і is the -а paradigm's only dative/locative form, so the -а
    # reading must beat invented soft -я stems there (Сковородя). (When a
    # consonant-stem homograph also exists — Тичина/Тичин — the choice is
    # genuinely ambiguous and stays priority-ranked, with both readings kept.)
    assert (
        to_nominative(family_name="Сковороді", gender="masculine")["family_name"]
        == "Сковорода"
    )
    result = to_nominative(family_name="Тичині", gender="masculine")
    readings = [result["family_name"], *result["alternatives"]["family_name"]]
    assert "Тичина" in readings and "Тичин" in readings


def test_ovi_is_dative_of_stem_not_ov_surname():
    assert (
        to_nominative(family_name="Шевченкові", gender="masculine")["family_name"]
        == "Шевченко"
    )
    assert (
        to_nominative(family_name="Гончарові", gender="masculine")["family_name"]
        == "Гончар"
    )
    # but -ов surnames survive their own common oblique forms
    assert (
        to_nominative(family_name="Павловим", gender="masculine")["family_name"]
        == "Павлов"
    )


def test_adjectival_surnames():
    assert to_nominative(family_name="ШИТОГО", gender="masculine")["family_name"] == "ШИТИЙ"
    # soft adjectives must not produce -ьой/-ькій pseudo-nominatives
    assert (
        to_nominative(family_name="Заболотнього", gender="masculine")["family_name"]
        == "Заболотній"
    )
    assert (
        to_nominative(family_name="Котляревського", gender="masculine")["family_name"]
        == "Котляревський"
    )


def test_feminine_oblique_forms():
    assert to_nominative(family_name="ГУРЄЄВУ", gender="feminine")["family_name"] == "ГУРЄЄВА"
    assert to_nominative(family_name="СЕРБУ", gender="feminine")["family_name"] == "СЕРБА"


def test_gender_resolved_from_given_name_dictionary():
    # No patronymic signal: the given name is inverted against the bundled
    # dictionary ("Івана" -> Іван, masculine), instead of raising.
    result = to_nominative(family_name="ЛЕЙКА", given_name="Івана")
    assert result["gender"] == "masculine"
    assert result["given_name"] == "Іван"

    result = to_nominative(given_name="Олени")
    assert result["gender"] == "feminine"
    assert result["given_name"] == "Олена"

    # Ambiguous dictionary hits (masc Валентин gen. vs fem Валентина nom.)
    # still raise rather than guess.
    with pytest.raises(shevchenko.InputValidationError):
        to_nominative(family_name="ЛИСА", given_name="Валентина")


def test_hyphenated_given_name_uses_dictionary_per_part():
    result = to_nominative(given_name="Анни-Марії", gender="feminine")
    assert result["given_name"] == "Анна-Марія"


# Regression: -ька genitive stripped to an impossible final -ьк cluster
# (ШЕПІТЬКА -> ШЕПІТЬК); the -ько reading is the real -ко class.
@pytest.mark.parametrize(
    "observed, expected",
    [
        ("ШЕПІТЬКА", "ШЕПІТЬКО"),
        ("ПРИХОДЬКА", "ПРИХОДЬКО"),
        ("РЕДЬКА", "РЕДЬКО"),
        ("ШЕЛУДЬКА", "ШЕЛУДЬКО"),
    ],
)
def test_soft_sign_ko_class(observed, expected):
    result = to_nominative(family_name=observed, gender="masculine")
    assert result["family_name"] == expected


def test_variant_paradigm_candidates_recovered():
    # The forward engine's first-choice rule cannot round-trip these (fleeting
    # rules or the adjective classifier pick another paradigm), so they are
    # verified under any applicable rule and ranked below standard round-trips:
    # ПРОРОКА would otherwise yield the metathesized ПРОРООК, ЗАВГОРОДНІЯ the
    # impossible ЗАВГОРОДНІЙО, ЛЕВЕНЕЦЯ the impossible ЛЕВЕНЕЦЙ(О).
    assert to_nominative(family_name="ПРОРОКА", gender="masculine")["family_name"] == "ПРОРОК"
    assert (
        to_nominative(family_name="ЗАВГОРОДНІЯ", gender="masculine")["family_name"]
        == "ЗАВГОРОДНІЙ"
    )
    assert (
        to_nominative(family_name="ЛЕВЕНЕЦЯ", gender="masculine")["family_name"]
        == "ЛЕВЕНЕЦЬ"
    )


def test_variant_paradigm_does_not_beat_standard_reading():
    # "Тую" is the ordinary accusative of Туя; the archaic-adjectival variant
    # reading (Тая -> acc Тую) must stay an alternative.
    result = to_nominative(family_name="Тую", gender="feminine")
    assert result["family_name"] == "Туя"


@pytest.mark.parametrize(
    "observed,expected",
    [
        ("СОЛОВЙОВА", "СОЛОВЙОВ"),
        ("ВОРОБЙОВА", "ВОРОБЙОВ"),
        ("ВЕРЕМЙОВА", "ВЕРЕМЙОВ"),
        ("КРАВЦОВА", "КРАВЦОВ"),
    ],
)
def test_labial_yo_stems_invert(observed, expected):
    # 0.5.0 regression: the consonant+й phonotactic ban wrongly covered the
    # standard labial+йо orthography (Соловйов, Воробйов, Муравйов), so these
    # surnames stopped inverting entirely — with an empty alternatives list,
    # a recall violation, not just a ranking miss.
    result = to_nominative(family_name=observed, gender="masculine")
    assert result["family_name"] == expected


def test_labial_yo_joint_input():
    result = to_nominative(
        family_name="СОЛОВЙОВА", given_name="Олега", patronymic_name="Едуардовича"
    )
    assert result["family_name"] == "СОЛОВЙОВ"
    assert result["given_name"] == "Олег"
    assert result["gender"] == "masculine"


@pytest.mark.parametrize("observed", ["КІМ", "АРАБАДЖИ"])
def test_indeclinable_foreign_surname_not_reinvented(observed):
    # 0.5.0 regression: a variant-paradigm reading must never displace a
    # plausible identity — КІМ was returned as the invented ablative stem
    # "КІЙ" and АРАБАДЖИ as "АРАБАДЖА", fabricating different surnames.
    result = to_nominative(family_name=observed, gender="masculine")
    assert result["family_name"] == observed


def test_feminine_consonant_surname_indeclinable():
    # 0.5.0 regression: feminine consonant-final surnames are indeclinable;
    # ПАТРАТІЙ must not become the invented adjectival reading Патрата(я).
    result = to_nominative(
        family_name="ПАТРАТІЙ", given_name="Олександру", patronymic_name="Сергіївну"
    )
    assert result["family_name"] == "ПАТРАТІЙ"
    assert result["gender"] == "feminine"
    single = to_nominative(family_name="ПАТРАТІЙ", gender="feminine")
    assert single["family_name"] == "ПАТРАТІЙ"


def test_feminine_ii_that_is_a_declined_form_still_inverts():
    # The counterweight to ПАТРАТІЙ: a feminine -ій that is the ordinary
    # dative/locative of a real -ня surname must keep inverting.
    result = to_nominative(family_name="Задорожній", gender="feminine")
    assert result["family_name"] == "Задорожня"


@pytest.mark.parametrize(
    "observed,expected",
    [
        ("КУХАРА", "КУХАР"),
        ("КІТА", "КІТ"),
        ("КОБЗАРА", "КОБЗАР"),
        ("СВІРІДА", "СВІРІД"),
        ("БЕНЗАРА", "БЕНЗАР"),
        ("ПІТЕРА", "ПІТЕР"),
    ],
)
def test_consonant_stem_genitive_over_o_hypocoristic(observed, expected):
    # The residual spurious -О class fixed in 0.5.0 must stay fixed.
    result = to_nominative(family_name=observed, gender="masculine")
    assert result["family_name"] == expected


@pytest.mark.parametrize(
    "observed,expected",
    [
        ("Задорожньою", "Задорожня"),
        ("Синьою", "Синя"),
        ("Житньою", "Житня"),
        ("Самотньою", "Самотня"),
    ],
)
def test_feminine_soft_adjectival_ablative(observed, expected):
    # -ньою ablatives must not yield the impossible ь+а primary "Задорожньа".
    result = to_nominative(family_name=observed, gender="feminine")
    assert result["family_name"] == expected


def test_nominative_rows_are_stable():
    # The corpus accuracy sweep covers only oblique rows, which left
    # already-nominative triples a blind spot in every release up to 0.5:
    # "КОЦЮБА Іван Іванович" came back as КОЦЮБ and СКОВОРОДА as СКОВОРІД.
    # A field that can only be nominative (Іванович — no rule explains it
    # in any oblique case) pins the shared case to nominative.
    for item in NAMES:
        nominative = item["grammaticalCases"]["nominative"]
        observed = {
            field: nominative[key]
            for field, key in FIELDS.items()
            if nominative.get(key)
        }
        if not observed:
            continue
        result = to_nominative(observed, gender=item["gender"])
        for field, value in observed.items():
            assert result[field] == value, (value, result[field])


@pytest.mark.parametrize("family", ["КОЦЮБА", "ГМИРЯ", "СКОВОРОДА", "МАЙБОРОДА"])
def test_nominative_row_masc_a_stem_family(family):
    result = to_nominative(
        family_name=family, given_name="Іван", patronymic_name="Іванович"
    )
    assert result["family_name"] == family
    assert result["given_name"] == "Іван"


def test_mixed_style_declined_surname_only():
    # A common document style declines only the surname while given name and
    # patronymic stay nominative. When the surname is strongly oblique-shaped
    # (-ого/-ому/-у: no real surname looks like that in nominative), the
    # nominative pin from the other fields yields and the surname inverts.
    for family, expected in [
        ("СІТКОВСЬКОГО", "СІТКОВСЬКИЙ"),
        ("СІТКОВСЬКОМУ", "СІТКОВСЬКИЙ"),
        ("ГОДОВАНЧУКУ", "ГОДОВАНЧУК"),
    ]:
        result = to_nominative(
            family_name=family,
            given_name="Олександр",
            patronymic_name="Олександрович",
        )
        assert result["family_name"] == expected, family
    result = to_nominative(
        family_name="ГУРЄЄВУ", given_name="Олена", patronymic_name="Іванівна"
    )
    assert result["family_name"] == "ГУРЄЄВА"
    # The -а shapes stay genuinely ambiguous with a true nominative row
    # ("КОЦЮБА Іван Іванович") and resolve toward stability; callers with a
    # surname-only-declined convention should re-ask the family field alone.
    result = to_nominative(
        family_name="МАТВІЙЧУКА", given_name="Іван", patronymic_name="Іванович"
    )
    assert result["family_name"] == "МАТВІЙЧУКА"
    assert "МАТВІЙЧУК" in result["alternatives"]["family_name"]


def test_rare_compound_ook_name_recoverable():
    # Синьоок is a real compound given name, so the -оок shape is demoted by
    # the priors, never banned: recall survives and the dictionary makes it
    # top-1 — while ПРОРОКА still avoids the fleeting-о artifact ПРОРООК.
    result = to_nominative(given_name="Синьока", gender="masculine", case="genitive")
    assert result["given_name"] == "Синьоок"
    result = to_nominative(family_name="ПРОРОКА", gender="masculine")
    assert result["family_name"] == "ПРОРОК"
    assert "ПРОРООК" not in [
        result["family_name"],
        *result.get("alternatives", {}).get("family_name", [])[:1],
    ]


# Regression: vowel-less stems (ЛЬВ, ДНЬ) round-trip mechanically but are
# impossible as Ukrainian words; the real nominative carries a fleeting vowel
# that the forward engine does not model for these words (Лев -> Льва,
# День -> Дня), so it must be recovered by re-voweling the stem.
@pytest.mark.parametrize(
    "observed, expected",
    [
        ("ЛЬВА", "ЛЕВ"),
        ("ЛЬВУ", "ЛЕВ"),
        ("ЛЬВОМ", "ЛЕВ"),
        ("ДНЯ", "ДЕНЬ"),
        ("ПНЯ", "ПЕНЬ"),
    ],
)
def test_fleeting_vowel_recovered_from_vowel_less_stem(observed, expected):
    result = to_nominative(family_name=observed, gender="masculine")
    assert result["family_name"] == expected


def test_fleeting_vowel_joint_row():
    # The reported document row: "ЛЬВА Валентина Ігоровича" (genitive) came
    # back as the impossible "ЛЬВ".
    result = to_nominative(
        family_name="ЛЬВА", given_name="Валентина", patronymic_name="Ігоровича"
    )
    assert result["family_name"] == "ЛЕВ"
    assert result["given_name"] == "Валентин"
    assert result["patronymic_name"] == "Ігорович"
    assert result["gender"] == "masculine"


def test_no_vowel_less_candidates():
    # No Ukrainian word lacks a vowel: neither the primary nor any alternative
    # may be vowel-less (the identity reading excepted — it is the input).
    vowels = set("аеєиіїоуюя")
    for observed in ["ЛЬВА", "ЛЬВУ", "ДНЯ", "ПНЯ", "Орла", "Шевця"]:
        result = to_nominative(family_name=observed, gender="masculine")
        for value in [
            result["family_name"],
            *result.get("alternatives", {}).get("family_name", []),
        ]:
            if value.lower() == observed.lower():
                continue
            assert vowels & set(value.lower()), (observed, value)


def test_oblique_shaped_identity_loses_to_standard_inversion():
    # The observed ending itself is evidence: -ю/-ою/-ею and -и/-і/-ї words
    # are read as oblique forms even when the engine treats the identity as
    # an indeclinable fixed point.
    for observed, expected, gender in [
        ("Сковороди", "Сковорода", "masculine"),
        ("Франком", "Франко", "masculine"),
        ("ГУРЄЄВУ", "ГУРЄЄВА", "feminine"),
    ]:
        result = to_nominative(family_name=observed, gender=gender)
        assert result["family_name"] == expected, observed
    # The identity must never win these; among active readings the joint
    # anchor decides (single-field Гмирю legitimately prefers the soft stem
    # Гмирь, like ВАЛЯ -> ВАЛЬ).
    for observed, case in [("Гмирю", "accusative"), ("Гмирею", "ablative")]:
        result = to_nominative(family_name=observed, gender="masculine", case=case)
        assert result["family_name"] == "Гмиря", observed

@pytest.mark.parametrize("case", [None, "dative"])
@pytest.mark.parametrize("family", ["ОЛЕЙНІЧЕНКУ", "ОЛЕЙНІЧЕНКОВІ"])
def test_parallel_dative_endings_in_joint_row(family, case):
    result = to_nominative(
        family_name=family,
        given_name="Віталію",
        patronymic_name="Юрійовичу",
        case=case,
    )
    assert result["family_name"] == "ОЛЕЙНІЧЕНКО"
    assert result["given_name"] == "Віталій"
    assert result["patronymic_name"] == "Юрійович"
    assert result["gender"] == "masculine"


@pytest.mark.parametrize(
    "kind, observed, expected",
    [
        ("family_name", "ОЛЕЙНІЧЕНКОВІ", "олейніченко"),
        ("given_name", "Ігореві", "ігор"),
        ("given_name", "Федорові", "федір"),
        ("patronymic_name", "Іллічеві", "ілліч"),
    ],
)
def test_secondary_endings_are_standard_dative_readings(kind, observed, expected):
    from shevchenko._inverse import field_candidates

    for case in [None, "dative"]:
        explained, alternate_only = field_candidates(observed, "masculine", kind, case)
        assert "dative" in explained[expected]
        assert expected not in alternate_only
        result = to_nominative(**{kind: observed}, gender="masculine", case=case)
        assert result[kind].lower() == expected


def test_reported_secondary_ending_row():
    result = to_nominative(
        family_name="ОЛЕЙНІЧЕНКОВІ", given_name="Андрію", patronymic_name="Андрійовичу"
    )
    assert result["family_name"] == "ОЛЕЙНІЧЕНКО"
    assert result["given_name"] == "Андрій"
    assert result["patronymic_name"] == "Андрійович"
    assert result["gender"] == "masculine"


@pytest.mark.parametrize(
    "family, expected",
    [
        ("Квітці-Олейніченкові", "Квітка-Олейніченко"),
        ("Даль-Олейніченкові", "Даль-Олейніченко"),
    ],
)
def test_parallel_endings_preserve_hyphenated_surname_rules(family, expected):
    result = to_nominative(
        family_name=family, given_name="Віталію", patronymic_name="Юрійовичу"
    )
    assert result["family_name"] == expected


def test_mixed_hyphenated_endings_are_verified_independently():
    from shevchenko._inverse import field_candidates

    explained, alternate_only = field_candidates(
        "ШЕВЧЕНКОВІ-Олейніченку", "masculine", "family_name", "dative"
    )
    candidate = "шевченко-олейніченко"
    assert explained[candidate] == {"dative"}
    assert candidate not in alternate_only
    result = to_nominative(
        given_name="Ігореві-Андрію", patronymic_name="Юрійовичу", case="dative"
    )
    assert result["given_name"] == "Ігор-Андрій"


def test_secondary_ending_of_lower_priority_rule_remains_alternate():
    from shevchenko._inverse import field_candidates

    explained, alternate_only = field_candidates(
        "Завгороднієві", "masculine", "family_name", "dative"
    )
    assert explained["завгородній"] == {"dative"}
    assert "завгородній" in alternate_only


@pytest.mark.parametrize(
    "first_entry",
    [
        {"0": {"action": "replace", "value": "ові"}},  # too long
        {"0": {"action": "replace", "value": "і"}},  # replace mismatch
        {"0": {"action": "append", "value": "і"}},  # append mismatch
    ],
)
def test_failed_command_entry_does_not_skip_later_entries(first_entry):
    from shevchenko._inverse import _rule_candidates

    rule = {
        "pattern": {"find": "ко$", "modify": "(.{1})$"},
        "grammaticalCases": {
            "dative": [first_entry, {"0": {"action": "replace", "value": "у"}}]
        },
    }
    assert set(_rule_candidates(rule, "dative", "ку")) == {"ко"}


@pytest.mark.parametrize(
    "given, patronymic",
    [("Олені", "Іванівні"), ("Олена", "Іванівна")],
)
def test_ko_surname_stays_indeclinable_for_feminine_names(given, patronymic):
    result = to_nominative(
        family_name="ОЛЕЙНІЧЕНКО", given_name=given, patronymic_name=patronymic
    )
    assert result["family_name"] == "ОЛЕЙНІЧЕНКО"
    assert result["given_name"] == "Олена"
    assert result["patronymic_name"] == "Іванівна"
    assert result["gender"] == "feminine"


def test_parallel_endings_keep_public_forward_preference():
    assert shevchenko.in_dative(
        family_name="ОЛЕЙНІЧЕНКО", given_name="Віталій", patronymic_name="Юрійович"
    ) == {
        "family_name": "ОЛЕЙНІЧЕНКУ",
        "given_name": "Віталію",
        "patronymic_name": "Юрійовичу",
    }
    assert shevchenko.in_dative(given_name="Ігор", gender="masculine") == {
        "given_name": "Ігорю"
    }
    assert shevchenko.in_locative(family_name="ОЛЕЙНІЧЕНКО", gender="masculine") == {
        "family_name": "ОЛЕЙНІЧЕНКОВІ"
    }
