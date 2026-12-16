CREATE TABLE channel_codes (
    code TEXT NOT NULL,
    display_name TEXT NOT NULL,
    is_obsolete BOOLEAN NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (code)
);
COMMENT ON TABLE channel_codes IS 'Closed event channel dictionary.';
COMMENT ON COLUMN channel_codes.code IS 'Stable event channel code.';
COMMENT ON COLUMN channel_codes.display_name IS 'English label of the channel.';
COMMENT ON COLUMN channel_codes.is_obsolete IS 'Whether new declarations must stop using this code.';
COMMENT ON COLUMN channel_codes.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN channel_codes.updated_at IS 'Time of last change. NULL until the first update.';

INSERT INTO channel_codes (code, display_name, is_obsolete, created_at, updated_at) VALUES
    ('debug', 'Debug', false, CURRENT_TIMESTAMP, NULL),
    ('business', 'Business', false, CURRENT_TIMESTAMP, NULL),
    ('security', 'Security', false, CURRENT_TIMESTAMP, NULL),
    ('compliance', 'Compliance', false, CURRENT_TIMESTAMP, NULL),
    ('error', 'Error', false, CURRENT_TIMESTAMP, NULL);

CREATE TABLE level_codes (
    code TEXT NOT NULL,
    display_name TEXT NOT NULL,
    is_obsolete BOOLEAN NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (code)
);
COMMENT ON TABLE level_codes IS 'Closed event level dictionary.';
COMMENT ON COLUMN level_codes.code IS 'Stable event level code.';
COMMENT ON COLUMN level_codes.display_name IS 'English label of the level.';
COMMENT ON COLUMN level_codes.is_obsolete IS 'Whether new declarations must stop using this code.';
COMMENT ON COLUMN level_codes.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN level_codes.updated_at IS 'Time of last change. NULL until the first update.';

INSERT INTO level_codes (code, display_name, is_obsolete, created_at, updated_at) VALUES
    ('info', 'Info', false, CURRENT_TIMESTAMP, NULL),
    ('warning', 'Warning', false, CURRENT_TIMESTAMP, NULL),
    ('critical', 'Critical', false, CURRENT_TIMESTAMP, NULL);

CREATE TABLE plugin_event_types (
    id UUID NOT NULL,
    plugin_version_id UUID NOT NULL,
    name TEXT NOT NULL,
    payload_schema TEXT NOT NULL,
    schema_digest TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    UNIQUE (plugin_version_id, name),
    FOREIGN KEY(plugin_version_id) REFERENCES plugin_version (id)
);
COMMENT ON TABLE plugin_event_types IS 'One typed organization event per plugin version.';
COMMENT ON COLUMN plugin_event_types.id IS 'Stable record identity.';
COMMENT ON COLUMN plugin_event_types.plugin_version_id IS 'Release in plugin_version that owns this declaration.';
COMMENT ON COLUMN plugin_event_types.name IS 'Event name unique within its writer.';
COMMENT ON COLUMN plugin_event_types.payload_schema IS 'Canonical JSON contract of the serialized payload.';
COMMENT ON COLUMN plugin_event_types.schema_digest IS 'SHA-256 of the canonical payload contract.';
COMMENT ON COLUMN plugin_event_types.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN plugin_event_types.updated_at IS 'Time of last change. NULL until the first update.';

CREATE TABLE plugin_event_type_versions (
    id UUID NOT NULL,
    valid_from_at TIMESTAMP WITH TIME ZONE NOT NULL,
    valid_to_at TIMESTAMP WITH TIME ZONE NULL,
    valid_during TSTZRANGE GENERATED ALWAYS AS (tstzrange(valid_from_at, valid_to_at)) STORED NOT NULL,
    author_id UUID NULL,
    operation TEXT NOT NULL,
    closed_by UUID NULL,
    closed_operation TEXT NULL,
    plugin_version_id UUID NOT NULL,
    name TEXT NOT NULL,
    payload_schema TEXT NOT NULL,
    schema_digest TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id, valid_from_at),
    CONSTRAINT plugin_event_type_versions_no_overlap EXCLUDE USING gist (id WITH =, valid_during WITH &&)
);
COMMENT ON TABLE plugin_event_type_versions IS 'History of plugin_event_types.';
COMMENT ON COLUMN plugin_event_type_versions.id IS 'Stable row identity from plugin_event_types.';
COMMENT ON COLUMN plugin_event_type_versions.valid_from_at IS 'Inclusive opening time.';
COMMENT ON COLUMN plugin_event_type_versions.valid_to_at IS 'Exclusive end. NULL while open.';
COMMENT ON COLUMN plugin_event_type_versions.valid_during IS 'Half-open validity interval.';
COMMENT ON COLUMN plugin_event_type_versions.author_id IS 'Opening actor. NULL for a system operation.';
COMMENT ON COLUMN plugin_event_type_versions.operation IS 'Operation that opened this interval.';
COMMENT ON COLUMN plugin_event_type_versions.closed_by IS 'Closing actor. NULL while open or for a system operation.';
COMMENT ON COLUMN plugin_event_type_versions.closed_operation IS 'Closing operation. NULL while open.';
COMMENT ON COLUMN plugin_event_type_versions.plugin_version_id IS 'Release in plugin_version that owns this declaration.';
COMMENT ON COLUMN plugin_event_type_versions.name IS 'Event name unique within its writer.';
COMMENT ON COLUMN plugin_event_type_versions.payload_schema IS 'Canonical JSON contract of the serialized payload.';
COMMENT ON COLUMN plugin_event_type_versions.schema_digest IS 'SHA-256 of the canonical payload contract.';
COMMENT ON COLUMN plugin_event_type_versions.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN plugin_event_type_versions.updated_at IS 'Time of last change. NULL until the first update.';
CREATE UNIQUE INDEX plugin_event_type_versions_open ON plugin_event_type_versions (id) WHERE valid_to_at IS NULL;
COMMENT ON INDEX plugin_event_type_versions_open IS 'At most one open interval per record.';

CREATE TABLE plugin_event_offers (
    id UUID NOT NULL,
    plugin_event_type_id UUID NOT NULL,
    channel_code TEXT NOT NULL,
    level_code TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    UNIQUE (plugin_event_type_id, channel_code, level_code),
    FOREIGN KEY(plugin_event_type_id) REFERENCES plugin_event_types (id),
    FOREIGN KEY(channel_code) REFERENCES channel_codes (code),
    FOREIGN KEY(level_code) REFERENCES level_codes (code)
);
COMMENT ON TABLE plugin_event_offers IS 'One explicit offer in the event contract.';
COMMENT ON COLUMN plugin_event_offers.id IS 'Stable record identity.';
COMMENT ON COLUMN plugin_event_offers.plugin_event_type_id IS 'Owner from plugin_event_types.';
COMMENT ON COLUMN plugin_event_offers.channel_code IS 'Selected channel from channel_codes.';
COMMENT ON COLUMN plugin_event_offers.level_code IS 'Selected level from level_codes.';
COMMENT ON COLUMN plugin_event_offers.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN plugin_event_offers.updated_at IS 'Time of last change. NULL until the first update.';

CREATE TABLE plugin_event_offer_versions (
    id UUID NOT NULL,
    valid_from_at TIMESTAMP WITH TIME ZONE NOT NULL,
    valid_to_at TIMESTAMP WITH TIME ZONE NULL,
    valid_during TSTZRANGE GENERATED ALWAYS AS (tstzrange(valid_from_at, valid_to_at)) STORED NOT NULL,
    author_id UUID NULL,
    operation TEXT NOT NULL,
    closed_by UUID NULL,
    closed_operation TEXT NULL,
    plugin_event_type_id UUID NOT NULL,
    channel_code TEXT NOT NULL,
    level_code TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id, valid_from_at),
    CONSTRAINT plugin_event_offer_versions_no_overlap EXCLUDE USING gist (id WITH =, valid_during WITH &&)
);
COMMENT ON TABLE plugin_event_offer_versions IS 'History of plugin_event_offers.';
COMMENT ON COLUMN plugin_event_offer_versions.id IS 'Stable row identity from plugin_event_offers.';
COMMENT ON COLUMN plugin_event_offer_versions.valid_from_at IS 'Inclusive opening time.';
COMMENT ON COLUMN plugin_event_offer_versions.valid_to_at IS 'Exclusive end. NULL while open.';
COMMENT ON COLUMN plugin_event_offer_versions.valid_during IS 'Half-open validity interval.';
COMMENT ON COLUMN plugin_event_offer_versions.author_id IS 'Opening actor. NULL for a system operation.';
COMMENT ON COLUMN plugin_event_offer_versions.operation IS 'Operation that opened this interval.';
COMMENT ON COLUMN plugin_event_offer_versions.closed_by IS 'Closing actor. NULL while open or for a system operation.';
COMMENT ON COLUMN plugin_event_offer_versions.closed_operation IS 'Closing operation. NULL while open.';
COMMENT ON COLUMN plugin_event_offer_versions.plugin_event_type_id IS 'Owner from plugin_event_types.';
COMMENT ON COLUMN plugin_event_offer_versions.channel_code IS 'Selected channel from channel_codes.';
COMMENT ON COLUMN plugin_event_offer_versions.level_code IS 'Selected level from level_codes.';
COMMENT ON COLUMN plugin_event_offer_versions.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN plugin_event_offer_versions.updated_at IS 'Time of last change. NULL until the first update.';
CREATE UNIQUE INDEX plugin_event_offer_versions_open ON plugin_event_offer_versions (id) WHERE valid_to_at IS NULL;
COMMENT ON INDEX plugin_event_offer_versions_open IS 'At most one open interval per record.';

CREATE TABLE plugin_event_subscriptions (
    id UUID NOT NULL,
    plugin_version_id UUID NOT NULL,
    ordinal INTEGER NOT NULL,
    writer_key TEXT NOT NULL,
    receiver TEXT NOT NULL,
    receiver_schema TEXT NOT NULL,
    any_event BOOLEAN NOT NULL,
    any_channel BOOLEAN NOT NULL,
    any_level BOOLEAN NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    UNIQUE (plugin_version_id, ordinal),
    CHECK (ordinal >= 0),
    FOREIGN KEY(plugin_version_id) REFERENCES plugin_version (id)
);
COMMENT ON TABLE plugin_event_subscriptions IS 'One ordinary event subscription of a release.';
COMMENT ON COLUMN plugin_event_subscriptions.id IS 'Stable record identity.';
COMMENT ON COLUMN plugin_event_subscriptions.plugin_version_id IS 'Release in plugin_version that owns this declaration.';
COMMENT ON COLUMN plugin_event_subscriptions.ordinal IS 'Zero-based position of the declaration.';
COMMENT ON COLUMN plugin_event_subscriptions.writer_key IS 'Core or direct writer identity.';
COMMENT ON COLUMN plugin_event_subscriptions.receiver IS 'Registered receiver path relative to the plugin API.';
COMMENT ON COLUMN plugin_event_subscriptions.receiver_schema IS 'Canonical JSON of the receiver action, roles and envelope.';
COMMENT ON COLUMN plugin_event_subscriptions.any_event IS 'Accept current and future event names.';
COMMENT ON COLUMN plugin_event_subscriptions.any_channel IS 'Accept current and future channels.';
COMMENT ON COLUMN plugin_event_subscriptions.any_level IS 'Accept current and future levels.';
COMMENT ON COLUMN plugin_event_subscriptions.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN plugin_event_subscriptions.updated_at IS 'Time of last change. NULL until the first update.';
CREATE INDEX plugin_event_subscriptions_by_writer ON plugin_event_subscriptions (writer_key);
COMMENT ON INDEX plugin_event_subscriptions_by_writer IS 'Find subscribers affected by a release.';

CREATE TABLE plugin_event_subscription_versions (
    id UUID NOT NULL,
    valid_from_at TIMESTAMP WITH TIME ZONE NOT NULL,
    valid_to_at TIMESTAMP WITH TIME ZONE NULL,
    valid_during TSTZRANGE GENERATED ALWAYS AS (tstzrange(valid_from_at, valid_to_at)) STORED NOT NULL,
    author_id UUID NULL,
    operation TEXT NOT NULL,
    closed_by UUID NULL,
    closed_operation TEXT NULL,
    plugin_version_id UUID NOT NULL,
    ordinal INTEGER NOT NULL,
    writer_key TEXT NOT NULL,
    receiver TEXT NOT NULL,
    receiver_schema TEXT NOT NULL,
    any_event BOOLEAN NOT NULL,
    any_channel BOOLEAN NOT NULL,
    any_level BOOLEAN NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id, valid_from_at),
    CONSTRAINT plugin_event_subscription_versions_no_overlap EXCLUDE USING gist (id WITH =, valid_during WITH &&)
);
COMMENT ON TABLE plugin_event_subscription_versions IS 'History of plugin_event_subscriptions.';
COMMENT ON COLUMN plugin_event_subscription_versions.id IS 'Stable row identity from plugin_event_subscriptions.';
COMMENT ON COLUMN plugin_event_subscription_versions.valid_from_at IS 'Inclusive opening time.';
COMMENT ON COLUMN plugin_event_subscription_versions.valid_to_at IS 'Exclusive end. NULL while open.';
COMMENT ON COLUMN plugin_event_subscription_versions.valid_during IS 'Half-open validity interval.';
COMMENT ON COLUMN plugin_event_subscription_versions.author_id IS 'Opening actor. NULL for a system operation.';
COMMENT ON COLUMN plugin_event_subscription_versions.operation IS 'Operation that opened this interval.';
COMMENT ON COLUMN plugin_event_subscription_versions.closed_by IS 'Closing actor. NULL while open or for a system operation.';
COMMENT ON COLUMN plugin_event_subscription_versions.closed_operation IS 'Closing operation. NULL while open.';
COMMENT ON COLUMN plugin_event_subscription_versions.plugin_version_id IS 'Release in plugin_version that owns this declaration.';
COMMENT ON COLUMN plugin_event_subscription_versions.ordinal IS 'Zero-based position of the declaration.';
COMMENT ON COLUMN plugin_event_subscription_versions.writer_key IS 'Core or direct writer identity.';
COMMENT ON COLUMN plugin_event_subscription_versions.receiver IS 'Registered receiver path relative to the plugin API.';
COMMENT ON COLUMN plugin_event_subscription_versions.receiver_schema IS 'Canonical JSON of the receiver action, roles and envelope.';
COMMENT ON COLUMN plugin_event_subscription_versions.any_event IS 'Accept current and future event names.';
COMMENT ON COLUMN plugin_event_subscription_versions.any_channel IS 'Accept current and future channels.';
COMMENT ON COLUMN plugin_event_subscription_versions.any_level IS 'Accept current and future levels.';
COMMENT ON COLUMN plugin_event_subscription_versions.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN plugin_event_subscription_versions.updated_at IS 'Time of last change. NULL until the first update.';
CREATE UNIQUE INDEX plugin_event_subscription_versions_open ON plugin_event_subscription_versions (id) WHERE valid_to_at IS NULL;
COMMENT ON INDEX plugin_event_subscription_versions_open IS 'At most one open interval per record.';

CREATE TABLE plugin_event_names (
    id UUID NOT NULL,
    plugin_event_subscription_id UUID NOT NULL,
    name TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    UNIQUE (plugin_event_subscription_id, name),
    FOREIGN KEY(plugin_event_subscription_id) REFERENCES plugin_event_subscriptions (id)
);
COMMENT ON TABLE plugin_event_names IS 'One explicit name in the event contract.';
COMMENT ON COLUMN plugin_event_names.id IS 'Stable record identity.';
COMMENT ON COLUMN plugin_event_names.plugin_event_subscription_id IS 'Owner from plugin_event_subscriptions.';
COMMENT ON COLUMN plugin_event_names.name IS 'Selected event name.';
COMMENT ON COLUMN plugin_event_names.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN plugin_event_names.updated_at IS 'Time of last change. NULL until the first update.';

CREATE TABLE plugin_event_name_versions (
    id UUID NOT NULL,
    valid_from_at TIMESTAMP WITH TIME ZONE NOT NULL,
    valid_to_at TIMESTAMP WITH TIME ZONE NULL,
    valid_during TSTZRANGE GENERATED ALWAYS AS (tstzrange(valid_from_at, valid_to_at)) STORED NOT NULL,
    author_id UUID NULL,
    operation TEXT NOT NULL,
    closed_by UUID NULL,
    closed_operation TEXT NULL,
    plugin_event_subscription_id UUID NOT NULL,
    name TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id, valid_from_at),
    CONSTRAINT plugin_event_name_versions_no_overlap EXCLUDE USING gist (id WITH =, valid_during WITH &&)
);
COMMENT ON TABLE plugin_event_name_versions IS 'History of plugin_event_names.';
COMMENT ON COLUMN plugin_event_name_versions.id IS 'Stable row identity from plugin_event_names.';
COMMENT ON COLUMN plugin_event_name_versions.valid_from_at IS 'Inclusive opening time.';
COMMENT ON COLUMN plugin_event_name_versions.valid_to_at IS 'Exclusive end. NULL while open.';
COMMENT ON COLUMN plugin_event_name_versions.valid_during IS 'Half-open validity interval.';
COMMENT ON COLUMN plugin_event_name_versions.author_id IS 'Opening actor. NULL for a system operation.';
COMMENT ON COLUMN plugin_event_name_versions.operation IS 'Operation that opened this interval.';
COMMENT ON COLUMN plugin_event_name_versions.closed_by IS 'Closing actor. NULL while open or for a system operation.';
COMMENT ON COLUMN plugin_event_name_versions.closed_operation IS 'Closing operation. NULL while open.';
COMMENT ON COLUMN plugin_event_name_versions.plugin_event_subscription_id IS 'Owner from plugin_event_subscriptions.';
COMMENT ON COLUMN plugin_event_name_versions.name IS 'Selected event name.';
COMMENT ON COLUMN plugin_event_name_versions.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN plugin_event_name_versions.updated_at IS 'Time of last change. NULL until the first update.';
CREATE UNIQUE INDEX plugin_event_name_versions_open ON plugin_event_name_versions (id) WHERE valid_to_at IS NULL;
COMMENT ON INDEX plugin_event_name_versions_open IS 'At most one open interval per record.';

CREATE TABLE plugin_event_channels (
    id UUID NOT NULL,
    plugin_event_subscription_id UUID NOT NULL,
    channel_code TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    UNIQUE (plugin_event_subscription_id, channel_code),
    FOREIGN KEY(plugin_event_subscription_id) REFERENCES plugin_event_subscriptions (id),
    FOREIGN KEY(channel_code) REFERENCES channel_codes (code)
);
COMMENT ON TABLE plugin_event_channels IS 'One explicit channel in the event contract.';
COMMENT ON COLUMN plugin_event_channels.id IS 'Stable record identity.';
COMMENT ON COLUMN plugin_event_channels.plugin_event_subscription_id IS 'Owner from plugin_event_subscriptions.';
COMMENT ON COLUMN plugin_event_channels.channel_code IS 'Selected channel from channel_codes.';
COMMENT ON COLUMN plugin_event_channels.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN plugin_event_channels.updated_at IS 'Time of last change. NULL until the first update.';

CREATE TABLE plugin_event_channel_versions (
    id UUID NOT NULL,
    valid_from_at TIMESTAMP WITH TIME ZONE NOT NULL,
    valid_to_at TIMESTAMP WITH TIME ZONE NULL,
    valid_during TSTZRANGE GENERATED ALWAYS AS (tstzrange(valid_from_at, valid_to_at)) STORED NOT NULL,
    author_id UUID NULL,
    operation TEXT NOT NULL,
    closed_by UUID NULL,
    closed_operation TEXT NULL,
    plugin_event_subscription_id UUID NOT NULL,
    channel_code TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id, valid_from_at),
    CONSTRAINT plugin_event_channel_versions_no_overlap EXCLUDE USING gist (id WITH =, valid_during WITH &&)
);
COMMENT ON TABLE plugin_event_channel_versions IS 'History of plugin_event_channels.';
COMMENT ON COLUMN plugin_event_channel_versions.id IS 'Stable row identity from plugin_event_channels.';
COMMENT ON COLUMN plugin_event_channel_versions.valid_from_at IS 'Inclusive opening time.';
COMMENT ON COLUMN plugin_event_channel_versions.valid_to_at IS 'Exclusive end. NULL while open.';
COMMENT ON COLUMN plugin_event_channel_versions.valid_during IS 'Half-open validity interval.';
COMMENT ON COLUMN plugin_event_channel_versions.author_id IS 'Opening actor. NULL for a system operation.';
COMMENT ON COLUMN plugin_event_channel_versions.operation IS 'Operation that opened this interval.';
COMMENT ON COLUMN plugin_event_channel_versions.closed_by IS 'Closing actor. NULL while open or for a system operation.';
COMMENT ON COLUMN plugin_event_channel_versions.closed_operation IS 'Closing operation. NULL while open.';
COMMENT ON COLUMN plugin_event_channel_versions.plugin_event_subscription_id IS 'Owner from plugin_event_subscriptions.';
COMMENT ON COLUMN plugin_event_channel_versions.channel_code IS 'Selected channel from channel_codes.';
COMMENT ON COLUMN plugin_event_channel_versions.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN plugin_event_channel_versions.updated_at IS 'Time of last change. NULL until the first update.';
CREATE UNIQUE INDEX plugin_event_channel_versions_open ON plugin_event_channel_versions (id) WHERE valid_to_at IS NULL;
COMMENT ON INDEX plugin_event_channel_versions_open IS 'At most one open interval per record.';

CREATE TABLE plugin_event_levels (
    id UUID NOT NULL,
    plugin_event_subscription_id UUID NOT NULL,
    level_code TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    UNIQUE (plugin_event_subscription_id, level_code),
    FOREIGN KEY(plugin_event_subscription_id) REFERENCES plugin_event_subscriptions (id),
    FOREIGN KEY(level_code) REFERENCES level_codes (code)
);
COMMENT ON TABLE plugin_event_levels IS 'One explicit level in the event contract.';
COMMENT ON COLUMN plugin_event_levels.id IS 'Stable record identity.';
COMMENT ON COLUMN plugin_event_levels.plugin_event_subscription_id IS 'Owner from plugin_event_subscriptions.';
COMMENT ON COLUMN plugin_event_levels.level_code IS 'Selected level from level_codes.';
COMMENT ON COLUMN plugin_event_levels.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN plugin_event_levels.updated_at IS 'Time of last change. NULL until the first update.';

CREATE TABLE plugin_event_level_versions (
    id UUID NOT NULL,
    valid_from_at TIMESTAMP WITH TIME ZONE NOT NULL,
    valid_to_at TIMESTAMP WITH TIME ZONE NULL,
    valid_during TSTZRANGE GENERATED ALWAYS AS (tstzrange(valid_from_at, valid_to_at)) STORED NOT NULL,
    author_id UUID NULL,
    operation TEXT NOT NULL,
    closed_by UUID NULL,
    closed_operation TEXT NULL,
    plugin_event_subscription_id UUID NOT NULL,
    level_code TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id, valid_from_at),
    CONSTRAINT plugin_event_level_versions_no_overlap EXCLUDE USING gist (id WITH =, valid_during WITH &&)
);
COMMENT ON TABLE plugin_event_level_versions IS 'History of plugin_event_levels.';
COMMENT ON COLUMN plugin_event_level_versions.id IS 'Stable row identity from plugin_event_levels.';
COMMENT ON COLUMN plugin_event_level_versions.valid_from_at IS 'Inclusive opening time.';
COMMENT ON COLUMN plugin_event_level_versions.valid_to_at IS 'Exclusive end. NULL while open.';
COMMENT ON COLUMN plugin_event_level_versions.valid_during IS 'Half-open validity interval.';
COMMENT ON COLUMN plugin_event_level_versions.author_id IS 'Opening actor. NULL for a system operation.';
COMMENT ON COLUMN plugin_event_level_versions.operation IS 'Operation that opened this interval.';
COMMENT ON COLUMN plugin_event_level_versions.closed_by IS 'Closing actor. NULL while open or for a system operation.';
COMMENT ON COLUMN plugin_event_level_versions.closed_operation IS 'Closing operation. NULL while open.';
COMMENT ON COLUMN plugin_event_level_versions.plugin_event_subscription_id IS 'Owner from plugin_event_subscriptions.';
COMMENT ON COLUMN plugin_event_level_versions.level_code IS 'Selected level from level_codes.';
COMMENT ON COLUMN plugin_event_level_versions.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN plugin_event_level_versions.updated_at IS 'Time of last change. NULL until the first update.';
CREATE UNIQUE INDEX plugin_event_level_versions_open ON plugin_event_level_versions (id) WHERE valid_to_at IS NULL;
COMMENT ON INDEX plugin_event_level_versions_open IS 'At most one open interval per record.';

CREATE TABLE plugin_event_captures (
    id UUID NOT NULL,
    plugin_version_id UUID NOT NULL,
    capture_format INTEGER NOT NULL,
    catalog_digest TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    CHECK (capture_format > 0),
    UNIQUE (plugin_version_id),
    FOREIGN KEY(plugin_version_id) REFERENCES plugin_version (id)
);
COMMENT ON TABLE plugin_event_captures IS 'Capture support verified for a plugin release.';
COMMENT ON COLUMN plugin_event_captures.id IS 'Stable record identity.';
COMMENT ON COLUMN plugin_event_captures.plugin_version_id IS 'Release in plugin_version that owns this declaration.';
COMMENT ON COLUMN plugin_event_captures.capture_format IS 'Supported capture protocol version.';
COMMENT ON COLUMN plugin_event_captures.catalog_digest IS 'SHA-256 of the verified organization catalog.';
COMMENT ON COLUMN plugin_event_captures.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN plugin_event_captures.updated_at IS 'Time of last change. NULL until the first update.';

CREATE TABLE plugin_event_capture_versions (
    id UUID NOT NULL,
    valid_from_at TIMESTAMP WITH TIME ZONE NOT NULL,
    valid_to_at TIMESTAMP WITH TIME ZONE NULL,
    valid_during TSTZRANGE GENERATED ALWAYS AS (tstzrange(valid_from_at, valid_to_at)) STORED NOT NULL,
    author_id UUID NULL,
    operation TEXT NOT NULL,
    closed_by UUID NULL,
    closed_operation TEXT NULL,
    plugin_version_id UUID NOT NULL,
    capture_format INTEGER NOT NULL,
    catalog_digest TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id, valid_from_at),
    CONSTRAINT plugin_event_capture_versions_no_overlap EXCLUDE USING gist (id WITH =, valid_during WITH &&)
);
COMMENT ON TABLE plugin_event_capture_versions IS 'History of plugin_event_captures.';
COMMENT ON COLUMN plugin_event_capture_versions.id IS 'Stable row identity from plugin_event_captures.';
COMMENT ON COLUMN plugin_event_capture_versions.valid_from_at IS 'Inclusive opening time.';
COMMENT ON COLUMN plugin_event_capture_versions.valid_to_at IS 'Exclusive end. NULL while open.';
COMMENT ON COLUMN plugin_event_capture_versions.valid_during IS 'Half-open validity interval.';
COMMENT ON COLUMN plugin_event_capture_versions.author_id IS 'Opening actor. NULL for a system operation.';
COMMENT ON COLUMN plugin_event_capture_versions.operation IS 'Operation that opened this interval.';
COMMENT ON COLUMN plugin_event_capture_versions.closed_by IS 'Closing actor. NULL while open or for a system operation.';
COMMENT ON COLUMN plugin_event_capture_versions.closed_operation IS 'Closing operation. NULL while open.';
COMMENT ON COLUMN plugin_event_capture_versions.plugin_version_id IS 'Release in plugin_version that owns this declaration.';
COMMENT ON COLUMN plugin_event_capture_versions.capture_format IS 'Supported capture protocol version.';
COMMENT ON COLUMN plugin_event_capture_versions.catalog_digest IS 'SHA-256 of the verified organization catalog.';
COMMENT ON COLUMN plugin_event_capture_versions.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN plugin_event_capture_versions.updated_at IS 'Time of last change. NULL until the first update.';
CREATE UNIQUE INDEX plugin_event_capture_versions_open ON plugin_event_capture_versions (id) WHERE valid_to_at IS NULL;
COMMENT ON INDEX plugin_event_capture_versions_open IS 'At most one open interval per record.';

CREATE TABLE plugin_event_journals (
    id UUID NOT NULL,
    plugin_version_id UUID NOT NULL,
    scope TEXT NOT NULL,
    receiver TEXT NOT NULL,
    receiver_schema TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    CHECK (scope = 'organization'),
    UNIQUE (plugin_version_id),
    FOREIGN KEY(plugin_version_id) REFERENCES plugin_version (id)
);
COMMENT ON TABLE plugin_event_journals IS 'Protected journal receiver requested by a reviewed release.';
COMMENT ON COLUMN plugin_event_journals.id IS 'Stable record identity.';
COMMENT ON COLUMN plugin_event_journals.plugin_version_id IS 'Release in plugin_version that owns this declaration.';
COMMENT ON COLUMN plugin_event_journals.scope IS 'Organization journal scope.';
COMMENT ON COLUMN plugin_event_journals.receiver IS 'Journal receiver path relative to the plugin API.';
COMMENT ON COLUMN plugin_event_journals.receiver_schema IS 'Canonical JSON of the protected receiver action, roles and envelope.';
COMMENT ON COLUMN plugin_event_journals.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN plugin_event_journals.updated_at IS 'Time of last change. NULL until the first update.';

CREATE TABLE plugin_event_journal_versions (
    id UUID NOT NULL,
    valid_from_at TIMESTAMP WITH TIME ZONE NOT NULL,
    valid_to_at TIMESTAMP WITH TIME ZONE NULL,
    valid_during TSTZRANGE GENERATED ALWAYS AS (tstzrange(valid_from_at, valid_to_at)) STORED NOT NULL,
    author_id UUID NULL,
    operation TEXT NOT NULL,
    closed_by UUID NULL,
    closed_operation TEXT NULL,
    plugin_version_id UUID NOT NULL,
    scope TEXT NOT NULL,
    receiver TEXT NOT NULL,
    receiver_schema TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id, valid_from_at),
    CONSTRAINT plugin_event_journal_versions_no_overlap EXCLUDE USING gist (id WITH =, valid_during WITH &&)
);
COMMENT ON TABLE plugin_event_journal_versions IS 'History of plugin_event_journals.';
COMMENT ON COLUMN plugin_event_journal_versions.id IS 'Stable row identity from plugin_event_journals.';
COMMENT ON COLUMN plugin_event_journal_versions.valid_from_at IS 'Inclusive opening time.';
COMMENT ON COLUMN plugin_event_journal_versions.valid_to_at IS 'Exclusive end. NULL while open.';
COMMENT ON COLUMN plugin_event_journal_versions.valid_during IS 'Half-open validity interval.';
COMMENT ON COLUMN plugin_event_journal_versions.author_id IS 'Opening actor. NULL for a system operation.';
COMMENT ON COLUMN plugin_event_journal_versions.operation IS 'Operation that opened this interval.';
COMMENT ON COLUMN plugin_event_journal_versions.closed_by IS 'Closing actor. NULL while open or for a system operation.';
COMMENT ON COLUMN plugin_event_journal_versions.closed_operation IS 'Closing operation. NULL while open.';
COMMENT ON COLUMN plugin_event_journal_versions.plugin_version_id IS 'Release in plugin_version that owns this declaration.';
COMMENT ON COLUMN plugin_event_journal_versions.scope IS 'Organization journal scope.';
COMMENT ON COLUMN plugin_event_journal_versions.receiver IS 'Journal receiver path relative to the plugin API.';
COMMENT ON COLUMN plugin_event_journal_versions.receiver_schema IS 'Canonical JSON of the protected receiver action, roles and envelope.';
COMMENT ON COLUMN plugin_event_journal_versions.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN plugin_event_journal_versions.updated_at IS 'Time of last change. NULL until the first update.';
CREATE UNIQUE INDEX plugin_event_journal_versions_open ON plugin_event_journal_versions (id) WHERE valid_to_at IS NULL;
COMMENT ON INDEX plugin_event_journal_versions_open IS 'At most one open interval per record.';

CREATE TABLE organization_journal_grants (
    id UUID NOT NULL,
    organization_id UUID NOT NULL,
    organization_plugin_id UUID NOT NULL,
    plugin_version_id UUID NOT NULL,
    approved_by UUID NOT NULL,
    ended_by UUID NULL,
    wheel_digest TEXT NOT NULL,
    generation UUID NOT NULL,
    started_at TIMESTAMP WITH TIME ZONE NOT NULL,
    ended_at TIMESTAMP WITH TIME ZONE NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(organization_id, organization_plugin_id) REFERENCES organization_plugin (organization_id, id),
    FOREIGN KEY(organization_id, approved_by) REFERENCES "user" (organization_id, id),
    FOREIGN KEY(organization_id, ended_by) REFERENCES "user" (organization_id, id),
    UNIQUE (generation),
    CHECK (wheel_digest ~ '^[0-9a-f]{64}$'),
    CHECK ((ended_at IS NULL) = (ended_by IS NULL) AND (ended_at IS NULL OR ended_at >= started_at)),
    FOREIGN KEY(plugin_version_id) REFERENCES plugin_version (id)
);
COMMENT ON TABLE organization_journal_grants IS 'An administrator''s approval of one organization journal release.';
COMMENT ON COLUMN organization_journal_grants.id IS 'Stable record identity.';
COMMENT ON COLUMN organization_journal_grants.organization_id IS 'Organization of the referenced organization_plugin installation.';
COMMENT ON COLUMN organization_journal_grants.organization_plugin_id IS 'Installation from organization_plugin.';
COMMENT ON COLUMN organization_journal_grants.plugin_version_id IS 'Release in plugin_version that owns this declaration.';
COMMENT ON COLUMN organization_journal_grants.approved_by IS 'Administrator in the organization''s user table.';
COMMENT ON COLUMN organization_journal_grants.ended_by IS 'Closing user in this organization. NULL while open.';
COMMENT ON COLUMN organization_journal_grants.wheel_digest IS 'SHA-256 of the approved wheel.';
COMMENT ON COLUMN organization_journal_grants.generation IS 'Unique approval generation.';
COMMENT ON COLUMN organization_journal_grants.started_at IS 'Inclusive start of continuous journal access.';
COMMENT ON COLUMN organization_journal_grants.ended_at IS 'Exclusive end of access. NULL while open.';
COMMENT ON COLUMN organization_journal_grants.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN organization_journal_grants.updated_at IS 'Time of last change. NULL until the first update.';
CREATE UNIQUE INDEX one_open_journal_per_organization ON organization_journal_grants (organization_id) WHERE ended_at IS NULL;
COMMENT ON INDEX one_open_journal_per_organization IS 'Only one current journal approval in an organization.';

CREATE TABLE organization_journal_grant_versions (
    id UUID NOT NULL,
    valid_from_at TIMESTAMP WITH TIME ZONE NOT NULL,
    valid_to_at TIMESTAMP WITH TIME ZONE NULL,
    valid_during TSTZRANGE GENERATED ALWAYS AS (tstzrange(valid_from_at, valid_to_at)) STORED NOT NULL,
    author_id UUID NULL,
    operation TEXT NOT NULL,
    closed_by UUID NULL,
    closed_operation TEXT NULL,
    organization_id UUID NOT NULL,
    organization_plugin_id UUID NOT NULL,
    plugin_version_id UUID NOT NULL,
    approved_by UUID NOT NULL,
    ended_by UUID NULL,
    wheel_digest TEXT NOT NULL,
    generation UUID NOT NULL,
    started_at TIMESTAMP WITH TIME ZONE NOT NULL,
    ended_at TIMESTAMP WITH TIME ZONE NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NULL,
    PRIMARY KEY (id, valid_from_at),
    CONSTRAINT organization_journal_grant_versions_no_overlap EXCLUDE USING gist (id WITH =, valid_during WITH &&)
);
COMMENT ON TABLE organization_journal_grant_versions IS 'History of organization_journal_grants.';
COMMENT ON COLUMN organization_journal_grant_versions.id IS 'Stable row identity from organization_journal_grants.';
COMMENT ON COLUMN organization_journal_grant_versions.valid_from_at IS 'Inclusive opening time.';
COMMENT ON COLUMN organization_journal_grant_versions.valid_to_at IS 'Exclusive end. NULL while open.';
COMMENT ON COLUMN organization_journal_grant_versions.valid_during IS 'Half-open validity interval.';
COMMENT ON COLUMN organization_journal_grant_versions.author_id IS 'Opening actor. NULL for a system operation.';
COMMENT ON COLUMN organization_journal_grant_versions.operation IS 'Operation that opened this interval.';
COMMENT ON COLUMN organization_journal_grant_versions.closed_by IS 'Closing actor. NULL while open or for a system operation.';
COMMENT ON COLUMN organization_journal_grant_versions.closed_operation IS 'Closing operation. NULL while open.';
COMMENT ON COLUMN organization_journal_grant_versions.organization_id IS 'Organization of the referenced organization_plugin installation.';
COMMENT ON COLUMN organization_journal_grant_versions.organization_plugin_id IS 'Installation from organization_plugin.';
COMMENT ON COLUMN organization_journal_grant_versions.plugin_version_id IS 'Release in plugin_version that owns this declaration.';
COMMENT ON COLUMN organization_journal_grant_versions.approved_by IS 'Administrator in the organization''s user table.';
COMMENT ON COLUMN organization_journal_grant_versions.ended_by IS 'Closing user in this organization. NULL while open.';
COMMENT ON COLUMN organization_journal_grant_versions.wheel_digest IS 'SHA-256 of the approved wheel.';
COMMENT ON COLUMN organization_journal_grant_versions.generation IS 'Unique approval generation.';
COMMENT ON COLUMN organization_journal_grant_versions.started_at IS 'Inclusive start of continuous journal access.';
COMMENT ON COLUMN organization_journal_grant_versions.ended_at IS 'Exclusive end of access. NULL while open.';
COMMENT ON COLUMN organization_journal_grant_versions.created_at IS 'Time the row was recorded.';
COMMENT ON COLUMN organization_journal_grant_versions.updated_at IS 'Time of last change. NULL until the first update.';
CREATE UNIQUE INDEX organization_journal_grant_versions_open ON organization_journal_grant_versions (id) WHERE valid_to_at IS NULL;
COMMENT ON INDEX organization_journal_grant_versions_open IS 'At most one open interval per record.';

GRANT SELECT ON channel_codes, level_codes TO maxitor_installer;

GRANT SELECT, INSERT ON plugin_event_types, plugin_event_type_versions TO maxitor_installer;

GRANT SELECT, INSERT ON plugin_event_offers, plugin_event_offer_versions TO maxitor_installer;

GRANT SELECT, INSERT ON plugin_event_subscriptions, plugin_event_subscription_versions TO maxitor_installer;

GRANT SELECT, INSERT ON plugin_event_names, plugin_event_name_versions TO maxitor_installer;

GRANT SELECT, INSERT ON plugin_event_channels, plugin_event_channel_versions TO maxitor_installer;

GRANT SELECT, INSERT ON plugin_event_levels, plugin_event_level_versions TO maxitor_installer;

GRANT SELECT, INSERT ON plugin_event_captures, plugin_event_capture_versions TO maxitor_installer;

GRANT SELECT, INSERT ON plugin_event_journals, plugin_event_journal_versions TO maxitor_installer;
