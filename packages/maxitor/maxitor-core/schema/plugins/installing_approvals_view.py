"""Approval evidence scoped to an open installation and its direct relationships."""

APPROVALS = """CREATE VIEW installing_approvals_view WITH (security_barrier = true) AS
WITH attempts AS (
    SELECT o.organization_id, o.id AS attempt_id, h.valid_from_at AS attempt_started_at,
           o.plugin_version_id AS candidate, p.passport_id
    FROM organization_plugin o
    JOIN organization_plugin_versions h ON h.organization_id=o.organization_id AND h.id=o.id
        AND h.plugin_version_id=o.plugin_version_id AND h.state='installing' AND h.valid_to_at IS NULL
    JOIN plugin p ON p.id=o.plugin_id
    WHERE o.state='installing'
), edges AS (
    SELECT plugin_version_id, passport_id FROM plugin_dependency
    UNION ALL
    SELECT plugin_version_id, passport_id FROM plugin_optional_dependencies
), relevant AS (
    SELECT DISTINCT a.organization_id, a.attempt_id, a.attempt_started_at,
           h.id AS organization_plugin_id, v.id AS plugin_version_id, v.sha256
    FROM attempts a
    JOIN organization_plugin_versions h ON h.organization_id=a.organization_id
        AND (h.valid_during @> a.attempt_started_at OR h.valid_to_at IS NULL)
        AND (h.state IN ('enabled','disabled') OR h.id=a.attempt_id)
    JOIN plugin_version v ON v.id=h.plugin_version_id AND v.plugin_id=h.plugin_id
    JOIN plugin p ON p.id=v.plugin_id
    JOIN plugin_event_journals j ON j.plugin_version_id=v.id AND j.scope='organization'
    WHERE h.id=a.attempt_id OR EXISTS (
        SELECT 1 FROM edges d WHERE (d.plugin_version_id=a.candidate AND d.passport_id=p.passport_id)
            OR (d.plugin_version_id=v.id AND d.passport_id=a.passport_id)
    )
)
SELECT r.organization_id, r.attempt_id, r.attempt_started_at, r.organization_plugin_id, r.plugin_version_id,
       previous.n=1 AS approved_at_review, live.generation IS NOT NULL AS approved_now,
       CASE WHEN previous.n=0 AND live.generation IS NULL THEN NOT EXISTS (
           SELECT 1 FROM organization_journal_grant_versions g
           WHERE g.organization_id=r.organization_id AND g.organization_plugin_id=r.organization_plugin_id
             AND g.plugin_version_id=r.plugin_version_id AND g.wheel_digest=r.sha256
             AND g.ended_at IS NULL AND g.valid_from_at>r.attempt_started_at
       ) ELSE previous.n=1 AND live.generation IS NOT NULL AND previous.generation=live.generation
              AND previous.continuous END AS same_generation
FROM relevant r
CROSS JOIN LATERAL (
    SELECT count(*) AS n, (array_agg(g.generation))[1] AS generation, bool_and(g.valid_to_at IS NULL) AS continuous
    FROM organization_journal_grant_versions g
    WHERE g.organization_id=r.organization_id AND g.organization_plugin_id=r.organization_plugin_id
      AND g.plugin_version_id=r.plugin_version_id AND g.wheel_digest=r.sha256
      AND g.valid_during @> r.attempt_started_at AND g.started_at<=r.attempt_started_at AND g.ended_at IS NULL
) previous
LEFT JOIN organization_journal_grants live ON live.organization_id=r.organization_id
    AND live.organization_plugin_id=r.organization_plugin_id AND live.plugin_version_id=r.plugin_version_id
    AND live.wheel_digest=r.sha256 AND live.ended_at IS NULL AND live.started_at<=statement_timestamp();
COMMENT ON VIEW installing_approvals_view IS 'Installer evidence for the current attempt and its protected peers.';
COMMENT ON COLUMN installing_approvals_view.organization_id IS 'Organization containing both selections.';
COMMENT ON COLUMN installing_approvals_view.attempt_id IS 'Installation still waiting for activation.';
COMMENT ON COLUMN installing_approvals_view.attempt_started_at IS 'Opening instant of the pending period.';
COMMENT ON COLUMN installing_approvals_view.organization_plugin_id IS 'Protected installation involved in the decision.';
COMMENT ON COLUMN installing_approvals_view.plugin_version_id IS 'Exact protected release.';
COMMENT ON COLUMN installing_approvals_view.approved_at_review IS 'A single approval covered the reviewed wheel at opening.';
COMMENT ON COLUMN installing_approvals_view.approved_now IS 'An approval covers that wheel now.';
COMMENT ON COLUMN installing_approvals_view.same_generation IS 'Approval or absence has continued without interruption.';
REVOKE ALL ON installing_approvals_view FROM PUBLIC, maxitor_plugin, maxitor_installer;
GRANT SELECT ON installing_approvals_view TO maxitor_installer;
"""
