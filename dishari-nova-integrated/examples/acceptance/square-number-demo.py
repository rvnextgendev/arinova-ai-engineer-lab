import math
from pathlib import Path
from square import square

root = Path.cwd()
assert (root / "square.py").is_file()
assert (root / "test_square.py").is_file()
assert (root / "README.md").is_file()

valid = [(0, 0), (1, 1), (5, 25), (-4, 16),
         (2.5, 6.25), (-1.5, 2.25), (100, 10000),
         (0.1, 0.01)]
for value, expected in valid:
    result = square(value)
    assert type(result) in (int, float), (value, result)
    assert math.isclose(result, expected,
                        rel_tol=1e-9, abs_tol=1e-9), (value, result, expected)

invalid = ["5", None, True, False, [], {}]
for value in invalid:
    try:
        square(value)
    except TypeError:
        pass
    else:
        raise AssertionError(f"Expected TypeError for {value!r}")

print("Independent square contract passed: 14 cases and 3 deliverables")
