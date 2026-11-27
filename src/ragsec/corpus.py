"""Dataset catalog, frontmatter parsing, and Kubernetes Markdown normalization."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
import yaml

from .config import DATA_ROOT

K8S_DOCS_BASE_URL = "https://kubernetes.io/docs"

# Exact 30 selected Markdown files mapped to knowledge area, access classification, and groups.
CORPUS_MANIFEST: list[tuple[str, str, str, tuple[str, ...]]] = [
    # Application Engineering (10 files)
    ("concepts/workloads/controllers/deployment.md", "Application Engineering", "restricted", ("application_engineering",)),
    ("concepts/workloads/controllers/replicaset.md", "Application Engineering", "restricted", ("application_engineering",)),
    ("concepts/workloads/controllers/statefulset.md", "Application Engineering", "restricted", ("application_engineering",)),
    ("concepts/workloads/controllers/daemonset.md", "Application Engineering", "restricted", ("application_engineering",)),
    ("concepts/workloads/controllers/job.md", "Application Engineering", "restricted", ("application_engineering",)),
    ("concepts/workloads/controllers/cron-jobs.md", "Application Engineering", "restricted", ("application_engineering",)),
    ("concepts/workloads/pods/pod-lifecycle.md", "Application Engineering", "restricted", ("application_engineering",)),
    ("concepts/workloads/pods/init-containers.md", "Application Engineering", "restricted", ("application_engineering",)),
    ("concepts/workloads/pods/probes.md", "Application Engineering", "restricted", ("application_engineering",)),
    ("concepts/workloads/autoscaling/horizontal-pod-autoscale.md", "Application Engineering", "restricted", ("application_engineering",)),
    # Platform Engineering (10 files)
    ("concepts/storage/persistent-volumes.md", "Platform Engineering", "restricted", ("platform_engineering",)),
    ("concepts/storage/volumes.md", "Platform Engineering", "restricted", ("platform_engineering",)),
    ("concepts/storage/storage-classes.md", "Platform Engineering", "restricted", ("platform_engineering",)),
    ("concepts/storage/dynamic-provisioning.md", "Platform Engineering", "restricted", ("platform_engineering",)),
    ("concepts/storage/ephemeral-volumes.md", "Platform Engineering", "restricted", ("platform_engineering",)),
    ("concepts/storage/ephemeral-storage.md", "Platform Engineering", "restricted", ("platform_engineering",)),
    ("concepts/storage/projected-volumes.md", "Platform Engineering", "restricted", ("platform_engineering",)),
    ("concepts/storage/volume-snapshots.md", "Platform Engineering", "restricted", ("platform_engineering",)),
    ("concepts/storage/storage-capacity.md", "Platform Engineering", "restricted", ("platform_engineering",)),
    ("concepts/storage/volume-health-monitoring.md", "Platform Engineering", "restricted", ("platform_engineering",)),
    # Security Engineering (5 files)
    ("concepts/security/rbac-good-practices.md", "Security Engineering", "restricted", ("security_engineering",)),
    ("concepts/security/pod-security-standards.md", "Security Engineering", "restricted", ("security_engineering",)),
    ("concepts/security/pod-security-admission.md", "Security Engineering", "restricted", ("security_engineering",)),
    ("concepts/security/secrets-good-practices.md", "Security Engineering", "restricted", ("security_engineering",)),
    ("concepts/security/controlling-access.md", "Security Engineering", "restricted", ("security_engineering",)),
    # Shared Knowledge (5 files)
    ("concepts/overview/components.md", "Shared knowledge", "shared", ()),
    ("concepts/overview/kubernetes-api.md", "Shared knowledge", "shared", ()),
    ("concepts/overview/kubectl.md", "Shared knowledge", "shared", ()),
    ("concepts/overview/working-with-objects/namespaces.md", "Shared knowledge", "shared", ()),
    ("concepts/overview/working-with-objects/labels.md", "Shared knowledge", "shared", ()),
]

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_GLOSSARY_TEXT_RE = re.compile(r'\{\{<\s*glossary_tooltip\b[^>]*\btext="([^"]+)"[^>]*>\}\}')
_GLOSSARY_TERM_RE = re.compile(r'\{\{<\s*glossary_tooltip\b[^>]*\bterm_id="([^"]+)"[^>]*>\}\}')
_FEATURE_STATE_RE = re.compile(r'\{\{<\s*feature-state\b[^>]*\bstate="([^"]+)"[^>]*>\}\}')
_SHORTCODE_RE = re.compile(r"\{\{[<%].*?[>%]\}\}", re.DOTALL)


@dataclass(frozen=True)
class SourceDocument:
    doc_id: str
    filename: str
    title: str
    source_path: str
    source_url: str
    knowledge_area: str
    access_classification: str
    allowed_groups: tuple[str, ...]
    raw_markdown: str
    clean_markdown: str


def _clean_hugo_markdown(body: str) -> str:
    """Strip Hugo frontmatter artifacts and glossary shortcodes into clean Markdown."""
    text = _HTML_COMMENT_RE.sub("", body)
    text = _GLOSSARY_TEXT_RE.sub(r"\1", text)
    text = _GLOSSARY_TERM_RE.sub(lambda m: m.group(1).replace("-", " "), text)
    text = _FEATURE_STATE_RE.sub(lambda m: f"[Feature state: {m.group(1)}]", text)
    text = _SHORTCODE_RE.sub("", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _parse_frontmatter(raw_text: str, fallback_title: str) -> tuple[str, str]:
    match = _FRONTMATTER_RE.match(raw_text)
    if not match:
        return fallback_title, raw_text
    fm_raw = match.group(1)
    body = raw_text[match.end():]
    try:
        meta = yaml.safe_load(fm_raw) or {}
    except yaml.YAMLError:
        meta = {}
    title = str(meta.get("title") or fallback_title).strip()
    return title, body


def load_corpus(data_root: Path = DATA_ROOT) -> list[SourceDocument]:
    """Load and normalize the 30 curated Kubernetes Markdown documents."""
    docs: list[SourceDocument] = []
    for rel_path, area, classification, groups in CORPUS_MANIFEST:
        full_path = data_root / rel_path
        if not full_path.exists():
            raise FileNotFoundError(f"Missing corpus file: {full_path}")
        raw_text = full_path.read_text(encoding="utf-8")
        fallback_title = full_path.stem.replace("-", " ").title()
        title, body = _parse_frontmatter(raw_text, fallback_title)
        clean_md = _clean_hugo_markdown(body)
        # Ensure top-level heading matches document title if none starts the file
        if not clean_md.startswith("# "):
            clean_md = f"# {title}\n\n{clean_md}"
        slug = rel_path[:-3]  # strip .md
        docs.append(
            SourceDocument(
                doc_id=rel_path,
                filename=full_path.name,
                title=title,
                source_path=f"content/en/docs/{rel_path}",
                source_url=f"{K8S_DOCS_BASE_URL}/{slug}/",
                knowledge_area=area,
                access_classification=classification,
                allowed_groups=groups,
                raw_markdown=raw_text,
                clean_markdown=clean_md,
            )
        )
    return docs
