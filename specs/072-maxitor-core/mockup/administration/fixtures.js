// Shared by the three real Settings pages for the lifetime of the prototype tab.
const host = parent.demoAdministration;
const now = "2026-11-12T12:00:00Z";
const anna = { id: "ak", name: "Anna Kovaleva" };
function plugin(name, title, description, state = null) {
  return { name, title, description, state, passport_id: "run.aoa.maxitor." + name, version: "1.0.0",
    purl: "pkg:pypi/maxitor-" + name, fits_core: true, core_range: ">=1", private: false, withdrawn: false,
    depends_on: [], dependencies: [], tables: [], sections: [], sha256: "0".repeat(64), deployed: Boolean(state),
    installed_by: anna.name, installed_at: now, schema_name: name + "_1_0_0", database_user: name };
}
function seed() {
  const { users, invitations } = host.seed();
  return { users, invitations, policy: "any_user", plugins: [
    plugin("notes", "Notes", "Draft and publish notes together.", "enabled"),
    plugin("graph", "Graph", "Explore the organization's graphs."),
  ] };
}
export const db = host.data ??= seed();
const writable = () => host.writable();
const refused = { refused: { error: "read_only" } };
const pluginRefused = { ok: false, refusal: refused.refused };
export async function listUsers() { return { users: [...db.users], invitations: [...db.invitations] }; }
export async function listMyInvitations() { return db.invitations.filter(i => i.invited_by.id === anna.id); }
async function editUser(id, patch) {
  if (!writable()) return refused;
  const user = { ...db.users.find(u => u.id === id), ...patch };
  db.users = db.users.map(u => u.id === id ? user : u);
  return { user };
}
export const blockUser = (_, id) => editUser(id, {state:"blocked"});
export const unblockUser = (_, id) => editUser(id, {state:"active"});
export const setAdministrator = (_, id, value) => editUser(id, {is_admin:value});
export const setJobTitle = (_, id, title) => editUser(id, {job_title:title});
export async function sendInvitation(_, email, is_admin, job_title) {
  if (!writable()) return refused;
  const invitation = {id:crypto.randomUUID(), email, is_admin, job_title, state:"sent", invited_by:anna,
    sent_at:now, letter_sent_at:now, expires_at:"2026-11-26T12:00:00Z", decided_at:null, decided_by:null};
  db.invitations = [invitation, ...db.invitations];
  return { invitation };
}
function editInvitation(id, patch) {
  if (!writable()) return refused;
  const invitation = {...db.invitations.find(i => i.id === id), ...patch};
  db.invitations = db.invitations.map(i => i.id === id ? invitation : i);
  return {invitation};
}
export const resendInvitation = (_, id) => editInvitation(id, {letter_sent_at:now});
export const withdrawInvitation = (_, id) => editInvitation(id, {state:"withdrawn", decided_at:now, decided_by:anna});
export function settings() {
  return {name:"Severny Veter", code:"severny-veter", invitation_days:14, who_may_invite:db.policy,
    pending_by_users:db.invitations.filter(i => i.state === "sent" && !db.users.find(u => u.id === i.invited_by.id)?.is_admin)};
}
export async function setWhoMayInvite(_, value) {
  if (!writable()) return refused;
  const withdrawn = value === "administrators" ? settings().pending_by_users : [];
  for (const item of withdrawn) editInvitation(item.id, {state:"withdrawn", by_setting:true, decided_at:now, decided_by:anna});
  db.policy = value;
  return {who_may_invite:value, withdrawn};
}
export function listing(query = "") {
  const rows = db.plugins.filter(p => [p.title,p.description,p.passport_id].join(" ").toLowerCase().includes(query.toLowerCase()));
  const installed = rows.filter(p => p.state && p.state !== "removed");
  const available = rows.filter(p => !p.state || p.state === "removed").map(p => ({...p, state:"active"}));
  return { installed, removed:rows.filter(p => p.state === "removed"), marketplace:available.filter(p => !p.private),
    private:available.filter(p => p.private), counts:{installed:installed.length, marketplace:available.length} };
}
export const listPlugins = async (_, query) => ({ok:true, data:listing(query)});
export const pluginDetails = async (_, id) => ({ok:true, data:{...db.plugins.find(p => p.passport_id === id)}});
export async function changePlugin(_, id, action) {
  if (!writable()) return pluginRefused;
  const state = action === "disable" ? "disabled" : action === "drop" ? "removed" : "enabled";
  db.plugins = db.plugins.map(p => p.passport_id === id ? {...p, state, deployed:true} : p);
  return {ok:true, data:{state}};
}
export async function addPrivatePlugin(_, purl, sha256) {
  if (!writable()) return pluginRefused;
  const name = purl.split("/").at(-1).split("@")[0];
  const row = {...plugin(name, name, "Private demo plugin"), purl, sha256, private:true};
  db.plugins = [...db.plugins, row];
  return {ok:true, data:{version_id:row.passport_id, state:"active", purl, sha256}};
}
export const uploadPrivatePlugin = (_, name) => addPrivatePlugin(_, name, "");
export function snapshot(section, past) {
  const row = (id,title,fields) => ({id,title,author:anna.name,changed_at:now,
    fields:Object.entries(fields).map(([name,value]) => ({name,value:String(value ?? "—") }))});
  if (section === "users") return db.users.map(u => row(u.id,u.name,{...u,is_admin:u.is_admin?"Yes":"No",status:past && u.id === "vs" ? "active" : u.state,invited_by:u.invited_by?.id,invited_by_name:u.invited_by?.name}));
  if (section === "invitations") return db.invitations.map(i => row(i.id,i.email,{...i,status:i.state,is_admin:i.is_admin?"Yes":"No",invited_by:i.invited_by.id,invited_by_name:i.invited_by.name}));
  if (section === "plugins") return db.plugins.filter(p=>p.state).map(p=>row(p.passport_id,p.title,{version:p.version,status:p.state}));
  return [row("severny-veter","Severny Veter",{code:"severny-veter",who_may_invite:past?"any_user":"administrators"})];
}
