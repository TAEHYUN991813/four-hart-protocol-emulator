# 도장 찍힌 four_harts 이미지 json 과 지금 펌웨어로 만든 이미지의 차이를 허용 목록과 대조하는 판정 함수
"""The image files of fpga/zcu104_demo/four_harts (images.json, images_v2.json) are evidence:
each has an OpenTimestamps stamp (.ots) next to it, taken with the prediction of 2026-11-23,
and the board runs of that day used them. They are not rewritten when a later commit changes
the firmware text they come from. Instead the tests compare the committed words with the words
built now and accept only the differences listed here, each with the commit that made it.

Accepted differences:
- d87dd28e (2026-11-25, 'LEN 0x88' -> '0x00' in SPI_FW of test_su_chip.py, which the core 0
  hart 0 image of four_harts uses): the 'pbwrite LEN' word 0x1088 -> 0x1000. Both values give the
  same rxlen and wlen (0 = 8); 0x88 also set LEN bit 7, the page bit, and the SPI master
  program does not use the page 1 registers.
"""


MISSING = "<missing key>"


def word_diffs(old, new, path=""):
    """Every difference between two image trees, each a hashable tuple:
    (path, index, old, new) for a changed list item that is a plain value, and
    (path, None, repr(old), repr(new)) for any structural or non-item difference: a list of
    another length, a key that is only on one side (shown as MISSING, which is not None/null),
    or a value of another type (1 and true differ, although 1 == True in Python)."""
    out = []
    if type(old) is not type(new):
        out.append((path, None, repr(old), repr(new)))
    elif isinstance(old, dict):
        for k in sorted(set(old) | set(new)):
            a, b = old.get(k, MISSING), new.get(k, MISSING)
            if a is MISSING or b is MISSING:
                out.append((f"{path}/{k}", None, a if a is MISSING else repr(a), b if b is MISSING else repr(b)))
            else:
                out += word_diffs(a, b, f"{path}/{k}")
    elif isinstance(old, list):
        if len(old) != len(new):
            out.append((path, None, f"list of {len(old)}", f"list of {len(new)}"))
        else:
            for i, (a, b) in enumerate(zip(old, new)):
                if type(a) is not type(b) or isinstance(a, (dict, list)):
                    out += word_diffs(a, b, f"{path}[{i}]")
                elif a != b:
                    out.append((path, i, a, b))
    elif old != new:
        out.append((path, None, repr(old), repr(new)))
    return out


def _key(d):
    # type-aware key, so that an allowed (.., 1) does not match a found (.., True)
    return tuple((type(x).__name__, x) for x in d)


def check(old, new, allowed):
    """Compare against the exact accepted list `allowed`, a set of (path, index, old, new).
    Returns (extra, missing): differences not in the list (a changed length, key or type is
    always extra), and listed differences that are not there any more. Both must be empty."""
    diffs = word_diffs(old, new)
    ok = {_key(a) for a in allowed}
    found = {_key(d) for d in diffs}
    return [d for d in diffs if _key(d) not in ok], sorted(a for a in allowed if _key(a) not in found)


def controls():
    """Boundary cases the comparator must refuse; returns the names of those it let pass."""
    cases = {
        "list of another length": ({"w": [1, 2]}, {"w": [1, 2, 3]}),
        "missing key vs null": ({"a": None}, {}),
        "1 vs true": ({"w": [1]}, {"w": [True]}),
        "1 vs true outside a list": ({"a": 1}, {"a": True}),
    }
    bad = []
    for name, (a, b) in cases.items():
        try:
            extra, _ = check(a, b, set())
        except Exception as e:  # a crash is not a diagnosis
            bad.append(f"{name} (raised {type(e).__name__})")
            continue
        if not extra:
            bad.append(name)
    return bad


def stamped(paths):
    """The files among `paths` that have an OpenTimestamps stamp (<file>.ots) next to them.
    FOUR_WRITE must not rewrite these: the stamp would no longer match (write a new name)."""
    import os
    return [p for p in paths if os.path.exists(p + ".ots")]
