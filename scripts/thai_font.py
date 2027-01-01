#!/usr/bin/env python3
"""The Thai source font of scripts/build_fonts.py: one glyph per character of scripts/thai_script.py.

A consonant with its marks is laid out by HarfBuzz with the source font's own rules (the narrow marks
of the tall consonants, the small tone mark above a vowel, the letters that lose their foot above a
lower vowel) and drawn into a single glyph, so the firmware needs no positioning of its own.

The instrument's line boxes are made for Latin text. A Thai stack is taller, and at 12 px its marks
would fall between pixels. `fit` in config/fonts.json therefore moves the heights that matter (the foot
of the lower vowels, the baseline, the top of the consonants, the upper vowels, the tone marks) to the
pixels given there: pairs of source height and drawn height in pixels at the face's size, linear in
between. Widths are never changed.
"""
import thai_script


def fitted(points):
    """The drawn height for a source height: linear between `points`, shifted with the nearest beyond them."""
    def place(y):
        if y <= points[0][0]:
            return points[0][1] + (y - points[0][0])
        for (low, drawn_low), (high, drawn_high) in zip(points, points[1:]):
            if y <= high:
                return drawn_low + (y - low) * (drawn_high - drawn_low) / (high - low)
        return points[-1][1] + (y - points[-1][0])
    return place


def write(source, characters, instance, output):
    """A static font at `output` with a glyph for each of `characters` (code points thai_script stores)."""
    import uharfbuzz as hb
    from fontTools.pens.filterPen import FilterPen
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    from fontTools.ttLib import TTFont

    class Placed(FilterPen):
        """Draws at an offset, with the heights fitted to the pixels."""
        def __init__(self, pen, dx, dy, height):
            super().__init__(pen)
            self.dx, self.dy, self.height = dx, dy, height

        def point(self, p):
            return None if p is None else (p[0] + self.dx, self.height(p[1] + self.dy))

        def moveTo(self, p):
            self._outPen.moveTo(self.point(p))

        def lineTo(self, p):
            self._outPen.lineTo(self.point(p))

        def qCurveTo(self, *points):
            self._outPen.qCurveTo(*map(self.point, points))

    with TTFont(source) as font:
        unit = font["head"].unitsPerEm / instance["size"]
        height = fitted([(a * unit, b * unit) for a, b in instance["fit"]]) if "fit" in instance else (lambda y: y)
        glyphs, metrics, shaper = font.getGlyphSet(), font["hmtx"], hb.Font(hb.Face(hb.Blob.from_file_path(str(source))))
        drawn = {}
        for code in characters:
            buffer = hb.Buffer()
            buffer.add_str(thai_script.decode(chr(code)))
            buffer.guess_segment_properties()
            hb.shape(shaper, buffer)
            pen, x = TTGlyphPen(None), 0
            for info, position in zip(buffer.glyph_infos, buffer.glyph_positions):
                if not info.codepoint:
                    raise SystemExit(f"{source.name}: no glyph for U+{code:04X} {thai_script.decode(chr(code))}")
                outline = DecomposingRecordingPen(glyphs)
                glyphs[shaper.glyph_to_string(info.codepoint)].draw(outline)
                outline.replay(Placed(pen, x + position.x_offset, position.y_offset, height))
                x += position.x_advance
            drawn[code] = pen.glyph(), x
        for code, (glyph, width) in drawn.items():
            name = f"thai{code:04X}"
            font["glyf"][name] = glyph
            glyph.recalcBounds(font["glyf"])
            metrics[name] = (width, getattr(glyph, "xMin", 0))
        for table in font["cmap"].tables:
            if table.isUnicode():
                table.cmap = {code: f"thai{code:04X}" for code in drawn}
        for tag in ("GSUB", "GPOS", "GDEF", "fpgm", "prep", "cvt ", "gasp", "DSIG"):  # Applied above, or for hinting.
            if tag in font:
                del font[tag]
        output.parent.mkdir(parents=True, exist_ok=True)
        font.save(output)
