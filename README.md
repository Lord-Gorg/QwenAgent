# Local Autonomous Windows AI Assistant (Qwen + CrewAI)

**Local Autonomous Windows AI Assistant** is a privacy-first multimodal AI workstation for Windows. It combines ultra-fast screen vision (Set-of-Mark + OCR), multi-agent task delegation, self-evolving Python skills, hybrid cloud-to-local orchestration with continuous knowledge & workflow distillation, and an isolated smart-speaker voice daemon.

## System & Architecture Overview

* **System Requirements:**
  * **OS:** Windows 10/11 (x64)
  * **Python:** `3.11` or `3.12` (strictly `< 3.13` for CrewAI/PyTorch compatibility)
  * **GPU (Minimum / Target):** NVIDIA RTX GPU with **8GB+ VRAM** (e.g., RTX 4060 Laptop / RTX 3060) with CUDA support. *Note: On Windows 11, WDDM driver overhead reserves ~1.7GB VRAM, leaving ~6.3GB usable for Ollama. On laptops with MUX Switch, enable Hybrid/Optimized GPU mode so Windows UI runs on iGPU.*
  * **CPU & RAM:** Multi-core CPU (Ryzen 7 / Core i7+) and **16GB+ System RAM**
* **Inference Backend:** Local Ollama server at `http://localhost:11434` (OpenAI-compatible endpoint: `http://localhost:11434/v1`, `api_key="ollama"`).
* **Core Models (6.3GB Usable VRAM Budget):**
  * `qwen2.5vl:7b` (~6.0 GB VRAM) — Primary multimodal vision-language model (GUI analysis, orchestration, general chat; fits 100% in GPU VRAM).
  * `qwen2.5-coder:7b` (~4.7 GB VRAM) — Specialized coding sub-agent (script generation, debugging, dynamic skill creation, and VS Code Zoo Code integration).
  * `UI-TARS-7B` (~4.7 GB VRAM, GGUF via Ollama) — Specialized GUI grounding sniper for icon-only visual targets without text labels.
* **Core Architectural Invariants (Mandatory for AI/Developers):**
  1. **Privacy & Configurable Cloud Vision Toggle:** All screen captures, OCR, STT, TTS, and RAG operations execute locally by default. In Step 7, an explicit UI toggle (`ALLOW_CLOUD_VISION = False` by default) controls whether screenshots are sent to the cloud teacher model for direct GUI control/mentoring or strictly processed locally via `qwen2.5vl:7b`.
  2. **VRAM Ceiling Enforcement:** Do not load models larger than `6.2GB` simultaneously; rely on Ollama's automatic model swapping between `qwen2.5vl:7b`, `qwen2.5-coder:7b`, and `UI-TARS-7B`.
  3. **Human-in-the-Loop (HITL) Safety:** A boolean guard (`REQUIRE_APPROVAL = True`) must intercept all physical GUI mutations, browser navigation, window closures, file deletions, and newly generated Python skills before execution.
  4. **Interactive Deadlock Fallback:** If the agent fails to locate a target UI element, encounters unknown local abbreviations, or repeats a failed action twice, it must pause execution and invoke `@tool ask_user_for_help(problem_description: str)` to request human guidance.
  5. **Self-Updating Glossary & Workflow Playbooks (Cloud Teacher Distillation):** Unknown local terms, app aliases (`word -> winword`), and step-by-step UI operating instructions (e.g., how to launch and navigate Microsoft Word) are persisted into `knowledge/glossary.md` and `knowledge/playbooks.md` via `@tool save_knowledge`—either from user answers offline (Step 3) or automatically distilled by the cloud teacher model when online (Step 7) so the local model learns how to operate software autonomously.
  6. **Sliding Window Context Management:** To prevent context bloat and hallucinations in 7B/8B models, only the global goal, the last `2–3` execution log entries, and the latest single screenshot are passed per step.
  7. **Concurrency & Audio Mutex (`agent.lock`):** When the Web UI or GUI Agent is actively executing a task, a lock state (`agent.lock`) must be active. If triggered by Wake Word during this state, the background smart-speaker daemon (`voice_daemon.py`) must not interrupt the cursor or VRAM, replying via external speaker TTS: *"Секунду, я сейчас занят задачей на экране"*.
  8. **Windows DPI & Coordinate Scaling:** Process DPI awareness must be forced (`ctypes.windll.shcore.SetProcessDpiAwareness(2)`) **strictly before** importing `pyautogui`.

---

## Current Repository Structure

* `D:\projects\QwenAgent\`
  * `.gitignore` — Excludes `venv/`, `__pycache__/`, `*.pyc`, `logs/`, `.env`, `*.lock`
  * `requirements.txt` — Pinned dependencies (`crewai`, `litellm`, `pyautogui`, `pillow`, `openai`, `pyperclip`, `uiautomation`, `rapidocr_onnxruntime`)
  * `task.txt` — Plain-text input task file for console execution
  * `logs/` — Auto-created directory for timestamped execution reports and Set-of-Mark debug captures
  * `src/`
    * `__init__.py` — Package marker
    * `agent_console.py` — Standalone CLI GUI agent with Set-of-Mark, OCR, Win32 window control, HITL & Deadlock Fallback
  * `README.md` — Project specification & current milestone status

---

## Technical Specification (Implemented Contracts)

### 1. Discrete GUI & System Toolset (`src/agent_console.py`)

To maximize reliability on 7B models, actions are exposed as discrete `@tool` functions guarded by `check_approval(action_desc: str)`:

* `look_at_screen(question: str)` — Captures screen, scans active window via `uiautomation` (`Set-of-Mark` yellow `[ID]` badges), saves debug image to `logs/last_som_view.png`, and queries `qwen2.5vl:7b` (`temperature=0.05`).
* `open_app(app_name: str)` — Uses native Win32 `EnumWindows` to find existing visible windows (`calc`, `notepad`, `chrome`, `explorer`) and brings them to focus (`SW_RESTORE` + `SetForegroundWindow`), or launches `os.startfile()` if not running.
* `open_new_window(app_name: str)` — Forces a brand-new application window (e.g., `chrome --new-window`).
* `close_window(app_name: str = "")` — Closes a specific application window via Win32 `WM_CLOSE` (`0x0010`) or closes the active foreground window via `alt+f4` if `app_name` is empty.
* `open_url(url_or_query: str)` — Opens direct URLs or Google search queries via `webbrowser.open()`.
* `click_element(element_id: int)` — Moves cursor (`duration=0.4`) and clicks the exact center of the numbered `[ID]` element from `ui_elements_map`.
* `double_click_element(element_id: int)` — Double-clicks the center of the numbered `[ID]` element (for desktop icons, folders, and files).
* `click_text(target_text: str)` — Scans screen via local `RapidOCR`, calculates bounding box center for matching text (`confidence > 0.5`), and clicks it.
* `double_click_coords(x: int, y: int)` — Double-clicks raw pixel coordinates.
* `type_text(text: str)` — Types ASCII text via `pyautogui.write()` or pastes Unicode/Cyrillic strings via `pyperclip` + `ctrl+v`.
* `press_key(key_name: str)` — Presses single system keys (`'enter'`, `'win'`, `'esc'`, `'tab'`, `'space'`, `'backspace'`).
* `press_hotkey(keys: str)` — Executes key combinations split by `+` (e.g., `'ctrl+shift+a'`, `'ctrl+l'`, `'ctrl+t'`, `'alt+tab'`).
* `scroll_screen(direction: str)` — Scrolls mouse wheel (`-400` down, `+400` up).
* `ask_user_for_help(problem_description: str)` — Restores console window, prompts user for guidance (or `'stop'`), logs feedback, and resumes execution.
* **Emergency Fail-Safe:** `pyautogui.FAILSAFE = True` (moving cursor to `(0, 0)` aborts execution).

---

## Current Milestone & Progress

### Completed Milestone: Step 1 — Terminal Prototype (`DONE`)

* **Deliverables:** `src/agent_console.py`, `src/__init__.py`, `task.txt`, `requirements.txt`, `.gitignore`.
* **Scope:** Offline CLI loop (`Ollama + qwen2.5vl:7b + CrewAI + PyAutoGUI`), Windows DPI awareness, Set-of-Mark (`uiautomation`) + `RapidOCR` targeting, Win32 smart window management (`open_app`, `open_new_window`, `close_window`, `open_url`), single/double click tools, HITL approval (`REQUIRE_APPROVAL`), Interactive Deadlock Fallback (`ask_user_for_help`), and session logging in `logs/`.

**Overall Project Progress:** `1 / 8` steps completed *(Ready for Step 2: Basic Local Web Interface)*
