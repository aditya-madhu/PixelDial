<p align="center"><img src="static/pixeldial.svg" width="78" height="78" alt="PixelDial mountain logo"></p>
<h1 align="center">PixelDial</h1>
<p align="center"><strong>A local image upscaler for Windows</strong><br>
Compare the same detail across two AI models, dial in the strength, and export a photo or a whole batch.</p>
<p align="center"><a href="https://github.com/aditya-madhu/PixelDial/archive/refs/heads/main.zip">Download for Windows</a> · <a href="#first-run-on-windows">Quick start</a> · <a href="#models-and-gpu">Models and GPU</a> · <a href="https://github.com/aditya-madhu/PixelDial/actions/workflows/windows-smoke.yml">Test results</a></p>

![PixelDial editor showing the bundled mountain cabin, the movable detail selector, and export controls](docs/editor.jpg)

## First run on Windows

1. **Extract the ZIP** to a writable folder. Install 64-bit Python **3.11 or 3.12** with the Windows Python launcher.
2. **Run `Setup AI.cmd`** to download the Vulkan engine and bundled models. For CPU-only bicubic resizing, go straight to step 3.
3. **Run `Start.cmd`.** The first launch installs the Python dependencies and opens PixelDial in your browser. Leave the console open while editing. Close it to stop the app.
4. **Try the cabin photo.** Choose **2×**, drag the detail box onto the roof, and click **Preview detail**. Inspect the shingles at **100%**, adjust **AI strength**, then click **Export image**.

**Updating an existing copy?** Close PixelDial and copy the contents of the new project folder into your existing folder, alongside `Start.cmd`. Your installed engine and downloaded models stay available.

### Check an incomplete AI installation

If bicubic resizing works but the bundled AI models are unavailable, open PowerShell in the extracted PixelDial folder and run

```powershell
@(
  'engine/realesrgan-ncnn-vulkan.exe'
  'engine/models/realesrgan-x4plus.bin'
  'engine/models/realesrgan-x4plus-anime.bin'
) | ForEach-Object {
  [pscustomobject]@{ File = $_; Present = Test-Path -LiteralPath $_ -PathType Leaf }
}
```

A `False` result identifies a missing file. Confirm the folder contains `Setup AI.cmd`, then rerun it and check its download messages. Three `True` results confirm file presence only. Use the cabin preview above to check that inference works on your GPU.

## Inside the editor

| What you want to do | Where to start |
| --- | --- |
| Inspect a small detail | Drag the preview box or move it one source pixel at a time with the arrow keys. The crop covers up to 192 × 192 source pixels. |
| Compare before and after | In CPU mode, drag the divider between original pixels and bicubic output. In AI mode, compare bicubic with the AI blend. **AI strength** changes the exported pixels from 0% bicubic to 100% AI. |
| Choose a model visually | Open **Compare two models**. Run any two installed models on the same crop, inspect their times, and select your preferred result. |
| Fit an exact size | Choose **2×**, **4×**, or a target width, height, or longest edge. A 1920 × 1280 photo with a 3840-pixel longest edge becomes 3840 × 2560. |
| Export a folder’s worth of photos | In **Batch**, select or drop multiple files. Cancel active processing, replace a failed input, or retry only failed rows. Download successes individually or in one ZIP. |
| Reuse export settings | Save an **Export preset** for the method, model, strength, size, format and memory mode. Select its name to apply it to the editor or batch. |

## Models and GPU

| Installed by Setup AI | Optional downloads in Manage models |
| --- | --- |
| **Photo** for photographs, **Illustration** for drawings, **Animation** for animation frames | **General v3** for a compact photo model, **General v3 · weak denoise** for lighter noise removal. Each download is about 2.44 MB. |

Under **GPU check**, select a processing device and run **Test my GPU**. On a hybrid laptop, the result helps you identify the active adapter. **Manage models** can test each model on that device and remember a default across launches. Optional model downloads are verified against pinned SHA-256 digests.

**Using a 4 GB GPU?** Try a detail preview with **Low-memory GPU mode**. It starts inference with 64-pixel tiles. When the engine reports an allocation failure, PixelDial retries with smaller tiles down to 32 pixels. A full export also needs system RAM.

## Benchmarks

**For speed**, run **GPU check → Benchmark export** on a 64, 256 or 512 pixel square sample. Download the JSON report or open **Benchmark history** for the last 100 successful timings. Compare runs with the same input size, output scale and memory mode.

**For image quality**, open **Benchmark**. PixelDial downsamples four 128 × 128 reference crops to 32 × 32, restores them with Bicubic, Photo and Illustration, and reports PSNR, SSIM and processing time. Check the lettering below to see where the methods differ.

| Reference | Bicubic 4× | Photo 4× |
| :---: | :---: | :---: |
| ![Original lettering](fixtures/type.png) | ![Bicubic lettering](docs/bicubic.png) | ![AI-restored lettering](docs/ai.png) |

<details>
<summary><strong>Recorded quality scores</strong></summary>

Higher SSIM indicates closer structural agreement with the reference. In this run, bicubic led on the portrait and rocket crops, while Illustration led on lettering and line art.

| Crop | Bicubic | Photo | Illustration |
| --- | ---: | ---: | ---: |
| Portrait | 0.80259 | 0.73106 | 0.64973 |
| Rocket launch | 0.85457 | 0.81841 | 0.81432 |
| Fine lettering | 0.70688 | 0.80387 | 0.83882 |
| Line art | 0.65103 | 0.83353 | 0.83405 |

The recorded run used Linux software Vulkan. Timings include engine startup. The lettering chart scored higher with Photo on SSIM and higher with bicubic on PSNR (18.44 vs. 17.45 dB).

</details>

## Formats and limits

- **Input:** JPG, PNG or WebP, up to 24 MiB and 16 megapixels per file.
- **Output:** PNG preserves transparency. JPEG composites transparent areas onto white.
- **Fixed scales:** 2× supports inputs up to 16 MP and outputs up to 64 MP. At 4×, the limits are 3 MP input and 48 MP output. Custom dimensions preserve aspect ratio and support up to 4× enlargement within the applicable output limit.
- **Batch ZIP:** Up to 2 GB of completed image data. Duplicate filenames receive numbered suffixes.

## Privacy and local storage

The editor connects to a Flask server on your computer’s loopback address. After setup, installed models can process photos offline. AI inference writes temporary images to disk, and the strength slider uses locally cached previews. A forced shutdown can leave temporary files behind. Exports go to your browser’s download location.

Presets, the default model and benchmark history are saved under `%LOCALAPPDATA%\PixelDial`. Benchmark timings use a bundled sample. Initial setup and optional model downloads require internet access.

## Tests and credits

The Windows workflow tests engine setup, first launch and PNG export from an extracted ZIP. Chromium end-to-end tests exercise the editor, model downloads, GPU inference through software Vulkan, target sizes and batch ZIPs. [View automated test runs](https://github.com/aditya-madhu/PixelDial/actions/workflows/windows-smoke.yml)

- AI inference uses [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) and its [Vulkan engine release](https://github.com/xinntao/Real-ESRGAN/releases/tag/v0.2.5.0). Optional models come from the [Upscayl model collection](https://github.com/upscayl/custom-models/tree/4b6d2cfa59c7442af115dfc6e50fd8d7d40b96ef).
- Pillow handles image processing, NumPy computes image metrics, and fflate packages ZIP downloads. [fflate license](static/vendor/fflate-LICENSE.txt)
- The cabin is a generated sample. The portrait and rocket crops use NASA and SpaceX imagery distributed with scikit-image. The lettering and line-art charts were created for this benchmark. [Image credits](https://scikit-image.org/docs/stable/api/skimage.data.html)

## License

PixelDial’s original software is available under the [MIT License](LICENSE). Third-party dependencies, engines, models, and sample imagery retain their respective licenses and notices. See [Tests and credits](#tests-and-credits) for their sources.

To open a local PNG directly after setup, run `.venv\Scripts\python.exe app.py --open-image "C:\Pictures\input.png"` from the PixelDial folder. The editor accepts PNG inputs up to 24 MiB and opens its sample when launched without a file.
