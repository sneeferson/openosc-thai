#!/usr/bin/env python3
"""Thai texts as the catalog stores them (scripts/thai_script.py)."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import i18n  # noqa: E402
import thai_script  # noqa: E402

MARKS = set(thai_script.VOWELS[1:]) | set(thai_script.TONES[1:])


def stack(text):
    """The one character a consonant with its marks is stored as."""
    vowel = next((c for c in text[1:] if c in thai_script.VOWELS), "")
    tone = next((c for c in text[1:] if c in thai_script.TONES), "")
    return thai_script.encode(text[0], vowel, tone)


class Shaping(unittest.TestCase):
    def test_marks_join_their_consonant(self):
        self.assertEqual(thai_script.shape("ที่"), stack("ที่"))
        self.assertEqual(thai_script.shape("เครื่อง"), "เค" + stack("รื่") + "อง")
        self.assertEqual(thai_script.shape("ปุ่ม"), stack("ปุ่") + "ม")
        self.assertEqual(thai_script.shape("เซนเซอร์"), "เซนเซอ" + stack("ร์"))

    def test_sara_am_is_drawn_as_its_two_parts(self):
        self.assertEqual(thai_script.shape("ทำ"), stack("ทํ") + "า")
        # The tone mark is written before sara am and stands above its circle.
        self.assertEqual(thai_script.shape("น้ำ"), thai_script.encode("น", "ํ", "้") + "า")

    def test_every_stack_has_its_own_character(self):
        seen = {}
        for consonant in thai_script.CONSONANTS:
            for vowel in thai_script.VOWELS:
                for tone in thai_script.TONES:
                    ch = thai_script.encode(consonant, vowel, tone)
                    self.assertNotIn(ch, seen)
                    seen[ch] = consonant + vowel + tone
                    self.assertEqual(thai_script.decode(ch), consonant + vowel + tone)
        stacks = [ord(c) for c in seen if ord(c) not in thai_script.BLOCK]
        self.assertEqual(min(stacks), thai_script.FIRST + 1)  # FIRST itself is the consonant without marks.
        self.assertEqual(max(stacks), thai_script.LAST)
        self.assertLess(thai_script.LAST, 0xF000)  # LVGL's symbols.

    def test_misplaced_marks_are_refused(self):
        for text in ("่ท", "ทท่ี", "ท่่", "ทีำ", "เ่"):  # No consonant, tone before vowel, two tones, two vowels, on a vowel.
            with self.assertRaises(thai_script.ScriptError, msg=ascii(text)):
                thai_script.shape(text)

    def test_zero_width_space_is_a_line_break_place(self):
        self.assertEqual(thai_script.shape("กด​ปุ่ม"), "กด" + thai_script.BREAK + stack("ปุ่") + "ม")
        for header in ("include/lv_conf.h", "test/support/lv_conf.h"):
            chars = re.search(r'#define LV_TXT_BREAK_CHARS "(.*)"', (ROOT / header).read_text(encoding="utf-8")).group(1)
            self.assertIn(f"\\x{ord(thai_script.BREAK):02X}", chars, header)

    def test_other_scripts_are_unchanged(self):
        for text in ("Up {time}", "Русский", "简体中文", "فارسی", "{{literal}}"):
            self.assertEqual(thai_script.displayed(text), text)


class Catalog(unittest.TestCase):
    def test_thai_texts_are_stored_shaped(self):
        thai = next(locale for locale in i18n.load() if locale.code == "th")
        used = set(i18n.characters([thai], pseudo_too=False))
        self.assertEqual([c for c in used if chr(c) in MARKS or chr(c) == thai_script.SARA_AM], [],
                         "combining marks reach the firmware unshaped")
        self.assertGreater(len([c for c in used if thai_script.FIRST <= c <= thai_script.LAST]), 100)
        self.assertNotIn(ord(thai_script.ZWSP), used)
        self.assertNotIn(ord(thai_script.BREAK), used)  # Never drawn, so no font needs it.


if __name__ == "__main__":
    unittest.main()
