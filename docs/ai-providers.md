# 🤖 AI providers

Anvil works **without any AI**: the built-in rules generator reads the live page and your requirements and writes a baseline plan offline. An AI provider adds richer, requirement-specific cases. Either way, every case goes through the same quality rules and needs a person's approval before it can run.

## 🔀 Choosing a generator

| Generator | Needs | Good for | Data leaves your machine? |
|---|---|---|---|
| 🧱 Built-in rules (default) | nothing | Page health, 404 handling, console errors, phone layout, slow network, HTTPS, sign-in forms, one traceable case per acceptance criterion | No |
| 🟢 OpenAI | API key | Rich cases from long requirements | Yes, to OpenAI |
| 🟠 Anthropic | API key | Rich cases from long requirements | Yes, to Anthropic |
| 🔷 Azure OpenAI (Microsoft Foundry) | Azure resource, deployment, key | Companies that keep AI traffic inside their Azure tenant; also the choice for teams that asked for "Copilot" (see below) | Yes, to your Azure OpenAI resource |
| ⚡ Groq | API key | Fast responses; **approved models only** | Yes, to Groq |

> 🔐 Before sending client requirements to any provider, check your contract and your company's data rules. The built-in rules generator is the safe default when in doubt.

## 🛠️ Set up a provider

1. **⚙️ Settings → 🤖 AI provider.**
2. Pick the provider and type the **Model ID** (examples below).
3. For Azure: fill **Azure endpoint** (`https://<resource>.openai.azure.com`), **Azure deployment** (your deployment's name) and keep the API version unless your Azure admin says otherwise. Type the underlying model (for example `gpt-4o`) in **Model ID** so the policy can check it.
4. Paste the API key under **🔐 Keys and tokens** and click **Save**. It is encrypted at once.
5. Click **🔌 Test connection**. You should see a ✅ message.

## ✅ Approved models (allow-list)

A model must match its provider's allow-list **and** must not match the deny-list. New models are refused until they are added on purpose in `anvil/ai/policy.py`.

| Provider | Allowed model IDs start with | Examples |
|---|---|---|
| OpenAI | `gpt-`, `o<digit>`, `chatgpt-` | `gpt-4.1`, `o4-mini` |
| Anthropic | `claude-` | `claude-sonnet-4-5` |
| Azure OpenAI | `gpt-`, `o<digit>` (the underlying model) | `gpt-4o` |
| Groq | `openai/gpt-oss-`, `llama-3`, `meta-llama/llama-` | `openai/gpt-oss-120b` |

## 🚫 Denied model families

Blocked for **every** provider, including hosts that serve third-party models, because they come from companies based in China:

| Pattern | Family |
|---|---|
| `qwen` | Qwen (Alibaba Cloud) |
| `kimi`, `moonshot` | Kimi (Moonshot AI) |
| `minimax` | MiniMax |
| `deepseek` | DeepSeek |
| `glm`, `zhipu`, `chatglm` | GLM (Zhipu AI) |
| `baichuan` | Baichuan |
| `ernie`, `wenxin` | ERNIE (Baidu) |
| `doubao`, `seed-oss`, `bytedance` | Doubao / Seed (ByteDance) |
| `hunyuan` | Hunyuan (Tencent) |
| `yi-`, `01-ai` | Yi (01.AI) |
| `internlm` | InternLM (Shanghai AI Laboratory) |
| `bge`, `baai` | BGE embeddings (Beijing Academy of Artificial Intelligence) |
| `step-<n>`, `stepfun` | Step (StepFun) |
| `spark`, `iflytek` | Spark (iFlytek) |

Trying to save one shows the reason in Settings (see the [user guide](user-guide.md)). The same check runs again right before every API call.

> ℹ️ **"Copilot" means Azure OpenAI here.** The earlier prototype offered a "Copilot" provider. The API that name pointed to, GitHub Models, was [retired by GitHub on 30 July 2026](https://github.blog/changelog/2026-07-30-github-models-is-now-retired/): its inference API, model catalog and bring-your-own-key access stopped working for every customer, and GitHub points to Microsoft Foundry instead. So choose **Azure OpenAI (Microsoft Foundry)** in Settings. GitHub Copilot itself has an SDK, but whether its terms allow a server app like this one to use it has not been checked, so it is not offered.

## 🧠 How generation works

```mermaid
flowchart LR
    A[Requirement sources] --> P[Prompt]
    K[Knowledge base: top 4 passages] --> P
    S[Live page accessibility snapshot] --> P
    P --> M[AI model]
    M --> V{Valid step format?}
    V -- no --> R[One repair request] --> V2{Valid now?}
    V2 -- no --> F[Plan marked failed with the reason]
    V2 -- yes --> L
    V -- yes --> L[Quality linter]
    L --> D[Draft / Needs clarification]
    D --> H[Person reviews and approves]
```

The model is told to: use only element names that appear in the page snapshot, never invent test data, never use fixed waits, check the specific error in negative tests, and ask a question (`needs_clarification`) instead of guessing. Code then enforces what can be enforced — the model's word is not trusted.

## 📚 Embeddings for the knowledge base

| Option | Needs | Notes |
|---|---|---|
| Local keyword hashing (default) | nothing | Offline. Matches words and word pairs. |
| OpenAI embeddings | OpenAI API key | `text-embedding-3-small`; matches by meaning |

Each document remembers which method indexed it, so switching later is safe; re-upload documents to re-index them with the new method.

## 💸 Cost and speed tips

- Keep plans focused: one feature or story per plan.
- Lower `ANVIL_MAX_CASES_PER_PLAN` if replies are long.
- Running approved cases never calls the AI — only generation does.
