"""Run against a fresh, running PixelDial with the bundled engine and a Vulkan device."""
from io import BytesIO
import os
from pathlib import Path
import zipfile

from PIL import Image
from playwright.sync_api import expect, sync_playwright

url = os.environ["PIXELDIAL_SMOKE_URL"]
with sync_playwright() as driver:
    browser = driver.chromium.launch(executable_path=os.getenv("PIXELDIAL_TEST_BROWSER"), args=["--no-sandbox"])
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(120_000)
    page.goto(url)
    page.locator("#modelManager summary").click()
    cards = page.locator(".model-card")
    expect(cards).to_have_count(5)
    for key in ("photo", "illustration", "animation", "general", "gentle"):
        card = page.locator(f'[data-model="{key}"]')
        if key in ("general", "gentle"):
            card.get_by_role("button", name="Download model").click()
            expect(card).to_contain_text("Installed", timeout=120_000)
        card.get_by_role("button", name="Test on my GPU").click()
        expect(card.get_by_role("status")).to_contain_text("128 × 128 px", timeout=120_000)
        print(key, card.get_by_role("status").inner_text(), flush=True)
    card.get_by_role("button", name="Set as default").click()
    expect(page.locator("#model")).to_have_value("gentle")
    page.reload()
    expect(page.locator("#model")).to_have_value("gentle")
    sample = Path(__file__).resolve().parents[1] / "sample.png"
    page.locator("#file").set_input_files(sample)
    with page.expect_download() as result:
        page.locator("#full").click()
    with Image.open(result.value.path()) as image:
        assert image.size == (64, 64) and image.format == "PNG"
    page.locator("#batchTab").click()
    page.locator("#batchFiles").set_input_files(sample)
    page.locator("#startBatch").click()
    expect(page.locator("#batchStatus")).to_contain_text("1 completed", timeout=120_000)
    with page.expect_download() as result:
        page.locator("#zipBatch").click()
    with zipfile.ZipFile(result.value.path()) as archive:
        assert len(archive.namelist()) == 1 and archive.testzip() is None
        assert Image.open(BytesIO(archive.read(archive.namelist()[0]))).size == (64, 64)
    assert not errors, errors
    browser.close()
    print("Default persisted after reload, editor PNG and batch ZIP passed.")
