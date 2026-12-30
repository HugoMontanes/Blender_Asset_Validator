"""Phase 6: the panel's long texts (findings, hints, the step's description) wrap to the region's width
instead of being cut in the middle. The drawn panel is checked with the interface (see the ROADMAP)."""
import sys, os, traceback
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
OUT_DIR = os.path.join(HERE, "_out")
os.makedirs(OUT_DIR, exist_ok=True)
OUT = os.path.join(OUT_DIR, os.path.splitext(os.path.basename(__file__))[0] + ".txt")
sys.path.insert(0, REPO)
out = open(OUT, "w", encoding="utf-8")
def say(m): out.write(m + "\n"); out.flush()
def check(name, cond, extra=""): say(f"{'PASS' if cond else 'FAIL'}  {name}  {extra}")
import bpy
try:
    from blender_asset_validator.ui.panel import text_measure, wrap

    chars = len  # one unit per character
    text = "'Barrel' has unapplied location (3.0, 0.0, 0.0): the engine places it off its origin"
    lines = wrap(text, 20, chars)
    check("every line fits the width, and the lines join back into the text",
          len(lines) > 1 and all(chars(l) <= 20 for l in lines) and " ".join(lines) == text, str(lines))
    lines = wrap(text, 30, chars, first_width=12)
    check("the first line, next to the buttons, fits its own narrower width",
          chars(lines[0]) <= 12 and all(chars(l) <= 30 for l in lines[1:]) and chars(lines[1]) > 12
          and " ".join(lines) == text, str(lines))
    long_word ="see //textures/a_very_long_folder_name/T_Crate_N.png now"
    lines = wrap(long_word, 20, chars)
    check("a word wider than the width gets a line of its own",
          lines == ["see", "//textures/a_very_long_folder_name/T_Crate_N.png", "now"], str(lines))
    check("a text that fits stays on one line", wrap("All checks passed", 20, chars) == ["All checks passed"])
    check("an empty text gives no lines", wrap("", 20, chars) == [], str(wrap("", 20, chars)))

    one, two = text_measure(1.0), text_measure(2.0)
    check("blf measures text, wider at a bigger interface scale",
          0 < one(text) < two(text), f"{one(text):.0f} px, {two(text):.0f} px")
    narrow, wide = wrap(text, 150, one), wrap(text, 400, one)
    check("with blf, a wider panel takes fewer lines and every line fits",
          len(wide) < len(narrow) and all(one(l) <= 150 for l in narrow), f"{len(narrow)} -> {len(wide)} lines")
except Exception:
    say("EXCEPTION\n" + traceback.format_exc())
say("DONE")
out.close()
bpy.ops.wm.quit_blender()
