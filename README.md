# Detail Lab

**A local photo upscaler for Windows.** Inspect a roof shingle, a strand of hair, or a line of small text before you upscale the whole frame. Blend Real-ESRGAN with bicubic resizing, then export at **2× or 4×**. After setup, image processing works offline.

[Windows quick start](#windows-quick-start) · [Inside the editor](#inside-the-editor) · [Quality benchmark](#quality-benchmark) · [Export limits](#export-limits)

![Detail Lab editor displaying a mountain cabin, a draggable crop selector, and the export settings panel](docs/editor.jpg)

## Windows quick start

1. Download the repository using **Code → Download ZIP** and extract it to a writable folder.
2. Install 64-bit **Python 3.11 or 3.12** with the Windows Python launcher.
3. Double-click **Setup AI.cmd** to download the upstream Real-ESRGAN Vulkan engine and model. For CPU-only bicubic resizing, skip this step.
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

The **Benchmark** tab shows three recorded comparisons and can rerun them on your device. Each test starts with a 128 × 128 reference, reduces it to 32 × 32 with bicubic filtering, and measures how closely each method reconstructs the original.

| Reference | Bicubic 4× | Real-ESRGAN 4× |
| :---: | :---: | :---: |
| ![Original lettering chart](docs/reference.png) | ![Lettering reconstructed using bicubic resizing](docs/bicubic.png) | ![Lettering reconstructed using Real-ESRGAN](docs/ai.png) |

**Recorded structural similarity (SSIM)** · Higher values indicate closer structural agreement.

| Reference crop | Bicubic | Real-ESRGAN |
| --- | ---: | ---: |
| Portrait | **0.80259** | 0.73106 |
| Rocket launch | **0.85457** | 0.81841 |
| Fine lettering | 0.70688 | **0.80387** |

On the lettering chart, AI scored higher on SSIM while bicubic scored higher on PSNR (18.44 vs. 17.45 dB). The benchmark includes both metrics, aligned crops, and elapsed processing times so you can inspect that trade-off. The recorded timings come from Linux software Vulkan and include engine startup.

## Export limits

| Setting | Maximum input | Maximum output |
| --- | ---: | ---: |
| **2×** | 16 megapixels | 64 megapixels |
| **4×** | 3 megapixels | 48 megapixels |

JPG, PNG and WebP inputs are limited to **24 MiB per file**. PNG output preserves transparency, including partially transparent edges. JPEG uses a white background. Batch ZIPs support up to 2 GB of completed image data.

<details>
<summary><strong>How local processing works</strong></summary>

The Flask app listens on the loopback interface. Pillow handles decoding, orientation, resizing, and export. AI inference uses the upstream Vulkan executable with 128-pixel engine tiles. For a 2× AI export, Detail Lab restores overlapping image regions at 4×, downsamples them with Lanczos, and joins their centers. The final canvas still needs system RAM.

The browser packages completed batch images locally using fflate. The quality benchmark uses NumPy for RGB PSNR and SSIM over valid 7 × 7 windows.

</details>

### Verification

Chromium end-to-end checks covered real-model inference on Linux software Vulkan, cached strength changes, transparent PNGs, a 12 MP bicubic export, batch cancellation, ZIP contents, and the three benchmark cases. Native Windows launch, full-size AI throughput, and peak VRAM on the RTX 3050 Laptop GPU still need hardware measurements.

### Credits

- [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) supplies the pretrained model and Vulkan engine. The setup script downloads the [upstream release](https://github.com/xinntao/Real-ESRGAN/releases/tag/v0.2.5.0).
- The portrait and rocket crops use NASA and SpaceX images distributed with scikit-image 0.25.2. The lettering chart was created for this benchmark. [Image provenance](https://scikit-image.org/docs/stable/api/skimage.data.html)
- The bundled cabin is a generated sample image. ZIP packaging uses fflate. [Bundled license](static/vendor/fflate-LICENSE.txt)
