from architect_az.roadmap import FEATURES,render
def test_roadmap():
    html=render()
    assert len(FEATURES)==22
    assert html.count('class="road-card"')==len(FEATURES)
    for status in ("Foundation","Integration required","Coming soon"):
        assert status in html
    assert "Print roadmap / PDF" in html
    assert "not live service health" in html
