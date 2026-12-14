import "./overlay";

import React from "react";
import {createRoot} from "react-dom/client";
import {PanelProvider} from "../../../../packages/maxitor-panel/src/PanelProvider";
import "@maxitor/tokens/tokens.css";
import "../../../../packages/maxitor-panel/src/panel.css";
import "../../../../packages/maxitor-panel/src/compare/marks.css";
import "../../../../packages/maxitor-panel/src/compare/compare.css";
import {useMoment, usePanelQuery} from "@maxitor/panel";
import {AdministrationPanel} from "@/components/administration/AdministrationPanel";
import {PluginsPage} from "@/components/PluginsPage";
import {OrganizationPage} from "@/components/OrganizationPage";
import {UsersPage} from "@/components/UsersPage";
import {db, listing, settings, snapshot} from "./fixtures";
import {usePathname} from "./navigation";

const code = "severny-veter";
const organization = "Severny Veter";
const initial = {users:db.users, invitations:db.invitations};
const plugins = listing();
function Page() {
  const page = usePathname().split("/").at(-1);
  const {tab} = usePanelQuery();
  const {at, against} = useMoment();
  const section = page === "users" && ["invitations", "history"].includes(tab) ? "invitations" : page;
  return <AdministrationPanel section={section} snapshot={snapshot(section, Boolean(at && !against))} against={against ? snapshot(section,true) : null}>
    {page === "users" ? <UsersPage code={code} organization={organization} me="ak" initial={initial} tab="users" open={null}/> :
      page === "organization" ? <OrganizationPage code={code} initial={settings()}/> :
      <PluginsPage code={code} orgName={organization} initial={plugins}/>}
  </AdministrationPanel>;
}
createRoot(document.getElementById("panel")).render(<PanelProvider build="presence-demo" prefixSegments={1}><Page/></PanelProvider>);
