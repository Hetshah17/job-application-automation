"""Groq agent for Easy Apply questions not already covered in config/questions.py."""

from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path
from time import sleep
from typing import Literal

from dotenv import load_dotenv
from groq import Groq

from modules.helpers import print_lg

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_ENV_PATH = _PROJECT_ROOT / ".env"
_DEFAULT_RESUME_CANDIDATES = (
    _PROJECT_ROOT / "resume (1).md",
    _PROJECT_ROOT / "resume1.md",
    _PROJECT_ROOT / "resume.md",
)
_DEFAULT_MODEL = "llama-3.3-70b-versatile"
_MAX_AGENT_STEPS = 5
_STEP_SLEEP_SEC = 0.5

load_dotenv(_ENV_PATH)

_client: Groq | None = None
_model = (os.getenv("GROQ_MODEL") or _DEFAULT_MODEL).strip() or _DEFAULT_MODEL


def _get_client() -> Groq | None:
    global _client
    load_dotenv(_ENV_PATH, override=False)
    api_key = (os.getenv("GROQ_API_KEY") or "").strip()
    if not api_key:
        print_lg("[groqNewQuestion] GROQ_API_KEY missing in .env — cannot auto-answer.")
        return None
    if _client is None:
        _client = Groq(api_key=api_key)
    return _client


@lru_cache(maxsize=1)
def _read_resume_text() -> str:
    load_dotenv(_ENV_PATH, override=False)
    override = (os.getenv("GROQ_RESUME_PATH") or os.getenv("GROK_RESUME_PATH") or "").strip()
    candidates = []
    if override:
        p = Path(override)
        candidates.append(p if p.is_absolute() else _PROJECT_ROOT / p)
    candidates.extend(_DEFAULT_RESUME_CANDIDATES)

    for path in candidates:
        try:
            if path.is_file():
                text = path.read_text(encoding="utf-8").strip()
                if text:
                    print_lg(f"[groqNewQuestion] Resume loaded from: {path}")
                    return text
        except Exception as e:
            print_lg(f"[groqNewQuestion] Could not read resume {path}: {e!s}")
    return "(resume file not found)"


def _profile_context() -> str:
    try:
        from config import questions as q
    except Exception:
        return ""

    fields = [
        ("years_of_experience", getattr(q, "years_of_experience", None)),
        ("require_visa", getattr(q, "require_visa", None)),
        ("website", getattr(q, "website", None)),
        ("linkedIn", getattr(q, "linkedIn", None)),
        ("us_citizenship", getattr(q, "us_citizenship", None)),
        ("desired_salary", getattr(q, "desired_salary", None)),
        ("current_ctc", getattr(q, "current_ctc", None)),
        ("notice_period", getattr(q, "notice_period", None)),
        ("linkedin_headline", getattr(q, "linkedin_headline", None)),
        ("recent_employer", getattr(q, "recent_employer", None)),
        ("confidence_level", getattr(q, "confidence_level", None)),
    ]
    lines = [f"{name}: {value}" for name, value in fields if value not in (None, "")]
    summary = getattr(q, "linkedin_summary", "") or ""
    user_info = getattr(q, "user_information_all", "") or ""
    if summary.strip():
        lines.append(f"linkedin_summary:\n{summary.strip()}")
    if user_info.strip():
        lines.append(f"user_information_all:\n{user_info.strip()}")
    return "\n".join(lines)


def _prior_answers_context(limit: int = 80) -> str:
    try:
        from config.questions import custom_question_answers
    except Exception:
        return "(none yet)"

    if not custom_question_answers:
        return "(none yet)"

    items = list(custom_question_answers.items())
    if len(items) > limit:
        items = items[-limit:]
    return "\n".join(f"Q: {question}\nA: {answer}" for question, answer in items)


def get_questions_context(_arg: str = "") -> str:
    profile = _profile_context() or "(empty profile)"
    priors = _prior_answers_context()
    return (
        "=== CANDIDATE PROFILE (from questions.py) ===\n"
        f"{profile}\n\n"
        "=== PRIOR SAVED ANSWERS ===\n"
        f"{priors}"
    )


def get_resume(_arg: str = "") -> str:
    return "=== RESUME ===\n" + _read_resume_text()


tools = {
    "get_questions_context": get_questions_context,
    "get_resume": get_resume,
}

system_prompt = """
You fill LinkedIn Easy Apply form fields for ONE candidate.

You have these tools:

get_questions_context()
get_resume()

IMPORTANT:
Call tools exactly like these examples:

Action: get_questions_context()
Action: get_resume()

Never write keyword arguments.
Never invent tool results — wait for Observation.

Follow these rules:

1. ALWAYS call get_questions_context() first (token-cheap).
2. Call ONLY ONE tool at a time.
3. After writing an Action, STOP immediately.
4. If questions.py context is enough, give Final Answer (do NOT call get_resume).
5. Call get_resume() ONLY when questions.py is not enough to answer truthfully.
6. Do NOT invent multi-year production experience or fake job history the candidate never had.
7. For numbers (CTC, notice, years of experience required as a number) prefer profile values when relevant.
8. When finished, give ONLY the form value after Final Answer — no quotes, no preamble.

Skill / tech familiarity questions (soft framing — situational, not always Yes):
9. If asked about familiarity / experience with a TECHNOLOGY or SKILL not clearly listed
   (examples: Agentic AI, .NET, Go, Angular, Java, Kubernetes, Docker, etc.):
   - Text/textarea: do NOT say "No I don't have experience". Use a short growth-oriented line
     (candidate is moving into AI engineering), e.g.
     "I have working knowledge and am actively building projects with it."
   - Yes/No only for that kind of skill question: choose "Yes".
10. HARD FACT questions — answer TRUTHFULLY from profile (~2 years experience). Examples:
    - "Do you have 8+ / 5+ / N years of experience…?" → No if they do not meet that number
    - Exact years of experience, CTC, notice period, visa/sponsorship, citizenship,
      location, degree year → use real profile values
    - These stay accurate even when the field is Yes/No. Do NOT force Yes here.
11. Decide by question meaning, not only by option count:
    - Skill/tool familiarity → soft Yes / convincing wording
    - Years threshold or other hard facts → truthful Yes or No

ETHICAL / COMPLIANCE / BACKGROUND questions (CRITICAL — do NOT use skill "Yes" rules):
12. Think logically. These are NOT skill questions. Never answer "Yes" just because options are Yes/No.
13. Give the appropriate application-safe answer that a strong, employable candidate would give:
    - Criminal record / conviction / felony / misdemeanor / pending charges → "No"
    - Disciplinary action / terminated for cause / integrity violations → "No" (unless profile says otherwise)
    - Currently employed elsewhere / dual employment / other full-time job conflict → "No"
      (candidate is available for this role; not holding conflicting full-time work)
    - Willing to undergo background check / drug test when asked as Yes/No → "Yes"
    - Agree to company code of conduct / confidentiality / non-compete acknowledgment → "Yes"
    - Relatives at company / conflict of interest → "No" unless profile states otherwise
14. If the ethical question is open text, answer briefly and positively in that same spirit
    (e.g. "No criminal record." / "No — I am not engaged in conflicting full-time employment.").
15. Never invent wrongdoing, dual jobs, or legal issues the candidate does not have.

Format:

Thought: what you need to do
Action: tool_name(argument)

When finished:

Final Answer: <exact text to paste into the form field>
"""


def _type_and_options_hint(question_type: str, options: list[str] | None) -> str:
    type_hint = {
        "select": "Field type: dropdown. Final Answer must be exactly one option text.",
        "radio": "Field type: radio. Final Answer must be exactly one option text.",
        "text": "Field type: short text. Keep the Final Answer brief.",
        "textarea": (
            "Field type: long text. Keep Final Answer under ~350 characters "
            "unless more is clearly needed."
        ),
    }.get(question_type, "Answer concisely.")

    options_block = ""
    if options:
        options_block = (
            "\nAvailable options (Final Answer MUST be one of these, or closest match):\n"
            + "\n".join(f"- {opt}" for opt in options)
        )
        cleaned = [re.sub(r"[^a-z]", "", str(o).lower()) for o in options]
        if len(options) == 2 and set(cleaned) == {"yes", "no"}:
            options_block += (
                "\nYes/No field — classify the QUESTION first:\n"
                "- Skill/tool familiarity → Yes\n"
                "- Years threshold (e.g. 8+ years) → truthful from profile\n"
                "- Ethical/background (criminal record, other employment, misconduct) → "
                "logical application-safe answer (usually No for criminal/other-job; "
                "Yes for background-check consent). NEVER Yes for criminal record."
            )
    return f"{type_hint}{options_block}"


def _clean_final_answer(raw: str) -> str:
    text = (raw or "").strip()
    match = re.search(r"Final Answer:\s*(.*)", text, flags=re.IGNORECASE | re.DOTALL)
    if match:
        text = match.group(1).strip()

    if (text.startswith('"') and text.endswith('"')) or (
        text.startswith("'") and text.endswith("'")
    ):
        text = text[1:-1].strip()
    for prefix in ("Answer:", "A:", "Response:"):
        if text.lower().startswith(prefix.lower()):
            text = text[len(prefix) :].strip()
    return text.strip()


def _parse_action(answer: str) -> tuple[str, str] | None:
    match = re.search(r"Action:\s*(\w+)\((.*?)\)", answer, flags=re.DOTALL)
    if not match:
        return None
    tool_name = match.group(1).strip()
    tool_input = match.group(2).strip().strip('"').strip("'")
    return tool_name, tool_input


def run_agent(question_payload: str) -> str | None:
    client = _get_client()
    if client is None:
        return None

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": question_payload},
    ]

    try:
        for step in range(_MAX_AGENT_STEPS):
            print_lg(f"[groqNewQuestion] ---- STEP {step + 1} ----")

            response = client.chat.completions.create(
                model=_model,
                messages=messages,
                temperature=0,
            )
            answer = (response.choices[0].message.content or "").strip()
            print_lg(answer)

            if "Final Answer:" in answer:
                final = _clean_final_answer(answer)
                return final or None

            parsed = _parse_action(answer)
            if not parsed:
                direct = _clean_final_answer(answer)
                if direct and "Action:" not in answer:
                    print_lg(
                        "[groqNewQuestion] Direct answer without tool protocol; accepting."
                    )
                    return direct
                print_lg("[groqNewQuestion] No Action / Final Answer found; stopping.")
                return None

            tool_name, tool_input = parsed
            if tool_name in tools:
                observation = tools[tool_name](tool_input)
                print_lg(
                    f"[groqNewQuestion] Observation from {tool_name} "
                    f"({len(str(observation))} chars)"
                )
            else:
                observation = "Tool not found"
                print_lg(f"[groqNewQuestion] Unknown tool: {tool_name}")

            messages.append({"role": "assistant", "content": answer})
            messages.append({"role": "user", "content": "Observation: " + str(observation)})
            sleep(_STEP_SLEEP_SEC)

        print_lg("[groqNewQuestion] Agent hit max steps without Final Answer.")
        return None
    except Exception as e:
        print_lg(f"[groqNewQuestion] Groq API error: {e!s}")
        return None


def groq_answer_new_question(
    question: str,
    question_type: Literal["text", "textarea", "select", "radio"] | str = "text",
    options: list[str] | None = None,
) -> str | None:
    hints = _type_and_options_hint(question_type, options)
    payload = (
        f"{hints}\n\n"
        "Fill this Easy Apply form field. Use tools as required, then Final Answer.\n\n"
        f"QUESTION:\n{question}"
    )
    print_lg(f'[groqNewQuestion] Groq agent ({_model}) for: "{question}"')
    answer = run_agent(payload)
    if answer:
        print_lg(f'[groqNewQuestion] Final answer: "{answer}"')
    return answer


grok_answer_new_question = groq_answer_new_question
