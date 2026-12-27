"""Geometry on supplied coordinates, never on inferred image proportions."""
from __future__ import annotations

from dataclasses import dataclass
from math import acos, asin, atan2, degrees, isfinite, sqrt

Point = tuple[float, float, float]
EPS = 1e-10


def sub(a: Point, b: Point) -> Point:
    return a[0]-b[0], a[1]-b[1], a[2]-b[2]


def dot(a: Point, b: Point) -> float:
    return sum(x*y for x, y in zip(a, b))


def cross(a: Point, b: Point) -> Point:
    x, y, z = a
    p, q, r = b
    return y*r-z*q, z*p-x*r, x*q-y*p


def length(a: Point) -> float:
    return sqrt(dot(a, a))


def scale(a: Point, k: float) -> Point:
    return a[0]*k, a[1]*k, a[2]*k


def unit(a: Point) -> Point:
    n = length(a)
    if not isfinite(n) or n <= EPS:
        raise ValueError("需要非零向量")
    return scale(a, 1/n)


def line_angle(u: Point, v: Point) -> float:
    return degrees(acos(min(1., abs(dot(unit(u), unit(v))))))


def dihedral(a: Point, b: Point, p: Point, q: Point) -> float:
    """Angle P-AB-Q, retaining the two specified half-planes."""
    axis = unit(sub(b, a))
    u, v = (unit(cross(axis, sub(i, a))) for i in (p, q))
    return degrees(acos(min(1., max(-1., dot(u, v)))))


def tetra_volume(a: Point, b: Point, c: Point, d: Point) -> float:
    return abs(dot(cross(sub(b, a), sub(c, a)), sub(d, a)))/6


@dataclass(frozen=True)
class Plane:
    origin: Point
    normal: Point

    @classmethod
    def through(cls, a: Point, b: Point, c: Point) -> Plane:
        return cls(a, unit(cross(sub(b, a), sub(c, a))))

    def signed_distance(self, p: Point) -> float:
        return dot(sub(p, self.origin), self.normal)

    def project(self, p: Point) -> Point:
        return sub(p, scale(self.normal, self.signed_distance(p)))

    def line(self, a: Point, b: Point) -> tuple[str, float]:
        sine = abs(dot(unit(sub(b, a)), self.normal))
        if sine < EPS:
            return ("contained" if abs(self.signed_distance(a)) < EPS else "parallel", 0.)
        return "intersects", degrees(asin(min(1., sine)))

    def section(self, edges: list[tuple[Point, Point]]) -> list[Point]:
        """Convex polyhedra only. Deduplicate intersections before angular sort."""
        hits = []
        for a, b in edges:
            da, db = self.signed_distance(a), self.signed_distance(b)
            candidates = [p for p, d in ((a, da), (b, db)) if abs(d) < EPS]
            if da*db < 0:
                candidates.append(sub(a, scale(sub(a, b), da/(da-db))))
            for p in candidates:
                if all(length(sub(p, q)) > EPS for q in hits):
                    hits.append(p)
        if len(hits) < 3:
            return []
        center = tuple(sum(row)/len(hits) for row in zip(*hits))
        u = unit(sub(hits[0], center))
        v = cross(self.normal, u)
        return sorted(hits, key=lambda p: atan2(dot(sub(p, center), v), dot(sub(p, center), u)))
