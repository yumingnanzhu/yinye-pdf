# YinYe PDF · 印页

[简体中文](README.md) · **English**　｜　English PDF → Simplified Chinese PDF　｜　[MIT License](LICENSE)

YinYe translates newspapers, magazines and scanned articles into searchable Chinese PDFs. It places Chinese text back into the original columns, adjusts line breaks and spacing, and preserves photographs and illustrations. Translation can run offline on your computer or, with explicit confirmation, on Google Colab.

## Install and open the local web app with one command

Paste one command into your terminal. The first run needs internet access. It sets up a private Python environment, dependencies, fonts, OCR and offline translation. No existing Python or Git installation is required. The default [HY-MT1.5 7B model](https://huggingface.co/tencent/HY-MT1.5-7B-GGUF/blob/main/License.txt) is about 4.62 GB. Check its license and regional restrictions before downloading. Allow at least 12 GB of free disk space.

**Windows x64 · PowerShell**　[Review the script](install.ps1)

```powershell
irm https://raw.githubusercontent.com/yumingnanzhu/yinye-pdf/main/install.ps1 | iex
```

**Linux x64 (glibc) or Apple silicon Mac · Terminal**　[Review the script](install.sh)　Experimental. Full installation on these systems has yet to be tested.

```sh
curl -fsSL https://raw.githubusercontent.com/yumingnanzhu/yinye-pdf/main/install.sh | sh
```

Keep the terminal open and select a PDF in the browser. If the browser doesn't open, use the `http://127.0.0.1:port/` address printed in the terminal. Select **退出印页** to stop the server. If a model download is interrupted, run the same command again to resume.

**Start again** with the local command below. Offline mode works without an internet connection after setup.

| System | Start command |
| --- | --- |
| Windows PowerShell | `& "$HOME\.yinye\start.cmd"` |
| Linux / macOS | `~/.yinye/start` |

<details>
<summary>Colab, optional revision model and custom install location</summary>

Set `YINYE_MODE` in the same terminal before running the install command. Use `$env:YINYE_MODE="colab"` in PowerShell or `export YINYE_MODE=colab` on Linux / macOS.

| Value | Components |
| --- | --- |
| `offline` (default) | Local OCR, layout and HY-MT translation |
| `colab` | Local OCR and layout, plus the Colab client. Skips local translation weights |
| `both` | Default offline components and the Colab client |
| `full` | Default offline components and the optional Qwen revision model (another 5.68 GB) |

For Colab, sign in once by running `Colab-Login.cmd` on Windows or `./colab-login` on Linux / macOS from the installation folder. Setup never allocates a GPU. Cloud translation requires a preview and confirmation and may consume compute units. Changing modes preserves existing components.

The default folder is `.yinye` in your home directory. Set `YINYE_HOME` to the absolute path of a dedicated empty folder to use another location. Use the start command in that folder for subsequent launches. Set `YINYE_NO_BROWSER=1` to disable automatic browser launch. Back up `data/`, `output/` and `proof/` before removing the installation folder.

</details>

## Full front page · Apollo 11 returns home

[![English on the left, Chinese on the right. A five-column front page with a banner headline, three historical photographs, news stories, captions and a flight log.](docs/preview.jpg)](docs/apollo-11.pdf)

**[Open the two-page PDF](docs/apollo-11.pdf)**　·　[Enlarge the comparison](docs/preview.jpg)

Page 1 is in English and page 2 is in Chinese. Zoom in to compare the photo credits, the three-column science story and the dates in the flight log. Search for “静海基地” on the Chinese page.

This original mock front page draws on NASA’s [mission overview](https://www.nasa.gov/history/apollo-11-mission-overview/) and [timeline](https://www.nasa.gov/wp-content/uploads/static/history/SP-4029/Apollo_11i_Timeline.htm). Photographs courtesy of NASA (AS11-40-5875, S69-39593 and AS11-44-6642). See the [media guidelines](https://www.nasa.gov/nasa-brand-center/images-and-media/). YinYe typeset the Chinese page from preset source boxes and translations. The sample demonstrates layout preservation and does not measure OCR or translation accuracy.

## How it handles a newspaper page

- **Read the page.** Use the PDF text layer where reliable, then apply layout detection and OCR as needed. A full-page scan can contain articles. Text inside photos or illustrations is generally preserved, while captions and credits outside them are handled separately.
- **Translate in context.** Identify headlines, body text and captions. Include nearby text when available. Pause a job and reuse completed translations when resuming.
- **Fit and check.** Reflow Chinese within the original text regions. Check text readback, missing glyphs, page bounds, overlaps and possible image intrusion. Add two-way links when the continuation of an article can be matched across pages.
- **Review.** Compare the original and translation side by side. Use Ctrl+F to find a passage, edit text or draw a box around a missed region. Save the draft and export the revised PDF.

## Optional manual setup for developers

After one-command setup, skip to [Using the workbench](#using-the-workbench). The repository excludes model weights, users’ documents and translations, private caches, credentials, standalone font files and compiled programs. The interface is in Simplified Chinese. These manual steps use Windows PowerShell.

### 1. Set up Python and fonts

YinYe was developed and tested with **Python 3.13 (64-bit)** on 64-bit Windows. If you already have this version, you can use it directly. Otherwise, download the Windows 64-bit installer for Python 3.13 from [python.org](https://www.python.org/downloads/windows/).

Run this command in PowerShell to check your installation. You should see `3.13.x 64-bit`. The patch number can vary.

```powershell
python -c "import sys, struct; print(sys.version.split()[0], str(struct.calcsize('P') * 8) + '-bit')"
```

If you have multiple Python versions installed, you can use `py -3.13` in place of `python` to check the version and create the virtual environment. You can also reuse a compatible virtual environment.

```powershell
git clone https://github.com/yumingnanzhu/yinye-pdf.git
cd yinye-pdf
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
& $py engine/typefaces.py
```

The font builder looks for `NotoSerifSC-VF.ttf` and `NotoSansSC-VF.ttf` in `runtime/fonts/`, then in the Windows Fonts directory. If missing, download variable TTFs with a `wght` axis from [Noto Serif SC](https://fonts.google.com/noto/specimen/Noto+Serif+SC) and [Noto Sans SC](https://fonts.google.com/noto/specimen/Noto+Sans+SC). Place them under the filenames above and rerun the script. Generating the four static weights can take a few minutes.

**Rebuild the sample.** Once the fonts are ready, run `& $py tests/demo.py`. The script reuses the three photos embedded in `docs/apollo-11.pdf`, rebuilds both files offline and checks text readback, glyphs, collisions and photo pixels. No translation models or Colab account are needed.

### 2. Choose components

Layout detection and OCR for new documents run locally. Put each complete Paddle inference directory under `models/official_models/`. Existing installations under `%LOCALAPPDATA%\PDFTR\models\official_models` or `%USERPROFILE%\.paddlex\official_models` are also detected. Keep the entire set under one root.

| Purpose | Files and locations |
| --- | --- |
| Layout and detailed OCR | [PP-DocLayoutV3](https://huggingface.co/PaddlePaddle/PP-DocLayoutV3), [PP-OCRv6_small_det](https://huggingface.co/PaddlePaddle/PP-OCRv6_small_det) and [PP-OCRv6_small_rec](https://huggingface.co/PaddlePaddle/PP-OCRv6_small_rec). Each directory should use its model name and contain `inference.pdiparams` alongside its configuration files. |
| Fast OCR, optional | Add `PP-OCRv6_tiny_det` and `PP-OCRv6_tiny_rec` under the same root. |
| Offline translation | Extract a [Windows build of llama.cpp](https://github.com/ggml-org/llama.cpp/releases) to `runtime/llama/`. Keep `llama-server.exe` with its DLLs. Place the Q4_K_M weights for [HY-MT1.5 7B](https://huggingface.co/tencent/HY-MT1.5-7B-GGUF) at `models/HY-MT1.5-7B-Q4_K_M.gguf`. |
| Local second pass, optional | Place the Q4_K_M weights for [Qwen3.5 9B](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF) at `models/Qwen3.5-9B-Q4_K_M.gguf`. |
| Colab translation, optional | No local GGUF or llama.cpp required. The bridge uses an authenticated [Google Colab CLI](https://github.com/googlecolab/google-colab-cli) environment and runs [Hy-MT3 30B A3B](https://huggingface.co/tencent/Hy-MT3-30B-A3B-GGUF) on a dedicated T4. Tested with CLI 0.8.1. |

For Colab, install with `uv tool install google-colab-cli==0.8.1`, then run `colab sessions` to sign in and verify session access. The bridge uses the CLI's Python modules, which can change between versions. Do not paste credentials into YinYe.

### 3. Start the workbench

```powershell
& $py -X utf8 -B engine/server.py
```

The service binds to `127.0.0.1`, looks for a free port starting at 18637 and opens your browser. Check **本机环境** (local environment) for missing components. Optionally, run `.\engine\build_launcher.ps1` to compile the Windows launcher `印页.exe`. It still needs Python. To reuse an existing interpreter, write its absolute path to the local file `runtime/python-path.txt`. The launcher checks `.venv` first.

## Using the workbench

Open **翻译工作台** (workbench), choose a PDF and select an OCR mode. Output goes to `output/pdf/` under the installation folder. Open **对照校阅** to compare the pages, **校订文字** to edit and **导出修订** to export changes. Closing the tab leaves background jobs running. Select **退出印页** to exit.

| Mode | Data and costs |
| --- | --- |
| 本机离线 · Offline, default | Runs without a network after setup. A local failure never triggers a cloud submission. |
| Colab 云端 · Cloud | Preview and confirm before sending. Only segment IDs, roles, text and short context are sent. PDFs, images, coordinates and filenames stay local. Complete OCR caches can bypass local recognition. Filtering the preview does not narrow the submission. |

Colab can consume compute units. The default budget per run is 1 unit, adjustable from 0.5 to 15. Download, startup and idle time count toward usage. Delayed balance updates mean the application cannot enforce a hard billing cap. If release is unconfirmed after a pause or interruption, check the runtime in Colab.

## Evaluation and limits

One 52-page scanned newspaper supplied 102 passages from 51 pages. Both workflows used the same recognition and layout inputs. The reviewer saw the English passage and two anonymized translations in randomized order. Each passage received one rating based on its most serious issue.

| Workflow | Faithful and fluent | Needs editing | Substantive error |
| --- | ---: | ---: | ---: |
| Earlier local pipeline, including selective second passes | 28 | 43 | 31 |
| Colab Hy-MT3 30B Q4 automatic draft | 39 | 50 | 13 |

**Automatic drafts still need review.** A separate comparison covered 185 passages from 48 pages. The general-purpose automatic draft contained 23 substantive errors. A version edited page by page by an AI assistant contained one at scoring time. The same assistant also reviewed the results. These experiments used different samples and workflows. Their counts cannot be pooled or treated as accuracy estimates for other documents. Edits made for the test issue do not carry over to new publications.

Small type, interrupted columns, text over artwork, proper names and units remain difficult. Line breaks and font sizes can change. The PDF may still contain complete original images. Treat the export and the local `data/`, `output/` and `proof/` directories as sensitive.

## Testing and source layout

```powershell
& $py -X utf8 -B tests/setup_test.py
& $py -X utf8 -B tests/regression.py
& $py -X utf8 -B tests/cloud_test.py
node tests/ui_flow.cjs
```

Generate the fonts before testing. The UI test also requires Node.js. These checks do not start translation models or allocate Colab runtimes. Tests requiring the private newspaper fixtures are skipped in a public checkout.

`engine/` contains the recognition, translation and typesetting pipeline. `engine/colab_link/` manages cloud communication. `web/` contains the workbench.

## License

YinYe's original code and documentation are available under the [MIT License](LICENSE). You may use, modify, distribute and sell them. Include the copyright and permission notices in all copies or substantial portions of the software.

Third-party dependencies, fonts and models retain their own licenses. YinYe directly uses [PyMuPDF](https://github.com/pymupdf/PyMuPDF), which is available under AGPL-3.0 or a commercial license. Before distributing an application that includes PyMuPDF or deploying it as a network service, check [Artifex's licensing guidance](https://artifex.com/licensing) for applicable source disclosure obligations or commercial licensing requirements.
