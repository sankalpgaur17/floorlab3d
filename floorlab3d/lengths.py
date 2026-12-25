"""Reading a written length."""
import re

PER_METRE = {"mm": 1000.0, "cm": 100.0, "m": 1.0}
_FEET = re.compile(r"""^(?:(\d+(?:\.\d+)?)\s*['′])?\s*-?\s*(?:(\d+(?:\.\d+)?)(?:\s+(\d+)/(\d+))?\s*(?:"|″|''))?$""")

def parse_length(text: str, unit: str = "mm") -> float | None:
    """Metres, or None when the text is not a length. Feet-inches are recognised in any unit."""
    s = text.strip()
    m = _FEET.match(s)
    if m and (m[1] or m[2]):
        inches = float(m[2] or 0) + (int(m[3]) / int(m[4]) if m[3] and int(m[4]) else 0)
        return float(m[1] or 0) * 0.3048 + inches * 0.0254
    m = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*(mm|cm|m)?", s)
    if not m or (unit == "ft" and not m[2]):
        return None
    number = m[1]
    if re.fullmatch(r"\d+,\d{3}", number):
        number = number.replace(",", "")
    return float(number.replace(",", ".")) / PER_METRE[m[2] or unit]
