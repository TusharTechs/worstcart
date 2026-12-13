from worstcart.brief import compile_brief
from worstcart.catalog import SYNTHETIC_CATALOG as C


def by_name(promos):
    return {p.name: p for p in promos}


def test_diwali_brief_reads_three_offers_and_banner():
    promos, spec, reader = compile_brief("DIWALI — up to 50% off! 10% off everything. Flat ₹300 off on orders above ₹999. "
                                         "Socks: 50% off.", C, use_ai=False)
    assert reader == "pattern reader"
    kinds = sorted((p.target, p.method, float(p.value)) for p in promos)
    assert ("order", "fixed", 300.0) in kinds and ("order", "percentage", 10.0) in kinds
    socks = [p for p in promos if p.target_handles == ["sport-socks-3"]]
    assert socks and float(socks[0].value) == 50
    assert float(spec.max_discount_pct) == 50
    assert any(float(p.min_item_subtotal or 0) == 999 for p in promos)


def test_buy_get_brief():
    promos, _, _ = compile_brief("Buy 2 tees or caps, get 1 tote free.", C, use_ai=False)
    bg = [p for p in promos if p.type == "buyget"]
    assert bg and set(bg[0].buy_handles) == {"classic-tee", "canvas-cap"} and bg[0].target_handles == ["tote-bag"]
    assert float(bg[0].value) == 100 and bg[0].buy_min_qty == 2 and bg[0].apply_qty == 1


def test_costs_never_in_prompt():
    from worstcart.brief import catalog_for_prompt
    text = catalog_for_prompt(C)
    assert "210" not in text and "cost" not in text.lower()


def test_reader_fails_safe_instead_of_misreading():
    from worstcart import service
    # two offers on one line: the pattern reader cannot map both, so the sale must not be called safe
    r = service.check(brief="Sitewide 18% off + extra ₹100 off above ₹1,199")
    assert r["reading"]["status"] == "uncertain" and r["reading"]["unread"]
    assert r["verdict"].startswith("NEEDS REVIEW") or r["verdict"] == "VIOLATION"
    r = service.check(brief="Get 25% off on our Zip Hoodie! Discount applies on a maximum of 2 hoodies per order.")
    assert r["reading"]["status"] == "uncertain"


def test_demo_briefs_read_completely():
    import re
    from pathlib import Path
    from worstcart import service
    js = (Path(__file__).resolve().parent.parent / "worstcart" / "web" / "app.js").read_text()
    examples = re.findall(r'"[^"]+": `([^`]+)`', js[:js.index("};")])
    assert len(examples) == 4      # Diwali, Weekend, Careful, Clean
    for b in examples:
        assert service.check(brief=b)["reading"]["status"] == "complete", b
