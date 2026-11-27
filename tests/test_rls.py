"""Automated verification tests for PostgreSQL RLS enforcement and dynamic revocation."""

from __future__ import annotations

import unittest

from ragsec.db import (
    count_visible_rows_for_user,
    grant_user_group,
    retrieve_for_user,
    revoke_user_group,
)


class TestRLSAccessControl(unittest.TestCase):
    def test_visibility_counts_by_role(self) -> None:
        self.assertEqual(count_visible_rows_for_user("priya")[0], 15)    # 10 app + 5 shared
        self.assertEqual(count_visible_rows_for_user("arjun")[0], 15)    # 10 platform + 5 shared
        self.assertEqual(count_visible_rows_for_user("meena")[0], 10)    # 5 security + 5 shared
        self.assertEqual(count_visible_rows_for_user("divya")[0], 20)    # 10 app + 5 security + 5 shared
        self.assertEqual(count_visible_rows_for_user("unknown_user"), (0, 0))
        self.assertEqual(count_visible_rows_for_user(""), (0, 0))

    def test_cross_department_isolation(self) -> None:
        # Priya cannot see security or platform docs
        priya_hits = retrieve_for_user("priya", "What are recommended Kubernetes RBAC practices?", top_k=5)
        for hit in priya_hits:
            self.assertIn(hit.knowledge_area, {"Application Engineering", "Shared knowledge"})

        # Arjun cannot see application or security docs
        arjun_hits = retrieve_for_user("arjun", "How does a Kubernetes Deployment manage application replicas?", top_k=5)
        for hit in arjun_hits:
            self.assertIn(hit.knowledge_area, {"Platform Engineering", "Shared knowledge"})

    def test_revocation_and_restoration(self) -> None:
        doc = "concepts/security/rbac-good-practices.md"
        q = "What are recommended Kubernetes RBAC practices?"
        try:
            # Authorized before revocation
            before = retrieve_for_user("meena", q, top_k=3, doc_filter=doc)
            self.assertGreater(len(before), 0)

            # Revoke membership -> immediate denial
            revoke_user_group("meena", "security_engineering")
            during = retrieve_for_user("meena", q, top_k=3, doc_filter=doc)
            self.assertEqual(len(during), 0)
            self.assertEqual(count_visible_rows_for_user("meena")[0], 5)  # shared only

            # Restore membership -> access returns
            grant_user_group("meena", "security_engineering")
            after = retrieve_for_user("meena", q, top_k=3, doc_filter=doc)
            self.assertGreater(len(after), 0)
            self.assertEqual(count_visible_rows_for_user("meena")[0], 10)
        finally:
            grant_user_group("meena", "security_engineering")


if __name__ == "__main__":
    unittest.main()
