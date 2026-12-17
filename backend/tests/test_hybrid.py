"""
Detektimi hibrid OpenCV + model. Përdoret një "model i rremë" me përgjigje të njohura,
që të testohen rregullat e kombinimit pa pasur nevojë për modelin e trajnuar.
"""
from app.damage import detector, model_detector
from app.damage.hybrid import Detection, combine, overlap
from conftest import DEMO

BEFORE, AFTER = DEMO / "para" / "FRONT.jpg", DEMO / "pas" / "FRONT.jpg"


class FakeModel:
    """Thirrja e parë = fotoja e marrjes, e dyta = fotoja e kthimit (siç i thërret detector.analyze)."""

    def __init__(self, before: list[Detection], after: list[Detection]):
        self.answers = [before, after]

    def __call__(self, image):
        return self.answers.pop(0)


def box_of(region, label="scratch", confidence=0.8) -> Detection:
    return Detection(region.x, region.y, region.w, region.h, label, confidence)


def test_model_confirms_an_opencv_region():
    plain = detector.analyze(BEFORE, AFTER)
    first = plain.regions[0]
    result = detector.analyze(BEFORE, AFTER, model=FakeModel([], [box_of(first, "scratch", 0.8)]))
    same = next(r for r in result.regions if overlap(r, first) > 0.9)
    assert same.source == "BOTH"
    assert same.damage_type == "scratch"
    unconfirmed = detector.analyze(BEFORE, AFTER, model=FakeModel([], [])).regions[0]
    assert same.confidence >= first.confidence > unconfirmed.confidence


def test_opencv_region_without_model_support_gets_lower_confidence():
    plain = detector.analyze(BEFORE, AFTER)
    result = detector.analyze(BEFORE, AFTER, model=FakeModel([], []))
    assert len(result.regions) == len(plain.regions)       # nuk fshihet asgjë – vendos njeriu
    assert all(r.source == "OPENCV" for r in result.regions)
    assert result.regions[0].confidence < plain.regions[0].confidence


def test_model_finds_a_new_dent_that_opencv_missed():
    dent = Detection(500, 300, 80, 60, "dent", 0.9)
    result = detector.analyze(BEFORE, BEFORE, model=FakeModel([], [dent]))   # fotot identike: OpenCV s'gjen gjë
    assert len(result.regions) == 1
    region = result.regions[0]
    assert (region.source, region.damage_type, region.severity) == ("MODEL", "dent", "MODERATE")


def test_old_damage_seen_at_pick_up_is_not_charged():
    old_dent = Detection(500, 300, 80, 60, "dent", 0.9)
    shifted = Detection(505, 302, 78, 60, "dent", 0.88)    # i njëjti dëm, pak i zhvendosur
    result = detector.analyze(BEFORE, BEFORE, model=FakeModel([old_dent], [shifted]))
    assert result.regions == []


def test_uncertain_model_only_findings_are_ignored():
    weak = Detection(500, 300, 80, 60, "scratch", 0.4)
    assert detector.analyze(BEFORE, BEFORE, model=FakeModel([], [weak])).regions == []


def test_severe_class_raises_severity():
    region = detector.DamageRegion(x=100, y=100, w=50, h=50, area_percent=0.2, confidence=0.7,
                                   severity="MINOR", estimated_cost=80)
    combined = combine([region], [], [Detection(100, 100, 50, 50, "glass_shatter", 0.7)], 1200 * 800, None)
    assert combined[0].severity == "SEVERE"


def test_without_weights_the_system_uses_only_opencv():
    assert model_detector.detect(None) == []           # DAMAGE_MODEL=off në teste
    assert model_detector.status() == {"enabled": False}


def test_report_says_who_found_each_damage(client, completed_reservation):
    report = client.get(f"/api/reservations/{completed_reservation['id']}/report",
                        headers=completed_reservation["user"]["headers"]).json()
    assert report["damages"] and all(d["detected_by"] == "OPENCV" for d in report["damages"])
