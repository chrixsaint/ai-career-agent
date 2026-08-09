# AI Development Workflow

> **Status:** Frozen
>
> **Lifecycle:** Workflow Document

The repository establishes two related but distinct workflow views:

- A broader development process, derived from the workflow specification, which follows this sequence: Research; Verification of Official Documentation; Architecture Design & Engineering Review; Architecture Validation; Implementation Planning; Incremental Implementation; Verification (Tests, Builds, Ruff); Documentation Synchronization; Project Status Update; Final Audit; Commit & Push.
- A canonical implementation-package lifecycle, derived from the canonical engineering workflow, which explicitly preserves these governed stages: Planning, Human Approval, GitHub Copilot Implementation, Verification, Review, NotebookLM Evidence Audit, ChatGPT Engineering Review, Final NotebookLM Evidence Audit, Freeze, and PROJECT_STATUS Update.

The playbook should therefore describe the broader development process in human-readable terms while preserving the canonical implementation-package lifecycle terminology exactly.

Each tool contributes a different capability.

---

# AI Tool Responsibilities

The project uses specialized AI tools throughout the development lifecycle.

| Activity                          | Primary Tool   | Responsibility                                                                                             |
| --------------------------------- | -------------- | ---------------------------------------------------------------------------------------------------------- |
| Documentation Research            | NotebookLM     | Research official documentation, verify engineering decisions, and validate documentation consistency.     |
| Architecture & Engineering Design | ChatGPT        | Design system architecture, evaluate engineering trade-offs, and assist with long-term technical planning. |
| Implementation                    | GitHub Copilot | Implement source code, refactor modules, and follow the repository's coding standards.                     |
| Production Runtime AI             | Google Gemini  | Primary AI provider for Job Intelligence and AI Assistance features.                                       |
| Production Runtime Fallback       | Groq           | Fallback AI provider for resilient inference when the primary provider is unavailable.                     |

Each tool should be used for the responsibilities where it provides the greatest value.

This separation improves research quality, architectural consistency, implementation accuracy, and production flexibility.

---

# Task Completion Workflow

Every implementation task must follow this workflow to keep the repository, documentation, Git history, and NotebookLM synchronized.

```text
Research
        │
        ▼
Verification of Official Documentation
        │
        ▼
Architecture Design & Engineering Review
        │
        ▼
Architecture Validation
        │
        ▼
Implementation Planning
        │
        ▼
Incremental Implementation
        │
        ▼
Verification (Tests, Builds, Ruff)
        │
        ▼
Documentation Synchronization
        │
        ▼
Project Status Update
        │
        ▼
Final Audit
        │
        ▼
Commit & Push
```

For implementation-package lifecycle governance, preserve the canonical sequence as a separate note:

```text
Planning
        │
        ▼
Human Approval
        │
        ▼
GitHub Copilot Implementation
        │
        ▼
Verification
        │
        ▼
Review
        │
        ▼
NotebookLM Evidence Audit
        │
        ▼
ChatGPT Engineering Review
        │
        ▼
Final NotebookLM Evidence Audit
        │
        ▼
Freeze
        │
        ▼
PROJECT_STATUS Update
```

## Workflow Rules

- Never implement without first validating the design against official documentation.
- Never commit unverified code.
- Always verify the implementation before updating project documentation or `PROJECT_STATUS.md`.
- Determine the commit message before updating `PROJECT_STATUS.md`.
- The **Last Commit** entry must exactly match the Git commit message.
- Commit the implementation, documentation updates, and `PROJECT_STATUS.md` together whenever they belong to the same task.
- Push only after the commit has been created successfully.

## Purpose

This workflow ensures:

- Engineering decisions are grounded in official documentation.
- The repository always reflects the current implementation state.
- Documentation, `PROJECT_STATUS.md`, and Git history remain synchronized.
- NotebookLM always has an accurate project snapshot.
- Every completed task is documented before it is committed.
- The development process remains simple, repeatable, evidence-based, and maintainable.
