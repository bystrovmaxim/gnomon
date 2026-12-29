// packages/maxitor/maxitor-core/web/components/PluginsPage.tsx
// Settings → Plugins (specs/073-plugin-marketplace/mockup 1.1–3.4, 5.1–5.11): the Installed and Marketplace tabs with
// one search, the details panel, installing with its checks, disabling and its refusal, enabling, a failed install
// retried or dropped, and a private plugin by a release's address or by uploading its wheel. While the installer has
// work on the page — an install or a private version's check — the page reads its state again every few seconds.
"use client";
import { passiveInput } from "@maxitor/panel/windows";
import { usePrivateDraft, useFollowEditor, useTabReadOnly } from "@maxitor/panel/collaboration";
import { Button, useSharedDialog, useSharedDialogInputs } from "@maxitor/panel";
import { EventAccess } from "./JournalAccess";
import { EventStatus } from "./EventStatus";
import { blockedChange, effectCount, journalId, sourceName } from "@/lib/eventAccess";
import { AdminDialog } from "./administration/AdminDialog";

import { useNotify, usePanelQuery, usePanelRouter } from "@maxitor/panel";
import { EventEffects, PluginEffects, ReferenceEffects } from "./PluginEffects";
import { ReferenceRecovery } from "./ReferenceRecovery";
import { useAdministrationLayers } from "./administration/AdministrationLayers";
import { AdministrationActions } from "./administration/AdministrationPanel";
import { useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import {
  addPrivatePlugin,
  changePlugin,
  listPlugins,
  pluginDetails,
  previewPluginChange,
  type PluginPreview,
  type OptionalConnection,
  uploadPrivatePlugin,
  type Card,
  type Details,
  type ExtensionRequirement,
  type Installed,
  type Listing,
} from "@/lib/plugins-client";
import { TreeMark } from "@/components/frame/treeMarks";
import { connectionStatus, pageExplanation, pageRoutes, prettyRange, requirementRefusal, requirementText, selectionKey } from "@/lib/pluginRequirements";
import { Icon } from "@/components/marks";
import { pluginTab } from "./administration/compare";
import { Tile } from "./PluginTile";
import { PluginRemovalDialog } from "./PluginRemovalDialog";
import { PluginRemovalStatus } from "./PluginRemovalStatus";
import { removable, removalNotice } from "@/lib/plugin-removal";
import type { Refusal } from "@/lib/core";

const MAX_WHEEL = 50 * 1024 * 1024;
const SHA256 = /^[0-9a-f]{64}$/;

type Dialog =
  | { kind: "install"; passportId: string }
  | { kind: "disable" | "enable" | "retry"; row: Installed }
  | { kind: "needed"; row: Installed; dependents: { passport_id: string; title: string }[] }
  | { kind: "private"; mode: "release" | "upload" }
  | null;

/** The page's words for the backend's refusals. */
function refusalText(refusal: Refusal): string {
  switch (refusal.error) {
    case "extension_missing":
    case "extension_range":
      return requirementRefusal(refusal);
    case "missing_dependency":
      return `It needs ${(refusal.missing as string[]).join(", ")}, which is not installed here. Install it first.`;
    case "core_range":
      return `It needs core ${String(refusal.range)}; this Maxitor runs another version.`;
    case "already_installed":
      return "It is already installed here.";
    case "not_installable":
      return "It is not offered any more.";
    case "dependency_disabled":
      return Array.isArray(refusal.dependencies)
        ? `It needs ${refusal.dependencies.join(", ")}, which is disabled. Enable it first.`
        : "Enable the required plugin first.";
    case "reference_contract_lost":
    case "reference_incompatible":
      return "The proposed release no longer supports protected links. Choose a compatible release.";
    case "reference_in_use":
      return "Existing links still need this installation.";
    case "reference_unverified":
    case "reference_unavailable":
      return "Protected links could not be verified. Check access and try again.";
    case "pypi_is_public":
      return "A package on PyPI is the public marketplace's. A private plugin comes from GitHub or GitLab.";
    case "not_a_purl":
      return "Not a Package URL of a release: pkg:github/<owner>/<repo>@<tag>?file=<wheel> or pkg:gitlab/…";
    case "no_file":
      return "Name the wheel: add ?file=<name>.whl — a release can carry several files.";
    case "sha256_form":
      return `A SHA-256 is 64 hexadecimal characters; this has ${String(refusal.length)}.`;
    case "too_large":
      return "A plugin's wheel may be at most 50 MB.";
    case "not_a_wheel":
      return "The file is not a wheel.";
    case "not_found":
      return "No such plugin here.";
    default:
      return "Something went wrong. Try again.";
  }
}

/** ``text`` with the search's match marked. */
function marked(text: string, query: string): ReactNode {
  const q = query.trim();
  const at = q ? text.toLowerCase().indexOf(q.toLowerCase()) : -1;
  if (at < 0) return text;
  return (
    <>
      {text.slice(0, at)}
      <mark>{text.slice(at, at + q.length)}</mark>
      {text.slice(at + q.length)}
    </>
  );
}

function StateBadge({ state }: { state: string }) {
  const busy = state === "installing" || state === "removing" || state === "draft";
  const label = state === "draft" ? "checking" : state;
  return <span className={`stt ${label}`}>{busy ? <span className="spin" /> : null}{label}</span>;
}

function refreshTree(code: string) {
  window.parent.postMessage({ type: "core.plugins.changed", code }, window.location.origin);
}

async function sha256Of(data: ArrayBuffer): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", data);
  return Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

function base64Of(data: ArrayBuffer): string {
  const bytes = new Uint8Array(data);
  let text = "";
  for (let i = 0; i < bytes.length; i += 0x8000) text += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(text);
}

function ExtensionRequirements({ requirements }: { requirements: ExtensionRequirement[] }) {
  if (!requirements.length) return null;
  return requirements.map((item) => {
    const fits = item.status === "compatible";
    return (
      <div key={item.extension} className="plugin-fact" role="group" aria-label={requirementText(item)}>
        <strong>{item.extension[0].toUpperCase() + item.extension.slice(1)} <small>{prettyRange(item.version)}</small></strong>
        <span className={fits ? "plugin-sending" : "plugin-gap"}>
          {fits ? <Icon.check /> : <Icon.alert />}
          {fits ? "Available" : item.installed_version ? "Incompatible" : "Missing"}
          {item.installed_version && " · " + item.installed_version}
        </span>
      </div>
    );
  });
}

function fitsExtensions(items: ExtensionRequirement[]) {
  return items.every((item) => item.status === "compatible");
}

function RemovalNotice({ listing, orgName }: { listing: Listing; orgName: string }) {
  const last = useRef(listing);
  const [notice, setNotice] = useState<ReturnType<typeof removalNotice>>(null);
  useEffect(() => {
    if (listing === last.current) return;
    setNotice(removalNotice(last.current, listing));
    last.current = listing;
  }, [listing]);
  if (!notice) return null;
  return <div className="alert ok plugin-completion" role="status">
    <Icon.check /><div><strong>{notice.title} {notice.state}</strong>
      <p>{notice.state === "removed" ? `A new installation in ${orgName} will start with empty Maxitor-managed storage.` :
        "This installation started with empty Maxitor-managed storage."}</p>
    </div>
  </div>;
}

export function PluginsPage({ code, orgName, initial: first }: { code: string; orgName: string; initial: Listing }) {
  const panelQuery = usePanelQuery();
  const panelRouter = usePanelRouter();
  const tab = pluginTab(panelQuery.tab);
  const setTab = (value: "installed" | "market") => panelRouter.push({ query: { ...panelQuery, tab: value } });
  const query = panelQuery.search ?? "";
  const setQuery = (value: string) => panelRouter.replace({ query: { ...panelQuery, search: value } });
  const [listing, setListing] = useState<Listing>(first);
  const titles = useMemo(() => new Map(
    [...first.installed, ...listing.installed, ...listing.marketplace, ...listing.private].map(p => [p.passport_id, p.title] as const)
  ), [first, listing]);
  const installedTitles = useMemo(() => new Map(
    [...first.installed, ...listing.installed].map(row => [row.name, row.title])
  ), [first, listing]);
  useAdministrationLayers({ param: "tab", label: "Plugin views", default: pluginTab(), options: [
    { value: "installed", label: "Installed", count: listing.counts.installed },
    { value: "market", label: "Marketplace", count: listing.counts.marketplace },
  ] });
  // A plugin enabled, disabled or removed changes the organization's tree: the frame is drawn again from the core.
  const states = selectionKey(listing.installed);
  const drawn = useRef(states);
  useEffect(() => {
    if (drawn.current === states) return;
    drawn.current = states;
    refreshTree(code);
  }, [code, states]);
  const [localDialog, setDialog] = useState<Dialog>(null);
  const following = useTabReadOnly();
  const setActions = useContext(AdministrationActions);
  useEffect(() => {
    if (following) return;
    setActions([{ title: "Add a private plugin", icon: "plus", onClick: () => setDialog({ kind: "private", mode: "release" }) }]);
    return () => setActions([]);
  }, [setActions, following]);
  const [localPanel, setPanel] = useState<(Details & { installation?: string }) | null>(null);
  const opening = useRef(0);
  const localAnchor = localDialog?.kind === "private" ? `dialog:private-${localDialog.mode}` :
    localDialog?.kind === "install" ? `dialog:install:${localDialog.passportId}` :
    localDialog ? `dialog:${localDialog.kind}:${localDialog.row.passport_id}:${localDialog.row.installation_id}` :
    localPanel ? `dialog:details:${localPanel.passport_id}:${localPanel.installation ?? ""}` : null;
  const shared = useSharedDialog(localAnchor);
  const remote = following ? shared : null;
  const [, kind, passport, remoteId] = remote?.split(":") ?? [];
  const installed = listing.installed.find(row => row.passport_id === passport && row.installation_id === remoteId);
  const [remoteDetails, setRemoteDetails] = useState<Details | null>(null);
  useEffect(() => {
    let current = true;
    if (kind === "details" && passport) {
      void pluginDetails(code, passport).then(result => {
        if (current) setRemoteDetails(result.ok ? result.data : null);
      });
    }
    return () => { current = false; };
  }, [code, kind, passport, remoteId]);
  const details = kind === "details" ? (remoteDetails?.passport_id === passport ? remoteDetails : null) : localPanel;
  const panelId = kind === "details" ? remoteId : localPanel?.installation;
  const panelRow = listing.installed.find(row => row.passport_id === details?.passport_id && row.installation_id === panelId);
  const panel = details && (details.state ? panelRow && details.version === panelRow.version &&
    details.state === panelRow.state && panelRow.state !== "removing" : !panelId) ? details : null;
  let dialog = localDialog;
  if (dialog && "row" in dialog) {
    const current = dialog.row;
    if (!listing.installed.some(row => row.installation_id === current.installation_id &&
        row.state === current.state && row.version === current.version)) dialog = null;
  }
  if (kind === "private-release" || kind === "private-upload") {
    dialog = {kind:"private", mode:kind === "private-release" ? "release" : "upload"};
  } else if (kind === "install" && passport) {
    dialog = {kind:"install", passportId:passport};
  } else if ((kind === "disable" || kind === "retry" || kind === "enable") && installed) {
    dialog = {kind, row:installed};
  } else if (kind === "needed" && installed) {
    dialog = {kind:"needed", row:installed, dependents:listing.installed.filter(row =>
      row.state === "enabled" && row.depends_on.includes(passport))};
  }
  const notify = useNotify();
  const [failure, setFailure] = useState<string | null>(null);
  const searched = useRef(query);
  const latest = useRef(0);

  const reload = useCallback(async () => {
    const request = ++latest.current;
    const search = searched.current;
    const answer = await listPlugins(code, search);
    if (request !== latest.current || search !== searched.current) return;
    if (answer.ok) setListing(answer.data);
    else if (["unauthorized", "forbidden", "not_found"].includes(answer.refusal.error)) {
      setDialog(null);
      setPanel(null);
      setListing({ installed: [], removed: [], marketplace: [], private: [], counts: { installed: 0, marketplace: 0 } });
      setFailure("Administration access lost. Check your access to this organization.");
    }
  }, [code]);

  useEffect(() => {
    searched.current = query;
    const timer = setTimeout(() => void reload(), 250);
    return () => clearTimeout(timer);
  }, [query, reload]);

  const waiting = listing.installed.some((r) => r.state === "installing" || r.state === "removing") || listing.private.some((c) => c.state === "draft");
  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(() => void reload(), 3000);
    return () => clearInterval(timer);
  }, [waiting, reload]);

  async function change(row: { passport_id: string; title: string }, verb: Change | "drop", done: string, review?: string): Promise<boolean> {
    setFailure(null);
    if (following) return false;
    const answer = await changePlugin(code, row.passport_id, verb, review);
    if (!answer.ok) {
      if (answer.refusal.error === "stale_review" || answer.refusal.error === "pending_events" ||
          answer.refusal.error === "events_unavailable") return false;
      if (answer.refusal.error === "needed_by" && "state" in row) {
        setDialog({ kind: "needed", row: row as Installed, dependents: answer.refusal.dependents as { passport_id: string; title: string }[] });
        return true;
      }
      setDialog(null);
      setFailure(`${row.title}: ${refusalText(answer.refusal)}`);
      return true;
    }
    setDialog(null);
    setPanel(null);
    if (verb === "install") panelRouter.push({ query: { tab: "installed" } });
    notify(done);
    await reload();
    return true;
  }

  async function openDetails(passportId: string) {
    const request = ++opening.current;
    const installation = listing.installed.find(row => row.passport_id === passportId)?.installation_id;
    const answer = await pluginDetails(code, passportId);
    if (request !== opening.current) return;
    if (answer.ok) setPanel({ ...answer.data, installation });
    else setFailure(refusalText(answer.refusal));
  }

  const onChanged = (message: string) => {
    setDialog(null);
    setPanel(null);
    setTab("installed");
    notify(message);
    void reload();
    refreshTree(code);
  };

  const reviewChange = (next: Dialog) => { setPanel(null); setDialog(next); };
  const rowActions = (row: Installed, inProfile = false) => {
    if (row.passport_id === journalId && (row.state === "disabled" || row.state === "failed")) {
      return <>
        <Button type="button" variant="primary" disabled={following} onClick={() => reviewChange({kind: row.state === "failed" ? "retry" : "enable", row})}>Review access</Button>
        {row.state === "failed" ? <Button type="button" variant="danger" disabled={following} onClick={() => void change(row, "drop", "Failed installation dropped.")}>Drop</Button> : null}
      </>;
    }
    switch (row.state) {
      case "enabled":
        return <>
          {row.passport_id === journalId && !inProfile && <Button type="button" variant="secondary" onClick={() => void openDetails(row.passport_id)}>Review access</Button>}
          <Button type="button" variant="secondary" disabled={following} onClick={() => reviewChange({kind: "disable", row})}>Disable</Button>
        </>;
      case "disabled":
        return <Button type="button" variant="primary" disabled={following} onClick={() => reviewChange({kind: "enable", row})}>Enable</Button>;
      case "failed":
        return (
          <>
            <Button type="button" variant="primary" disabled={following} onClick={() => reviewChange({kind: "retry", row})}>Retry</Button>
            <Button type="button" variant="danger" disabled={following} onClick={() => void change(row, "drop", `The failed install of ${row.title} is dropped.`)}>Drop</Button>
          </>
        );
      default:
        return null;
    }
  };

  const installedRow = (row: Installed) => (
    <div key={row.installation_id} data-room-anchor={`plugins:${row.installation_id}`} className={`prow${row.state === "removed" ? " gone" : ""}`}>
      <Tile id={row.passport_id} title={row.title} />
      <div className="pmain">
        <div className="ptitle">
          {row.state === "removing" || row.state === "removed" ? <strong>{marked(row.title, query)}</strong> :
            <Button type="button" variant="link" className="plink" onClick={() => void openDetails(row.passport_id)}>{marked(row.title, query)}</Button>}
          <span className="ver">{row.version}</span>
          <StateBadge state={row.state} />
          {row.private ? <span className="stt private">private</span> : null}
        </div>
        {row.state === "removing" || row.state === "removed" ?
          <PluginRemovalStatus row={row} orgName={orgName} /> : <>
        {row.description ? <div className="desc">{marked(row.description, query)}</div> : null}
        {query.trim() && row.passport_id.toLowerCase().includes(query.trim().toLowerCase()) ? (
          <div className="pmeta matched">{marked(row.passport_id, query)}</div>
        ) : null}
        {row.state === "installing" ? <div className="prog"><div className="cur"><span className="spin" />The installer is building and enabling it…</div></div> : null}
        {row.state === "failed" ? <div className="pnote bad"><Icon.alert /><div><b>The install failed:</b> {row.reason}. Nothing of {orgName} was changed.</div></div> : null}
        {row.withdrawn ? (
          <div className="pnote warn"><Icon.info /><div><b>Withdrawn from the marketplace.</b> It keeps working here; no organization can install it anew.</div></div>
        ) : null}
        </>}
      </div>
      {row.state !== "removed" && row.state !== "removing" && <div className="pacts">
        <Button type="button" variant="secondary" onClick={() => void openDetails(row.passport_id)}>Details</Button>
        {rowActions(row)}
      </div>}
      {row.state === "removed" && row.removal && listing.marketplace.some(card =>
        card.passport_id === row.passport_id && card.state === "active" && card.fits_core && fitsExtensions(card.extension_requirements)) &&
        <div className="pacts"><Button disabled={following} onClick={() => setTab("market")}>Open the marketplace</Button></div>}
    </div>
  );

  const card = (c: Card) => (
    <div key={`${c.passport_id}-${c.version}`} className={`mcard${c.fits_core || c.state !== "active" ? "" : " dim"}`}>
      <div className="top">
        <Tile id={c.passport_id} title={c.title} />
        <div className="pmain">
          <div className="ptitle">
            {c.state === "active" ? <Button type="button" variant="link" className="plink" onClick={() => void openDetails(c.passport_id)}>{marked(c.title, query)}</Button> : marked(c.title, query)}
            <span className="ver">{c.version}</span>
            {c.state !== "active" ? <StateBadge state={c.state} /> : null}
            {c.private ? <span className="stt private">private</span> : null}
          </div>
          <div className="by">{c.private ? `Private to ${orgName}` : "Maxitor marketplace"}</div>
          {query.trim() && c.passport_id.toLowerCase().includes(query.trim().toLowerCase()) ? (
            <div className="pmeta matched">{marked(c.passport_id, query)}</div>
          ) : null}
        </div>
      </div>
      {c.state === "active" ? (
        <>
          {c.description ? <div className="desc">{marked(c.description, query)}</div> : null}
          <div className="ft">
            <Button type="button" variant="secondary" onClick={() => void openDetails(c.passport_id)}>Details</Button>
            <Button type="button" variant="primary" disabled={following || !c.fits_core || !fitsExtensions(c.extension_requirements)} onClick={() => setDialog({ kind: "install", passportId: c.passport_id })}>Install</Button>
          </div>
        </>
      ) : c.state === "draft" ? (
        <div className="prog"><div className="cur"><span className="spin" />Maxitor downloads the wheel, compares its SHA-256, reads its passport and schema.yaml…</div>{c.reason ? <div className="todo">{c.reason}</div> : null}</div>
      ) : (
        <>
          <div className="pnote bad"><Icon.alert /><div><b>Rejected.</b> {c.reason}</div></div>
          <div className="ft">
            <span />
            {c.reason?.startsWith("closed_repository") ? (
              <Button type="button" variant="primary" disabled={following} onClick={() => setDialog({ kind: "private", mode: "upload" })}>Upload the wheel</Button>
            ) : (
              <Button type="button" variant="primary" disabled={following} onClick={() => setDialog({ kind: "private", mode: "release" })}>Add again</Button>
            )}
          </div>
        </>
      )}
    </div>
  );

  const nothing = (
    <div className="empty-st">
      <b>No plugin matches “{query.trim()}”</b>The search looks through the name, the id and the description.
      <br />
      <Button type="button" variant="secondary" onClick={() => setQuery("")}>Clear the search</Button>
    </div>
  );

  const searching = query.trim() !== "";
  let body: ReactNode;
  if (tab === "installed") {
    if (listing.installed.length === 0 && listing.removed.length === 0) {
      body = searching ? nothing : (
        <div className="empty-st">
          <b>No plugin is installed yet</b>{orgName} is empty. Plugins from the marketplace add their sections to the tree.
          <br />
          <Button type="button" variant="primary" onClick={() => setTab("market")}>Open the marketplace</Button>
        </div>
      );
    } else {
      body = (
        <>
          <div className="grid">{listing.installed.map(installedRow)}</div>
          {listing.removed.length ? <><div className="sec">Removed <span>— kept in the history</span></div><div className="grid">{listing.removed.map(installedRow)}</div></> : null}
        </>
      );
    }
  } else if (listing.marketplace.length === 0 && listing.private.length === 0) {
    body = searching ? nothing : <div className="empty-st"><b>Everything is installed</b>{orgName} has every plugin of the marketplace.</div>;
  } else {
    body = (
      <>
        {listing.private.length ? <><div className="sec"><Icon.lock />Private to {orgName}</div><div className="grid">{listing.private.map(card)}</div></> : null}
        {listing.private.length ? <div className="sec" style={{ marginTop: 22 }}>Maxitor marketplace</div> : null}
        {listing.marketplace.length ? <div className="grid">{listing.marketplace.map(card)}</div> : <div className="empty-st">No plugin of the marketplace matches.</div>}
      </>
    );
  }

  return (
    <div className="page marketplace-page">
      <div className="inner">
        <label className="search">
          <Icon.search />
          <input type="search" placeholder="Search plugins" title="Search plugins by name, id or description" value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Search plugins" />
          {query ? <Button type="button" variant="icon" className="clr" aria-label="Clear the search" onClick={() => setQuery("")}><Icon.x /></Button> : null}
        </label>
        {failure ? <div className="alert bad"><Icon.alert /><div>{failure}</div></div> : null}
        {tab === "installed" && !following && !failure &&
          <RemovalNotice key={JSON.stringify([code, query])} listing={listing} orgName={orgName} />}
        <div id="plugin-list">{body}</div>
      </div>
      {panel && !dialog && <DetailsPanel key={panelId ?? panel.passport_id} onRefresh={reload} titles={titles} installedTitles={installedTitles} code={code} onChanged={onChanged} details={panel} orgName={orgName}
        installed={panelRow} onClose={() => setPanel(null)}
        actions={panelRow ? rowActions(panelRow, true) : panel.fits_core && fitsExtensions(panel.extension_requirements) &&
          <Button type="button" variant="primary" disabled={following} onClick={() => reviewChange({kind:"install",passportId:panel.passport_id})}>Install</Button>} />}
      {dialog && dialog.kind !== "needed" && dialog.kind !== "private" && <ChangeDialog
        key={localAnchor ?? remote} titles={titles} onChanged={onChanged} code={code} orgName={orgName}
        passportId={dialog.kind === "install" ? dialog.passportId : dialog.row.passport_id}
        fresh={dialog.kind === "install" && listing.removed.some(old => old.passport_id === dialog?.passportId && old.removal)}
        operation={dialog.kind} onClose={() => setDialog(null)}
        onConfirm={(details, proof) => change(details, dialog.kind as Change,
          dialog.kind === "disable" ? details.title + " is disabled. Its data stays." :
          dialog.kind === "enable" ? details.title + " is enabled again." : details.title + " is being installed.", proof)}
        onDetails={id => { setDialog(null); void openDetails(id); }}
        onFirst={passportId => setDialog({kind:"install",passportId})} />}
      {dialog?.kind === "needed" ? (
        <Sheet onClose={() => setDialog(null)}>
          <h3>{dialog.row.title} cannot be disabled yet</h3>
          <div className="sub">{dialog.dependents.map((d) => d.title).join(", ")} {dialog.dependents.length > 1 ? "need" : "needs"} {dialog.row.title} and {dialog.dependents.length > 1 ? "are" : "is"} enabled in {orgName}. Disable {dialog.dependents.length > 1 ? "them" : "it"} first.</div>
          {dialog.dependents.map((d) => {
            const dependent = listing.installed.find((r) => r.passport_id === d.passport_id);
            return (
              <div key={d.passport_id} className="dep">
                <Tile id={d.passport_id} title={d.title} />
                <div className="dn"><b>{d.title}</b><div>enabled · needs {dialog.row.title}</div></div>
                {dependent ? <Button type="button" variant="primary" disabled={following} onClick={() => setDialog({ kind: "disable", row: dependent })}>Disable {d.title}</Button> : null}
              </div>
            );
          })}
          <div className="ft"><Button type="button" variant="primary" onClick={() => setDialog(null)}>Close</Button></div>
        </Sheet>
      ) : null}
      {(!following || remote) && dialog?.kind === "private" ? (
        <PrivateDialog
          code={code}
          orgName={orgName}
          mode={dialog.mode}
          onMode={(mode) => setDialog({ kind: "private", mode })}
          onClose={() => setDialog(null)}
          onAdded={() => {
            setDialog(null);
            setTab("market");
            notify("Maxitor is checking the new private plugin");
            void reload();
          }}
        />
      ) : null}
    </div>
  );
}

function Sheet({ children, onClose }: { children: ReactNode; onClose: () => void }) {
  const locked = useTabReadOnly();
  return (
    <AdminDialog title="Plugin settings" onClose={onClose}><div className="dlg sheet" inert={locked || undefined}>{children}</div></AdminDialog>
  );
}

type PluginNames = ReadonlyMap<string, string>;
type Change = "install" | "retry" | "disable" | "enable";
const verbs = { install: "Install", retry: "Retry", enable: "Enable", disable: "Disable" };

function OptionalRows({ connections, titles, incoming = false }: {
  connections: OptionalConnection[]; titles: PluginNames; incoming?: boolean;
}) {
  return connections.map(item => {
    const provider = titles.get(item.provider) ?? item.provider_title;
    const name = incoming ? item.consumer_title : provider;
    const version = incoming ? item.consumer_version : item.provider_version;
    const connected = item.reason === "connected";
    return <div className="plugin-peer" key={incoming ? item.consumer : item.provider}>
      <Tile id={incoming ? item.consumer : item.provider} title={name} />
      <div>
        <div className="plugin-fact">
          <strong>{name}{version && <small> {version}</small>}
            {!incoming && <small> Requires {prettyRange(item.version_range)}</small>}
          </strong>
          <span className={connected ? "plugin-sending" : "muted"}>
            {connected ? <Icon.check /> : <Icon.info />}{connectionStatus(item, incoming)}
          </span>
        </div>
        {item.pages.length ? item.pages.map(page =>
          <p key={page.id}>{pageExplanation(item, page, provider)}</p>) : <p>API access only. No attached pages.</p>}
      </div>
    </div>;
  });
}

function ProtectedLinks({ details, titles }: { details: Details; titles: PluginNames }) {
  const { reference_uses: uses, reference_targets: targets } = details;
  if (!targets.length && !uses.length) return null;
  const active = uses.some(use => use.reason === "connected");
  return <section className="plugin-access">
    <h4>Protected links</h4>
    {targets.length > 0 && <p>Objects stay available while another plugin links to them. Protected types · {targets.join(", ")}.</p>}
    {uses.length > 0 && <p>{active ? "Each saved link protects its target until the link is removed."
      : "New links are unavailable. Existing links still protect their targets."}</p>}
    {uses.map(use => {
      const peer = use.owner === details.passport_id ? use.consumer : use.owner;
      const title = sourceName(peer, titles);
      const connected = use.reason === "connected";
      return <div key={JSON.stringify([use.owner, use.consumer, use.source, use.relation, use.target])} className="plugin-peer">
        <Tile id={peer} title={title} />
        <div><div className="plugin-fact"><strong>{title}</strong>
          <span className={connected ? "plugin-sending" : "plugin-gap"}>
            {connected ? <Icon.check /> : <Icon.info />}{connected ? "Active" : "Inactive"}
          </span>
        </div>
          <p>{use.source.replaceAll("_", " ")} · {use.relation.replaceAll("_", " ")} → {use.target.replaceAll("_", " ")} · {use.optional ? "Optional" : "Required"}</p>
        </div>
      </div>;
    })}
  </section>;
}

function PluginOverview({ details: d, titles, orgName, code, installed, onChanged, onClose, onInspect }: {
  details: Details; titles: PluginNames; orgName: string; code: string; installed?: Installed;
  onChanged: (message: string) => void; onClose: () => void; onInspect: () => void;
}) {
  const locked = useTabReadOnly();
  const checksum = "?checksum=sha256:" + d.sha256;
  const source = d.purl.endsWith(checksum) ? d.purl.slice(0, -checksum.length) : d.purl;
  const outgoing = d.optional_dependencies.filter(row => row.consumer === d.passport_id);
  const incoming = d.optional_dependencies.filter(row => row.provider === d.passport_id);
  const hasScope = d.event_access?.journal || !!d.event_access?.subscriptions.length || !!d.event_access?.event_effects.length;
  const routes = pageRoutes(d.pages);
  const audience = [...new Set(routes.map(route => route.audience))];
  const singleAudience = audience.length === 1;
  return <div className="plugin-overview">
    <div className="plugin-main">
      {d.description && <p className="desc">{d.description}</p>}
      {d.withdrawn && <div className="pnote warn"><Icon.info />Withdrawn from the marketplace. Existing installations keep working.</div>}
      {installed?.reason && <p className="alert bad">{installed.reason}</p>}
      {(d.pages.length > 0 || d.sections.length > 0) && <section>
        <h4>Pages</h4>
        {routes.length ? routes.map(({parts, audience},i) => <div className="plugin-path" key={i}>
          <TreeMark.page />
          {parts.map((part, index) => <span key={index}>{index > 0 && <Icon.chevron />}{part}</span>)}
          {!singleAudience && <small>{audience}</small>}
        </div>) : d.sections.map(section => <div className="plugin-path" key={section.path}><TreeMark.page />{section.title}</div>)}
        <p>{singleAudience && audience[0] + " · "}{d.state === "enabled" ? "Available in the sidebar" : "Appears when enabled"}</p>
      </section>}
      <section className="plugin-requirements">
        <h4>Requirements</h4>
        <div className="plugin-fact"><strong>Maxitor <small>{d.core_range && prettyRange(d.core_range)}</small></strong>
          <span className={d.fits_core ? "plugin-sending" : "plugin-gap"}>{d.fits_core ? <Icon.check /> : <Icon.alert />}
            {d.fits_core ? "Compatible" : "Incompatible"} · {d.core_version}</span></div>
        {d.dependencies.length > 0 && <h5>Required plugins</h5>}
        {d.dependencies.map(dep => <div className="plugin-fact" key={dep.passport_id}>
          <strong>{sourceName(dep.passport_id, titles)} <small>{prettyRange(d.required_versions[dep.passport_id] ?? "")}</small></strong>
          <span>{dep.installed ? "Installed" : "Not installed"}</span>
        </div>)}
        {d.extension_requirements.length > 0 && <h5>Required extensions</h5>}
        <ExtensionRequirements requirements={d.extension_requirements} />
        {d.required_by.length > 0 && <><h5>Required by</h5><p>Disable {d.required_by.join(", ")} before disabling {d.title}.</p></>}
        {outgoing.length > 0 && <><h5>Optional plugins</h5><OptionalRows connections={outgoing} titles={titles} /></>}
        {incoming.length > 0 && <><h5>Optional for</h5><OptionalRows connections={incoming} titles={titles} incoming /></>}
      </section>
      {routes.length > 0 && !d.event_access?.journal && <section>
        <h4>Access</h4>
        <p>
          {singleAudience ? audience[0] + " can open the listed pages." : "Page access depends on the roles listed above."}
          {outgoing.some(row => row.pages.length) && " Attached pages require access to the selected item in the other plugin."}
        </p>
      </section>}
      <ProtectedLinks details={d} titles={titles} />
      {d.reference_installation && <section>
        <h4>Recovery</h4>
        <p className="desc">Check pending link changes for {d.title} in {orgName}.</p>
        <Button variant="link" disabled={locked} onClick={onInspect}>Inspect operations</Button>
      </section>}
      <EventAccess details={d} titles={titles} code={code} onClose={onClose} onChanged={d.state ? onChanged : undefined} />
      {hasScope && (d.state === "enabled" || d.state === "disabled") &&
        <EventStatus key={code + ":" + d.passport_id} code={code} subscriber={d.passport_id}
          effects={d.event_access?.event_effects} titles={titles} following={locked} />}
    </div>
    <aside className="plugin-meta" aria-label="Installation and package">
      <section>
        <h4>Installation</h4>
        <dl className="plugin-fields">
          <dt>Organization</dt><dd>{orgName}</dd>
          {installed ? <>
            <dt>Installed by</dt><dd>{installed.installed_by}</dd>
            <dt>Installed on</dt><dd><time dateTime={installed.installed_at}>{new Date(installed.installed_at).toLocaleString("en-GB", {dateStyle:"medium", timeStyle:"short"})}</time></dd>
          </> : <><dt>Status</dt><dd>{d.state ?? "Not installed"}</dd></>}
        </dl>
      </section>
      <section>
        <h4>Package</h4>
        <dl className="plugin-fields plugin-package">
          <dt>Plugin ID</dt><dd><code>{d.passport_id}</code></dd>
          <dt>Package URL</dt><dd><code>{source}</code></dd>
          <dt>SHA-256</dt><dd><code className="plugin-digest">{d.sha256}</code></dd>
        </dl>
      </section>
      <section>
        <h4>Database</h4>
        <dl className="plugin-fields">
          {d.schema_name && <><dt>Schema</dt><dd><code>{d.schema_name}</code></dd></>}
          {d.database_user && <><dt>Database user</dt><dd><code>{d.database_user}</code></dd></>}
          <dt>Deployment</dt><dd>{d.deployed ? "Deployed" : "Pending"}</dd>
        </dl>
        {d.tables.length ? <dl className="plugin-fields plugin-package"><dt>Tables ({d.tables.length})</dt>
          <dd><code>{d.tables.join(", ")}</code></dd></dl> : <p>{d.tables_known ? "No business tables." : "Table information unavailable."}</p>}
      </section>
      {installed && removable(installed) && <section className="decision">
        <h4>Remove from {orgName}</h4>
        <p>Review dependencies and data loss before confirming. To keep the data, disable the plugin instead.</p>
        {locked && <p role="status">Read only. Stop following to manage plugins.</p>}
      </section>}
    </aside>
  </div>;
}

function DetailsPanel({ details: d, titles, installedTitles, code, orgName, onChanged, onClose, onRefresh, installed, actions }: {
  details: Details; titles: PluginNames; code: string; orgName: string; installed?: Installed; actions: ReactNode;
  installedTitles: PluginNames; onRefresh: () => void;
  onChanged: (message: string) => void; onClose: () => void;
}) {
  const locked = useTabReadOnly();
  const [inspect, setInspect] = useState(false);
  const [review, setReview] = useState<Installed | null>(null);
  const restore = useRef(false);
  useEffect(() => { if (locked) { setInspect(false); setReview(null); } }, [locked]);
  if (review && !locked) {
    return <PluginRemovalDialog code={code} orgName={orgName} row={review} readOnly={locked}
      titles={new Map([...installedTitles, ...titles])} onRefresh={onRefresh}
      onClose={() => { restore.current = true; setReview(null); }}
      onAccepted={() => onChanged("Removal accepted. Check Installed for progress.")}
      onInspect={d.reference_installation ? () => { setReview(null); setInspect(true); } : undefined} />;
  }
  if (inspect && !locked && d.reference_installation) {
    return <ReferenceRecovery key={code + d.reference_installation} code={code} orgName={orgName}
      owner={d.title} installation={d.reference_installation} titles={installedTitles} onClose={() => setInspect(false)} />;
  }
  return <AdminDialog title={d.title} onClose={onClose}>
    <div className="panel plugin-profile" inert={locked || undefined}>
      <header>
        <Tile id={d.passport_id} title={d.title} large />
        <div><h3>{d.title}</h3><div className="plugin-release">Version {d.version}
          {d.state && <StateBadge state={d.state} />}
          <span>{d.private ? `Private to ${orgName}` : "Maxitor marketplace"}</span>
        </div></div>
        <Button type="button" variant="icon" aria-label="Close dialog" onClick={onClose}><Icon.x /></Button>
      </header>
      <PluginOverview details={d} titles={titles} code={code} installed={installed} orgName={orgName} onChanged={onChanged} onClose={onClose}
        onInspect={() => setInspect(true)} />
      <div className="pf"><Button type="button" variant="secondary" onClick={onClose}>Close</Button>{actions}
        {installed && removable(installed) &&
          <span ref={node => {
            if (node && restore.current) { restore.current = false; node.querySelector("button")?.focus(); }
          }}><Button variant="danger" disabled={locked} onClick={() => setReview(installed)}>Review removal</Button></span>}
      </div>
    </div>
  </AdminDialog>;
}

function ChangeDialog({ code, orgName, titles, passportId, fresh, operation, onClose, onConfirm, onFirst, onChanged, onDetails }: {
  code: string; orgName: string; titles: PluginNames; passportId: string; fresh: boolean; operation: Change;
  onConfirm: (details: Details, proof: string) => Promise<boolean>; onFirst: (passport: string) => void;
  onChanged: (message: string) => void; onClose: () => void; onDetails: (id: string) => void;
}) {
  const [view, setView] = useState<{ details: Details; plan: PluginPreview }>();
  const [refused, setRefused] = useState("");
  const [pending, setPending] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const following = useTabReadOnly();
  useEffect(() => {
    let active = true;
    async function read() {
      const result = await pluginDetails(code, passportId);
      if (!active) return;
      if (!result.ok) return setRefused(refusalText(result.refusal));
      const preview = await previewPluginChange(code, passportId, operation);
      if (!active) return;
      if (!preview.ok) return setRefused(refusalText(preview.refusal));
      const details = result.data, plan = preview.data;
      if (plan.digest !== details.sha256 || plan.version !== details.version) return setRefused("The release changed. Review it again.");
      if (!plan.review && !plan.approval && !blockedChange(plan)) return setRefused("The change needs a fresh review.");
      setView({ details, plan });
    }
    void read().catch(() => { if (active) setRefused("Unable to read the change. Please retry."); });
    return () => { active = false; };
  }, [attempt, code, passportId, operation]);
  function retry() {
    setRefused("");
    setView(undefined);
    setAttempt(value => value + 1);
  }
  const heading = view && <div className="plugin-install-heading">
    <Tile id={passportId} title={view.details.title} />
    <div><h3>{verbs[operation]} {view.details.title} <span className="ver">{view.details.version}</span></h3>
      <div className="by">For {orgName} · {view.details.private ? "Private plugin" : "Maxitor marketplace"}</div>
    </div>
  </div>;
  if (refused || !view) return <Sheet onClose={onClose}>
    {heading}
    {refused ? <div className="alert bad" role="alert"><Icon.alert /><span>{refused}</span></div> : <p>Reading the change…</p>}
    <div className="ft"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
      {refused && <Button type="button" onClick={retry}>Review again</Button>}</div>
  </Sheet>;
  const { details, plan } = view;
  const missing = details.dependencies.find(dep => !dep.installed);
  const blocked = blockedChange(plan);
  const stranded = plan.event_effects.filter(effect => effect.affected > 0);
  const recovery = plan.refusal === "pending_events" || !!plan.pending_events || !!stranded.length;
  const unavailable = plan.refusal === "events_unavailable";
  const protectedRefusal = plan.refusal?.startsWith("reference_");
  const protectedDependency = plan.reference_uses.find(use => !use.optional && use.reason !== "connected" &&
    use.reason !== "inactive" && (plan.blocked.includes(use.owner) || plan.blocked.includes(use.consumer)));
  const blockedLink = protectedRefusal || !!protectedDependency;
  const hasLinks = plan.reference_uses.length > 0 || plan.current_reference_uses.length > 0;
  const disable = operation === "disable";
  const queued = operation === "install" || operation === "retry";
  async function submit() {
    if (blocked || pending || following || !plan.review) return;
    setPending(true);
    try {
      if (!await onConfirm(details, plan.review)) setRefused("The queue or access changed since this review. Check the latest effects before confirming.");
    } catch { setRefused("Unable to confirm the change. Review its current state."); }
    finally { setPending(false); }
  }
  return <Sheet onClose={onClose}>
    {heading}
    {fresh && <p>This will be a new installation in {orgName}. The previous data cannot be recovered.</p>}
    {operation === "install" && <p>{details.title} {details.deployed ? "is already deployed in Maxitor" : "is deployed for the first time"}. Its pages will appear after activation.</p>}
    {disable ? !blockedLink && <p>{hasLinks ? "The plugin will leave the sidebar. Its saved links will continue to protect their targets."
      : `Its pages will leave the tree for everyone in ${orgName}. Saved data will stay available after reactivation.`}</p>
      : <div className="plugin-requirements"><ExtensionRequirements requirements={details.extension_requirements} /></div>}
    {operation === "enable" && hasLinks && !blocked && <p>Saved links will be checked again before pending work resumes.</p>}
    {blockedLink && <div className="alert bad" role="alert"><Icon.alert /><span><strong>Change blocked. </strong>
      {protectedDependency ? `${sourceName(protectedDependency.consumer, titles)} requires a compatible, enabled ${sourceName(protectedDependency.owner, titles)}.`
        : refusalText({ error: plan.refusal! })} The current setup stays in place.</span></div>}
    {unavailable && <div className="alert bad" role="alert"><Icon.alert />
      <span>Delivery unavailable. Review again when the service recovers.</span></div>}
    {plan.refusal && !protectedRefusal && !unavailable && plan.refusal !== "pending_events" && <p role="alert">{plan.refusal === "core_range" ? "This release requires a different Maxitor version." : "This release does not meet the current installation requirements."}</p>}
    {!!plan.cycle.length && <p role="alert">Dependency cycle · {plan.cycle.map(id => sourceName(id, titles)).join(" → ")}</p>}
    {!!plan.blocked.length && !protectedDependency && <p role="alert">{disable ? "Disable these plugins first" : "Required plugins unavailable"} · {plan.blocked.map(id => sourceName(id,titles)).join(", ")}</p>}
    <ReferenceEffects plan={plan} titles={titles} />
    {!plan.approval && <PluginEffects effects={plan.effects} queued={queued} titles={titles} />}
    <EventEffects effects={plan.event_effects} queued={queued} titles={titles} />
    {!disable && <EventAccess details={details} titles={titles} code={code} onClose={onClose}
      reviewingEffects={!!plan.event_effects.length} onChanged={blocked ? undefined : onChanged} />}
    {recovery && <>
      {!stranded.length && <p role="alert">{effectCount({affected: plan.pending_events, in_flight: 0})}. The current selection stays in place.</p>}
      <EventStatus code={code} subscriber={passportId} effects={stranded} titles={titles} following={following} />
      <p>Wait for delivery or repair the receiver. Review again after the queue clears. No change will run automatically.</p>
    </>}
    {(!plan.approval || blocked) && <div className="ft">
      {blockedLink ? <Button variant="secondary" onClick={() => onDetails(passportId)} disabled={pending}>Back to details</Button>
        : <Button type="button" variant="secondary" onClick={onClose} disabled={pending}>Cancel</Button>}
      {recovery || unavailable ? <Button type="button" variant="primary" disabled={pending || following} onClick={retry}>Review again</Button> :
        missing && !disable ? <Button type="button" variant="primary" onClick={() => onFirst(missing.passport_id)}>Install {sourceName(missing.passport_id, titles)} first</Button> :
        !blocked && <Button type="button" variant={disable ? "danger" : "primary"} disabled={!plan.review || pending || following} onClick={() => void submit()}>
          {verbs[operation]}{operation === "install" ? " " + details.title : ""}
        </Button>}
    </div>}
  </Sheet>;
}


function PrivateDialog({
  code,
  orgName,
  mode,
  onMode,
  onClose,
  onAdded,
}: {
  code: string;
  orgName: string;
  mode: "release" | "upload";
  onMode: (mode: "release" | "upload") => void;
  onClose: () => void;
  onAdded: () => void;
}) {
  const following = useTabReadOnly();
  const inputs = useSharedDialogInputs("dialog:private-release");
  const [ownUrl, setPurl] = useState("");
  const [ownHash, setSha] = useState("");
  const address = inputs?.find(input => input.label === "Package URL");
  const checksum = inputs?.find(input => input.label === "SHA-256 of the wheel");
  // Validation and button appearance follow the displayed text. Only local edits own a draft.
  const purl = following ? address?.value ?? "" : ownUrl;
  const sha = following ? checksum?.value ?? "" : ownHash;
  const [file, setFile] = useState<{ name: string; size: number; data: ArrayBuffer; sha256: string } | null>(null);
  const [refused, setRefused] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const dirty = !following && !!(ownUrl || ownHash || file);
  usePrivateDraft("private-plugin", dirty, {mode, purl:ownUrl, sha:ownHash, file}, saved => {
    onMode(saved.mode); setPurl(saved.purl); setSha(saved.sha); setFile(saved.file);
  });
  const purlHint = purl.startsWith("pkg:pypi/")
    ? { bad: true, text: "A package on PyPI is the public marketplace's. A private plugin comes from GitHub or GitLab." }
    : /^pkg:(github|gitlab)\//.test(purl) && !/[?&]file=[^&]+\.whl/.test(purl)
      ? { bad: true, text: "Name the wheel: add ?file=<name>.whl — a release can carry several files." }
      : { bad: false, text: "A release on GitHub or GitLab that downloads without signing in, with the wheel's file name." };
  const shaBad = sha !== "" && !SHA256.test(sha.trim().toLowerCase());
  const tooLarge = file !== null && file.size > MAX_WHEEL;
  const ready = mode === "release" ? purl !== "" && !purlHint.bad && sha !== "" && !shaBad : file !== null && !tooLarge;

  async function choose(chosen: File | undefined) {
    setRefused(null);
    if (following || !chosen) return;
    if (chosen.size > MAX_WHEEL) {
      setFile({ name: chosen.name, size: chosen.size, data: new ArrayBuffer(0), sha256: "" });
      return;
    }
    const data = await chosen.arrayBuffer();
    setFile({ name: chosen.name, size: chosen.size, data, sha256: await sha256Of(data) });
  }

  async function submit() {
    if (following) return false;
    setBusy(true);
    setRefused(null);
    const answer =
      mode === "release"
        ? await addPrivatePlugin(code, purl.trim(), sha.trim())
        : await uploadPrivatePlugin(code, file!.name, base64Of(file!.data));
    setBusy(false);
    if (answer.ok) onAdded();
    else setRefused(refusalText(answer.refusal));
    return answer.ok;
  }
  useFollowEditor(dirty, async () => !busy && (mode === "release" ? !!(purl && sha) : !!file) && await submit(), onClose);

  return (
    <Sheet onClose={onClose}>
      <h3>Add a private plugin</h3>
      <div className="sub">A wheel of your own. Only <b>{orgName}</b> sees it; it goes through the same checks as the marketplace&apos;s plugins.</div>
      <div className="seg" data-follow-fields="controlled">
        <button type="button" className={mode === "release" ? "on" : ""} onClick={() => onMode("release")}>From a release</button>
        <button type="button" className={mode === "upload" ? "on" : ""} onClick={() => onMode("upload")}>Upload a wheel</button>
      </div>
      {refused ? <div className="alert bad"><Icon.alert /><div>{refused}</div></div> : null}
      {mode === "release" ? (
        <>
          <div className="lab">Package URL</div>
          <div className={`inp mono${purlHint.bad ? " bad" : ""}`}><input {...passiveInput(following, address?.focusScroll)} value={purl} onChange={(e) => setPurl(e.target.value)} placeholder="pkg:github/acme/maxitor-notes@v1.2.0?file=…whl" aria-label="Package URL" /></div>
          <div className={`hintl${purlHint.bad ? " bad" : ""}`}>{purlHint.text}</div>
          <div className="lab">SHA-256 of the wheel</div>
          <div className={`inp mono${shaBad ? " bad" : ""}`}><input {...passiveInput(following, checksum?.focusScroll)} value={sha} onChange={(e) => setSha(e.target.value)} placeholder="64 hexadecimal characters" aria-label="SHA-256 of the wheel" /></div>
          <div className={`hintl${shaBad ? " bad" : ""}`}>{shaBad ? `64 hexadecimal characters; this has ${sha.trim().length}.` : "Of the .whl file: shasum -a 256 <wheel>. Maxitor installs only a wheel with this hash."}</div>
        </>
      ) : (
        <>
          <label className="drop">
            <input type="file" accept=".whl" onChange={(e) => void choose(e.target.files?.[0])} aria-label="Choose a wheel" />
            <Icon.plus /> <b>Choose a .whl file</b>
            <br />
            <span>Up to 50 MB. For a closed repository, a CI artifact or any other source.</span>
          </label>
          {file ? (
            <div className={`frow${tooLarge ? " bad" : ""}`}>
              {tooLarge ? <Icon.alert /> : <Icon.page />}
              <div className="fn"><b>{file.name}</b><div>{tooLarge ? `${(file.size / 1048576).toFixed(1)} MB — larger than the 50 MB a plugin's wheel may be` : `${Math.max(1, Math.round(file.size / 1024))} KB`}</div></div>
            </div>
          ) : null}
          {file && !tooLarge ? (
            <>
              <div className="lab">SHA-256, computed by Maxitor</div>
              <div className="inp mono ok">{file.sha256}</div>
              <div className="hintl">Compare it with the hash of your build.</div>
            </>
          ) : null}
        </>
      )}
      <div className="ft">
        <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
        <Button type="button" variant="primary" disabled={!ready || busy} onClick={() => void submit()}>{busy ? "Adding…" : "Add and check"}</Button>
      </div>
    </Sheet>
  );
}
