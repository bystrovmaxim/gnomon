"""One physical relation observed in a deployed release's PostgreSQL catalog."""

from maxitor.core.plugins.plugins_domain import PluginsDomain
from pydantic import Field

from aoa.action_machine.domain import BaseCoreEntity
from aoa.action_machine.intents.entity import entity


@entity(description="Catalog evidence for one relation in an isolated deployment.", domain=PluginsDomain)
class RemovalTableCoreEntity(BaseCoreEntity):
    """Names are local to the deployment. No business value enters the inventory."""

    id: str = Field(description="Physical table name inside the selected schema.")
    namespace: str = Field(description="Schema bound to an installer-verified physical table.")
    columns: tuple[str, ...] = Field(description="Column names in storage order.")
    kinds: tuple[str, ...] = Field(description="PostgreSQL types in column order.")
    update_columns: tuple[str, ...] = Field(description="Column grants when the login cannot update the entire table.")
    primary_key: tuple[str, ...] = Field(description="Complete ordered primary key.")
    core_keys: tuple[str, ...] = Field(default=(), description="Ordered dependency columns to the core organization schema.")
    foreign_keys: tuple[str, ...] = Field(description="Ordered local and referenced column pairs.")
    parents: tuple[str, ...] = Field(description="Referenced tables in the same schema.")
    indexed: bool = Field(description="Availability of the primary index for ordered lookup.")
    owned: bool = Field(description="Installer ownership of both the schema and the base table.")
    restricted: bool = Field(description="Absence of unsupported writers, triggers and incoming dependencies.")
    rights: tuple[str, ...] = Field(description="Effective table grants to the selected deployment login.")
    definition: tuple[str, ...] = Field(description="Ordered physical column, constraint, grant and index definitions.")
    foreign_access: bool = Field(description="Availability of scoped lookups on incoming foreign key columns.")
