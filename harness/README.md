# WebCoder harness

This directory is **data** (not code): the quality harness staged into every job
workspace so the coding agent produces high-quality code. It has three parts.

## `superpowers/`  — the general quality skills (vendored)

Vendor the obra/superpowers skills here so runs are reproducible and work inside the
network-isolated job container (we do **not** rely on the host `~/.claude` cache).

```bash
# one-time, from the repo root:
git clone --depth 1 https://github.com/obra/superpowers harness/superpowers
# keep only the skills/ payload if you like; SKILL.md files are what matter
```

At job time `skills_loader.stage_skills` copies these into the workspace at the
location the active agent auto-discovers:
- Claude Code / simulated → `.claude/skills/`
- Copilot                 → `.github/skills/`

## `skills/`  — WebCoder domain skills (authored later)

Domain skills in the NetSkills `SKILL.md` format
(`{domain}.{subdomain}.{topic}__{altitude}/SKILL.md` + `references/`), indexed by
`MANIFEST.md`. This is where you teach the agent your RAN/Python conventions and, in
particular, the **template-map** for each uploaded template — the table of every
`<<WEBCODER:...>>` edit point, its meaning, and how to validate the replacement. Use
`harness/template_map.py:draft_template_map` to bootstrap one from an uploaded template.

## `ladder.yaml`  — the effort ladder

Maps `low | medium | high | max` to the number of independent reviewers, fix rounds,
final review, model tier, and whether to verify. Edit to retune; see the file header.

---

The effort level (chosen by the user in the GUI) selects a row of `ladder.yaml`; the
backend then runs that many **independent** reviewer passes over the committed diff.
"More reviewers = higher effort" is literally the length of the `reviewers` list.
