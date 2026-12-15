"""Title-level keyword rules used to pre-screen the law codebook subclass review.

A record whose current subclass is confirmed by a strong title rule is marked
'rule-confirmed'; every other record is reviewed individually (subclass_review.csv).
"""
import re

TITLE_RULES = [
    ("A1", r"\bturn(s|ing)?\b(?!pike)|u-turn"),
    ("A2", r"through traffic|local traffic|residential (street|district)s? .*restrict|closed to through"),
    ("A3", r"one-way|rotary|roundabout|circulation|direction of traffic"),
    ("A4", r"\bpermit|exemption|special use"),
    ("A5", r"truck|weight|oversize|overweight|size and weight|commercial vehicle|hazardous material|axle|length|width|height|vehicle restriction|load limit|tonnage|bus(es)?\b|heavy vehicle"),
    ("B1", r"clos(e|ure|ing)|barricade|vacat|abandon|diverter|obstruct"),
    ("B2", r"speed (hump|bump|table|cushion)|traffic calming"),
    ("B4", r"roundabout|traffic circle|intersection design"),
    ("B5", r"bicycle lane|bike lane|bus lane|transit lane|pedestrian mall|shared street"),
    ("C1", r"signal"),
    ("C2", r"stop sign|yield|stop and yield|through highway|right[- ]of[- ]way at intersection|preferential"),
    ("C3", r"ramp meter"),
    ("C4", r"speed|school zone|work zone"),
    ("C5", r"lane|hov|high[- ]occupancy|reversible|shoulder"),
    ("D1", r"congestion pric|cordon|central business district toll"),
    ("D2", r"toll|turnpike|tollway"),
    ("D3", r"dynamic pric|variable pric|mileage-based|road usage charge|per-mile"),
    ("D4", r"vehicle-differentiated|registration fee by weight"),
    ("D5", r"permit fee|access fee"),
    ("D6", r"parking"),
    ("E2", r"traffic[- ]control device|obedience|uniform (system|manual)|mutcd|sign(s|ing)?\b|marking"),
    ("E3", r"routing software|navigation|route guidance|routing"),
    ("F3", r"traffic (study|impact|analysis|count)|monitor"),
    ("F4", r"plan(ning)?\b|transportation improvement program|metropolitan|corridor"),
    ("F5", r"demand management|trip reduction|commute|rideshar|carpool|vanpool"),
    ("F6", r"traveler information|511|motorist information"),
    ("F7", r"subdivision|development|access management|driveway|plat"),
]
TITLE_RES = [(c, re.compile(p, re.I)) for c, p in TITLE_RULES]


def title_codes(title: str) -> list[str]:
    return [c for c, rx in TITLE_RES if rx.search(title or "")]
