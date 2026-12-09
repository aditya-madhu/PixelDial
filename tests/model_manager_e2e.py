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
    # A saved CPU preset may outlive the optional AI model it once referenced.
    headers = {"X-PixelDial": page.locator('meta[name="local-token"]').get_attribute("content")}
    preset = dict(name="CPU preset with missing model", mode="bicubic", model="gentle", scale="2", format="png", strength=65)
    assert page.request.post(url + "/presets", headers=headers, data=preset).ok
    page.reload()
    page.get_by_text("Export presets", exact=True).click()
    page.locator("#preset").select_option(preset["name"])
    expect(page.locator("#mode")).to_have_value("bicubic")
    page.locator("#preview").click()
    expect(page.locator("#slider")).to_be_visible()
    expect(page.locator("#beforeTag")).to_have_text("Original")
    expect(page.locator("#blendTag")).to_have_text("Bicubic")
    page.locator("#slider").fill("25")
    assert page.locator("#stage").evaluate("e => e.style.getPropertyValue('--split')") == "25%"
    page.locator("#mode").select_option("ai")
    expect(page.locator("#model")).to_have_value("photo")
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
    photo_result = page.locator('[data-model="photo"] [role=status]')
    expect(photo_result).to_contain_text("128 × 128 px")
    card.get_by_role("button", name="Set as default").click()
    expect(page.locator("#model")).to_have_value("gentle")
    expect(photo_result).to_contain_text("128 × 128 px")
    page.locator("#gpuPanel summary").click()
    page.locator("#device").select_option(index=1)
    expect(photo_result).to_have_text("")
    page.locator("#device").select_option("")
    expect(photo_result).to_contain_text("128 × 128 px")
    page.reload()
    expect(page.locator("#model")).to_have_value("gentle")
    sample = Path(__file__).resolve().parents[1] / "sample.png"
    page.locator("#file").set_input_files(sample)
    with page.expect_download() as result:
        page.locator("#full").click()
    with Image.open(result.value.path()) as image:
        assert image.size == (64, 64) and image.format == "PNG"
    expect(page.locator("#beforeTag")).to_have_text("Bicubic")
    expect(page.locator("#slider")).to_be_visible()
    page.locator("#batchTab").click()
    page.locator("#batchFiles").set_input_files(sample)
    page.locator("#startBatch").click()
    expect(page.locator("#batchStatus")).to_contain_text("1 completed", timeout=120_000)
    with page.expect_download() as result:
        page.locator("#zipBatch").click()
    with zipfile.ZipFile(result.value.path()) as archive:
        assert len(archive.namelist()) == 1 and archive.testzip() is None
        assert Image.open(BytesIO(archive.read(archive.namelist()[0]))).size == (64, 64)
    # Leave the first batch in place to exercise starting a fresh queue.
    page.locator("#editorTab").click()
    page.locator("#lowMemory").check()
    page.locator("#comparePanel summary").click()
    page.locator("#leftModel").select_option("general")
    page.locator("#rightModel").select_option("gentle")
    page.locator("#compareModels").click()
    expect(page.locator("#useRight")).to_be_visible(timeout=120_000)
    expect(page.locator("#beforeTag")).to_contain_text("General v3")
    expect(page.locator("#blendTag")).to_contain_text("weak denoise")
    page.locator("#slider").fill("73")
    expect(page.locator("#before")).to_be_visible()
    page.locator("#useLeft").click()
    expect(page.locator("#model")).to_have_value("general")

    page.locator("#gpuPanel summary").first.click()
    page.locator("#perfSize").select_option("64")
    page.locator("#testPerformance").click()
    expect(page.locator("#perfResult")).to_contain_text("Completed", timeout=120_000)
    page.reload()
    expect(page.locator("#benchHistory")).to_contain_text("64 × 64")
    expect(page.locator("#benchHistory")).to_contain_text("General v3")
    page.locator("#file").set_input_files(sample)
    page.locator("#sizeBy").select_option("longest")
    page.locator("#targetPx").fill("51")
    expect(page.locator("#dimensions")).to_have_text("51 × 51 px")
    with page.expect_download() as custom:
        page.locator("#full").click()
    assert Image.open(custom.value.path()).size == (51, 51)

    page.locator("#mode").select_option("bicubic")
    page.locator("#batchTab").click()
    broken = {"name":"bad.png", "mimeType":"image/png", "buffer":b"bad"}
    good = {"name":"good.png", "mimeType":"image/png", "buffer":sample.read_bytes()}
    page.locator("#batchFiles").set_input_files([good, broken])
    page.locator("#startBatch").click()
    expect(page.locator("#batchStatus")).to_contain_text("1 completed · 1 failed")
    expect(page.locator("#queue li")).to_have_count(2)
    first_url = page.locator("#queue a").first.get_attribute("href")
    page.locator("#queue input").set_input_files(sample)
    page.locator("#retryBatch").click()
    expect(page.locator("#batchStatus")).to_contain_text("2 completed · 0 failed")
    assert page.locator("#queue a").first.get_attribute("href") == first_url
    with page.expect_download() as combined:
        page.locator("#zipBatch").click()
    with zipfile.ZipFile(combined.value.path()) as archive:
        assert len(archive.namelist()) == 2 and archive.testzip() is None
        for name in archive.namelist():
            assert Image.open(BytesIO(archive.read(name))).size == (51, 51)
    assert not errors, errors
    browser.close()
    print("Default persisted after reload, editor PNG and batch ZIP passed.")
