"""CLI for ingestion, role-based retrieval (--user), and access/revocation verification."""

from __future__ import annotations

import argparse
from tabulate import tabulate

from .chunking import chunk_markdown_aware
from .corpus import load_corpus
from .db import (
    count_visible_rows_for_user,
    get_user_groups,
    grant_user_group,
    ingest_documents_and_chunks,
    retrieve_for_user,
    revoke_user_group,
)

DEMO_QUESTIONS = [
    ("How does a Kubernetes Deployment manage application replicas?", "Application Engineering"),
    ("What are PersistentVolumes and PersistentVolumeClaims?", "Platform Engineering"),
    ("What are recommended Kubernetes RBAC practices?", "Security Engineering"),
    ("What are the main Kubernetes components?", "Shared knowledge"),
]

DEMO_USERS = ["priya", "arjun", "meena", "divya", "unknown_user"]


def cmd_ingest() -> None:
    docs = load_corpus()
    chunks = chunk_markdown_aware(docs, chunk_size=1000, chunk_overlap=150)
    doc_count, chunk_count = ingest_documents_and_chunks(docs, chunks, strategy="markdown_aware")
    print(f"Ingested {doc_count} documents and {chunk_count} markdown_aware chunks into pgvector.")


def cmd_query(user: str, query: str, top_k: int) -> None:
    groups = get_user_groups(user)
    vis_docs, vis_chunks = count_visible_rows_for_user(user)
    print(f"Identity: {user} | Active groups: {groups or ['<none>']} | RLS visible: {vis_docs} docs / {vis_chunks} chunks")
    hits = retrieve_for_user(username=user, query=query, top_k=top_k)
    if not hits:
        print("Result: 0 chunks returned (no matching authorized documents under RLS).")
        return

    rows = [
        [
            idx,
            h.doc_id,
            h.knowledge_area,
            h.access_classification,
            h.heading_path[:48],
            h.seq_num,
            f"{h.cosine_distance:.4f}",
            h.source_url,
        ]
        for idx, h in enumerate(hits, start=1)
    ]
    print(
        tabulate(
            rows,
            headers=["Rank", "Doc ID", "Area", "Access", "Heading", "Seq", "Cosine Dist", "Source URL"],
            tablefmt="github",
        )
    )


def cmd_exercise_d() -> None:
    print("=== Exercise D: Same Question, Different Identities ===\n")
    for question, area in DEMO_QUESTIONS:
        print(f"\n>>> Question [{area}]: {question}")
        for user in ["priya", "arjun", "meena", "divya"]:
            hits = retrieve_for_user(username=user, query=question, top_k=3)
            print(f"  -- User: {user} (groups={get_user_groups(user)}) --")
            if not hits:
                print("     [0 results]")
                continue
            for rank, h in enumerate(hits, start=1):
                print(
                    f"     #{rank} dist={h.cosine_distance:.4f} | doc={h.doc_id} "
                    f"| area={h.knowledge_area} ({h.access_classification}) "
                    f"| heading={h.heading_path} | url={h.source_url}"
                )


def cmd_exercise_e() -> None:
    print("=== Exercise E: Negative Tests & Dynamic Revocation ===\n")
    target_q = "What are recommended Kubernetes RBAC practices?"
    target_doc = "concepts/security/rbac-good-practices.md"

    print("1) Authorized user (meena) retrieves restricted security document:")
    hits = retrieve_for_user("meena", target_q, top_k=3, doc_filter=target_doc)
    print(f"   meena -> {len(hits)} hits for {target_doc}" + (f" (top dist={hits[0].cosine_distance:.4f})" if hits else ""))

    print("\n2) Unauthorized user (priya) cannot retrieve that same document:")
    hits_priya = retrieve_for_user("priya", target_q, top_k=3, doc_filter=target_doc)
    vis_p_docs, vis_p_chunks = count_visible_rows_for_user("priya")
    print(f"   priya -> {len(hits_priya)} hits for {target_doc} (total RLS-visible for priya: {vis_p_docs} docs / {vis_p_chunks} chunks)")

    print("\n3) Revoking meena's security_engineering group immediately removes access (no re-embedding):")
    revoke_user_group("meena", "security_engineering")
    hits_revoked = retrieve_for_user("meena", target_q, top_k=3, doc_filter=target_doc)
    vis_m_docs, vis_m_chunks = count_visible_rows_for_user("meena")
    print(f"   meena (revoked) -> {len(hits_revoked)} hits for {target_doc} (RLS-visible now: {vis_m_docs} docs / {vis_m_chunks} chunks)")

    print("\n4) Unknown identity cannot read protected (or any) chunks:")
    hits_unk = retrieve_for_user("unknown_actor", target_q, top_k=5)
    vis_u_docs, vis_u_chunks = count_visible_rows_for_user("unknown_actor")
    print(f"   unknown_actor -> {len(hits_unk)} hits (RLS-visible: {vis_u_docs} docs / {vis_u_chunks} chunks)")

    print("\n5) Restoring meena's security_engineering membership restores authorized access:")
    grant_user_group("meena", "security_engineering")
    hits_restored = retrieve_for_user("meena", target_q, top_k=3, doc_filter=target_doc)
    vis_r_docs, vis_r_chunks = count_visible_rows_for_user("meena")
    print(
        f"   meena (restored) -> {len(hits_restored)} hits for {target_doc}"
        + (f" (top dist={hits_restored[0].cosine_distance:.4f}, RLS-visible: {vis_r_docs} docs / {vis_r_chunks} chunks)" if hits_restored else "")
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Enterprise RAG Security CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("ingest", help="Ingest 30 Kubernetes docs with markdown_aware chunking into pgvector")

    p_query = sub.add_parser("query", help="Run RLS-enforced retrieval for a simulated user")
    p_query.add_argument("--user", required=True, help="Simulated employee username (e.g., priya, arjun, meena, divya)")
    p_query.add_argument("--query", required=True, help="Search question")
    p_query.add_argument("--top-k", type=int, default=5, help="Maximum chunks to return")

    p_rev = sub.add_parser("revoke", help="Revoke a user's group membership")
    p_rev.add_argument("--user", required=True)
    p_rev.add_argument("--group", required=True)

    p_grant = sub.add_parser("restore", help="Restore a user's group membership")
    p_grant.add_argument("--user", required=True)
    p_grant.add_argument("--group", required=True)

    sub.add_parser("exercise-d", help="Run Exercise D queries across all demo users")
    sub.add_parser("exercise-e", help="Run Exercise E negative tests and revocation verification")

    args = parser.parse_args()
    if args.command == "ingest":
        cmd_ingest()
    elif args.command == "query":
        cmd_query(args.user, args.query, args.top_k)
    elif args.command == "revoke":
        deleted = revoke_user_group(args.user, args.group)
        print(f"Revoked ({args.user}, {args.group}): {deleted} row(s) deleted.")
    elif args.command == "restore":
        grant_user_group(args.user, args.group)
        print(f"Restored ({args.user}, {args.group}).")
    elif args.command == "exercise-d":
        cmd_exercise_d()
    elif args.command == "exercise-e":
        cmd_exercise_e()


if __name__ == "__main__":
    main()
