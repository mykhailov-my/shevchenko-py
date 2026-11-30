# Inverse declension: any grammatical case → nominative

Design notes and linguistic grounding for `shevchenko.to_nominative`. The
linguistic findings below come from a multi-source research pass (2026-07-18)
in which every claim was adversarially verified against primary sources
(3 independent verification votes per claim; all findings below survived 3–0).

## Method

The inverter never guesses: candidates are **generated** by mechanically
undoing the replace/append commands of the 99 forward declension rules, then
**verified** by declining each candidate forward through the real engine and
comparing with the observed word. Reverse verification accepts **any valid
forward form of the selected rule**, including secondary endings (for example,
both dative Шевченку and Шевченкові). These are standard readings, not variant
paradigms. Each hyphenated part is verified independently, preserving the
forward surname rules for monosyllabic first parts. The public forward API
continues to return **one preferred form** (the first entry), so re-declining
a recovered nominative through that API may give a different valid ending.
The forward rules act as the oracle; the research confirmed this
generate-and-validate architecture is the only sound one, since shevchenko-js
(and this port) expose no inverse and the alternations are not phonologically
invertible.

One deliberate relaxation: real documents sometimes decline a surname under a
**variant paradigm** — noun-style «Завгороднія» for the adjective surname
Завгородній, non-dropped «Левенеця» for Левенець (standard Левенця), plain
«Пророка» where the fleeting-о rule would produce Прорка. Family-name
candidates that round-trip only under another *applicable* forward rule (not
the engine's first choice) are therefore also admitted, ranked below standard
round-trips of equal shape plausibility. Without this, the truth would be
unreachable and an orthographically impossible artifact («ПРОРООК»,
«ЗАВГОРОДНІЙО») would win. (The Пророк→Прорка forward misfire itself is an
upstream rule gap worth reporting: the fleeting-о drop is lexical, and
пророк/урок-type stems keep their -о-.)

Ambiguity is structural, not a defect: distinct nominatives can share an
oblique form. Ranking is deterministic; the true nominative is always either
the returned value or in `alternatives`.

## Verified linguistic findings that shaped the design

1. **Genitive -а/-я discriminator** (Правопис 2019 § 142.1 прим. 2): *all*
   masculine II-declension surnames take genitive -а/-я, even where the
   homonymous common noun takes -у/-ю (Мороз→Мороза vs мороз→морозу). A
   genitive in -у/-ю never comes from such a surname.
2. **г/к/х→з/ц/с before dative/locative -і is regular and exceptionless**
   (Ольга→Ользі, Мамалига→Мамализі), but its inverse is one-to-many: -зі/-ці/-сі
   also arise from genuine з/ц/с stems (Лариса→Ларисі). The inverter emits both
   candidate classes (Балабусі → Балабуха *and* Балабуся/Балабуса).
3. **і↔о alternation is lexically restricted, not phonological** (§ 143.2
   прим. 1): Сидір→Сидора but Олефір→Олефіра — phonologically parallel names
   behave differently. The exception lexicon lives in the forward rules
   (which list the alternating words explicitly), so rule inversion inherits
   it for free.
4. **Surname fleeting vowels diverge from common nouns** (§ 142.1): the
   surname Швець declines Швеця (not Шевця like the profession noun); Slavic
   -ець drops -е- (Малець→Мальця) while Czech/Polish -ек/-ер keeps it
   (Гашек→Гашека). Again inherited from the forward rules.
5. **Indeclinability is gender-conditioned** (§ 142.3 прим. 2): feminine
   surnames on a consonant or -о are indeclinable while identical masculine
   ones decline. Gender is therefore an obligatory input; `to_nominative`
   derives it from the patronymic (whose -вич/-івн- marker survives every
   case), or accepts it explicitly.
6. **-ов/-ів/-ин surnames have codified parallel oblique stems**
   (Ковалів → Ковалева *or* Коваліва, § 142.3): a built-in one-to-many
   inversion. Ranking prefers the higher-priority (alternated) reading, per
   Ponomariv's assessment that non-alternating variants are colloquial; both
   are reported.
7. **Noun-vs-adjective class of a surname is not decidable from the surface
   form** — upstream needs an ML classifier plus a corrections cache for the
   forward direction. The inverse verifies candidates through the same
   classifier path, so class ambiguity surfaces as explicit alternatives.
8. **No published rule-based case→nominative inverter for Ukrainian proper
   names exists.** The published approach (nlp_uk / LanguageTool / pymorphy2)
   is dictionary lookup over VESUM/dict_uk paradigms; surnames are open-class,
   so lookup has inherent OOV gaps. This module complements, not duplicates,
   that ecosystem. VESUM (53k+ tagged proper names) remains the natural future
   enhancement as a ranking/lookup layer.

Primary sources: Український правопис 2019 §§ 142–143 (slovnyk.ua, mirrors),
pre-2019 §§ 102–103 (litopys.org.ua), kyivdictionary.com (прізвища grammar),
Krashtan "A Search Engine for VESUM" (eLex 2023), brown-uk/dict_uk and
brown-uk/nlp_uk repositories, tooleks/shevchenko-js source.

## Deterministic priors used for ranking

Applied in order after candidate verification:

1. **Given-name dictionary**: candidates that are among the 1,144 bundled real
   names with matching gender outrank invented ones (hyphenated names look up
   their final part). The same dictionary resolves gender when neither the
   patronymic nor an explicit `gender=` decides («Івана» → Іван → masculine).
2. **Oblique-shape evidence against the identity reading**: the word may
   already be nominative, and that reading is always kept — but the observed
   ending itself is weighed. A final -у/-ю (incl. -ою/-ею) is an oblique
   ending and almost never a nominative («Гмирю» reads as a form of Гмиря,
   not an indeclinable Гмирю); -и/-і/-ї is oblique too but also occurs in
   real foreign nominatives, so the penalty is moderate (Сковороди →
   Сковорода, while АРАБАДЖИ survives as itself); a feminine -ій is only
   weakly suspect, because consonant-final feminine surnames are
   legitimately indeclinable (Задорожній → Задорожня, but ПАТРАТІЙ stays).
   A consonant-final or -а/-о/-й word carries no such evidence, so
   plausible identities win over invented readings (КІМ stays КІМ, never
   the fabricated ablative stem «КІЙ»). Patronymics are the exception:
   real ones always decline, so an identity reading never outranks an
   actual inversion there.
3. **Joint case resolution**: all name fields of one input share a grammatical
   case; each field is anchored by the cases best supported by the *other*
   fields, so unambiguous patronymics pin the case for ambiguous fields
   (Оксані + Любомирівні → dative → Оксана, not Оксаня; КОЦЮБУ +
   Олександровича → accusative → КОЦЮБА, not the dative reading КОЦЮБ).
   When no field carries an oblique reading but some field can *only* be
   nominative (Іванович), the shared case is pinned to nominative, so an
   already-nominative row stays untouched («КОЦЮБА Іван Іванович» keeps
   КОЦЮБА rather than reading it as the genitive of КОЦЮБ). The pin yields
   when the field itself is strongly oblique-shaped, which handles the
   common mixed document style that declines only the surname:
   «СІТКОВСЬКОГО Олександр Олександрович» → Сітковський (no real surname
   ends in -ого). The -а/-я shapes are genuinely undecidable between the
   two conventions and resolve toward stability — a caller whose documents
   decline only the surname should re-ask such a family name as a
   single-field query when it comes back unchanged. A field with no
   outside support — any single-field input — gets no anchor and is ranked
   on morphology alone, never on an arbitrary case-order prior.
4. **Surname morphology priors** (shape frequency in real Ukrainian names,
   most→least plausible for masculine): consonant stems and -енко/-єнко;
   -ко after a consonant (Бойко — its bare-stem competitor Бойк ends in an
   impossible cluster); fleeting-vowel -ок (Мазурок); -а stems (Коцюба);
   other -о (a genitive «Джулика» is far more likely Джулик than a rare -о
   hypocoristic Джулико); bare consonant+к/л stems (Кравченк, Павл); soft -я;
   -ькій/-ьой (impossible as nominatives). Two context exceptions: observed
   plain -і prefers the -а/-я paradigm (Сковороді → Сковорода — dative -і is
   that paradigm's only form there), and observed -ові/-еві penalizes -ов/-ев
   candidates (Шевченкові is Шевченко's dative, not surname «Шевченков»).
   For feminine: hard -а over soft -я (productive vs closed), except -ня and
   doubled-consonant stems (Задорожня, Рілля) where soft is the norm. The
   same priors serve as a fallback for out-of-dictionary given names.
5. **Standard over variant paradigm, identity between them**: candidates
   that round-trip through the engine's own rule choice outrank
   variant-paradigm readings of equal shape plausibility («Тую» → Туя, with
   the archaic-adjectival reading Тая kept as an alternative), but shape
   wins first (Завгородній, variant, beats the impossible Завгороднійо,
   standard). The identity reading sits between the two at equal shape
   plausibility: a variant paradigm is a recovery mechanism, never evidence
   against a plausible nominative already in front of us.
6. **Preferred-form reading**, then **forward-rule priority**, as the final
   morphological tiebreaks. At equal shape and reading tier, a candidate whose
   selected rule produces the observed ending as its preferred form wins over
   one using a secondary ending (Сковороді → Сковорода over Сковорід). Both
   remain standard readings. Like the other morphology priors, this compares
   the final part of a hyphenated name. Forward-rule priority then decides
   (a candidate explained by a lexically-restricted alternation rule beats
   one explained by the generic paradigm — Батозі → Батіг over Батога).
7. **Phonotactic filter**: enumeration artifacts containing impossible
   sequences (ьи, vowel+ь, ь+hard vowel (ьа/ьу/ье — real words spell these
   ья/ью/ьє), ьй outside -ьйо- (мільйон), consonant+й outside -йо- clusters
   (labial+йо as in Соловйов/Воробйов, рйо as in курйоз), word-final -ьк,
   apostrophe before a consonant) are discarded before ranking — «ГАЙДАЯ»
   can only yield ГАЙДАЙ, never «ГАЙДАЬ»; «ШЕПІТЬКА» can never yield
   «ШЕПІТЬК»; «Задорожньою» can never yield «Задорожньа». Final consonant+к
   in general is *not* banned (Марк, Кларк), and neither is word-final -оок:
   usually a fleeting-о artifact («пророок»), it is real in compound names
   (Синьоок), so the shape priors demote it instead — recall is never
   sacrificed for shapes real names can have. Candidates with no vowel at
   all (Льв, Днь) are likewise discarded — no Ukrainian word is vowel-less —
   but such a stem that *does* round-trip betrays a fleeting vowel the
   forward engine does not model for that word (Лев → Льва, День → Дня):
   the stem is re-voweled (ь between consonants ↔ е: льв → Лев; otherwise
   е/о restored before the final consonant: днь → День) and the derived
   real-word nominatives are admitted like variant-paradigm readings, so
   «ЛЬВА Валентина Ігоровича» → ЛЕВ, never the impossible «ЛЬВ». The
   counterweight is «Львові» → Львов: -ові observations penalize -ов/-ев
   candidates including the fleeting reading Лев, because Львові is the
   ordinary dative/locative of the real surname Львов; ЛЕВ stays among the
   alternatives.

For military phrases: only leading adjectives and the first head noun invert;
words after the head are genitive attributes and stay as written. Exceptions,
each deterministic: quoted embedded titles re-nominativize («звання "капітана
1 рангу"» → «капітан 1 рангу»), a standalone dash starts a new segment with
its own head (заступник командира — навідник-оператор), single-word
parentheticals are appositions and decline with the head (пілот (оператор)),
and a segment-final adjective agrees with the head (диспетчер поїзний).

## Measured accuracy (upstream corpora, 2026-07-19)

| Input | top-1 | truth in top-1 ∪ alternatives |
|---|---|---|
| Patronymics (any case) | **100%** | 100% |
| Given names (case unknown, joint) | 99.2% | **100%** |
| Given names (case known, single field) | 99.2% | **100%** |
| Family names (case unknown, joint) | 93.1% | **100%** |
| Family names (case known, single field) | 93.2% | **100%** |
| Military ranks (all 225 forms) | **100%** | 100% |
| Military appointments (4,615 forms) | 96.7% | 99.3% |
| Gender from oblique patronymic | 99.5% | — |

The 100% recall rows are the design guarantee: rule inversion is exhaustive
over what the forward engine can produce, so the truth cannot be lost — only
outranked by an equally valid reading. The remaining family-name top-1 gap is
dominated by irreducible homograph pairs where both readings are real
surnames (Гончар/Гончаров from «Гончарові», Тичин/Тичина from «Тичині»,
Гмиря/Гмира, Сашко/Сашок, russian-style Толстой vs Ukrainian Толстий);
resolving those further requires frequency data (e.g. VESUM or census surname
lists), not better rules.

## Known limitations

- Vocative inversion only via explicit `case="vocative"` (excluded from the
  default sweep: it collides with nominative -о/-е forms and does not occur
  in the document flows this targets).
- Substantivized-adjective appointment heads ("черговий стрілочного поста")
  invert their attribute chain; truth remains in alternatives.
- Typographic apostrophe variants (ʼ, ’) are accepted on input; candidates
  are generated with the ASCII apostrophe.
