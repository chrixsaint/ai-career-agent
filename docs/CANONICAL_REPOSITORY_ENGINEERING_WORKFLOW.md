
# Canonical Repository Engineering Workflow

**Status:** Frozen
**Lifecycle:** Governance Document

This document defines the reusable engineering workflow for every repository change, derived from the frozen standards of the **AI Career Agent** project.

---

##### **1. Planning (Step 5)**

- **Responsible Actor:** NotebookLM and Human Developer.
- **Required Inputs:** Implementation objective (milestone or task), technical context (governing requirements, architecture, or data contracts).
- **Required Outputs:** An authoritative, modular simulation plan pre-loaded into the active implementation specification file (`docs/audit/temporary/<package-name>/mini-task-X-implementation-specification.md`).
- **Observable Evidence:** Physical presence of the approved specification file in the temporary directory containing exact authorized files, protected files, implementation sequence, verification commands, and stop conditions.
- **Governing Repository Documents:** `docs/AI_DEVELOPMENT_WORKFLOW.md`, `docs/specifications/prompts/implementation-plan.prompt.specification.md`.

---

##### **2. Human Approval (Implementation Gate)**

- **Responsible Actor:** Human Developer.
- **Required Inputs:** The pre-change simulation checklist produced in Step 1 (`mini-task-X-implementation-specification.md`).
- **Required Outputs:** Explicit human authorization to proceed with implementation.
- **Observable Evidence:** Unambiguous approval noted in the chat history or project tracking tools.
- **Governing Repository Documents:** `docs/COPILOT_CONFIGURATION.md`, `docs/REPOSITORY_STANDARD.md`.

---

##### **3. GitHub Copilot Implementation (Step 6)**

- **Responsible Actor:** GitHub Copilot using approved implementation workflows.
- **Required Inputs:** Approved `mini-task-X-implementation-specification.md` and current source code.
- **Required Outputs:** Incremental changes to authorized code or test files.
- **Observable Evidence:** Physical worktree modifications matching the authorized file scope exactly.
- **Governing Repository Documents:** `docs/CODING_STANDARDS.md`, `docs/ARCHITECTURE.md`, `docs/PACKAGE_STRUCTURE.md`.

---

##### **4. Verification (Step 7)**

- **Responsible Actor:** GitHub Copilot and Human Developer.
- **Required Inputs:** Newly implemented code and verification requirements.
- **Required Outputs:** Executable test suites, passing checks, and Copilot's complete response persisted in `docs/audit/temporary/<package-name>/copilot-mini-task-X-correction-report.md`.
- **Observable Evidence:** Verbatim terminal commands, raw outputs, exit codes, test results, and implementation findings contained in the complete Copilot response.
- **Governing Repository Documents:** `docs/CODING_STANDARDS.md`, `docs/COPILOT_CONFIGURATION.md`.

---

##### **5. NotebookLM Independent Evidence Audit**

- **Responsible Actor:** NotebookLM (Independent Verifier).
- **Required Inputs:**
  - `docs/audit/temporary/<package-name>/mini-task-X-implementation-specification.md`
  - `docs/audit/temporary/<package-name>/copilot-mini-task-X-correction-report.md`
  - Physical mirror copies of files actually modified or created during the implementation turn, stored under `current-state/`.
- **Required Outputs:** Independent, rigorous verification of correctness, scope isolation, and compliance.
- **Observable Evidence:** Audit findings supported by the physical mirrors, Copilot's complete correction report, and the authoritative implementation specification.
- **Governing Repository Documents:** `docs/REPOSITORY_STANDARD.md`.

---

##### **6. ChatGPT Intermediary Review**

- **Responsible Actor:** ChatGPT (Intermediary).
- **Required Inputs:** NotebookLM's independent audit findings and the current physical repository state.
- **Required Outputs:** The exact minimum correction instructions required to resolve identified defects, written into or provided for incorporation into `mini-task-X-implementation-specification.md`.
- **Observable Evidence:** The implementation specification contains clear, non-innovative instructions for Copilot to execute.
- **Governing Repository Documents:** `docs/AI_DEVELOPMENT_PLAYBOOK.md`.

---

##### **7. Correction Loop Execution**

- **Responsible Actor:** GitHub Copilot.
- **Required Inputs:** The corrected `mini-task-X-implementation-specification.md`.
- **Required Outputs:** Targeted corrections applied strictly to authorized files, with the complete Copilot response appended to or persisted in `copilot-mini-task-X-correction-report.md`.
- **Observable Evidence:** Verification commands passing cleanly with exit code `0`.
- **Loop Rule:** The NotebookLM audit → ChatGPT intermediary review → specification correction → Copilot correction cycle repeats until NotebookLM issues a final `PASS / SAFE TO KEEP` verdict.
- **Governing Repository Documents:** `docs/AI_WORKFLOW_SPECIFICATION.md`.

---

##### **8. Documentation Synchronization**

- **Responsible Actor:** GitHub Copilot and Human Developer.
- **Required Inputs:** Completed and verified implementation diffs and the project-wide documentation set.
- **Required Outputs:** Synchronized documentation matching implemented repository truth exactly, when documentation changes are required by the milestone.
- **Observable Evidence:** Documentation updates contain no speculative designs and do not modify frozen governance without explicit authorization.
- **Governing Repository Documents:** `docs/specifications/prompts/sync-documentation.prompt.specification.md`.

---

##### **9. Freeze (Lifecycle Gate)**

- **Responsible Actor:** Human Developer.
- **Required Inputs:** Successful, non-truncated final NotebookLM audit issuing `PASS / SAFE TO KEEP`.
- **Required Outputs:** Human sign-off advancing the milestone lifecycle state to `Frozen` or `Released`.
- **Observable Evidence:** Explicit human freeze approval recorded in the session chat or project tracking.
- **Governing Repository Documents:** `docs/REPOSITORY_STANDARD.md`.

---

##### **10. PROJECT_STATUS Update & Purge**

- **Responsible Actor:** GitHub Copilot and Human Developer.
- **Required Inputs:** Completed, verified, and human-approved frozen implementation package.
- **Required Outputs:**
  1. `docs/PROJECT_STATUS.md` updated to record the completed milestone as `Frozen`.
  2. The temporary directory `docs/audit/temporary/<package-name>/` completely deleted from the physical workspace.
- **Observable Evidence:** Physical absence of the temporary package directory and the updated milestone state in `PROJECT_STATUS.md`.
- **Governing Repository Documents:** `docs/REPOSITORY_STANDARD.md`, `docs/AI_DEVELOPMENT_WORKFLOW.md`.

---

##### **11. Commit Preparation & Push**

- **Responsible Actor:** GitHub Copilot and Human Developer.
- **Required Inputs:** Approved implementation diffs, tests, documentation updates, and successful final verification.
- **Required Outputs:** An evidence-based commit message generated inside the Copilot correction report for human approval before committing.
- **Observable Evidence:** Human-approved atomic commit and push containing only the intended repository changes.
- **Governing Repository Documents:** `docs/GIT_WORKFLOW.md`, `docs/specifications/prompts/generate-commit.prompt.specification.md`.

---

#### **12. Workflow Handoff Policy**

Temporary engineering artifacts exist solely to support one active implementation package.

##### **12.1 Temporary Artifact Standards**

To minimize AI service token consumption and avoid redundant documentation tasks, temporary engineering artifacts for an implementation package are strictly consolidated and shall be stored in the milestone-specific directory:

`docs/audit/temporary/<package-name>/`

Only two primary collaborative artifacts are authorized for standard handoffs and local record-keeping:

1. **`mini-task-X-implementation-specification.md`**
   Pre-generated by NotebookLM as the authoritative implementation plan, simulation checklist, sequential instruction set, and subsequent correction instruction container.

2. **`copilot-mini-task-X-correction-report.md`**
   Populated by the developer with Copilot's complete, untruncated response, including terminal commands, raw execution output, exit codes, verification results, implementation changes, and final findings.

No other separate intermediate handoff artifacts shall be generated by default.

The following files are therefore prohibited as routine workflow artifacts:

- `plan.md`
- `logs.md`
- `audit.md`
- `eng-review.md`
- `evidence.md`
- `correction.md`
- `commit.md`

NotebookLM's independent audit and ChatGPT's intermediary review occur through the active specification, correction report, physical mirrors, and chat/specification streams rather than through additional intermediate files.

Every required handoff must occur through the two primary files so downstream workflow stages can continue without relying on transient chat history.

---

##### **12.2 Physical Mirror Policy**

When Copilot modifies or creates a source, configuration, or test file and NotebookLM needs to inspect its exact physical contents:

1. ChatGPT identifies the exact changed files from Copilot's complete response and `git status`.
2. The developer creates exact `.md` mirror copies of **only** those files that were actually modified or created.
3. The mirrors are stored in:
   `docs/audit/temporary/<package-name>/current-state/`
4. The mirrors are uploaded to NotebookLM for independent evidence auditing.
5. Unchanged files do not require mirrors.

These mirrors are temporary evidence artifacts and are not repository truth.

When the implementation package reaches its terminal state — **Frozen**, **Abandoned**, or **Superseded** — the entire package-specific temporary directory shall be completely deleted from the physical workspace.

Repository truth is represented only by the permanent implementation and governance artifacts that remain after completion.

---

### **13. Consolidated Implementation Cycle**

The standard implementation cycle is:

```text
                                  [ Milestone Start ]
                                           │
                    1. pre-populate: 'mini-task-X-specification.md'
                                           │
                                           ▼
                                 [ Copilot Execution ]
                                           │
                    2. populate: 'copilot-mini-task-X-report.md'
                                (includes terminal logs & diffs)
                                           │
                                           ▼
                               [ NotebookLM Audit Gate ]
                                    (via mirrors)
                                      /        \
                                     /          \
                            (Fail: Correction)  (Pass: Freeze)
                                   /              \
         3. update specification file              4. update PROJECT_STATUS.md
         & Copilot runs correction                 & Purge temporary directories
````

The actual handoff sequence is therefore:

**NotebookLM simulation/specification**
→ **Human approval**
→ **Copilot implementation**
→ **Copilot complete correction report**
→ **ChatGPT identifies exact changed files**
→ **Physical mirrors created**
→ **NotebookLM independent audit**
→ **ChatGPT intermediary review**
→ **Specification updated with exact corrections, if required**
→ **Copilot correction**
→ **Repeat until PASS / SAFE TO KEEP**
→ **Human Freeze approval**
→ **PROJECT_STATUS update and temporary-directory purge**
→ **Commit and push**

---

### **14. Repository Truth and Temporary Artifacts**

Temporary artifacts exist only to preserve implementation context and enable independent verification during an active milestone.

Temporary artifacts:

* are not repository truth;
* must not become permanent project documentation;
* must contain only information necessary for the active implementation package;
* must be physically removed when the package reaches `Frozen`, `Abandoned`, or `Superseded`.

The permanent repository state consists only of the implementation, tests, configuration, migrations, governance documents, and other explicitly retained project artifacts.

---

### **15. Human Approval Gates**

Human approval is required at the following critical points:

1. Before Copilot begins implementation from the NotebookLM specification.
2. Before any correction that falls outside the originally authorized scope.
3. Before the milestone is marked `Frozen`.
4. Before commit/push operations.

A successful automated test suite does not independently constitute human freeze approval.

---

**Governing Standard:** `docs/REPOSITORY_STANDARD.md`
**Repository:** AI Career Agent
