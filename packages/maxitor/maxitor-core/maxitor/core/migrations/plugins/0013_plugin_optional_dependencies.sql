CREATE TABLE plugin_optional_dependencies (
    id UUID NOT NULL,
    plugin_version_id UUID NOT NULL,
    passport_id TEXT NOT NULL,
    provider_name TEXT NOT NULL,
    version_range TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    CONSTRAINT plugin_optional_dependency_identity UNIQUE (plugin_version_id, passport_id),
    CONSTRAINT plugin_optional_dependency_name UNIQUE (plugin_version_id, provider_name),
    CONSTRAINT plugin_optional_dependency_owner FOREIGN KEY(plugin_version_id) REFERENCES plugin_version (id)
);
COMMENT ON TABLE plugin_optional_dependencies IS 'An optional plugin declared by one reviewed release.';
COMMENT ON COLUMN plugin_optional_dependencies.id IS 'Stable declaration identity.';
COMMENT ON COLUMN plugin_optional_dependencies.plugin_version_id IS 'Consumer release that owns the declaration.';
COMMENT ON COLUMN plugin_optional_dependencies.passport_id IS 'Expected provider passport identity.';
COMMENT ON COLUMN plugin_optional_dependencies.provider_name IS 'Expected short name for navigation and API calls.';
COMMENT ON COLUMN plugin_optional_dependencies.version_range IS 'Accepted versions exactly as declared.';
COMMENT ON COLUMN plugin_optional_dependencies.created_at IS 'Time of marketplace acceptance.';
COMMENT ON COLUMN plugin_optional_dependencies.updated_at IS 'Time of last change. NULL until the first update.';
CREATE INDEX plugin_optional_dependencies_by_provider ON plugin_optional_dependencies (passport_id);
COMMENT ON INDEX plugin_optional_dependencies_by_provider IS 'Find releases declaring this optional provider.';

CREATE TABLE plugin_optional_dependency_versions (
    id UUID NOT NULL,
    valid_from_at TIMESTAMP WITH TIME ZONE NOT NULL,
    valid_to_at TIMESTAMP WITH TIME ZONE NULL,
    valid_during TSTZRANGE GENERATED ALWAYS AS (tstzrange(valid_from_at, valid_to_at)) STORED NOT NULL,
    author_id UUID NULL,
    operation TEXT NOT NULL,
    closed_by UUID NULL,
    closed_operation TEXT NULL,
    plugin_version_id UUID NOT NULL,
    passport_id TEXT NOT NULL,
    provider_name TEXT NOT NULL,
    version_range TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id, valid_from_at),
    CONSTRAINT plugin_optional_dependency_versions_no_overlap EXCLUDE USING gist (id WITH =, valid_during WITH &&)
);
COMMENT ON TABLE plugin_optional_dependency_versions IS 'History of each declared optional dependency.';
COMMENT ON COLUMN plugin_optional_dependency_versions.id IS 'Stable row identity from plugin_optional_dependencies.';
COMMENT ON COLUMN plugin_optional_dependency_versions.valid_from_at IS 'Inclusive start of this release period.';
COMMENT ON COLUMN plugin_optional_dependency_versions.valid_to_at IS 'Exclusive end. NULL for the current period.';
COMMENT ON COLUMN plugin_optional_dependency_versions.valid_during IS 'Period of validity for overlap checks.';
COMMENT ON COLUMN plugin_optional_dependency_versions.author_id IS 'Opening actor. NULL for a system change.';
COMMENT ON COLUMN plugin_optional_dependency_versions.operation IS 'Operation that opened the period.';
COMMENT ON COLUMN plugin_optional_dependency_versions.closed_by IS 'Closing actor. NULL while open or for a system change.';
COMMENT ON COLUMN plugin_optional_dependency_versions.closed_operation IS 'Operation that ended the period. NULL while open.';
COMMENT ON COLUMN plugin_optional_dependency_versions.plugin_version_id IS 'Consumer release that owns the declaration.';
COMMENT ON COLUMN plugin_optional_dependency_versions.passport_id IS 'Expected provider passport identity.';
COMMENT ON COLUMN plugin_optional_dependency_versions.provider_name IS 'Expected short name for navigation and API calls.';
COMMENT ON COLUMN plugin_optional_dependency_versions.version_range IS 'Accepted versions exactly as declared.';
COMMENT ON COLUMN plugin_optional_dependency_versions.created_at IS 'Time of marketplace acceptance.';
COMMENT ON COLUMN plugin_optional_dependency_versions.updated_at IS 'Time of last change. NULL until the first update.';
CREATE UNIQUE INDEX plugin_optional_dependency_versions_open ON plugin_optional_dependency_versions (id) WHERE valid_to_at IS NULL;
COMMENT ON INDEX plugin_optional_dependency_versions_open IS 'At most one open period per declaration.';

GRANT SELECT, INSERT ON plugin_optional_dependencies, plugin_optional_dependency_versions TO maxitor_installer;

CREATE VIEW installing_approvals_view WITH (security_barrier = true) AS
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
