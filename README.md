# 印页 · YinYe PDF

**简体中文** · [English](README.en.md)　｜　英文 PDF → 简体中文 PDF　｜　[MIT 许可证](LICENSE)

印页把英文报纸、杂志和扫描件译成可搜索的中文 PDF。它沿用原页的栏目、标题层级、图注与版线，在原来的文字区域重新安排中文换行、字距和字号。可在本机离线翻译，也可逐次确认后将文字交给 Google Colab 上的翻译模型。

## 一行安装，自动打开本机网页

按系统复制一行到终端。首次需要联网，脚本会自动准备独立的 Python、依赖、字体、OCR 和本机翻译模型。无需预装 Python 或 Git。默认下载的 [混元 HY-MT1.5 7B](https://huggingface.co/tencent/HY-MT1.5-7B-GGUF/blob/main/License.txt) 约 4.62 GB，请先确认模型许可适用于你的用途和地区，建议预留至少 12 GB 磁盘空间。

**Windows x64 · PowerShell**　[查看脚本](install.ps1)

```powershell
irm https://raw.githubusercontent.com/yumingnanzhu/yinye-pdf/main/install.ps1 | iex
```

**Linux x64（glibc）或 Apple 芯片 Mac · 终端**　[查看脚本](install.sh)　实验性支持，尚未在这两个系统上完整实装。

```sh
curl -fsSL https://raw.githubusercontent.com/yumingnanzhu/yinye-pdf/main/install.sh | sh
```

安装完成后，保留终端窗口，在网页上选择 PDF。若浏览器没有弹出，打开终端显示的 `http://127.0.0.1:端口/`。在网页点「退出印页」可结束服务。下载中断时，重新运行相同命令即可续传模型。

**下次打开**　直接使用下表中的本地命令，离线模式无需联网。

| 系统 | 启动命令 |
| --- | --- |
| Windows PowerShell | `& "$HOME\.yinye\start.cmd"` |
| Linux / macOS | `~/.yinye/start` |

<details>
<summary>只用 Colab、加装校译模型或更改安装目录</summary>

在运行上面的安装命令前，先在同一终端设置 `YINYE_MODE`。PowerShell 用 `$env:YINYE_MODE="colab"`，Linux / macOS 用 `export YINYE_MODE=colab`。

| 值 | 安装内容 |
| --- | --- |
| `offline`（默认） | 本机识别、排版与混元翻译，准备完成后可断网使用 |
| `colab` | 本机识别和排版，加装 Colab 客户端，跳过本机翻译模型 |
| `both` | 同时安装默认离线组件和 Colab 客户端 |
| `full` | 在默认离线组件基础上加装约 5.68 GB 的 Qwen 校译模型 |

首次使用 Colab，在安装目录运行 `Colab-Login.cmd`（Windows）或 `./colab-login`（Linux / macOS）登录。安装不会申请 GPU。翻译时须预览并确认发送，可能扣减计算单元。更换模式重装会保留已下载的组件。

默认安装到用户主目录的 `.yinye`。可预设 `YINYE_HOME` 为单独的空目录绝对路径，之后使用该目录中的启动命令。`YINYE_NO_BROWSER=1` 可关闭自动弹出浏览器。用户文件和译稿也在安装目录中，删除前请备份 `data/`、`output/` 和 `proof/`。

</details>

## 整版对照 · 阿波罗 11 号返航特报

[![左为英文原版，右为印页排出的中文。五栏头版包含通栏标题、三张历史照片、分栏报道、图注和飞行日程表。](docs/preview.jpg)](docs/apollo-11.pdf)

**[打开双页 PDF](docs/apollo-11.pdf)**　·　[放大对照图](docs/preview.jpg)

第 1 页是英文，第 2 页是中文。可放大查看月面照片下方的署名、三栏报道的断行和右侧表格的日期，也可以搜索“静海基地”。

这是根据 NASA [任务记录](https://www.nasa.gov/history/apollo-11-mission-overview/)和[时间表](https://www.nasa.gov/wp-content/uploads/static/history/SP-4029/Apollo_11i_Timeline.htm)创作的模拟头版。三张照片由 NASA 提供（AS11-40-5875、S69-39593、AS11-44-6642），参见[图片使用说明](https://www.nasa.gov/nasa-brand-center/images-and-media/)。样例预设英文文字框和中文译文，由印页完成中文排版，用来展示版面保留效果，不衡量 OCR 或机器翻译准确率。

## 它怎么处理一页报纸

- **识别**　优先读取可靠的 PDF 文字层。遇到整版扫描件，按版面区域识别文章。照片、插图中的文字通常保留，图外标题、署名和说明单独处理。
- **翻译**　根据标题、正文、图注等角色组织文字，在可用时带上邻文。支持中途暂停并复用已完成的译文。
- **排版**　中文在原文字框内重新分行。程序检查文字层、缺字、越界、重叠和图片覆盖风险，并尝试为明确匹配的转版文章建立双向链接。
- **校阅**　原文与译文并排查看，按 Ctrl+F 查找，定位疑点、改字或框选漏译区域。保存草稿后点「导出修订」生成新 PDF。

## 从源码手动安装（开发者可选）

使用一行安装的读者可跳过手动配置，直接阅读[使用与导出](#使用与导出)。仓库不含模型权重、用户原件与译稿、私人缓存、凭据、独立字体文件和编译好的程序。下面以 Windows PowerShell 为例。

### 1. 准备环境

本项目在 64 位 Windows 上使用 **Python 3.13（64 位）** 开发和测试。如果已经安装，可以直接使用。需要安装时，请从 [Python 官网](https://www.python.org/downloads/windows/) 选择 Python 3.13 的 Windows 64 位安装程序。

在 PowerShell 中运行下面的命令。看到 `3.13.x 64-bit` 即表示版本和位数符合开发环境，末尾的小版本号可以不同。

```powershell
python -c "import sys, struct; print(sys.version.split()[0], str(struct.calcsize('P') * 8) + '-bit')"
```

如果电脑上装了多个 Python 版本，可以用 `py -3.13` 代替 `python` 来检查版本和创建虚拟环境。已有兼容虚拟环境时可以复用。首次安装依赖和准备模型通常需要联网。

```powershell
git clone https://github.com/yumingnanzhu/yinye-pdf.git
cd yinye-pdf
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
& $py engine/typefaces.py
```

字体脚本先在 `runtime/fonts/` 查找 `NotoSerifSC-VF.ttf` 和 `NotoSansSC-VF.ttf`，再查找 Windows 字体目录。若缺失，请从 [Noto Serif SC](https://fonts.google.com/noto/specimen/Noto+Serif+SC) 和 [Noto Sans SC](https://fonts.google.com/noto/specimen/Noto+Sans+SC) 获取含 `wght` 轴的可变 TTF，按上面的文件名放好后重试。生成四个静态字重可能需要几分钟。

**重建整版样例**　字体准备好后，运行 `& $py tests/demo.py`。脚本从 `docs/apollo-11.pdf` 读取三张原图，离线重建 PDF 和对照图，核对译文、缺字、文字框碰撞和照片像素。无需翻译模型或 Colab。

### 2. 准备识别和翻译组件

新文档的版面分析和 OCR 在本机执行。将每个 Paddle 模型的完整推理目录放在 `models/official_models/` 下。程序也能读取现有的 `%LOCALAPPDATA%\PDFTR\models\official_models` 或 `%USERPROFILE%\.paddlex\official_models`。同一套模型应放在同一个根目录下。

| 用途 | 组件及放置方法 |
| --- | --- |
| 版面与精细识别 | [PP-DocLayoutV3](https://huggingface.co/PaddlePaddle/PP-DocLayoutV3)、[PP-OCRv6_small_det](https://huggingface.co/PaddlePaddle/PP-OCRv6_small_det)、[PP-OCRv6_small_rec](https://huggingface.co/PaddlePaddle/PP-OCRv6_small_rec)。各自同名子目录内应直接包含 `inference.pdiparams` 等文件。 |
| 快速识别，可选 | 同一目录下添加 `PP-OCRv6_tiny_det` 和 `PP-OCRv6_tiny_rec`。 |
| 本机离线翻译 | 解压 [llama.cpp Windows 发行包](https://github.com/ggml-org/llama.cpp/releases) 到 `runtime/llama/`，让 `llama-server.exe` 与其配套 DLL 在一起。将 [混元 HY-MT1.5 7B](https://huggingface.co/tencent/HY-MT1.5-7B-GGUF) 的 Q4_K_M 权重放在 `models/HY-MT1.5-7B-Q4_K_M.gguf`。 |
| 本机二次校译，可选 | 将 [Qwen3.5 9B](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF) 的 Q4_K_M 权重放在 `models/Qwen3.5-9B-Q4_K_M.gguf`。 |
| Colab 翻译，可选 | 无需本机 GGUF 或 llama.cpp。桥接程序使用独立安装并登录的 [Google Colab CLI](https://github.com/googlecolab/google-colab-cli)，在独立 T4 上运行 [混元 Hy-MT3 30B A3B](https://huggingface.co/tencent/Hy-MT3-30B-A3B-GGUF)。测试时使用 CLI 0.8.1。 |

可选云端环境使用 `uv tool install google-colab-cli==0.8.1` 安装，再运行 `colab sessions` 完成登录并确认能读取会话。桥接程序使用 CLI 的 Python 模块，其他版本的接口可能不同。无需在印页中填写密钥。

### 3. 启动和导出

```powershell
& $py -X utf8 -B engine/server.py
```

本机服务只监听 `127.0.0.1`，默认从 18637 端口开始查找空闲端口，自动打开浏览器。点「本机环境」检查组件。也可以运行 `.\engine\build_launcher.ps1` 编译 Windows 启动器 `印页.exe`，后者仍依赖 Python 环境。已有环境可将解释器绝对路径写入本地文件 `runtime/python-path.txt`，启动器优先使用 `.venv`。

## 使用与导出

在「翻译工作台」选择 PDF 和识别精度，再选翻译方式。输出在安装目录的 `output/pdf/`。关掉浏览器标签页不会结束后台任务，要彻底退出请点「退出印页」。

| 模式 | 数据和费用 |
| --- | --- |
| 本机离线，默认 | 备齐依赖后可以断网运行。失败时不会自动转发到云端。 |
| Colab 云端 | 先预览再确认。只发送待译编号、文字类型、原文和短上下文。PDF、图片、坐标和文件名留在本机。识别缓存完整时可跳过本机识别。搜索只过滤预览，不缩小发送范围。 |

Colab 可能扣减计算单元。每轮默认预算 1 个，可设 0.5 至 15 个。模型下载、启动和等待也计时。余额可能延迟，程序的预算控制无法保证账单硬上限。暂停或网络中断后，若未确认释放，请在 Colab 核对运行时。

## 实测与限制

在一份 52 页的扫描报纸上，用相同的识别和分栏结果，从 51 页抽取 102 段，隐藏两路来源并打乱顺序后对照英文评阅。每段按最严重的问题计一次。

| 流程 | 忠实通顺 | 需要润色 | 实质错误 |
| --- | ---: | ---: | ---: |
| 旧本机流程，含部分二次校译 | 28 | 43 | 31 |
| Colab 混元 30B Q4 自动稿 | 39 | 50 | 13 |

**自动输出仍需校阅。** 另一次对 48 页的 185 组文字复核中，通用自动稿有 23 组实质错误，经过 AI 助手逐页校订的版本在评分时有 1 组。校订者也参与了评分。两组实验的样本和流程不同，数据不能相加，也不能当作其他文档的准确率。最终校订稿中的专项改动不会自动套用到新文档。

特别小的字、跨栏接续、图文叠压、专名和数字单位仍可能出错。换行与局部字号会变化。原图可能完整嵌入输出文件，导出不会清除敏感信息。请妥善保管 `data/`、`output/` 和 `proof/`。

## 验证和代码结构

```powershell
& $py -X utf8 -B tests/setup_test.py
& $py -X utf8 -B tests/regression.py
& $py -X utf8 -B tests/cloud_test.py
node tests/ui_flow.cjs
```

测试需要已生成的字体，界面测试还需要 Node.js。它们不会加载翻译模型或申请 Colab 实例。依赖私有样报的用例在公开版中自动跳过。`engine/` 包含识别、翻译和排版引擎，`engine/colab_link/` 负责云端通信，`web/` 包含工作台界面。

## 许可证

印页的原创代码和文档采用 [MIT 许可证](LICENSE)。你可以使用、修改、分发和商业使用这些内容。复制或分发软件的全部或实质性部分时，请保留版权声明和许可声明。

第三方依赖、字体和模型各自的许可条款仍然适用。印页直接使用的 [PyMuPDF](https://github.com/pymupdf/PyMuPDF) 提供 AGPL-3.0 和商业授权两种选择。分发包含 PyMuPDF 的应用或将其部署为网络服务前，请查阅 [Artifex 授权说明](https://artifex.com/licensing)，确认适用的源码提供义务或商业授权要求。
