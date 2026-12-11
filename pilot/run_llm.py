"""Ask one or more LLMs to implement every task.

    python -m pilot.run_llm openai:gpt-4.1-mini deepseek:deepseek-chat
    python -m pilot.run_llm gemini:gemini-2.5-flash --tasks umami-1234 rallly-567

Model spec is provider:model. Providers and the environment variable each needs:
  openai     OPENAI_API_KEY
  anthropic  ANTHROPIC_API_KEY
  gemini     GEMINI_API_KEY
  deepseek   DEEPSEEK_API_KEY
  qwen       DASHSCOPE_API_KEY   (Alibaba Cloud Model Studio, OpenAI-compatible)
  openrouter OPENROUTER_API_KEY  (many models, e.g. openrouter:qwen/qwen3-coder:free)

Pilot simplification ("oracle context"): the model sees the files the human
changed, as they were before the change, plus the paths of files the human
created. Responses are cached: a task/model pair that already has a response
is skipped, so you only pay once. Delete the folder to re-run it.
"""
import argparse
import json
import os
import re
import time
import urllib.error
import urllib.request

from .common import RESULTS_DIR, TASKS_DIR

RUNS = RESULTS_DIR / "runs"

SYSTEM = (
    "You are an experienced full-stack TypeScript developer working in an existing web application. "
    "Implement the requested feature completely: update every layer that needs it (database schema and "
    "migrations, server/API code, shared types and validation, UI). Keep the existing code style. "
    "Do not explain. Output ONLY complete new file contents, each in exactly this format:\n"
    "=== FILE: <path> ===\n<entire file content>\n=== END FILE ===\n"
    "Output every file you change or create, in full. To delete a file, output\n"
    "=== DELETE: <path> ===\n"
)

OPENAI_COMPAT = {
    "openai": ("https://api.openai.com/v1/chat/completions", "OPENAI_API_KEY"),
    "deepseek": ("https://api.deepseek.com/chat/completions", "DEEPSEEK_API_KEY"),
    "qwen": ("https://dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions", "DASHSCOPE_API_KEY"),
    "openrouter": ("https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_API_KEY"),
}


def build_prompt(task):
    tdir = TASKS_DIR / task["id"]
    parts = [f"# Feature request\n\n{task['request']}\n",
             "# Relevant existing files\n"]
    for f in task["files"]:
        p = tdir / "context" / f
        if p.exists():
            parts.append(f"=== FILE: {f} ===\n{p.read_text(encoding='utf8')}\n=== END FILE ===\n")
    if task["new_files"]:
        parts.append("# Files that may need to be created\n" + "\n".join(task["new_files"]) + "\n")
    parts.append("Implement the feature now.")
    return "\n".join(parts)


def post(url, headers, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", **headers})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:500]
            if e.code in (429, 500, 502, 503, 529) and attempt < 3:
                time.sleep(20 * (attempt + 1))
                continue
            raise RuntimeError(f"HTTP {e.code}: {msg}")


def key(var):
    v = os.environ.get(var)
    if not v:
        raise RuntimeError(f"{var} is not set")
    return v


def call(spec, prompt):
    """Return (text, usage dict)."""
    provider, model = spec.split(":", 1)
    if provider in OPENAI_COMPAT:
        url, var = OPENAI_COMPAT[provider]
        d = post(url, {"Authorization": f"Bearer {key(var)}"},
                 {"model": model, "messages": [{"role": "system", "content": SYSTEM},
                                               {"role": "user", "content": prompt}]})
        return d["choices"][0]["message"]["content"], d.get("usage", {})
    if provider == "anthropic":
        d = post("https://api.anthropic.com/v1/messages",
                 {"x-api-key": key("ANTHROPIC_API_KEY"), "anthropic-version": "2023-06-01"},
                 {"model": model, "max_tokens": 32000, "system": SYSTEM,
                  "messages": [{"role": "user", "content": prompt}]})
        return "".join(b.get("text", "") for b in d["content"]), d.get("usage", {})
    if provider == "gemini":
        body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}]}
        if model.startswith("gemma"):   # Gemma has no separate system instruction
            body["contents"][0]["parts"][0]["text"] = SYSTEM + "\n\n" + prompt
        else:
            body["systemInstruction"] = {"parts": [{"text": SYSTEM}]}
        d = post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                 {"x-goog-api-key": key("GEMINI_API_KEY")}, body)
        text = "".join(p.get("text", "") for p in d["candidates"][0]["content"]["parts"]
                       if not p.get("thought"))   # drop reasoning parts
        return text, d.get("usageMetadata", {})
    raise RuntimeError(f"unknown provider {provider!r}")


# A header quoted in backticks (a model "thinking aloud") is not a file, and a block may not
# contain another header, so stray mentions before the real answer are skipped.
FILE_RX = re.compile(r"(?<!`)=== FILE: ([^\n`]+?) ===\r?\n((?:(?!=== FILE: ).)*?)\r?\n=== END FILE ===", re.S)
DEL_RX = re.compile(r"=== DELETE: (.+?) ===")


def parse(text):
    files = {m.group(1).strip(): m.group(2) for m in FILE_RX.finditer(text)}
    # strip a markdown fence the model may have put inside the block
    for k, v in files.items():
        files[k] = re.sub(r"^```\w*\n|\n```\s*$", "", v)
    return files, [m.group(1).strip() for m in DEL_RX.finditer(text)]


def slug(spec):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", spec)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("models", nargs="+", help="provider:model")
    ap.add_argument("--tasks", nargs="*", help="task ids (default: all)")
    a = ap.parse_args()
    tasks = sorted(p.name for p in TASKS_DIR.iterdir() if (p / "task.json").exists())
    if a.tasks:
        tasks = [t for t in tasks if t in a.tasks]
    for tid in tasks:
        task = json.loads((TASKS_DIR / tid / "task.json").read_text(encoding="utf8"))
        prompt = build_prompt(task)
        for spec in a.models:
            out = RUNS / tid / slug(spec)
            if (out / "response.md").exists():
                print(f"{tid} / {spec}: cached")
                continue
            print(f"{tid} / {spec}: calling ...", flush=True)
            t0 = time.time()
            try:
                text, usage = call(spec, prompt)
            except Exception as e:
                print(f"  failed: {e}")
                continue
            files, deleted = parse(text)
            out.mkdir(parents=True, exist_ok=True)
            (out / "prompt.md").write_text(prompt, encoding="utf8")
            (out / "response.md").write_text(text, encoding="utf8")
            (out / "meta.json").write_text(json.dumps({
                "task": tid, "model": spec, "seconds": round(time.time() - t0, 1), "usage": usage,
                "files": sorted(files), "deleted": deleted}, indent=2), encoding="utf8")
            print(f"  {len(files)} files, {len(deleted)} deletions, {time.time() - t0:.0f}s")
    print("\nNext: python -m pilot.verify")


if __name__ == "__main__":
    main()
