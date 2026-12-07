"""Input boundaries shared by the independent workshop tools."""

from math import isfinite
import re


def structure(raw, keys, title):
    if not isinstance(raw, dict) or set(raw) != set(keys.split()):
        raise ValueError(f"{title} requires: {', '.join(keys.split())}.")
    return raw


def text(raw, title, limit, *, optional=False, multiline=False):
    if not isinstance(raw, str) or len(raw) > limit:
        raise ValueError(f"{title} must be text of at most {limit} characters.")
    if any((ord(ch) < 32 and not (multiline and ch in "\n\r\t")) or
           0xD800 <= ord(ch) <= 0xDFFF or ord(ch) in (0xFFFE, 0xFFFF) for ch in raw):
        raise ValueError(f"{title} contains an unsupported character.")
    if not optional and not raw.strip():
        raise ValueError(f"{title} cannot be blank.")
    return raw


def real(raw, title, minimum, maximum):
    if type(raw) not in (int, float) or not minimum <= raw <= maximum or not isfinite(raw):
        raise ValueError(f"{title} must be a number from {minimum:g} to {maximum:g}.")
    return float(raw)


def integer(raw, title, minimum, maximum):
    if type(raw) is not int or not minimum <= raw <= maximum:
        raise ValueError(f"{title} must be an integer from {minimum} to {maximum}.")
    return raw


def identifier(raw, title, size=36):
    if not isinstance(raw, str) or not re.fullmatch(r"[a-z0-9]+(?:[-_][a-z0-9]+)*", raw) or len(raw) > size:
        raise ValueError(f"{title} must contain lowercase name parts separated by - or _.")
    return raw


def array(raw, title, maximum):
    if not isinstance(raw, (list, tuple)) or len(raw) > maximum:
        raise ValueError(f"{title} must contain at most {maximum} entries.")
    return raw


def option(raw, title, options):
    if raw not in options:
        raise ValueError(f"{title} must be one of: {', '.join(options)}.")
    return raw
