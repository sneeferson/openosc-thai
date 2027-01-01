#!/usr/bin/env python3
"""Thai texts as the instrument draws them: one glyph per consonant with its vowel and tone marks.

LVGL draws one glyph per code point and cannot place a combining mark: in "ที่" the tone mark has to
move up above the vowel, in "ปี" both marks move left of the tall consonant. A Thai text therefore
reaches the firmware with each consonant and the marks on it replaced by one code point of the Private
Use Area, whose glyph scripts/build_fonts.py draws with the marks where the font's own positioning
rules (GPOS) put them. Every way of drawing and measuring the text then treats the syllable's stack as
the one letter it is: marks never separate from their consonant at a line's end or under an ellipsis.

The code point is computed, not listed, so it never moves when the texts change:
  FIRST + (consonant * VOWELS + vowel) * TONES + tone
Letters without marks, the vowels written beside the consonant and the signs keep their own code points.
Sara am is drawn as its two parts, the circle on the consonant (with the tone mark above it) and sara aa.

Thai writes no spaces between words. A zero-width space (U+200B) in a locale file marks a place where a
long text may take a new line. The firmware stores it as BREAK, a control character that LVGL neither
draws nor measures (lv_text_is_marker) and that include/lv_conf.h lists in LV_TXT_BREAK_CHARS.
"""

BLOCK = range(0x0E00, 0x0E80)
CONSONANTS = tuple(map(chr, range(0x0E01, 0x0E2F)))
# No vowel; above: mai han-akat, sara i, ii, ue, uee, maitaikhu, nikhahit; below: sara u, uu.
VOWELS = ("", "\u0e31", "\u0e34", "\u0e35", "\u0e36", "\u0e37", "\u0e47", "\u0e4d", "\u0e38", "\u0e39")
TONES = ("", "\u0e48", "\u0e49", "\u0e4a", "\u0e4b", "\u0e4c")  # mai ek, tho, tri, chattawa, thanthakhat.
NIKHAHIT, SARA_AA, SARA_AM = "\u0e4d", "\u0e32", "\u0e33"
FIRST = 0xE000  # ..0xEAC7: below the Tabler icons the firmware draws and LVGL's own symbols (U+F000 on).
LAST = FIRST + len(CONSONANTS) * len(VOWELS) * len(TONES) - 1
ZWSP, BREAK = "\u200b", "\x1f"


class ScriptError(ValueError):
    pass


def uses_script(text):
    return any(ord(ch) in BLOCK for ch in text)


def encode(consonant, vowel, tone):
    """The character of a consonant with its marks (the consonant itself without any)."""
    if not vowel and not tone:
        return consonant
    row = CONSONANTS.index(consonant) * len(VOWELS) + VOWELS.index(vowel)
    return chr(FIRST + row * len(TONES) + TONES.index(tone))


def decode(ch):
    """The Thai text a stored character stands for."""
    code = ord(ch)
    if not FIRST <= code <= LAST:
        return ch
    row, tone = divmod(code - FIRST, len(TONES))
    consonant, vowel = divmod(row, len(VOWELS))
    return CONSONANTS[consonant] + VOWELS[vowel] + TONES[tone]


def shape(text):
    """`text` with each consonant and its marks as one character, zero-width spaces as BREAK."""
    out, i = [], 0
    while i < len(text):
        ch = text[i]
        i += 1
        if ch in CONSONANTS:
            vowel = tone = ""
            if i < len(text) and text[i] in VOWELS[1:]:
                vowel = text[i]
                i += 1
            if i < len(text) and text[i] in TONES[1:]:
                tone = text[i]
                i += 1
            if i < len(text) and text[i] == SARA_AM:
                if vowel:
                    raise ScriptError(f"{ch + vowel + tone + SARA_AM!r}: two vowels on one consonant")
                out.append(encode(ch, NIKHAHIT, tone) + SARA_AA)
                i += 1
                continue
            out.append(encode(ch, vowel, tone))
        elif ch in VOWELS[1:] or ch in TONES[1:] or ch == SARA_AM:
            raise ScriptError(f"U+{ord(ch):04X}: a mark without a consonant (write the vowel before the tone mark)")
        elif ch == ZWSP:
            out.append(BREAK)
        else:
            out.append(ch)
    return "".join(out)


def displayed(text):
    """The text the firmware stores. Texts without the Thai script are returned unchanged."""
    return shape(text) if uses_script(text) else text
