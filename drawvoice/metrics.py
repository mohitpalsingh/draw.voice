"""System-font advances. CoreText when available; conservative portable SVG fallback."""
import ctypes as ct
from functools import lru_cache
import sys
import unicodedata

FONT = "Chalkboard"       # macOS supplied. No fonts bundled.
SVG_FONTS = "Chalkboard, Trebuchet MS, system-ui, sans-serif"


class _CGRect(ct.Structure):
    _fields_ = [(k, ct.c_double) for k in ("x", "y", "w", "h")]


@lru_cache(maxsize=1)
def _core_text():
    if sys.platform != "darwin":
        return None
    try:
        cf = ct.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        core = ct.CDLL("/System/Library/Frameworks/CoreText.framework/CoreText")
    except OSError:
        return None
    ptr, num = ct.c_void_p, ct.c_double

    def bind(lib, name, args, ret):
        f = getattr(lib, name)
        f.argtypes, f.restype = args, ret
        return f

    string = bind(cf, "CFStringCreateWithCString", [ptr, ct.c_char_p, ct.c_uint32], ptr)
    release = bind(cf, "CFRelease", [ptr], None)
    font = bind(core, "CTFontCreateWithName", [ptr, num, ptr], ptr)
    dictionary = bind(cf, "CFDictionaryCreate", [ptr, ct.POINTER(ptr), ct.POINTER(ptr),
                                                ct.c_long, ptr, ptr], ptr)
    attr = bind(cf, "CFAttributedStringCreate", [ptr, ptr, ptr], ptr)
    line = bind(core, "CTLineCreateWithAttributedString", [ptr], ptr)
    width = bind(core, "CTLineGetTypographicBounds", [ptr, ptr, ptr, ptr], num)
    ink = bind(core, "CTLineGetBoundsWithOptions", [ptr, ct.c_ulong], _CGRect)
    key = ptr.in_dll(core, "kCTFontAttributeName")
    # CF dictionaries must retain their CF objects when CoreText copies the
    # attributes. These are addresses of the exported callback structs, not
    # pointers stored inside them.
    key_callbacks = ct.addressof(ct.c_byte.in_dll(cf, "kCFTypeDictionaryKeyCallBacks"))
    value_callbacks = ct.addressof(ct.c_byte.in_dll(cf, "kCFTypeDictionaryValueCallBacks"))
    return (string, release, font, dictionary, attr, line, width, ink, key,
            key_callbacks, value_callbacks)


@lru_cache(maxsize=4096)
def _measure(text, size):
    api = _core_text()
    if api is None:
        # W: fullwidth characters and emoji. Wider than a typical system sans.
        return sum((1.13 if unicodedata.east_asian_width(c) in "WF" or c in "MW@"
                    else .32 if c in " il.,;:'!" else .74) * size for c in text), .32*size
    (string, release, font, dictionary, attr, line, width, ink, key,
     key_callbacks, value_callbacks) = api
    owned = []

    def own(ref):
        if not ref:
            raise RuntimeError("System font measurement unavailable.")
        owned.append(ref)
        return ref

    try:
        family = own(string(None, b"Chalkboard", 0x08000100))
        face = own(font(family, size, None))
        keys, values = (ct.c_void_p * 1)(key), (ct.c_void_p * 1)(face)
        attributes = own(dictionary(None, keys, values, 1, key_callbacks, value_callbacks))
        literal = own(string(None, text.encode("utf-8"), 0x08000100))
        attributed = own(attr(None, literal, attributes))
        shaped = own(line(attributed))
        box = ink(shaped, 1 << 3)  # kCTLineBoundsUseGlyphPathBounds
        return max(1., width(shaped, None, None, None)), box.y + box.h/2
    finally:
        for ref in reversed(owned):
            release(ref)


def advance(text, size):
    return _measure(text, size)[0]


def ink_baseline(text, size):
    """Offset down from the center to put the actual glyph ink on that center."""
    return _measure(text, size)[1]
