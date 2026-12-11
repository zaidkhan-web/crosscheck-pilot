<div align="center">

# 🔍 CrossCheck Pilot

### Do LLMs break the links between the database, the API and the UI?

*A pilot study of cross-layer errors in LLM-generated full-stack code*

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![TypeScript](https://img.shields.io/badge/Target-TypeScript-3178C6?logo=typescript&logoColor=white)
![Prisma](https://img.shields.io/badge/Checks-Prisma%20%2B%20tsc-2D3748?logo=prisma&logoColor=white)
![Status](https://img.shields.io/badge/Status-Pilot%20complete-success)

</div>

---

## 💡 The idea in one paragraph

Real features in web applications rarely touch one file. Adding a setting usually means a
**database column**, an **API** change and a **UI** change, and all three have to agree.
LLM coding tools are mostly tested on single functions or single files, so we know little about
how often they break the *links between layers*. This pilot takes real pull requests that
changed several layers, asks LLMs to build the same features, and checks what goes wrong.

It is the preliminary work for my MS research proposal (see [About the author](#-about-the-author)).

---

## 📊 Key results

> **11** real multi-layer pull requests · **2** open-source TypeScript apps · **3** LLMs · **27** attempts

| | |
|---|---|
| ❌ Failed attempts | **8 of 27** |
| 🔗 Failures that broke consistency between layers | **3 of 8** |
| 🙈 Cross-layer error that passed *every* automatic check | **1** |
| 👻 Most common error inside one layer | using a file or function that does not exist (**5**) |

### Per model

| Model | Tasks | Failed | Cross-layer failures |
|---|:---:|:---:|:---:|
| Gemini 3.8 Flash | 11 | 3 | 0 |
| Nemotron 3 Ultra (550B) | 11 | 4 | 2 |
| Gemma 4 31B | 5\* | 1 | 1 |

<sub>\* Gemma could only be run on tasks with shorter prompts because of free-tier rate limits.</sub>

### 🧩 Example: a cross-layer error

In one task (Papermark, *"ignore domains in notifications"*) two models added a new
`ignoredDomains` column to the database, then had the settings page read
`team.ignoredDomains`. But the `Team` type used by the UI is filled by a different API and never
carries that field:

```text
pages/settings/general.tsx
  TS2339: Property 'ignoredDomains' does not exist on type 'Team'.
```

Each layer looks reasonable on its own; the error is in the **link** between them.

In another task (Rallly, *"disable comments by default"*) a model changed the database default
but not the API, which kept returning the old value. That answer **passed every check**:
compilers cannot see this kind of error.

Full numbers: [`results/summary.md`](results/summary.md) ·
per-answer checks: [`results/verify.csv`](results/verify.csv) ·
hand labels: [`results/labels.csv`](results/labels.csv)

---

## ⚙️ How it works

```mermaid
flowchart LR
    A[Mine pull requests<br/>schema + API + UI] --> B[Build tasks<br/>request + old files]
    B --> C[Ask LLMs to<br/>implement the feature]
    C --> D[Apply each answer<br/>to the repository]
    D --> E[Run Prisma +<br/>TypeScript checks]
    E --> F[Label failures<br/>by hand]
    F --> G[Summary]
```

| Step | Command | Output |
|---|---|---|
| 1. Mine candidate changes | `python -m pilot.mine` | `results/candidates.csv` |
| 2. Pick tasks by hand | mark `y` in the `selected` column | |
| 3. Build tasks | `python -m pilot.make_tasks` | `tasks/<id>/` |
| 4. Run LLMs | `python -m pilot.run_llm <provider:model> ...` | `results/runs/` |
| 5. Verify | `python -m pilot.verify` | `results/verify.csv` |
| 6. Label failures | edit `results/labels.csv` (see [`taxonomy.md`](taxonomy.md)) | |
| 7. Summarize | `python -m pilot.summarize` | `results/summary.md` |

**Verification.** For each task the tool checks out the repository, installs dependencies once,
and runs the checks on three versions: the code *before* the change, the *real merged* change,
and each *model's* change. Only errors the change introduced are counted, and each one is tagged
with its layer (schema / api / shared / ui). Tasks where the real merged change itself fails the
checks are excluded automatically.

**Error taxonomy.** Failures are labelled by hand as cross-layer
(`SCHEMA_API_MISMATCH`, `API_UI_MISMATCH`, `CONTRACT_TYPE_BROKEN`, `LAYER_NOT_UPDATED`, …)
or inside one layer (`HALLUCINATED_API`, `SYNTAX_OR_TYPE_LOCAL`, …). See [`taxonomy.md`](taxonomy.md).

---

## 🚀 Run it yourself

Requirements: Python 3.10+, git, Node.js. No extra Python packages.

Set API keys **only in your terminal**, never in a file (PowerShell):

```powershell
$env:GEMINI_API_KEY     = "..."
$env:OPENROUTER_API_KEY = "..."
```

Supported providers: `openai`, `anthropic`, `gemini`, `deepseek`, `qwen`, `openrouter`.

```powershell
python -m pilot.run_llm gemini:gemini-3.8-flash openrouter:nvidia/nemotron-3-ultra-550b-a55b:free
python -m pilot.verify
python -m pilot.summarize
```

Answers are cached, so re-running costs nothing. Installing dependencies for a large monorepo
can take 5–15 minutes the first time.

---

## ⚠️ Limitations

- **Small sample.** 11 tasks and 8 failures: the numbers motivate a study, they do not prove
  anything. No claims of statistical significance.
- **Oracle context.** Models are shown exactly the files the real change edited. Real agents
  must find those files themselves, so this is an easier setting.
- **One attempt per model,** no repair loop.
- **Static checks only.** Logic errors that compile are found only by hand labelling, and only
  one person labelled them so far.
- **Pipeline gaps.** Translation files were not shown to the models, so translation errors in
  one task are not counted against them. Layer detection is based on file paths.
- Two smaller free models (Particle-1, Flint 1.1) were tried and dropped: most of their answers
  tried to run shell commands instead of writing code.

---

## 👤 About the author

**Zaid Khan**, full-stack developer (React, Next.js, Node.js, PostgreSQL, AWS) with 2 years of
experience building AI-powered SaaS platforms. BS Computer Science, University of Swat (2025).

This pilot supports my MS research proposal, **"CrossCheck: Making Large Language Models
Reliable Full-Stack Developers through Cross-Layer Verification and Repair"**, which plans to:

1. study cross-layer errors on a larger scale,
2. release a benchmark of real multi-layer tasks,
3. build cross-layer retrieval for code generation, and
4. build a generate → verify → repair loop that checks the links between layers.

📄 CV / résumé: *available on request* <!-- or link it here: [CV (PDF)](https://...) -->

---

<sub>Tasks are built from <a href="https://github.com/mfts/papermark">Papermark</a> and
<a href="https://github.com/lukevella/rallly">Rallly</a> (both AGPL-3.0). The files under
<code>tasks/</code> are copies of their code, kept under their original licence, with thanks to
their authors.</sub>
