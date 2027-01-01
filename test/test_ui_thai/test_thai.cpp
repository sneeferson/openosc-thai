// Thai text on LVGL's layout, with the generated catalog and fonts (env:native_ui):
// - the catalog stores each consonant with its marks as one character (scripts/thai_script.py): no
//   combining mark or zero-width space reaches a label or a raw draw;
// - those characters come from the glyphs joined to the Arabic subsets at the end of each face's
//   fallback chain, and a syllable's stack stays within what a label of one line draws;
// - a label of one line shows the marks above its box whichever way it treats a long text;
// - a long text takes a new line at its marked word boundaries, which are neither drawn nor measured.
#include "openosc/i18n/text.hpp"
#include "openosc/i18n/utf8.hpp"
#include "openosc/ui/components/text_fit.hpp"
#include "openosc/ui/fonts.hpp"
#include "src/misc/lv_text_private.h"
#include <cstdio>
#include <cstring>
#include <string>
#include <unity.h>

using namespace openosc;
using openosc::ui::TextFit;

namespace {
constexpr i18n::Variant Variants[] = {i18n::Variant::Full, i18n::Variant::Short, i18n::Variant::Compact};
constexpr uint32_t FirstStack = 0xE000, LastStack = 0xEAC7; // scripts/thai_script.py: FIRST, LAST.
constexpr uint32_t Break = 0x1F;                            // scripts/thai_script.py: BREAK.
lv_display_t *display;
uint16_t pixels[320 * 40], screen[320 * 240];
uint8_t thai;

bool stacked(uint32_t c) { return c >= FirstStack && c <= LastStack; }
bool mark(uint32_t c) { return c == 0x0E31 || (c >= 0x0E33 && c <= 0x0E3A) || (c >= 0x0E47 && c <= 0x0E4E); }

// Calls `visit` with every character of every Thai text.
template <typename Visit> void characters(Visit visit) {
    for (unsigned id = 0; id < unsigned(TextId::Count); ++id)
        for (auto variant : Variants) {
            const char *text = i18n::tr(thai, TextId(id), variant);
            for (const char *at = text; *at;) {
                unsigned bytes = 0;
                const uint32_t c = utf8::decode(at, bytes);
                at += bytes ? bytes : 1;
                visit(text, c);
            }
        }
}
} // namespace

void setUp() {}
void tearDown() { i18n::select(i18n::English); }

void test_thai_is_stored_shaped() {
    unsigned stacks = 0, breaks = 0;
    characters([&](const char *text, uint32_t c) {
        if (mark(c) || c == 0x200B) TEST_FAIL_MESSAGE(text);
        stacks += stacked(c);
        breaks += c == Break;
    });
    TEST_ASSERT_GREATER_THAN_UINT(5000, stacks);
    TEST_ASSERT_GREATER_THAN_UINT(1000, breaks);
}

void test_stacks_come_from_the_joined_glyphs() {
    struct { const lv_font_t *face, *subset; } const faces[] = {
        {&openosc_ui_11c, &openosc_arabic_12},  {&openosc_ui_12, &openosc_arabic_12},   {&openosc_ui_14, &openosc_arabic_14},
        {&openosc_ui_24, &openosc_arabic_24},   {&openosc_mono_12, &openosc_arabic_12}, {&openosc_mono_14, &openosc_arabic_14},
        {&openosc_mono_24, &openosc_arabic_24}};
    for (const auto &item : faces)
        characters([&](const char *text, uint32_t c) {
            if (!stacked(c) && (c < 0x0E00 || c > 0x0E7F)) return;
            lv_font_glyph_dsc_t glyph;
            TEST_ASSERT_TRUE_MESSAGE(lv_font_get_glyph_dsc(item.face, &glyph, c, 0), text);
            TEST_ASSERT_EQUAL_PTR_MESSAGE(item.subset, glyph.resolved_font, text);
            TEST_ASSERT_GREATER_THAN_UINT_MESSAGE(0, glyph.adv_w, text);
            // A label draws up to a quarter of a line above its box, and nothing below it (lv_label.c).
            const int line = lv_font_get_line_height(item.face), slack = line / 4;
            const int top = line - item.face->base_line - glyph.box_h - glyph.ofs_y, bottom = top + glyph.box_h;
            if (top < -slack || bottom > line) {
                char message[160];
                std::snprintf(message, sizeof message, "U+%04X in a line of %d px: rows %d..%d of '%s'", unsigned(c), line, top, bottom, text);
                TEST_FAIL_MESSAGE(message);
            }
        });
}

void test_lines_break_at_word_boundaries() {
    // "The scope | measures | a signal", stored shaped, its word boundaries as BREAK.
    const std::string words[] = {"สโคป", "\xEE\xA3\xAE" "ด", "\xEE\xA6\xA2" "ญญาณ"};
    const std::string marked = words[0] + "\x1F" + words[1] + "\x1F" + words[2], plain = words[0] + words[1] + words[2];
    const auto *font = &openosc_ui_12;
    TEST_ASSERT_EQUAL_INT(TextFit::width(plain.c_str(), font), TextFit::width(marked.c_str(), font)); // Not measured.
    const int room = TextFit::width((words[0] + words[1]).c_str(), font) + 3;
    lv_text_attributes_t attributes{};
    lv_text_attributes_init(&attributes);
    attributes.max_width = room;
    const uint32_t line = lv_text_get_next_line(marked.c_str(), LV_TEXT_LEN_MAX, font, nullptr, &attributes);
    TEST_ASSERT_EQUAL_UINT(words[0].size() + words[1].size() + 2, line);
}

// No line of a wrapped Thai text starts inside a marked word when its words fit the line.
void test_catalog_texts_wrap_between_words() {
    const auto *font = &openosc_ui_12;
    constexpr int Room = 120;
    unsigned wrapped = 0;
    for (unsigned id = 0; id < unsigned(TextId::Count); ++id) {
        const char *text = i18n::tr(thai, TextId(id), i18n::Variant::Full);
        if (TextFit::width(text, font) <= Room) continue;
        lv_text_attributes_t attributes{};
        lv_text_attributes_init(&attributes);
        attributes.max_width = Room;
        for (const char *at = text; *at;) {
            const uint32_t length = lv_text_get_next_line(at, LV_TEXT_LEN_MAX, font, nullptr, &attributes);
            TEST_ASSERT_GREATER_THAN_UINT32(0, length);
            at += length;
            // A line its words fill exactly leaves the break, which takes no room, to the next line.
            if (*at && *at != char(Break) && !std::strchr(LV_TXT_BREAK_CHARS "\n", at[-1])) TEST_FAIL_MESSAGE(text);
        }
        ++wrapped;
    }
    TEST_ASSERT_GREATER_THAN_UINT(200, wrapped);
}

// The marks of "frequency" and "waveform" stand above the line box: a clipped label, the instrument's
// usual one (ui::Elements::label), draws them as one that ends in dots does (lv_label.c).
void test_a_clipped_label_shows_the_marks_above_its_line() {
    constexpr int Top = 20;
    for (const auto id : {TextId::Frequency, TextId::Wave}) {
        const char *text = i18n::tr(thai, id, i18n::Variant::Full);
        TEST_ASSERT_EQUAL_INT_MESSAGE(1, TextFit::rise(text, &openosc_ui_12), text);
        TEST_ASSERT_EQUAL_INT(0, TextFit::rise("Frequency", &openosc_ui_12));
        for (const auto mode : {LV_LABEL_LONG_MODE_CLIP, LV_LABEL_LONG_MODE_DOTS}) {
            auto *label = lv_label_create(lv_screen_active());
            lv_obj_set_style_text_font(label, &openosc_ui_12, 0);
            lv_label_set_long_mode(label, mode);
            lv_obj_set_pos(label, 10, Top);
            lv_obj_set_size(label, 120, lv_font_get_line_height(&openosc_ui_12));
            lv_label_set_text(label, text);
            lv_refr_now(display);
            unsigned above = 0;
            for (int x = 10; x < 130; ++x) above += screen[(Top - 1) * 320 + x] != screen[0];
            lv_obj_delete(label);
            TEST_ASSERT_GREATER_THAN_UINT_MESSAGE(0, above, text);
        }
    }
}

int main() {
    lv_init();
    display = lv_display_create(320, 240);
    lv_display_set_buffers(display, pixels, nullptr, sizeof pixels, LV_DISPLAY_RENDER_MODE_PARTIAL);
    lv_display_set_flush_cb(display, [](lv_display_t *d, const lv_area_t *area, uint8_t *data) {
        const auto *from = reinterpret_cast<const uint16_t *>(data);
        for (int y = area->y1; y <= area->y2; ++y)
            for (int x = area->x1; x <= area->x2; ++x) screen[y * 320 + x] = *from++;
        lv_display_flush_ready(d);
    });
    thai = i18n::find("th");
    UNITY_BEGIN();
    RUN_TEST(test_thai_is_stored_shaped);
    RUN_TEST(test_stacks_come_from_the_joined_glyphs);
    RUN_TEST(test_a_clipped_label_shows_the_marks_above_its_line);
    RUN_TEST(test_lines_break_at_word_boundaries);
    RUN_TEST(test_catalog_texts_wrap_between_words);
    return UNITY_END();
}
