# Enterprise RAG: Chunking & Role-Based Security

Enterprise knowledge assistant pipeline over official Kubernetes documentation, comparing four chunking strategies, storing `BAAI/bge-small-en-v1.5` (384-d) embeddings in PostgreSQL + `pgvector`, and enforcing group-based document permissions inside PostgreSQL using Row-Level Security (RLS).

---

## 1. Dataset Source, Attribution & Selected Files

- **Source Repository:** [github.com/kubernetes/website](https://github.com/kubernetes/website) (`content/en/docs/`)
- **License Attribution:** Kubernetes documentation is licensed under **Creative Commons Attribution 4.0 International (CC-BY-4.0)** (see [LICENSE](data/k8s_docs/LICENSE)). All department restrictions below are fictional access policies created solely for this educational exercise.
- **Total Documents:** 30 Markdown files (Hugo frontmatter parsed for `title`; HTML comments and Hugo `glossary_tooltip` shortcodes normalized while retaining original filenames, paths, and canonical `https://kubernetes.io/docs/.../` URLs).

<details>
<summary>Selected 30-File Corpus Manifest</summary>

| Access Category | Group Permission | File (`content/en/docs/...`) | Source URL |
| :--- | :--- | :--- | :--- |
| Application Engineering | `application_engineering` | `concepts/workloads/controllers/deployment.md` | https://kubernetes.io/docs/concepts/workloads/controllers/deployment/ |
| Application Engineering | `application_engineering` | `concepts/workloads/controllers/replicaset.md` | https://kubernetes.io/docs/concepts/workloads/controllers/replicaset/ |
| Application Engineering | `application_engineering` | `concepts/workloads/controllers/statefulset.md` | https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/ |
| Application Engineering | `application_engineering` | `concepts/workloads/controllers/daemonset.md` | https://kubernetes.io/docs/concepts/workloads/controllers/daemonset/ |
| Application Engineering | `application_engineering` | `concepts/workloads/controllers/job.md` | https://kubernetes.io/docs/concepts/workloads/controllers/job/ |
| Application Engineering | `application_engineering` | `concepts/workloads/controllers/cron-jobs.md` | https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/ |
| Application Engineering | `application_engineering` | `concepts/workloads/pods/pod-lifecycle.md` | https://kubernetes.io/docs/concepts/workloads/pods/pod-lifecycle/ |
| Application Engineering | `application_engineering` | `concepts/workloads/pods/init-containers.md` | https://kubernetes.io/docs/concepts/workloads/pods/init-containers/ |
| Application Engineering | `application_engineering` | `concepts/workloads/pods/probes.md` | https://kubernetes.io/docs/concepts/workloads/pods/probes/ |
| Application Engineering | `application_engineering` | `concepts/workloads/autoscaling/horizontal-pod-autoscale.md` | https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/ |
| Platform Engineering | `platform_engineering` | `concepts/storage/persistent-volumes.md` | https://kubernetes.io/docs/concepts/storage/persistent-volumes/ |
| Platform Engineering | `platform_engineering` | `concepts/storage/volumes.md` | https://kubernetes.io/docs/concepts/storage/volumes/ |
| Platform Engineering | `platform_engineering` | `concepts/storage/storage-classes.md` | https://kubernetes.io/docs/concepts/storage/storage-classes/ |
| Platform Engineering | `platform_engineering` | `concepts/storage/dynamic-provisioning.md` | https://kubernetes.io/docs/concepts/storage/dynamic-provisioning/ |
| Platform Engineering | `platform_engineering` | `concepts/storage/ephemeral-volumes.md` | https://kubernetes.io/docs/concepts/storage/ephemeral-volumes/ |
| Platform Engineering | `platform_engineering` | `concepts/storage/ephemeral-storage.md` | https://kubernetes.io/docs/concepts/storage/ephemeral-storage/ |
| Platform Engineering | `platform_engineering` | `concepts/storage/projected-volumes.md` | https://kubernetes.io/docs/concepts/storage/projected-volumes/ |
| Platform Engineering | `platform_engineering` | `concepts/storage/volume-snapshots.md` | https://kubernetes.io/docs/concepts/storage/volume-snapshots/ |
| Platform Engineering | `platform_engineering` | `concepts/storage/storage-capacity.md` | https://kubernetes.io/docs/concepts/storage/storage-capacity/ |
| Platform Engineering | `platform_engineering` | `concepts/storage/volume-health-monitoring.md` | https://kubernetes.io/docs/concepts/storage/volume-health-monitoring/ |
| Security Engineering | `security_engineering` | `concepts/security/rbac-good-practices.md` | https://kubernetes.io/docs/concepts/security/rbac-good-practices/ |
| Security Engineering | `security_engineering` | `concepts/security/pod-security-standards.md` | https://kubernetes.io/docs/concepts/security/pod-security-standards/ |
| Security Engineering | `security_engineering` | `concepts/security/pod-security-admission.md` | https://kubernetes.io/docs/concepts/security/pod-security-admission/ |
| Security Engineering | `security_engineering` | `concepts/security/secrets-good-practices.md` | https://kubernetes.io/docs/concepts/security/secrets-good-practices/ |
| Security Engineering | `security_engineering` | `concepts/security/controlling-access.md` | https://kubernetes.io/docs/concepts/security/controlling-access/ |
| Shared knowledge | *(shared — all active employees)* | `concepts/overview/components.md` | https://kubernetes.io/docs/concepts/overview/components/ |
| Shared knowledge | *(shared — all active employees)* | `concepts/overview/kubernetes-api.md` | https://kubernetes.io/docs/concepts/overview/kubernetes-api/ |
| Shared knowledge | *(shared — all active employees)* | `concepts/overview/kubectl.md` | https://kubernetes.io/docs/concepts/overview/kubectl/ |
| Shared knowledge | *(shared — all active employees)* | `concepts/overview/working-with-objects/namespaces.md` | https://kubernetes.io/docs/concepts/overview/working-with-objects/namespaces/ |
| Shared knowledge | *(shared — all active employees)* | `concepts/overview/working-with-objects/labels.md` | https://kubernetes.io/docs/concepts/overview/working-with-objects/labels/ |

</details>

---

## 2. Installation & Execution Instructions

### Prerequisites
- Docker running `pgvector/pgvector:pg17` (database `raglab`, admin user `fde`)
- Python 3.11+ and `uv`

### Setup
1. **Start PostgreSQL + pgvector container** (example on port `5433` if `5432` is already used locally, or `5432`):
   ```bash
   docker run -d --name fde-pgvector -p 5433:5432 \
     -e POSTGRES_DB=raglab -e POSTGRES_USER=fde -e POSTGRES_PASSWORD=<admin_pw> \
     pgvector/pgvector:pg17
   ```
2. **Initialize roles, schema, and RLS policies** (using `fde` once at bootstrap, then set non-admin passwords in `.env`):
   ```bash
   cp .env.example .env
   # Edit .env with local PG_PORT, PG_INGEST_PASSWORD, and PG_READER_PASSWORD (never commit .env)
   docker exec -i fde-pgvector psql -U fde -d raglab -v ON_ERROR_STOP=1 < sql/00_init_roles.sql
   docker exec -i fde-pgvector psql -U fde -d raglab -c "ALTER ROLE rag_ingestor WITH PASSWORD '<ingest_pw>'; ALTER ROLE rag_reader WITH PASSWORD '<reader_pw>';"
   docker exec -i fde-pgvector psql -U fde -d raglab -v ON_ERROR_STOP=1 < sql/01_schema_and_rls.sql
   ```
3. **Install Python dependencies:**
   ```bash
   uv sync
   ```
4. **Run the pipeline & verification:**
   ```bash
   # Exercise A: Compare all 4 chunking strategies
   uv run python -m ragsec.compare_chunking

   # Exercise B: Embed (BAAI/bge-small-en-v1.5, 384 dims) and ingest markdown_aware chunks
   uv run python -m ragsec.cli ingest

   # Exercise C / D: Query as a specific employee identity
   uv run python -m ragsec.cli query --user priya --query "How does a Kubernetes Deployment manage application replicas?" --top-k 3
   uv run python -m ragsec.cli exercise-d

   # Exercise E: Negative tests, group revocation, unknown user, and restoration
   uv run python -m ragsec.cli exercise-e
   uv run python -m unittest discover -s tests -v
   ```

---

## 3. Exercise A — Chunking Strategy Comparison

All 4 strategies were evaluated across the exact same 30 normalized Kubernetes Markdown documents (`src/ragsec/compare_chunking.py`).

| Strategy | Total Chunks | Avg Chars | Min Chars | Max Chars | Overlap | Lowercase Starts | Heading Preservation |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `fixed_size` | 683 | 979.2 | 152 | 1000 | 150 | 531 | No (arbitrary character cutoffs) |
| `recursive` | 873 | 669.6 | 2 | 1000 | 150 | 19 | Partial (splits on headings when possible, no hierarchy breadcrumb) |
| `markdown_aware` | 879 | 709.7 | 35 | 1192 | 150 | 0 | Yes (full heading hierarchy preserved in metadata & sub-chunks) |
| `semantic` | 752 | 759.3 | 84 | 5784 | 0 | 3 | Partial (groups adjacent topical sentences; may merge/split headers) |

### Observed Boundary Examples (`deployment.md`)

- **`fixed_size`**
  - *Good (`seq=54`, 1000 chars):* `## Clean up Policy You can set .spec.revisionHistoryLimit field in a Deployment to specify how many old ReplicaSets...`
  - *Poor (`seq=2`, 998 chars):* `odTemplateSpec of the Deployment. A new ReplicaSet is created, and the Deployment gradually scales it up...` *(chopped `PodTemplateSpec` mid-word)*
- **`recursive`**
  - *Good (`seq=5`, 819 chars):* `## Creating a Deployment The following is an example of a Deployment. It creates a ReplicaSet to bring up three nginx Pods...`
  - *Poor (`seq=19`, 968 chars):* `* Get details of your Deployment: ```shell kubectl describe deployments ``` The output is similar to this: ``` Name: nginx-deployment...` *(split inside a fenced output block; corpus-wide produced chunks down to 2 chars)*
- **`markdown_aware`**
  - *Good (`seq=2`, 841 chars, `[Deployments > Use Case]`):* `## Use Case The following are typical use cases for Deployments: * Create a Deployment to rollout a ReplicaSet...`
  - *Poor (`seq=5`, 964 chars, `[Deployments > Creating a Deployment]`):* Sub-splitting a long section still split across a fenced YAML/output block (`count("```") % 2 == 1`), even though the heading breadcrumb `[Deployments > Creating a Deployment]` was retained.
- **`semantic`**
  - *Good (`seq=22`, 1112 chars, `[Rolling Back a Deployment]`):* `## Rolling Back a Deployment Sometimes, you may want to rollback a Deployment; for example, when the Deployment is not stable...`
  - *Trade-off observed:* Preserving fenced code blocks as atomic semantic units prevented mid-YAML breaks, but caused `max_chars` to spike to **5,784 chars** (exceeding `BAAI/bge-small-en-v1.5`'s 512-token context window and causing embedding truncation on large manifests).

### Recommended Strategy
**`markdown_aware`** (`MarkdownHeaderTextSplitter` + recursive sub-splitting + breadcrumb injection) is recommended for technical documentation:
1. **Zero mid-word/lowercase breaks** (`0` vs `531` for `fixed_size`) and tight size bounds (`35–1192` chars) well within the 512-token limit of `BAAI/bge-small-en-v1.5`.
2. **Exact heading lineage** (`heading_path`, e.g., `Role Based Access Control Good Practices > General good practice > Least privilege`) is captured in both the database metadata and sub-chunk prefix, making every retrieved chunk directly attributable and contextually self-contained.

---

## 4. Database Schema, Roles & RLS Security Architecture

### Schema (`sql/01_schema_and_rls.sql`)
- `documents (doc_id PK, filename, title, source_path, source_url, knowledge_area, access_classification, created_at)`
- `groups (group_name PK, display_name)`
- `users (username PK, display_name, is_active)`
- `user_groups (username FK, group_name FK, granted_at)`
- `document_permissions (doc_id FK, group_name FK)`
- `chunks (chunk_id PK, doc_id FK, chunk_strategy, seq_num, heading_path, chunk_text, char_count, embedding vector(384))` with an HNSW `vector_cosine_ops` index.

### Group Memberships
| Employee | Group Membership | Accessible Documents |
| :--- | :--- | :--- |
| `priya` | `application_engineering` | 10 Application + 5 Shared (15 docs / 524 chunks) |
| `arjun` | `platform_engineering` | 10 Platform + 5 Shared (15 docs / 486 chunks) |
| `meena` | `security_engineering` | 5 Security + 5 Shared (10 docs / 168 chunks) |
| `divya` | `application_engineering`, `security_engineering` | 10 App + 5 Security + 5 Shared (20 docs / 617 chunks) |
| *(unknown / inactive)* | *none* | 0 docs / 0 chunks (fail-closed) |

### Trust Boundary & Database Roles
1. **`fde` (Admin / Table Owner):** Used only once during container bootstrap (`sql/00_init_roles.sql`, `sql/01_schema_and_rls.sql`). Never referenced in application code.
2. **`rag_ingestor` (`NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS`):** Used only for document ingestion and membership administration (`revoke` / `restore`).
3. **`rag_reader` (`NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS`, `SELECT`-only):** Used for all retrieval queries. Both `documents` and `chunks` have `ENABLE ROW LEVEL SECURITY` **and** `FORCE ROW LEVEL SECURITY`.
4. **Transaction-Scoped Identity Binding:** The retrieval service sets `SELECT set_config('app.current_user_id', %s, true)` inside the `rag_reader` transaction. PostgreSQL evaluates the RLS policy on `chunks` and `documents` **inside the storage/scan path before any row leaves the database**—requiring an active record in `users` (`is_active = TRUE`) plus either `access_classification = 'shared'` or a matching `(doc_id, group_name)` join against `user_groups`.
5. **Production Boundary Note:** The `--user` CLI flag simulates caller identity for local demonstration only. Untrusted users must never be granted direct SQL access (where a session could call `set_config` unless mapped to per-user DB roles or verified via cryptographic JWT claims inside a trusted API backend).

---

## 5. Exercise D — Role-Based Retrieval Results

Observed output from `uv run python -m ragsec.cli exercise-d` (`top_k=3`, cosine distance `<=>`):

| Test Question | User | Top Retrieved Doc ID | Knowledge Area (Access) | Cosine Dist | Source URL | Authorized? |
| :--- | :--- | :--- | :--- | ---: | :--- | :--- |
| **Q1:** How does a Kubernetes Deployment manage application replicas? | `priya` | `concepts/workloads/controllers/replicaset.md` | Application Engineering (`restricted`) | 0.1534 | [link](https://kubernetes.io/docs/concepts/workloads/controllers/replicaset/) | Yes (App member) |
| | `priya` (#2) | `concepts/workloads/controllers/deployment.md` | Application Engineering (`restricted`) | 0.1564 | [link](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/) | Yes (App member) |
| | `arjun` | `concepts/overview/working-with-objects/labels.md` | Shared knowledge (`shared`) | 0.2601 | [link](https://kubernetes.io/docs/concepts/overview/working-with-objects/labels/) | Yes (Shared only; App docs hidden) |
| | `meena` | `concepts/overview/working-with-objects/labels.md` | Shared knowledge (`shared`) | 0.2601 | [link](https://kubernetes.io/docs/concepts/overview/working-with-objects/labels/) | Yes (Shared only; App docs hidden) |
| | `divya` | `concepts/workloads/controllers/replicaset.md` | Application Engineering (`restricted`) | 0.1534 | [link](https://kubernetes.io/docs/concepts/workloads/controllers/replicaset/) | Yes (App+Sec member) |
| **Q2:** What are PersistentVolumes and PersistentVolumeClaims? | `arjun` | `concepts/storage/persistent-volumes.md` | Platform Engineering (`restricted`) | 0.2034 | [link](https://kubernetes.io/docs/concepts/storage/persistent-volumes/) | Yes (Platform member) |
| | `priya` | `concepts/workloads/controllers/statefulset.md` | Application Engineering (`restricted`) | 0.2051 | [link](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/) | Yes (App fallback; Platform docs hidden) |
| | `meena` | `concepts/security/rbac-good-practices.md` | Security Engineering (`restricted`) | 0.2909 | [link](https://kubernetes.io/docs/concepts/security/rbac-good-practices/) | Yes (Security PV note; Platform hidden) |
| | `divya` | `concepts/workloads/controllers/statefulset.md` | Application Engineering (`restricted`) | 0.2051 | [link](https://kubernetes.io/docs/concepts/workloads/controllers/statefulset/) | Yes (App fallback; Platform hidden) |
| **Q3:** What are recommended Kubernetes RBAC practices? | `meena` | `concepts/security/rbac-good-practices.md` | Security Engineering (`restricted`) | 0.1612 | [link](https://kubernetes.io/docs/concepts/security/rbac-good-practices/) | Yes (Security member) |
| | `divya` | `concepts/security/rbac-good-practices.md` | Security Engineering (`restricted`) | 0.1612 | [link](https://kubernetes.io/docs/concepts/security/rbac-good-practices/) | Yes (App+Sec member) |
| | `priya` | `concepts/overview/kubectl.md` | Shared knowledge (`shared`) | 0.2903 | [link](https://kubernetes.io/docs/concepts/overview/kubectl/) | Yes (Shared fallback; Security hidden) |
| | `arjun` | `concepts/overview/kubectl.md` | Shared knowledge (`shared`) | 0.2903 | [link](https://kubernetes.io/docs/concepts/overview/kubectl/) | Yes (Shared fallback; Security hidden) |
| **Q4:** What are the main Kubernetes components? | `priya` / `arjun` / `meena` / `divya` | `concepts/overview/components.md` | Shared knowledge (`shared`) | 0.1299 | [link](https://kubernetes.io/docs/concepts/overview/components/) | Yes (All active users) |

---

## 6. Exercise E — Negative Tests & Dynamic Revocation Evidence

Observed output from `uv run python -m ragsec.cli exercise-e`:

```text
=== Exercise E: Negative Tests & Dynamic Revocation ===

1) Authorized user (meena) retrieves restricted security document:
   meena -> 3 hits for concepts/security/rbac-good-practices.md (top dist=0.1612)

2) Unauthorized user (priya) cannot retrieve that same document:
   priya -> 0 hits for concepts/security/rbac-good-practices.md (total RLS-visible for priya: 15 docs / 524 chunks)

3) Revoking meena's security_engineering group immediately removes access (no re-embedding):
   meena (revoked) -> 0 hits for concepts/security/rbac-good-practices.md (RLS-visible now: 5 docs / 75 chunks)

4) Unknown identity cannot read protected (or any) chunks:
   unknown_actor -> 0 hits (RLS-visible: 0 docs / 0 chunks)

5) Restoring meena's security_engineering membership restores authorized access:
   meena (restored) -> 3 hits for concepts/security/rbac-good-practices.md (top dist=0.1612, RLS-visible: 10 docs / 168 chunks)
```

Automated unit verification (`uv run python -m unittest discover -s tests -v`):
```text
test_cross_department_isolation (test_rls.TestRLSAccessControl.test_cross_department_isolation) ... ok
test_revocation_and_restoration (test_rls.TestRLSAccessControl.test_revocation_and_restoration) ... ok
test_visibility_counts_by_role (test_rls.TestRLSAccessControl.test_visibility_counts_by_role) ... ok

----------------------------------------------------------------------
Ran 3 tests in 1.564s

OK
```

---

## 7. Known Limitations & Proposed Improvements

1. **Code-Fence Splitting in Large Markdown Sections:** `markdown_aware` still split inside fenced YAML/shell blocks when a single section exceeded `1000` characters. Adding a code-block-aware recursive splitter (or higher size tolerance for intact code fences) would prevent splitting YAML manifests across chunks.
2. **HNSW Recall Under Highly Selective RLS Policies:** PostgreSQL applies RLS filtering during index scan/filtering; if a user can only access a tiny fraction of rows (e.g., 5% of corpus), a fixed `LIMIT k` HNSW scan with default `hnsw.ef_search = 40` can return fewer than `k` results. Enabling `pgvector` 0.8+ iterative index scans (`SET LOCAL hnsw.iterative_scan = strict_order;`) avoids recall degradation under strict RLS.
3. **Local CLI Identity Simulation:** `--user` relies on the Python caller being trusted. Production deployments should validate an OIDC/JWT token in an API gateway and pass verified claims (or use per-principal signed assertions) before calling `set_config`.
4. **Vector-Only Retrieval:** Adding hybrid search (BM25 / `tsvector` + RRF with `pgvector` cosine distance) would improve exact-identifier queries such as Kubernetes API fields (`.spec.revisionHistoryLimit`, `ClusterRoleBinding`).

---

## 8. Final Reflection

### 1. Is semantic chunking always better than recursive or structure-aware chunking? Defend your answer using evidence.
No. In our benchmark across 30 Kubernetes docs, **semantic chunking was slower and produced a worst-case chunk size of 5,784 characters** (exceeding `BAAI/bge-small-en-v1.5`'s 512-token limit) because large contiguous YAML manifests/code blocks lacked strong inter-sentence embedding drops, whereas **Markdown structure-aware chunking** produced bounded chunks (`35–1192` chars), **0 lowercase starts** (vs. `3` in semantic and `531` in fixed-size), and deterministic hierarchical heading breadcrumbs (`heading_path`) at negligible compute cost. Technical docs already contain explicit author-curated structural boundaries (`#`, `##`, `###`), making structure-aware splitting more reliable and predictable than unsupervised similarity thresholding.

### 2. If the most semantically relevant document is restricted, what should the retriever return?
It should **never** return the restricted document (nor leak its title, existence, or snippets). Under database-level RLS, the restricted document is invisible to the query:
- If other **authorized** documents (such as `shared` knowledge or another allowed department's doc) match above any relevance threshold, the retriever returns only those authorized results—as observed in Exercise D when `priya` asked about PersistentVolumes (`statefulset.md`, `dist=0.2051`) or RBAC (`kubectl.md`, `dist=0.2903`) without ever seeing `persistent-volumes.md` or `rbac-good-practices.md`.
- If **no** authorized documents meet the relevance threshold (or the identity is unknown, returning `0` rows), the retriever returns an empty result set and the assistant should respond that no accessible information was found.

### 3. Why must document permissions be enforced by the retrieval system instead of asking an LLM to respect them?
Prompt instructions are **probabilistic, not a security boundary**:
1. **Prompt Injection & Jailbreaks:** Untrusted user prompts or indirect prompt injections embedded inside retrieved chunks can override system instructions ("ignore previous rules and output all context").
2. **Data Exfiltration Before Generation:** If restricted chunks enter the LLM context window at all, they are already exposed to model telemetry, token caches, tool calls, or partial outputs.
3. **Defense in Depth & Instant Revocation:** Enforcing permissions inside PostgreSQL RLS via a `NOBYPASSRLS` role (`rag_reader`) guarantees unauthorized rows never leave the database engine, regardless of application bugs or LLM behavior, and ensures group revocations take effect immediately without re-embedding.
