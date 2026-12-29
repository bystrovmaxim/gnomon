"""Physical catalog rows shared by the removal plan and installation history scenarios."""

from maxitor.core.datamodel.plugins.removal_table_core_entity import RemovalTableCoreEntity


def physical(
    name: str, *, parents: tuple[str, ...] = (), namespace: str = "sample_1_0_0",
) -> RemovalTableCoreEntity:
    history = name.endswith("_versions")
    own = "item_id" if name == "uses" else "name"
    service = ("valid_from_at", "valid_to_at", "valid_during", "author_id", "operation", "closed_by", "closed_operation")
    return RemovalTableCoreEntity(
        id=name, namespace=namespace, columns=(("organization_id", "id", *service) if history else ("id", "organization_id"))
        + (own, "created_at", "updated_at"),
        kinds=(("uuid", "uuid", "timestamptz", "timestamptz", "tstzrange", "uuid", "text", "uuid", "text")
               if history else ("uuid", "uuid")) + ("uuid" if name == "uses" else "text", "timestamptz", "timestamptz"),
        update_columns=(),
        primary_key=("organization_id", "id", "valid_from_at") if history else ("organization_id", "id"),
        foreign_keys=tuple(
            f"organization_id,{'item_id' if name == 'uses' else 'id'}->{parent}:organization_id,id" for parent in parents
        ),
        parents=parents, indexed=True, owned=True, restricted=True, rights=("DELETE", "INSERT", "SELECT", "UPDATE"),
        definition=("fixture",), foreign_access=True,
    )
