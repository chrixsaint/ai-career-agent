# Canonical Repository Engineering Workflow

> **Status:** Frozen
>
> **Lifecycle:** Governance Document

This document defines the reusable engineering workflow for every repository change, derived from the frozen standards of the **AI Career Agent** project.

---

### **1. Planning (Step 5)**

- **Responsible Actor:** GitHub Copilot (`/implementation-plan`).
- **Required Inputs:** Implementation objective (milestone or task), technical context (governing requirements, architecture, or data contracts).
- **Required Outputs:** A standardized **Implementation Plan** checklist.
- **Observable Evidence:** Markdown checklist containing affected files, implementation sequence, and verification commands.
- **Governing Repository Documents:** `docs/AI_DEVELOPMENT_WORKFLOW.md`, `docs/specifications/prompts/implementation-plan.prompt.specification.md`.

---

### **2. Human Approval (Implementation Gate)**

- **Responsible Actor:** Human Developer.
- **Required Inputs:** Implementation Plan produced in Step 1.
- **Required Outputs:** Explicit approval to proceed.
- **Observable Evidence:** Documentation of approval (for example, chat history or an "Approved" status in project tracking).
- **Governing Repository Documents:** `docs/COPILOT_CONFIGURATION.md`, `docs/REPOSITORY_STANDARD.md`.

---

### **3. GitHub Copilot Implementation (Step 6)**

- **Responsible Actor:** GitHub Copilot (`/refactor-module` or standard Chat/Agent implementation).
- **Required Inputs:** Approved Implementation Plan and existing source code.
- **Required Outputs:** Updated source code or new artifacts.
- **Observable Evidence:** Physical implementation diffs and confirmation of Single Responsibility Principle (SRP) adherence.
- **Governing Repository Documents:** `docs/CODING_STANDARDS.md`, `docs/ARCHITECTURE.md`, `docs/PACKAGE_STRUCTURE.md`.

---

### **4. Verification (Step 7)**

- **Responsible Actor:** GitHub Copilot (`/generate-tests`).
- **Required Inputs:** New source code and functional requirements.
- **Required Outputs:** Executable Python tests (pytest + AsyncClient) and a test coverage summary.
- **Observable Evidence:** Successful execution of `ruff check .`, `ruff format . --check`, and `pytest`.
- **Governing Repository Documents:** `docs/CODING_STANDARDS.md`, `docs/COPILOT_CONFIGURATION.md`.

---

### **5. Review (Steps 7 & 10 Transition)**

- **Responsible Actor:** GitHub Copilot (`/review-code`).
- **Required Inputs:** Implementation objective, approved implementation plan, implementation diff, and governing technical context.
- **Required Outputs:** **Review Audit Report** (Markdown).
- **Observable Evidence:** Adversarial assessment of correctness, standards compliance, and verification results.
- **Governing Repository Documents:** `docs/specifications/prompts/review-code.prompt.specification.md`.

---

### **6. NotebookLM Evidence Audit**

- **Responsible Actor:** NotebookLM (Independent Verifier).
- **Required Inputs:**
  - Review Audit Report
  - Verification Evidence containing the observable outputs required by repository governance
- **Required Outputs:** Evidence Audit findings classified as:
  - Verified Repository Truth
  - Supported Engineering Recommendation
  - Unsupported Statement
  - Requires Additional Evidence
- **Observable Evidence:** Repository citations and observable verification evidence supporting every finding.
- **Governing Repository Documents:** `docs/REPOSITORY_STANDARD.md`.

---

### **7. ChatGPT Engineering Review**

- **Responsible Actor:** ChatGPT.
- **Required Inputs:** Engineering artifact together with the governing repository documents required for its review.
- **Required Outputs:** Engineering Review that corrects factual inaccuracies, contradictions, unsupported statements, and engineering defects while preserving engineering intent.
- **What ChatGPT must NEVER modify:**
  - Frozen repository governance
  - Repository truth
  - Engineering intent without evidence
- **Governing Repository Documents:** `docs/AI_DEVELOPMENT_PLAYBOOK.md`.

---

### **8. Final NotebookLM Evidence Audit**

- **Responsible Actor:** NotebookLM.
- **Objective:** Independently verify the Engineering Review before Freeze.
- **Required Inputs:**
  - Reviewed engineering artifact
  - Engineering Review
  - Observable repository evidence
- **Observable Evidence:** Every accepted statement must be supported by uploaded repository evidence.
- **Governing Repository Documents:** `docs/AI_WORKFLOW_SPECIFICATION.md`.

---

### **9. Freeze (Lifecycle Gate)**

- **Responsible Actor:** Human Developer.
- **Required Inputs:** Successful NotebookLM Evidence Audit.
- **Required Outputs:** Artifact lifecycle advanced to **Frozen** or **Released**, as appropriate.
- **Observable Evidence:** Repository lifecycle state updated in accordance with repository governance.
- **Governing Repository Documents:** `docs/REPOSITORY_STANDARD.md`.

---

### **10. PROJECT_STATUS Update**

- **Responsible Actor:** GitHub Copilot and Human Developer.
- **Required Inputs:** Completed and verified implementation package.
- **Required Outputs:** Updated `docs/PROJECT_STATUS.md`.
- **Observable Evidence:** Updated implementation status, completed deliverable, and traceability information.
- **Governing Repository Documents:** `docs/REPOSITORY_STANDARD.md`.

## 11. Workflow Handoff Policy

Temporary engineering artifacts exist solely to support one implementation package.

### 11.1 Temporary Artifact Standards

Temporary engineering artifacts for an implementation package shall be stored in a package-specific directory at `docs/audit/temporary/<package-name>/`.

The following artifact names are reserved for standard workflow handoffs within that directory:

- `plan.md`
- `logs.md`
- `audit.md`
- `eng-review.md`
- `evidence.md`
- `correction.md`
- `commit.md`

These artifacts are temporary and remain available only while the implementation package is active.

Every required handoff artifact must be physically persisted in the repository so that downstream workflow stages can continue without relying on transient chat history.

Each handoff stage must read the preceding artifact(s) required for that stage before producing the next artifact.

When the implementation package reaches **Frozen**, **Abandoned**, or **Superseded**, the package-specific temporary artifact directory shall be deleted.

They may include:

- Implementation Plans
- Review Audit Reports
- Engineering Reviews
- NotebookLM Evidence Audits
- Verification Logs
- Correction Reports
- Commit Message Proposals

These artifacts are not repository truth.

Every engineering workflow handoff must occur through an observable physical artifact unless repository governance explicitly permits another mechanism.

The artifact must contain the information required by the consuming stage to continue the implementation package without relying on transient chat history.

When the implementation package is:

- Frozen;
- Abandoned; or
- Superseded;

all temporary implementation artifacts created solely for that package shall be removed from the repository.

Repository truth is represented only by the permanent implementation and governance artifacts that remain after completion.

Temporary engineering artifacts may be retained during an active implementation package for planning, implementation, verification, review, correction, and evidence auditing.

## Historical archival of implementation-package artifacts is outside the default repository lifecycle and requires a separate approved archival policy.

# Verification Evidence

## Question

Must Ruff and pytest logs be embedded inside the Review Audit Report?

### Repository Evidence

The repository consistently requires **observable evidence** and states that summaries must not replace observable evidence.

NotebookLM Evidence Audits also require observable evidence before findings can be classified as **Verified Repository Truth**.

The uploaded repository evidence reviewed for this artifact does not explicitly establish whether observable verification evidence must be:

- embedded directly within the Review Audit Report, or
- supplied through a separate Verification Evidence artifact.

### Determination

Observable verification evidence is required for NotebookLM Evidence Audit.

Based on the uploaded repository evidence reviewed for this artifact, it cannot be concluded that repository governance explicitly requires raw Ruff and pytest logs to be embedded within the Review Audit Report itself.

Whether embedded logs are mandatory or whether a separate Verification Evidence artifact is sufficient remains unresolved by the available repository evidence.

---

# Repository Governance Conflicts

The following repository governance conflicts remain unresolved and should be synchronized separately from this workflow.

1. **Lifecycle Definition Conflict**
   - `AI_DEVELOPMENT_PLAYBOOK.md` describes a 10-step engineering workflow.
   - `AI_WORKFLOW_SPECIFICATION.md` and associated prompt specifications describe an 11-step engineering workflow.

2. **Primary AI Tool Conflict**
   - `AI_DEVELOPMENT_PLAYBOOK.md` references Claude Code as the implementation assistant.
   - Operational prompt files are implemented for GitHub Copilot.

3. **Governance Lifecycle Conflict**
   - `docs/COPILOT_CONFIGURATION.md` is identified as Draft.
   - `.github/copilot-instructions.md` depends upon it while simultaneously presenting conflicting lifecycle status.

4. **Review Prompt Alignment**
   - `review-code.prompt.md` currently instructs the implementation assistant to summarize verification outputs.
   - `COPILOT_CONFIGURATION.md` states that summaries must not replace observable evidence.

---

**Open Question**

The uploaded repository evidence does not conclusively establish whether observable verification evidence must be embedded directly inside Review Audit Reports or whether a separate Verification Evidence artifact satisfies repository governance.

---

**Governing Standard:** `docs/REPOSITORY_STANDARD.md`

**Repository:** AI Career Agent
