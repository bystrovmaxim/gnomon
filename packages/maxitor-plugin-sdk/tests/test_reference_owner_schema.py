"""Verify owner grants, storage models, dictionary values and public action contracts."""

import pytest
from maxitor_plugin_sdk import plugin_schema as schemas

from tests.reference_schema_checks import assert_models, assert_seeds


def test_the_read_only_and_append_only_grants_have_no_write_backdoor():
    permissions = {table: (insert, update) for table, insert, update in schemas.reference_permissions(("owner",))}
    assert permissions["reference_admissions"] == (False, ())
    assert permissions["protected_reference_states"] == (False, ())
    assert permissions["reference_targets"] == (True, ("closed_at", "updated_at"))
    assert permissions["protected_references"] == (True, ("protected_reference_state", "updated_at"))
    assert permissions["reference_decisions"] == permissions["reference_repair_attempts"] == (True, ())
    with pytest.raises(schemas.PluginSchemaError):
        schemas.reference_statements(("foreign",))


def test_owner_models_have_one_storage_mapping_and_real_inverse_links():
    from maxitor_plugin_sdk.references.storage.reference_owner_storage_wrapper import OWNER_ENTITIES

    mappings = {
        "ReferenceAdmissionCoreEntity": ("reference_admissions", {"state": "reference_admission_state"}, ()),
        "ReferenceTargetCoreEntity": ("reference_targets", {}, ("protected_references",)),
        "ProtectedReferenceCoreEntity": ("protected_references", {
            "reference_target": "reference_target_id", "state": "protected_reference_state",
        }, ()),
        "ReferenceDecisionCoreEntity": ("reference_decisions", {
            "reference_step": "reference_step_code", "reference_outcome": "reference_outcome_code",
        }, ()),
        "ReferenceRepairAttemptCoreEntity": ("reference_repair_attempts", {
            "reference_reason": "reference_reason_code", "reference_outcome": "reference_outcome_code",
        }, ()),
    }
    assert_models(OWNER_ENTITIES, mappings)


def test_owner_dictionary_codes_match_current_lifecycles_and_seeds():
    from maxitor_plugin_sdk.references.model.protected_reference_core_entity import ProtectedReferenceStateEntity
    from maxitor_plugin_sdk.references.model.reference_admission_core_entity import ReferenceAdmissionStateEntity
    from maxitor_plugin_sdk.references.model.reference_outcome_enum_entity import ReferenceOutcomeEnumEntity
    from maxitor_plugin_sdk.references.model.reference_reason_enum_entity import ReferenceReasonEnumEntity
    from maxitor_plugin_sdk.references.model.reference_step_enum_entity import ReferenceStepEnumEntity

    assert_seeds({
        "reference_admission_states": ReferenceAdmissionStateEntity,
        "protected_reference_states": ProtectedReferenceStateEntity,
        "reference_outcome_codes": ReferenceOutcomeEnumEntity,
        "reference_reason_codes": ReferenceReasonEnumEntity,
        "reference_step_codes": ReferenceStepEnumEntity,
    })


def test_public_owner_actions_have_local_contracts_and_class_named_modules():
    import re
    from importlib import import_module

    from maxitor_plugin_sdk import references

    for stem in ("ResolveReferenceTarget", "GuardReferenceRemoval", "OpenReferenceTarget", "ReserveReference",
                 "ConfirmReference", "ReleaseReference", "CancelReference", "ReferenceStatus",
                 "ReadReferenceCandidates", "ReadReferenceSourceVisibility"):
        action_name = stem + "Action"
        module = getattr(references, action_name).__module__
        expected = re.sub(r"(?<!^)(?=[A-Z])", "_", action_name).lower()
        assert module.rsplit(".", 1)[-1] == expected
        for suffix in ("Params", "Result"):
            contract = getattr(import_module(module), stem + suffix)
            assert contract.__module__ == module
            assert contract.model_config.get("frozen")
    assert len(references.__all__) == len(set(references.__all__))
    assert all(getattr(references, name) is not None for name in references.__all__)
