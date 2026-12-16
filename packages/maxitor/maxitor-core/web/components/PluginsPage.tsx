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
import { journalId } from "@/lib/eventAccess";
import { AdminDialog } from "./administration/AdminDialog";

import { useNotify, usePanelQuery, usePanelRouter } from "@maxitor/panel";
import { useRouter } from "next/navigation";
import { useAdministrationLayers } from "./administration/AdministrationLayers";
import { AdministrationActions } from "./administration/AdministrationPanel";
import { useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import {
  addPrivatePlugin,
  changePlugin,
  listPlugins,
  pluginDetails,
  uploadPrivatePlugin,
  type Card,
  type Details,
  type ExtensionRequirement,
  type Installed,
  type Listing,
} from "@/lib/plugins-client";
import { requirementRefusal, requirementText } from "@/lib/pluginRequirements";
import { Icon } from "@/components/marks";
import { pluginTab } from "./administration/compare";
import { colorOf } from "@/lib/colors";
import type { Refusal } from "@/lib/core";

const MAX_WHEEL = 50 * 1024 * 1024;
const SHA256 = /^[0-9a-f]{64}$/;

type Dialog =
  | { kind: "install"; passportId: string }
  | { kind: "disable"; row: Installed }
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
      return `It needs ${(refusal.dependencies as string[]).join(", ")}, which is disabled. Enable it first.`;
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

function initial(title: string): string {
  return (title.trim()[0] ?? "?").toUpperCase();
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

function Tile({ id, title, large }: { id: string; title: string; large?: boolean }) {
  return <span className={`ptile${large ? " lg" : ""}`} style={{ background: colorOf(id) }}>{initial(title)}</span>;
}

function StateBadge({ state }: { state: string }) {
  const busy = state === "installing" || state === "removing" || state === "draft";
  const label = state === "draft" ? "checking" : state;
  return <span className={`stt ${label}`}>{busy ? <span className="spin" /> : null}{label}</span>;
}

function day(iso: string): string {
  return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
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
      <div key={item.extension} className={`req ${fits ? "ok" : "bad"}`}>
        {fits ? <Icon.check /> : <Icon.x />}
        <span>{requirementText(item)}</span>
      </div>
    );
  });
}

function fitsExtensions(items: ExtensionRequirement[]) {
  return items.every((item) => item.status === "compatible");
}

export function PluginsPage({ code, orgName, initial: first }: { code: string; orgName: string; initial: Listing }) {
  const panelQuery = usePanelQuery();
  const panelRouter = usePanelRouter();
  const tab = pluginTab(panelQuery.tab);
  const setTab = (value: "installed" | "market") => panelRouter.push({ query: { ...panelQuery, tab: value } });
  const query = panelQuery.search ?? "";
  const setQuery = (value: string) => panelRouter.replace({ query: { ...panelQuery, search: value } });
  const [listing, setListing] = useState<Listing>(first);
  useAdministrationLayers({ param: "tab", label: "Plugin views", default: "market", options: [
    { value: "installed", label: "Installed", count: listing.counts.installed },
    { value: "market", label: "Marketplace", count: listing.counts.marketplace },
  ] });
  // A plugin enabled, disabled or removed changes the organization's tree: the frame is drawn again from the core.
  const router = useRouter();
  const states = listing.installed.map((row) => `${row.passport_id}:${row.state}`).join(",");
  const drawn = useRef(states);
  useEffect(() => {
    if (drawn.current === states) return;
    drawn.current = states;
    router.refresh();
  }, [router, states]);
  const [localDialog, setDialog] = useState<Dialog>(null);
  const following = useTabReadOnly();
  const setActions = useContext(AdministrationActions);
  useEffect(() => {
    if (following) return;
    setActions([{ title: "Add a private plugin", icon: "plus", onClick: () => setDialog({ kind: "private", mode: "release" }) }]);
    return () => setActions([]);
  }, [setActions, following]);
  const [localPanel, setPanel] = useState<Details | null>(null);
  const localAnchor = localDialog?.kind === "private" ? `dialog:private-${localDialog.mode}` :
    localDialog?.kind === "install" ? `dialog:install:${localDialog.passportId}` :
    localDialog ? `dialog:${localDialog.kind}:${localDialog.row.passport_id}` :
    localPanel ? `dialog:details:${localPanel.passport_id}` : null;
  const shared = useSharedDialog(localAnchor);
  const remote = following ? shared : null;
  const [, kind, passport] = remote?.split(":") ?? [];
  const installed = listing.installed.find(row => row.passport_id === passport);
  const [remoteDetails, setRemoteDetails] = useState<Details | null>(null);
  useEffect(() => {
    let current = true;
    if (kind === "details" && passport) {
      void pluginDetails(code, passport).then(result => {
        if (current) setRemoteDetails(result.ok ? result.data : null);
      });
    }
    return () => { current = false; };
  }, [code, kind, passport]);
  const panel = kind === "details" ? (remoteDetails?.passport_id === passport ? remoteDetails : null) : localPanel;
  let dialog = localDialog;
  if (kind === "private-release" || kind === "private-upload") {
    dialog = {kind:"private", mode:kind === "private-release" ? "release" : "upload"};
  } else if (kind === "install" && passport) {
    dialog = {kind:"install", passportId:passport};
  } else if (kind === "disable" && installed) {
    dialog = {kind:"disable", row:installed};
  } else if (kind === "needed" && installed) {
    dialog = {kind:"needed", row:installed, dependents:listing.installed.filter(row =>
      row.state === "enabled" && row.depends_on.includes(passport))};
  }
  const notify = useNotify();
  const [failure, setFailure] = useState<string | null>(null);
  const searched = useRef(query);

  const reload = useCallback(async () => {
    const answer = await listPlugins(code, searched.current);
    if (answer.ok) setListing(answer.data);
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

  async function change(row: { passport_id: string; title: string }, verb: "install" | "retry" | "drop" | "disable" | "enable", done: string) {
    setFailure(null);
    if (following) return;
    const answer = await changePlugin(code, row.passport_id, verb);
    if (!answer.ok) {
      if (answer.refusal.error === "needed_by" && "state" in row) {
        setDialog({ kind: "needed", row: row as Installed, dependents: answer.refusal.dependents as { passport_id: string; title: string }[] });
        return;
      }
      setDialog(null);
      setFailure(`${row.title}: ${refusalText(answer.refusal)}`);
      return;
    }
    setDialog(null);
    setPanel(null);
    if (verb === "install") setTab("installed");
    notify(done);
    await reload();
  }

  async function openDetails(passportId: string) {
    const answer = await pluginDetails(code, passportId);
    if (answer.ok) setPanel(answer.data);
  }

  const onChanged = (message: string) => {
    setDialog(null);
    setPanel(null);
    setTab("installed");
    notify(message);
    void reload();
    router.refresh();
  };

  const rowActions = (row: Installed) => {
    if (row.passport_id === journalId && (row.state === "disabled" || row.state === "failed")) {
      return <>
        <Button type="button" variant="primary" disabled={following} onClick={() => void openDetails(row.passport_id)}>Review access</Button>
        {row.state === "failed" ? <Button type="button" variant="danger" disabled={following} onClick={() => void change(row, "drop", "Failed installation dropped.")}>Drop</Button> : null}
      </>;
    }
    switch (row.state) {
      case "enabled":
        return <Button type="button" variant="primary" disabled={following} onClick={() => setDialog({ kind: "disable", row })}>Disable</Button>;
      case "disabled":
        return <Button type="button" variant="primary" disabled={following} onClick={() => void change(row, "enable", `${row.title} is enabled again.`)}>Enable</Button>;
      case "failed":
        return (
          <>
            <Button type="button" variant="primary" disabled={following} onClick={() => void change(row, "retry", `${row.title} is being installed again.`)}>Retry</Button>
            <Button type="button" variant="danger" disabled={following} onClick={() => void change(row, "drop", `The failed install of ${row.title} is dropped.`)}>Drop</Button>
          </>
        );
      default:
        return null;
    }
  };

  const installedRow = (row: Installed) => (
    <div key={`${row.passport_id}-${row.installed_at}`} data-room-anchor={`plugins:${row.passport_id}`} className={`prow${row.state === "removed" ? " gone" : ""}`}>
      <Tile id={row.passport_id} title={row.title} />
      <div className="pmain">
        <div className="ptitle">
          <Button type="button" variant="link" className="plink" onClick={() => void openDetails(row.passport_id)}>{marked(row.title, query)}</Button>
          <span className="ver">{row.version}</span>
          <StateBadge state={row.state} />
          {row.private ? <span className="stt private">private</span> : null}
        </div>
        {query.trim() && !row.title.toLowerCase().includes(query.trim().toLowerCase()) ? (
          <div className="pmeta matched">{marked(row.description.toLowerCase().includes(query.trim().toLowerCase()) ? row.description : row.passport_id, query)}</div>
        ) : null}
        <div className="pmeta">
          <span className="mono">{row.purl}</span>
          <br />
          {row.state === "removed" ? `Removed — kept in ${orgName}'s history` : `Installed by ${row.installed_by} on ${day(row.installed_at)}`}
          {row.depends_on.length ? <> · needs <b>{row.depends_on.join(", ")}</b></> : null}
        </div>
        <ExtensionRequirements requirements={row.extension_requirements} />
        {row.state === "installing" ? <div className="prog"><div className="cur"><span className="spin" />The installer is building and enabling it…</div></div> : null}
        {row.state === "failed" ? <div className="pnote bad"><Icon.alert /><div><b>The install failed:</b> {row.reason}. Nothing of {orgName} was changed.</div></div> : null}
        {row.withdrawn && row.state !== "removed" ? (
          <div className="pnote warn"><Icon.info /><div><b>Withdrawn from the marketplace.</b> It keeps working here; no organization can install it anew.</div></div>
        ) : null}
      </div>
      <div className="pacts">{rowActions(row)}</div>
    </div>
  );

  const card = (c: Card) => (
    <div key={`${c.passport_id}-${c.version}`} className={`mcard${c.fits_core || c.state !== "active" ? "" : " dim"}`}>
      <div className="top">
        <Tile id={c.passport_id} title={c.title} />
        <div className="pmain">
          <div className="ptitle">
            {marked(c.title, query)}
            <span className="ver">{c.version}</span>
            {c.state !== "active" ? <StateBadge state={c.state} /> : null}
            {c.private ? <span className="stt private">private</span> : null}
          </div>
          <div className="by">{c.private ? `${orgName}'s own` : "Maxitor marketplace"} · <span className="mono">{c.state === "active" ? marked(c.passport_id, query) : c.purl}</span></div>
        </div>
      </div>
      {c.state === "active" ? (
        <>
          {c.description ? <div className="desc">{marked(c.description, query)}</div> : null}
          <div className="reqs">
            <div className={`req ${c.fits_core ? "ok" : "bad"}`}>{c.fits_core ? <Icon.check /> : <Icon.x />}{c.fits_core ? "Works with this Maxitor" : "Needs another version of the core"}</div>
            <ExtensionRequirements requirements={c.extension_requirements} />
            {c.dependencies.map((d) => (
              <div key={d.passport_id} className={`req ${d.installed ? "ok" : "bad"}`}>{d.installed ? <Icon.check /> : <Icon.x />}Needs {d.passport_id}{d.installed ? " — installed" : " — not installed"}</div>
            ))}
          </div>
          <div className="ft">
            <Button type="button" variant="link" className="lnk2" onClick={() => void openDetails(c.passport_id)}>Details</Button>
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
          <input type="search" placeholder="Search plugins by name, id or description" value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Search plugins" />
          {query ? <Button type="button" variant="icon" className="clr" aria-label="Clear the search" onClick={() => setQuery("")}><Icon.x /></Button> : null}
        </label>
        {failure ? <div className="alert bad"><Icon.alert /><div>{failure}</div></div> : null}
        <EventStatus key={code} code={code} following={following} />
        <div id="plugin-list">{body}</div>
      </div>
      {panel ? <DetailsPanel code={code} onChanged={onChanged} details={panel} orgName={orgName} onClose={() => setPanel(null)} onInstall={() => setDialog({ kind: "install", passportId: panel.passport_id })} /> : null}
      {dialog?.kind === "install" ? (
        <InstallDialog
          key={code + ":" + dialog.passportId}
          onChanged={onChanged}
          code={code}
          orgName={orgName}
          passportId={dialog.passportId}
          onClose={() => setDialog(null)}
          onInstall={(d) => void change({ passport_id: d.passport_id, title: d.title }, "install", `${d.title} ${d.version} is being installed; its sections appear in the tree once it is enabled.`)}
          onFirst={(passportId) => setDialog({ kind: "install", passportId })}
        />
      ) : null}
      {dialog?.kind === "disable" ? (
        <Sheet onClose={() => setDialog(null)}>
          <h3>Disable {dialog.row.title}?</h3>
          <div className="sub">For everyone in <b>{orgName}</b>.</div>
          <ul className="bul"><li>Its sections leave the tree.</li><li>Its data stays as it is. Enabling it brings everything back.</li></ul>
          <div className="ft">
            <Button type="button" variant="secondary" onClick={() => setDialog(null)}>Cancel</Button>
            <Button type="button" variant="primary" disabled={following} onClick={() => void change(dialog.row, "disable", `${dialog.row.title} is disabled. Its data stays.`)}>Disable</Button>
          </div>
        </Sheet>
      ) : null}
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

function DetailsPanel({ details: d, orgName, code, onChanged, onClose, onInstall }: { code: string; onChanged: (message: string) => void; details: Details; orgName: string; onClose: () => void; onInstall: () => void }) {
  const locked = useTabReadOnly();
  return (
    <AdminDialog title={d.title} onClose={onClose}>
      <div className="panel" inert={locked || undefined}>
        <div className="pb">
          <Button type="button" variant="link" className="pback" onClick={onClose}><Icon.left />Plugins</Button>
          <div className="phd">
            <Tile id={d.passport_id} title={d.title} large />
            <div><h3>{d.title}</h3><div className="ver">{d.version} {d.state ? <StateBadge state={d.state} /> : null} {d.private ? <span className="stt private">private</span> : null}</div></div>
            <Button type="button" variant="icon" className="close" aria-label="Close" onClick={onClose}><Icon.x /></Button>
          </div>
          {d.description ? <div className="desc">{d.description}</div> : null}
          {d.withdrawn ? <div className="pnote warn"><Icon.info /><div>Withdrawn from the marketplace: installed copies keep working, new installs are closed.</div></div> : null}
          <div className="dsec">From its passport</div>
          <dl className="kv">
            <dt>Id</dt><dd className="mono">{d.passport_id}</dd>
            <dt>Name</dt><dd className="mono">{d.name}</dd>
            <dt>Core</dt><dd><span className="mono">{d.core_range}</span> {d.fits_core ? <span className="okt">— fits this core</span> : <span className="badt">— does not fit this core</span>}</dd>
            <dt>Needs</dt><dd>{d.dependencies.length ? d.dependencies.map((x) => `${x.passport_id} (${x.installed ? "installed" : "not installed"})`).join(", ") : "none"}</dd>
            {d.extension_requirements.length ? (
              <><dt>Core extensions</dt><dd><ExtensionRequirements requirements={d.extension_requirements} /></dd></>
            ) : null}
            <dt>Owner</dt><dd>{d.private ? `${orgName} — private` : "Maxitor marketplace — public"}</dd>
          </dl>
          <EventAccess details={d} code={code} onClose={onClose} onChanged={d.state && d.state !== "removed" ? onChanged : undefined} />
          <div className="dsec">Its wheel</div>
          <dl className="kv">
            <dt>Source</dt><dd className="mono">{d.purl}</dd>
            <dt>SHA-256</dt><dd className="mono">{d.sha256}</dd>
          </dl>
          <div className="dsec">Its tables, from schema.yaml</div>
          <dl className="kv">
            <dt>Tables</dt><dd><div className="tbl">{d.tables.length ? d.tables.map((t) => <span key={t}>{t}</span>) : "not read yet"}</div></dd>
            <dt>Schema</dt><dd className="mono">{d.schema_name}</dd>
            <dt>Database user</dt><dd className="mono">{d.database_user}</dd>
            <dt>Deployed</dt><dd>{d.deployed ? "Yes — shared by every organization on this version" : "Not yet — the first install builds it"}</dd>
          </dl>
          {d.sections.length ? <><div className="dsec">In the tree</div><div className="tbl">{d.sections.map((s) => <span key={s.title} className="word">{s.title}</span>)}</div></> : null}
        </div>
        <div className="pf">
          <Button type="button" variant="secondary" onClick={onClose}>Close</Button>
          {d.state === null && d.fits_core && fitsExtensions(d.extension_requirements) ? <Button type="button" variant="primary" onClick={onInstall}>Install</Button> : null}
        </div>
      </div>
    </AdminDialog>
  );
}

function InstallDialog({
  code,
  orgName,
  passportId,
  onClose,
  onInstall,
  onFirst,
  onChanged,
}: {
  onChanged: (message: string) => void;
  code: string;
  orgName: string;
  passportId: string;
  onClose: () => void;
  onInstall: (d: Details) => void;
  onFirst: (passportId: string) => void;
}) {
  const [details, setDetails] = useState<Details | null>(null);
  const [refused, setRefused] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    void pluginDetails(code, passportId).then(answer => {
      if (active) answer.ok ? setDetails(answer.data) : setRefused(refusalText(answer.refusal));
    });
    return () => { active = false; };
  }, [code, passportId]);
  const missing = useMemo(() => details?.dependencies.filter((d) => !d.installed) ?? [], [details]);
  if (!details) {
    return <Sheet onClose={onClose}>{refused ? <div className="alert bad"><Icon.alert /><div>{refused}</div></div> : <div className="sub">Reading the plugin…</div>}</Sheet>;
  }
  return (
    <Sheet onClose={onClose}>
      <h3>Install {details.title} {details.version}</h3>
      <div className="sub">Into <b>{orgName}</b>, from <span className="mono">{details.purl}</span></div>
      {missing.length ? <div className="alert bad"><Icon.alert /><div><b>{details.title} cannot be installed yet:</b> it needs {missing.map((d) => d.passport_id).join(", ")}.</div></div> : null}
      <div className="dsec">Checks</div>
      <div className={`chk ${details.fits_core ? "ok" : "bad"}`}>{details.fits_core ? <Icon.check /> : <Icon.x />}<div>Works with this Maxitor<div className="d">The core is within <code>{details.core_range}</code> of its passport.</div></div></div>
      <ExtensionRequirements requirements={details.extension_requirements} />
      {details.dependencies.map((d) => (
        <div key={d.passport_id} className={`chk ${d.installed ? "ok" : "bad"}`}>{d.installed ? <Icon.check /> : <Icon.x />}<div>Needs {d.passport_id}<div className="d">{d.installed ? `Installed in ${orgName}.` : `Not installed in ${orgName}. Install it first; then come back.`}</div></div></div>
      ))}
      <EventAccess details={details} code={code} onClose={onClose} onChanged={onChanged} />
      {details.event_access?.journal ? null : <>
      {missing.length === 0 && fitsExtensions(details.extension_requirements) ? (
        <>
          <div className="dsec">What happens</div>
          {details.deployed ? (
            <div className="alert info"><Icon.info /><div>Version {details.version} is already deployed in Maxitor. Installing only adds it to {orgName}: nothing new is built in the database.</div></div>
          ) : (
            <ul className="bul">
              <li>Version {details.version} is deployed for the first time: the schema <code>{details.schema_name}</code>, the database user <code>{details.database_user}</code>, and {details.tables.length || "its"} tables from its <code>schema.yaml</code> with their version tables.</li>
              <li>The user reads and writes its own schema only.</li>
              <li>Once enabled, everyone in {orgName} sees its sections in the tree.</li>
            </ul>
          )}
        </>
      ) : null}
      <div className="ft">
        <Button type="button" variant="secondary" onClick={onClose}>Cancel</Button>
        {missing.length ? (
          <Button type="button" variant="primary" onClick={() => onFirst(missing[0].passport_id)}>Install {missing[0].passport_id} first</Button>
        ) : (
          <Button type="button" variant="primary" disabled={!details.fits_core || !fitsExtensions(details.extension_requirements)} onClick={() => onInstall(details)}>Install {details.title}</Button>
        )}
      </div>
      </>}
    </Sheet>
  );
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
