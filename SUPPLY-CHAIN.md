# 🔐 Supply chain

Forkable-Test-Anvil keeps its dependency list short, pinned and reviewed. **No package, model, embedding, browser library or service from a company based in China is used**, and a CI check fails the build if one appears.

## 📏 The policy

| Rule | Where it is enforced |
|---|---|
| Every installed Python package must be on the allow-list with its publisher and purpose | `supply-chain/policy.json` + `scripts/check_supply_chain.py` (CI, every push) |
| Known China-origin packages and name patterns are denied outright | same |
| Bundled browser files are listed and checked; ECharts is denied | same |
| AI models must match a per-provider allow-list and must not match the deny-list | `anvil/ai/policy.py` (on save in Settings and before every API call) |
| Versions are pinned | `requirements*.txt` |
| AI providers are called over plain HTTPS with `requests` — no vendor SDKs to audit | `anvil/ai/providers.py` |

> ⚖️ **Scope and limits.** The check covers companies, organizations and project owners behind each component. It cannot vet every individual contributor to every open-source project, and it does not screen people by nationality. Re-check this list against your own compliance rules when you add or upgrade anything.

## ✅ Allowed Python packages

Publishers are copied from each package's own metadata.

| Package | Version | Publisher | License | Why |
|---|---|---|---|---|
| Django | 6.1.4 | Django Software Foundation | BSD-3-Clause | Web framework |
| asgiref | 3.14.0 | Django Software Foundation | BSD-3-Clause | Django dependency |
| sqlparse | 0.6.1 | Andi Albrecht | BSD-3-Clause | Django dependency |
| tzdata *(Windows)* | latest | Python Software Foundation | Apache-2.0 | Time zones on Windows |
| cryptography | 51.0.1 | Python Cryptographic Authority | Apache-2.0 OR BSD-3-Clause | Encrypts stored secrets |
| cffi | 2.1.1 | Armin Rigo, Maciej Fijalkowski | MIT-0 | cryptography dependency |
| pycparser | 3.12 | Eli Bendersky | BSD-3-Clause | cffi dependency |
| requests | 2.34.2 | Kenneth Reitz / PSF | Apache-2.0 | Jira, Azure DevOps and AI calls |
| urllib3 | 2.8.1 | Andrey Petrov, Seth Michael Larson | MIT | requests dependency |
| idna | 3.22 | Kim Davies | BSD-3-Clause | requests dependency |
| charset-normalizer | 3.5.3 | Ahmed R. Tahri | MIT | requests dependency |
| certifi | 2026.11.20 | certifi project (Kenneth Reitz) | MPL-2.0 | CA certificates |
| playwright | 1.66.0 | Microsoft Corporation | Apache-2.0 | Browser automation |
| greenlet | 3.5.6 | Alexey Borzenkov, Jason Madden | MIT AND PSF-2.0 | playwright dependency |
| pypdf | 7.4.1 | Mathieu Fenniak / py-pdf | BSD-3-Clause | Reads PDF requirements |
| python-docx | 1.2.0 | Steve Canny | MIT | Reads Word requirements |
| lxml | 6.2.1 | lxml dev team | BSD-3-Clause | python-docx dependency |
| typing_extensions | 4.16.0 | Python typing team | PSF-2.0 | python-docx dependency |
| openpyxl | 3.1.5 | openpyxl project | MIT | Reads Excel requirements |
| et_xmlfile | 2.0.0 | openpyxl project | MIT | openpyxl dependency |
| psycopg / psycopg-binary *(optional)* | 3.3.10 | Daniele Varrazzo | LGPL-3.0-only | PostgreSQL driver |
| pytest *(dev)* | 9.2.0 | pytest-dev | MIT | Test runner |
| pluggy, iniconfig *(dev)* | 1.7.0, 2.3.1 | pytest-dev | MIT | pytest dependencies |
| packaging *(dev)* | 26.4 | PyPA | Apache-2.0 OR BSD-2-Clause | pytest dependency |
| Pygments *(dev)* | 2.21.0 | Pygments team | BSD-2-Clause | pytest dependency |
| colorama *(dev, Windows)* | latest | Jonathan Hartley | BSD-3-Clause | pytest dependency on Windows |
| pytest-django *(dev)* | 4.14.0 | Andreas Pelme | BSD-3-Clause | Django test integration |
| ruff *(dev)* | 0.17.8 | Astral Software Inc. | MIT | Linter and formatter |
| mypy *(dev)* | 2.5.0 | Jukka Lehtosalo / mypy project | MIT | Static type checking |
| mypy_extensions, pathspec *(dev)* | 1.2.0, 1.1.1 | mypy project, Caleb P. Burns | MIT, MPL-2.0 | mypy dependencies |
| ast_serialize, librt *(dev)* | 0.13.1, 0.17.0 | mypyc project | MIT | mypy dependencies (mypyc runtime) |
| django-stubs, django-stubs-ext *(dev)* | 6.1.3 | TypedDjango | MIT | Django type stubs for mypy |
| types-requests, types-PyYAML *(dev)* | 2.33.0.20261030, 6.0.12.20261217 | python/typeshed | Apache-2.0 | Type stubs for mypy |
| PyYAML *(dev)* | 6.0.5 | Kirill Simonov | MIT | pre-commit dependency |
| pytest-cov *(dev)* | 7.1.0 | Marc Schlaich / pytest-dev | MIT | Coverage reporting in pytest |
| coverage *(dev)* | 7.18.0 | Ned Batchelder | Apache-2.0 | pytest-cov dependency |
| pre-commit *(dev)* | 4.7.0 | Anthony Sottile | MIT | Manages local pre-commit hooks |
| cfgv, identify *(dev)* | 3.5.0, 2.6.20 | Anthony Sottile, Chris Kuehl | MIT | pre-commit dependencies |
| nodeenv *(dev)* | 1.12.0 | Eugene Kalinin | BSD-3-Clause | pre-commit dependency |
| virtualenv *(dev)* | 21.19.0 | PyPA | MIT | pre-commit dependency |
| distlib, filelock, platformdirs, python-discovery *(dev)* | 0.4.5, 4.7.0, 4.16.0, 1.9.15 | PyPA / tox-dev | Python-2.0.1, MIT, MIT, MIT | virtualenv dependencies |

Print what is installed in your environment: `python scripts/check_supply_chain.py --report`.

The check covers the packages installed into the environment it runs in (its site-packages, which is
your virtual environment's). A package that is only visible from somewhere else on `sys.path`, such as
a tool pre-installed on a CI runner, did not come from this project's requirements: the check lists it
by name and location as "Not checked" (and as a warning on GitHub Actions) rather than failing on it.

## 🛠️ CI-only tools and GitHub Actions

These run only on GitHub's runners, never in the app. Each is pinned: the actions to a full
commit SHA (Dependabot bumps the SHA and the version comment together), zizmor to an exact
version run with `pipx run`.

| Tool | Version | Publisher | License | Why |
|---|---|---|---|---|
| actions/checkout | v7.0.1 (`3d3c42e`) | GitHub | MIT | Checks out the repository, with `persist-credentials: false` |
| actions/setup-python | v6.3.0 (`ece7cb0`) | GitHub | MIT | Installs Python on the runner |
| zizmor | 1.33.1 | zizmor project (zizmorcore) | MIT | Fails the build on unpinned actions, template injection or leaked credentials in workflows |

## 🌐 Bundled browser files

| File | Package | Publisher | License |
|---|---|---|---|
| `static/vendor/htmx/htmx.min.js` | htmx.org 2.0.11 | Big Sky Software (Carson Gross) | 0BSD |
| `static/vendor/chartjs/chart.umd.min.js` | chart.js 4.6.3 | Chart.js contributors | MIT |

They are served from your own server — pages never load scripts from a CDN.

## 🚫 Denied, and what is used instead

| Denied | Why | Used instead |
|---|---|---|
| Apache ECharts / pyecharts | [Originated at Baidu in 2013](https://news.apache.org/?p=3725) | Chart.js |
| Milvus / pymilvus | [Built by Zilliz, a startup that began in Shanghai](https://techcrunch.com/2022/08/24/zilliz-the-startup-behind-the-milvus-open-source-vector-database-for-ai-applications-raises-60m-and-relocates-to-sf) | Similarity search in Python over the app's own database |
| BGE embeddings / FlagEmbedding | [Created by the Beijing Academy of Artificial Intelligence](https://docs.langchain.com/oss/python/integrations/embeddings/bge_huggingface) | Offline keyword hashing, or OpenAI `text-embedding-3-small` |
| PaddleOCR / PaddlePaddle | [Developed by Baidu's PaddlePaddle team](https://arxiv.org/html/2507.05595v1) | Text extraction with pypdf (no OCR) |
| Valkey | [Tencent was among the companies that forked it from Redis](https://en.wikipedia.org/wiki/Valkey) | No cache/broker needed: the job queue lives in the database |
| Qwen, Kimi and MiniMax models on Groq | [Groq's model list includes Alibaba Cloud's Qwen and Moonshot AI's Kimi](https://console.groq.com/docs/models), and [MiniMax for Enterprise customers](https://console.groq.com/docs/changelog) | Groq allowed only for `openai/gpt-oss-*` and Meta Llama models |
| DeepSeek, GLM/Zhipu, Baichuan, ERNIE, Doubao/Seed, Hunyuan, Yi, InternLM, StepFun, iFlytek Spark models; DashScope, Qianfan, ZhipuAI, ModelScope, Volcano Engine and Tencent Cloud SDKs | China-based companies (widely documented; re-confirm in your own review) | OpenAI, Anthropic, Azure OpenAI |

## ➕ Adding a dependency

1. Find the publisher and license on the package's PyPI page and repository.
2. Confirm the publisher is acceptable under this policy.
3. Add it to `supply-chain/policy.json` (`publisher`, `license`, `why`) and pin it in the right `requirements*.txt`.
4. Run `python scripts/check_supply_chain.py` and the tests.
5. Mention the review in the pull request.
