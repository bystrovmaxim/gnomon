# Probe observations

This domain records what the stand extension observed on each successful connection.
It has no references to or from other domains. It stores no credentials, SDK values or user data.

Create the only table in the private PostgreSQL schema `ext_probe` after the host has provisioned its ledger.

| Order | Table | Kind | Purpose |
| --- | --- | --- | --- |
| 1 | `observations` | Core | Keep the version from the approved core read and the label supplied by the operator. |

Version 1.1 adds nullable `label`. Null identifies an observation predating that field.
