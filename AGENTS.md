# AGENTS.md — My AI Ecosystem Project Rules

> **Target Local Workspace:** `D:\Antigravity\Ecosystem of AI Agents`
> **Architecture Basis:** State of AI 2026 (Token Economics · Simple Markdown Memory + Pruning · Graph Stages · Human Guardrails)

## 1. First-Read Context (Low-Token Startup)
When starting a new conversation in this workspace, read these files first instead of scanning everything:
1. `New Rule/HANDOFF.md` (if present) — current project state, active decisions, and exact next actions.
2. `memory/profile.md` — verified student & project facts (KKUIC Year 3 IE, GSA, EnglishScore, 5 core projects).
3. `rules/guardrails.md` & `rules/token-economics.md` — hard safety and cost rules.

## 2. Hard Guardrails
- **Human-in-the-Loop Gate:** NEVER auto-send emails to **Wei yang**, KKUIC faculty, CIWIE staff, or companies, and NEVER auto-post to TikTok/IG/YouTube. Prepare drafts/MP4s only.
- **Zero Fabrication:** Never invent grades, English scores, or projects outside `memory/profile.md`.
- **Memory Pruning:** Review and prune `memory/*.md` every 14 days via `memory/learnings-pruned.md`.

## 3. Running Locally (Windows)
- **Dashboard:** `node server.mjs` → open `http://localhost:4321`
- **MiniCheese 9:16 Video Renderer (with Google AI Studio Fola audio):**
  ```powershell
  .\.venv\Scripts\python.exe studio\render_episode.py studio\episodes\ep01-ai-marketing-trap.json --audio path\to\ep01_fola.wav
  ```
