# SPDX-FileCopyrightText: Copyright (c) 2024 Samuele Cornell
# SPDX-FileCopyrightText: Copyright (c) 2022 OpenAI
# SPDX-License-Identifier: MIT

"""CHiME-8's text normalizer, the word rule of cpWER and tcpWER.

Copied from chime-utils at commit 152882404f572d40769ef02bf91c5a9a9cfc9c78, the files
english.py and basic.py of chime_utils/text_norm/whisper_like, with the two JSON tables unchanged.
https://github.com/chimechallenge/chime-utils

The conversion of spelled-out numbers to digits is left out, since CHiME-8 does not use it, and
with it the more_itertools dependency. ``normalize`` at the end is added. Everything else is as
upstream wrote it, so a difference from upstream is a mistake.
"""

import json
import os
import re
import unicodedata
from functools import lru_cache

# non-ASCII letters that are not separated by "NFKD" normalization
ADDITIONAL_DIACRITICS = {
    "œ": "oe",
    "Œ": "OE",
    "ø": "o",
    "Ø": "O",
    "æ": "ae",
    "Æ": "AE",
    "ß": "ss",
    "ẞ": "SS",
    "đ": "d",
    "Đ": "D",
    "ð": "d",
    "Ð": "D",
    "þ": "th",
    "Þ": "th",
    "ł": "l",
    "Ł": "L",
}


def remove_symbols_and_diacritics(s: str, keep=""):
    """
    Replace any other markers, symbols, and punctuations with a space,
    and drop any diacritics (category 'Mn' and some manual mappings)
    """
    return "".join(
        (
            c
            if c in keep
            else (
                ADDITIONAL_DIACRITICS[c]
                if c in ADDITIONAL_DIACRITICS
                else (
                    ""
                    if unicodedata.category(c) == "Mn"
                    else " "
                    if unicodedata.category(c)[0] in "MSP"
                    else c
                )
            )
        )
        for c in unicodedata.normalize("NFKD", s)
    )


class EnglishNumberNormalizer:
    """The number tables that EnglishReverseNumberNormalizer turns around."""

    def __init__(self):
        super().__init__()

        self.zeros = {"o", "zero"}
        self.ones = {
            name: i
            for i, name in enumerate(
                [
                    "one",
                    "two",
                    "three",
                    "four",
                    "five",
                    "six",
                    "seven",
                    "eight",
                    "nine",
                    "ten",
                    "eleven",
                    "twelve",
                    "thirteen",
                    "fourteen",
                    "fifteen",
                    "sixteen",
                    "seventeen",
                    "eighteen",
                    "nineteen",
                ],
                start=1,
            )
        }
        self.ones_plural = {
            "sixes" if name == "six" else name + "s": (value, "s")
            for name, value in self.ones.items()
        }
        self.ones_ordinal = {
            "zeroth": (0, "th"),
            "first": (1, "st"),
            "second": (2, "nd"),
            "third": (3, "rd"),
            "fifth": (5, "th"),
            "twelfth": (12, "th"),
            **{
                name + ("h" if name.endswith("t") else "th"): (value, "th")
                for name, value in self.ones.items()
                if value > 3 and value != 5 and value != 12
            },
        }
        self.ones_suffixed = {**self.ones_plural, **self.ones_ordinal}

        self.tens = {
            "twenty": 20,
            "thirty": 30,
            "forty": 40,
            "fifty": 50,
            "sixty": 60,
            "seventy": 70,
            "eighty": 80,
            "ninety": 90,
        }
        self.tens_plural = {
            name.replace("y", "ies"): (value, "s") for name, value in self.tens.items()
        }
        self.tens_ordinal = {
            name.replace("y", "ieth"): (value, "th")
            for name, value in self.tens.items()
        }
        self.tens_suffixed = {**self.tens_plural, **self.tens_ordinal}

        self.multipliers = {
            "hundred": 100,
            "thousand": 1_000,
            "million": 1_000_000,
            "billion": 1_000_000_000,
            "trillion": 1_000_000_000_000,
            "quadrillion": 1_000_000_000_000_000,
            "quintillion": 1_000_000_000_000_000_000,
            "sextillion": 1_000_000_000_000_000_000_000,
            "septillion": 1_000_000_000_000_000_000_000_000,
            "octillion": 1_000_000_000_000_000_000_000_000_000,
            "nonillion": 1_000_000_000_000_000_000_000_000_000_000,
            "decillion": 1_000_000_000_000_000_000_000_000_000_000_000,
        }
        self.multipliers_plural = {
            name + "s": (value, "s") for name, value in self.multipliers.items()
        }
        self.multipliers_ordinal = {
            name + "th": (value, "th") for name, value in self.multipliers.items()
        }
        self.multipliers_suffixed = {
            **self.multipliers_plural,
            **self.multipliers_ordinal,
        }
        self.decimals = {*self.ones, *self.tens, *self.zeros}

        self.preceding_prefixers = {
            "minus": "-",
            "negative": "-",
            "plus": "+",
            "positive": "+",
        }
        self.following_prefixers = {
            "pound": "£",
            "pounds": "£",
            "euro": "€",
            "euros": "€",
            "dollar": "$",
            "dollars": "$",
            "cent": "¢",
            "cents": "¢",
        }
        self.prefixes = set(
            list(self.preceding_prefixers.values())
            + list(self.following_prefixers.values())
        )
        self.suffixers = {
            "per": {"cent": "%"},
            "percent": "%",
        }
        self.specials = {"and", "double", "triple", "point"}

        self.words = set(
            [
                key
                for mapping in [
                    self.zeros,
                    self.ones,
                    self.ones_suffixed,
                    self.tens,
                    self.tens_suffixed,
                    self.multipliers,
                    self.multipliers_suffixed,
                    self.preceding_prefixers,
                    self.following_prefixers,
                    self.suffixers,
                    self.specials,
                ]
                for key in mapping
            ]
        )
        self.literal_words = {"one", "ones"}


class EnglishReverseNumberNormalizer(EnglishNumberNormalizer):
    """
    This is an approximate inverse of EnglishNumberNormalizer that converts arabic numerals
    into spelled-out numbers.

    Motivation: Whisper's original EnglishNumberNormalizer produces numberals that match Whisper's rich
    token set, which many ASRs cannot output.
    This class takes an alternative normalization approach, converting Whisper's numberals back to
    spelled-out numbers. This ensures compatibility with the token sets of other ASR systems while
    avoiding penalizing Whisper for outputting numerals.

    Examples of cases handled:
    - "365" -> "three hundred sixty five"
    - "$20" -> "twenty dollars"
    - "50%" -> "fifty percent"
    - "12th" -> "twelfth", "12s" -> "twelves"
    - "90th" -> "ninetieth", "90s" -> "nineties"
    - The special cases of "70 000" -> "seventy thousand" but not larger numbers.

    Caveats: this class takes care of the majority of cases, but it is not perfect.
    - Only numerals within the 0-1000 range are handled.
    - Minus/plus signs are not handled.
    - There is inherent ambiguity e.g. "100" -> "one hundred" or "a hundred".
    """

    def __init__(self):
        super().__init__()
        # Reverse dictionaries
        self.int_to_ones = {v: k for k, v in self.ones.items()}
        self.int_to_tens = {v: k for k, v in self.tens.items()}

        # 11th -> eleventh etc.
        self.str_to_ones_suffixed = {
            str(n) + s: k for k, (n, s) in self.ones_suffixed.items()
        }
        # 20s -> twenties etc.
        self.str_to_tens_suffixed = {
            str(n) + s: k for k, (n, s) in self.tens_suffixed.items()
        }

    def __call__(self, s: str):
        # "$x[.y]" -> "x[.y] dollars"
        s = re.sub(r"\$(\d+(\.\d+)?)", r"\1 dollars", s)
        s = re.sub(r"(\d+(\.\d+)?)\$", r"\1 dollars", s)
        # "x[.y]"% -> "x[.y] percent"
        s = re.sub(r"(\d+(\.\d+)?)%", r"\1 percent", s)
        # note this doesn't handle cases such as -x or +x.

        def number_to_words(w: str):
            if w.isdigit():
                num = int(w)
                if w == "000":
                    return "thousand"  # will work in case of "70 000" -> "seventy thousand"
                if num == 0:
                    return "zero"
                elif num == 100:
                    return "hundred"
                elif 0 < num < 1000:
                    hundreds, remainder = divmod(num, 100)
                    tens, ones = divmod(remainder, 10)
                    h = (
                        [f"{self.int_to_ones[hundreds]} hundred"]
                        if hundreds > 0
                        else []
                    )
                    if 0 < remainder <= 19:
                        t = [self.int_to_ones[remainder]]
                        o = []
                    else:
                        t = [self.int_to_tens[tens * 10]] if tens > 0 else []
                        o = [self.int_to_ones[ones]] if ones > 0 else []
                    return " ".join(h + t + o)
                elif num == 1000:
                    return "thousand"
                else:
                    return w  # case not handled
            else:
                # suffixed numbers
                w = self.str_to_ones_suffixed.get(w, w)
                w = self.str_to_tens_suffixed.get(w, w)
                return w

        return " ".join(number_to_words(w) for w in s.split())


class EnglishSpellingNormalizer:
    """
    Applies British-American spelling mappings as listed in [1].

    [1] https://www.tysto.com/uk-us-spelling-list.html
    """

    def __init__(self, mapping_name="english.json"):
        mapping_path = os.path.join(os.path.dirname(__file__), mapping_name)
        self.mapping = json.load(open(mapping_path))

    def __call__(self, s: str):
        return " ".join(self.mapping.get(word, word) for word in s.split())


class EnglishTextNormalizer:
    """
    This is a modified version of the Whisper text normalizer designed to enhance compatibility
    across various ASRs.

    Key features:

    1. Idempotency: output is unchanged with repeated application.
    2. The original Whisper-tailored number normalization is replaced with one that is compatible with
        other ASR systems, mapping numerals into spelled-out numbers.
        See EnglishReverseNumberNormalizer for details and limitations.
    3. Filler words are removed by default, similar to the original normalizer: ['hmm', 'uh', 'ah', 'eh'].
        This is for compatibility with ASRs trained to ignore these.
    4. Added normalization for some common words: okay -> ok, everyday -> every day etc.

    """

    def __init__(
        self,
        standardize_numbers=False,
        standardize_numbers_rev=True,
        remove_fillers=True,
    ):
        self.replacers = {
            # common non verbal sounds are mapped to the similar ones
            r"\u2019": ("'"),
            r"\b(hm+)\b|\b(mhm)\b|\b(mm+)\b|\b(m+h)\b|\b(hm+)\b|\b(um+)\b|\b(uhm+)\b": (  # noqa e501
                "hmm"
            ),
            r"\b(a+h+)\b|\b(ha+)\b": "ah",
            r"[!?.]+(?=$|\s)": "",  # Okay.. --> okay
            r"\b(o+h+)\b|\b(h+o+)\b": "oh",
            r"\b(u+h+)\b|\b(h+u+)\b|\b(h+u+h+)\b": "uh",
            # common contractions
            r"\b(wi\sfi)\b": "wifi",
            r"\b(goin)\b": "going",
            r"\wi-fi\b": "wifi",
            r"\bwon't\b": "will not",
            r"\bcan't\b": "can not",
            r"\blet's\b": "let us",
            r"\bain't\b": "aint",
            r"\by'all\b": "you all",
            r"\bwanna\b": "want to",
            r"\bgotta\b": "got to",
            r"\bgonna\b": "going to",
            r"\bi'ma\b": "i am going to",
            r"\bimma\b": "i am going to",
            r"\bwoulda\b": "would have",
            r"\bcoulda\b": "could have",
            r"\bshoulda\b": "should have",
            r"\bma'am\b": "madam",
            r"\bokay\b": "ok",
            r"\bsetup\b": "set up",
            r"\beveryday\b": "every day",
            # contractions in titles/prefixes
            r"\bmr\b": "mister ",
            r"\bmrs\b": "missus ",
            r"\bst\b": "saint ",
            r"\bdr\b": "doctor ",
            r"\bprof\b": "professor ",
            r"\bcapt\b": "captain ",
            r"\bgov\b": "governor ",
            r"\bald\b": "alderman ",
            r"\bgen\b": "general ",
            r"\bsen\b": "senator ",
            r"\brep\b": "representative ",
            r"\bpres\b": "president ",
            r"\brev\b": "reverend ",
            r"\bhon\b": "honorable ",
            r"\basst\b": "assistant ",
            r"\bassoc\b": "associate ",
            r"\blt\b": "lieutenant ",
            r"\bcol\b": "colonel ",
            r"\bjr\b": "junior ",
            r"\bsr\b": "senior ",
            r"\besq\b": "esquire ",
            r"'d been\b": " had been",
            r"'s been\b": " has been",
            r"'d gone\b": " had gone",
            r"'s gone\b": " has gone",
            r"'d done\b": " had done",
            r"'s got\b": " has got",
            # general contractions
            r"n't\b": " not",
            r"'re\b": " are",
            r"'s\b": " is",
            r"'d\b": " would",
            r"'ll\b": " will",
            r"'t\b": " not",
            r"'ve\b": " have",
            r"'m\b": " am",
        }
        if standardize_numbers:
            self.standardize_numbers = EnglishNumberNormalizer()
            assert not standardize_numbers_rev
        else:
            self.standardize_numbers = None

        if standardize_numbers_rev:
            self.standardize_numbers_rev = EnglishReverseNumberNormalizer()
        else:
            self.standardize_numbers_rev = None

        self.standardize_spellings = EnglishSpellingNormalizer()
        self.pre_standardize_spellings = EnglishSpellingNormalizer("pre_english.json")

        if remove_fillers:
            self.fillers = [
                "hmm",
                "uh",
                "ah",
                "eh",
            ]  # assumes replacers have been applied
        else:
            self.fillers = None

    def __call__(self, s: str):
        s = s.lower()

        s = re.sub(r"[<\[][^>\]]*[>\]]", "", s)
        # remove words between brackets
        s = re.sub(r"\(([^)]+?)\)", "", s)
        # remove words between parenthesis
        s = self.pre_standardize_spellings(s)
        s = re.sub(r"\s+'", "'", s)
        # when there's a space before an apostrophe

        for pattern, replacement in self.replacers.items():
            s = re.sub(pattern, replacement, s)

        s = re.sub(r"(\d),(\d)", r"\1\2", s)
        # remove commas between digits
        s = re.sub(r"\.([^0-9]|$)", r" \1", s)
        # remove periods not followed by numbers
        s = remove_symbols_and_diacritics(s, keep=".%$¢€£")
        # keep numeric symbols

        if self.standardize_numbers is not None:
            s = self.standardize_numbers(s)

        if self.standardize_numbers_rev is not None:
            s = self.standardize_numbers_rev(s)

        s = self.standardize_spellings(s)
        # now remove prefix/suffix symbols
        # that are not preceded/followed by numbers
        s = re.sub(r"[.$¢€£]([^0-9])", r" \1", s)
        s = re.sub(r"([^0-9])%", r"\1 ", s)

        # remove filler words
        # motivation: these words are very common, yet hold little information in the majority of cases.
        # some ASR systems may ignore them by convention and will be penalized unfairly.
        if self.fillers:
            s = re.sub(r"\b(" + "|".join(self.fillers) + r")\b", "", s)

        s = re.sub(r"\s+", " ", s)
        # replace any successive whitespaces with a space

        s = re.sub(r"^\s+|\s+$", "", s)
        # remove leading and trailing whitespaces

        return s


@lru_cache(maxsize=1 << 18)
def normalize(word: str) -> str:
    """One word by CHiME-8's rule, which can give no word or several."""
    return _NORMALIZER(word)


_NORMALIZER = EnglishTextNormalizer()
