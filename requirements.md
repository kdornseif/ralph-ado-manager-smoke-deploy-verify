# ADO Manager – Vision v0.1 (Draft)

## 1. Summary

ADO Manager turns Azure DevOps configuration into a GitOps‑style product: anyone can propose changes through PRs or prompts, AI helps design and document them, stewards control what reaches production, and every approved change becomes part of a reusable, searchable change catalog for humans and AI.

---

## 2. Problem statement

We are migrating from Jira to Azure DevOps (ADO) to align with enterprise standards, and unifying two engineering groups with different workflows and business needs.

In Jira, uncontrolled configuration changes (especially fields and workflows) led to:

- Configuration sprawl and inconsistent patterns  
- Drift between teams and projects  
- Changes that were hard to understand, review, or roll back  

Today, ADO configuration is heading toward the same risks:

- There is **no shared catalog of past changes** that future requesters can reuse or learn from.  
- Efficiency gains are mostly individual: people learn where things live and how to click or script them, but that knowledge is not codified.  

We want a system where **every piece of work makes future work cheaper** because it leaves behind automation, documentation, and a change record that is discoverable by both humans and AI.

---

## 3. Guiding principles

- **Configuration as Code by Default** – Production ADO configuration is expressed as code and changed via a pipeline.  
- **Sandbox is for Learning, Pipeline is for Changing** – Any change that matters goes through the pipeline, even if it originated in the UI.  
- **AI Assists, Humans Decide** – AI can propose but cannot push to production without human approval.  
- **Single Unit of Change** – Config Change Sets are the atomic unit we track from request → sandbox → IaC → production.  
- **Transparency Over Heroics** – Every change is traceable and explainable; no “hero” manual fixes in production.

---

## 4. Future state vision

ADO Manager is a governed, infrastructure‑as‑code and AI‑assisted change pipeline for ADO itself, with optional sandbox testing and a durable catalog of changes.

### 4.1. Config Change Sets as the unit of change

All meaningful ADO configuration changes (e.g., fields, work item types, basic workflows) are represented as **Config Change Sets**:

- A Config Change Set describes:
  - What changed  
  - Where it applies (org, projects, processes)  
  - Why it changed  
  - Who requested and approved it  

- A Config Change Set can start from:
  - A **pull request** that modifies IaC or config metadata, or  
  - A **prompt / conversational request** (optionally backed by an ADO work item if the requester chooses or other systems require it).

Creation of an ADO work item is **not required** to make a change to this system; PRs and prompts are first‑class entry points. All Config Change Sets still pass through review and approval gates.

### 4.2. Production as code, sandbox as optional safety net

- The **production ADO organization** is managed through IaC and a pipeline.  
  - Production changes are derived from Config Change Sets and applied via code.  
  - Understanding the existing production and sandbox structures with Terraform (or similar) is in scope for the MVP.

- The **sandbox ADO organization** is available as an optional place to:
  - Try changes through UI, API, or scripts  
  - Validate Config Change Sets before promotion  

Sandbox testing is encouraged but **not mandatory** for every change: some Config Change Sets may go directly from design → code → production when risk and impact are low and stewards are comfortable.

### 4.3. Change catalog and reuse

Every approved Config Change Set becomes part of a **structured change catalog**:

- Captures:
  - The intent and context of the change  
  - The technical implementation (IaC, scripts, API calls)  
  - The affected artifacts (fields, WITs, projects, etc.)

- Future requesters and AI can:
  - Discover similar past changes  
  - Reuse or adapt previous Config Change Sets instead of starting from scratch  
  - Learn from decisions and constraints that were already considered

Over time, the catalog turns configuration work into a **compound asset**, not a one‑off activity.

### 4.4. Governance, approvals, and impacted parties

All Config Change Sets that affect production go through human review and approval:

- **Code owners** approve changes based on area of impact (e.g., fields, WITs, processes, projects).  
- **Interested parties** can subscribe to specific areas (for example, field definitions) and be notified when relevant change sets are proposed (post‑MVP).

Where possible in the future state, **impacted parties** are identified automatically, for example:

- Teams in projects whose work item types reference a changed field  
- Other known impact conditions derived from production usage

Impacted users are:

- **Curated for approvers and promoters** as part of the review context (e.g., “this change touches these teams / fields / projects”).  
- Able to **discover relevant changes** in a **non‑intrusive** way:
  - No spammy notifications for micro‑changes  
  - Access to a view or feed that shows changes relevant to their teams and domains

(Automatic impact detection is a future capability; the MVP may rely on simpler, more manual approaches.)

### 4.5. AI‑assisted, human‑approved workflow

AI is used to:

- Interpret natural‑language requests into candidate Config Change Sets  
- Propose sandbox changes, Terraform/scripts, and PRs  
- Enrich the change catalog with structured metadata  
- Be triggered by specific work item or commit conditions to **propose** actions, not to apply them directly

Humans:

- Decide which Config Change Sets exist  
- Approve what goes to production  
- Curate and interpret the most critical changes

---

## 5. MVP outcomes and scope

The ADO Manager MVP aims to deliver the needed changes for teams to start working.

### 5.1. Config Change Sets as a concrete boundary object

- A defined format and workflow for Config Change Sets, starting from either PRs or prompts.

### 5.2. IaC‑backed production configuration for a focused domain

- Initial focus on a high‑value configuration area (likely work item types and fields).  
- Production configuration reflected in Terraform or similar, with a pipeline to apply changes.

### 5.3. Basic change catalog

- Each approved Config Change Set is captured in a way that is:
  - Queryable  
  - Reusable  
  - Discoverable by humans and AI

### 5.4. Governed promotion flow

- At least one end‑to‑end path:
  - PR or prompt → Config Change Set → optional sandbox test → IaC PR → approval → pipeline → production

### 5.5. In scope (MVP)

- Understanding existing production and sandbox ADO structures using Terraform (or equivalent)  
- Managing a narrow but critical slice of ADO configuration (e.g., work item types & fields) via IaC  
- Representing changes as Config Change Sets that may:
  - Start from a PR or a prompt (no ADO work item required)  
  - Optionally be tested in the sandbox  
- Capturing approved Config Change Sets into a basic change catalog  

### 5.6. Out of scope (MVP)

- Fully automated production promotion without human approval  
- Automated actions based solely on work items or commits (beyond triggering proposals)  
- Rich, UI‑driven subscription management for notifications  
- Comprehensive coverage of all ADO configuration domains (permissions, pipelines, analytics, etc.)  
- Automated impacted‑party detection (for now, impact analysis may be manual or best‑effort)
