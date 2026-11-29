import math


def clamp(x):
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def lerp(a, b, t):
    return a + (b - a) * t


def out_cubic(t):
    t = clamp(t)
    return 1 - (1 - t) ** 3


def out_back(t, s=1.70158):
    t = clamp(t) - 1
    return t * t * ((s + 1) * t + s) + 1


def bump(t):
    """0 -> 1 -> 0 mulus, untuk efek lompat kecil."""
    return math.sin(clamp(t) * math.pi)
