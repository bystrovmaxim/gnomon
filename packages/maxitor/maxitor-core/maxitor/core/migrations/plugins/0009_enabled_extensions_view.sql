CREATE VIEW enabled_extensions_view AS
SELECT enabled_extensions.extension_key, enabled_extensions.package_name, enabled_extensions.version, enabled_extensions.wheel_sha256, enabled_extensions.generation
FROM enabled_extensions;
COMMENT ON VIEW enabled_extensions_view IS 'Activated releases visible to the installer for admission checks.';
COMMENT ON COLUMN enabled_extensions_view.extension_key IS 'Stable ASCII identifier from the extension passport.';
COMMENT ON COLUMN enabled_extensions_view.package_name IS 'Normalized distribution owning the extension.';
COMMENT ON COLUMN enabled_extensions_view.version IS 'Release that last connected successfully.';
COMMENT ON COLUMN enabled_extensions_view.wheel_sha256 IS 'SHA-256 of the activated wheel bytes.';
COMMENT ON COLUMN enabled_extensions_view.generation IS 'Deployment selected at successful activation.';
REVOKE ALL ON enabled_extensions_view FROM PUBLIC, maxitor_installer, maxitor_plugin;
GRANT SELECT ON enabled_extensions_view TO maxitor_installer;
