# Evaluation & Quality Harness (`docs/EVALS.md`)

**Authoritative Spec:** [docs/SPEC.md](SPEC.md) §13

## Phase 1 Foundation Ready
- Database models `prompt_versions` and `eval_runs` exist with PostgreSQL RLS isolation (`0002_spec_v2_alignment.py`).
- Versioned department prompt files live under `apps/api/prompts/v1.0.0/`.
- Deterministic `LLMProvider` Pydantic JSON validation + single retry + fail-safe is verified (`test_step_b_controls_and_security.py`).

## Planned for Phases 3–6 (Not Built in Phase 1)
- 50+ example golden datasets for lead scoring, reply classification (`>= 90%` accuracy, zero unsubscribe misses), objection handling, campaign parsing (`>= 90%` field accuracy), and multilingual Hindi/Hinglish/English scripted voice checks.
- Company Brain draft hallucination scanner & A/B subject/opener experiment runner.
