# PixelDial

**A local photo upscaler for Windows.** Inspect a roof shingle, a strand of hair, or a line of small text before you upscale the whole frame. Blend Real-ESRGAN with bicubic resizing, then export at **2× or 4×**. After setup, image processing works offline.

[Windows quick start](#windows-quick-start) · [Inside the editor](#inside-the-editor) · [Quality benchmark](#quality-benchmark) · [Export limits](#export-limits)

![PixelDial editor displaying a mountain cabin, a draggable crop selector, and the export settings panel](docs/editor.jpg)

## Windows quick start

1. Download the repository using **Code → Download ZIP** and extract it to a writable folder.
2. Install 64-bit **Python 3.11 or 3.12** with the Windows Python launcher.
3. Double-click **Setup AI.cmd** to download the upstream Real-ESRGAN Vulkan engine and models. For CPU-only bicubic resizing, skip this step.
4. Double-click **Start.cmd**. On first launch it installs the Python dependencies, then opens the editor in your browser. Close the console window to stop the app.

**First export:** Open the bundled cabin photo, set the scale to **2×**, drag the detail box over the roof, and choose **Preview detail**. Inspect the shingles at **100%**, adjust **AI strength**, then choose **Export image**.

## Inside the editor

| Control | What it does |
| --- | --- |
| **Comparison divider** | Reveals bicubic and blended output on opposite sides of the same image. Moving it only changes the view. |
| **AI strength** | Changes the exported pixels. At 0% you get bicubic, at 100% you get Real-ESRGAN. Adjusting a processed result reuses both cached images. |
| **Detail preview** | Processes a crop of up to 192 × 192 source pixels. Drag to reposition it or use the arrow keys for one-pixel adjustments. |
| **Batch** | Queues photos one at a time. Cancel active AI processing and download completed images individually or together as a ZIP. Duplicate names receive numbered suffixes. |
| **GPU check** | Runs a 32 × 32 sample and checks for a 128 × 128 result. On a hybrid laptop, choose the dedicated GPU and retest. |

## Quality benchmark

The **Benchmark** tab shows four recorded comparisons and can rerun them on your device. Each test starts with a 128 × 128 reference, reduces it to 32 × 32 with bicubic filtering, and measures how closely each method reconstructs the original.

| Reference | Bicubic 4× | Real-ESRGAN 4× |
| :---: | :---: | :---: |
| ![Original lettering chart](docs/reference.png) | ![Lettering reconstructed using bicubic resizing](docs/bicubic.png) | ![Lettering reconstructed using Real-ESRGAN](docs/ai.png) |

**Recorded structural similarity (SSIM)** · Higher values indicate closer structural agreement.

| Reference crop | Bicubic | Photo | Illustration |
| --- | ---: | ---: | ---: |
| Portrait | 0.80259 | 0.73106 | 0.64973 |
| Rocket launch | 0.85457 | 0.81841 | 0.81432 |
| Fine lettering | 0.70688 | 0.80387 | 0.83882 |
| Line art | 0.65103 | 0.83353 | 0.83405 |

On the lettering chart, the Photo model scored higher on SSIM while bicubic scored higher on PSNR (18.44 vs. 17.45 dB). The benchmark includes both metrics, aligned crops, and elapsed processing times so you can inspect that trade-off. The recorded timings come from Linux software Vulkan and include engine startup.

## Export limits

| Setting | Maximum input | Maximum output |
| --- | ---: | ---: |
| **2×** | 16 megapixels | 64 megapixels |
| **4×** | 3 megapixels | 48 megapixels |

JPG, PNG and WebP inputs are limited to **24 MiB per file**. PNG output preserves transparency, including partially transparent edges. JPEG uses a white background. Batch ZIPs support up to 2 GB of completed image data.

<details>
<summary><strong>How local processing works</strong></summary>

The Flask app listens on the loopback interface. Pillow handles decoding, orientation, resizing, and export. AI inference uses the upstream Vulkan executable with 128-pixel engine tiles. For a 2× AI export, PixelDial restores overlapping image regions at 4×, downsamples them with Lanczos, and joins their centers. The final canvas still needs system RAM.

The browser packages completed batch images locally using fflate. The quality benchmark uses NumPy for RGB PSNR and SSIM over valid 7 × 7 windows.

</details>

### Verification

Chromium end-to-end checks covered real-model inference on Linux software Vulkan, cached strength changes, transparent PNGs, a 12 MP bicubic export, batch cancellation, ZIP contents, and the original benchmark cases. The [Windows smoke test](../../actions/workflows/windows-smoke.yml) checks engine installation, first launch, and a PNG export from a fresh checkout. Full-size AI throughput and peak VRAM depend on the GPU and driver.

### Credits

- [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) supplies the pretrained model and Vulkan engine. The setup script downloads the [upstream release](https://github.com/xinntao/Real-ESRGAN/releases/tag/v0.2.5.0).
- The portrait and rocket crops use NASA and SpaceX images distributed with scikit-image 0.25.2. The lettering chart was created for this benchmark. [Image provenance](https://scikit-image.org/docs/stable/api/skimage.data.html)
- The bundled cabin is a generated sample image. ZIP packaging uses fflate. [Bundled license](static/vendor/fflate-LICENSE.txt)

## Models, presets, and export diagnostics

Choose **Photo** for the general Real-ESRGAN x4plus model or **Illustration** for x4plus-anime. The Windows engine package includes both. **Compare models on this detail** runs each model at full strength on the same selected crop. The quality benchmark shows both models alongside the reference and bicubic for all four crops.

In **Export presets**, name the current method, model, scale, format, and strength, then save. Selecting a saved name restores it for the editor and batch queue. Saving an existing name updates it. Presets persist across launches in the local user's PixelDial settings directory.

Single-image processing now supports cancellation. During tiled 2× AI exports the progress bar counts completed tiles and the status identifies the current tile. During a single engine invocation or PNG/JPEG encoding, the app displays the current stage. Cancellation stops active inference and is checked between CPU stages.

Under **GPU check → Benchmark export**, choose a 64, 256, or 512 pixel square input and run the selected model and scale. The report records the operating system, adapter when identified, dimensions, elapsed restoration and PNG encoding/verification time, and completion status. Download the JSON to compare runs on the same hardware. Native RTX 3050 measurements require a run on that laptop.

### Manage models

Open **Manage models** in the editor sidebar. Setup AI installs Photo, Illustration, and Animation. The manager also offers General v3 and General v3 · weak denoise, approximately 2.44 MB each. Both are native 4× NCNN models from the [Upscayl model collection](https://github.com/upscayl/custom-models/tree/4b6d2cfa59c7442af115dfc6e50fd8d7d40b96ef). Downloads are checked against pinned SHA-256 digests before installation. Installed models work offline.

Choose a processing device under **GPU check**, then click **Test on my GPU** on any installed model. Each test processes the same 32 × 32 sample and checks for a 128 × 128 output. Use **Set as default** to select a model for the editor and batch exports and remember it for the next launch. Changing the AI model dropdown for one export leaves that preference intact. For an existing installation, extract the update into the same PixelDial folder with the app closed to keep the installed engine and models.

### Comparing, sizing and retrying exports

- Open **Compare two models**, pick two installed models and preview the same crop. Drag the divider to inspect their outputs and use either result’s button to select that model for the current export. Times include generating and displaying the crop.
- Under **Size by**, choose width, height or longest edge and enter the final pixel length. Each image keeps its aspect ratio, including in a mixed-orientation batch. The editor shows the full output dimensions. Targets support reductions and enlargements up to 4× within the export limits.
- Failed batch rows show the reason and offer **Replace file**. Adjust settings or replace a damaged source, then click **Retry failed**. The combined ZIP includes earlier successes.
- **Benchmark history** remembers the last 100 successful timed exports across restarts. Compare like-sized inputs, scales, devices and memory settings.
- **Low-memory GPU mode** starts AI processing with 64-pixel tiles. A reported allocation failure retries at smaller tile sizes down to 32 pixels. You can cancel an active export, comparison, timed benchmark or batch during the retry.
