// The workspace, account landing pages and catalog share this presentation. The host owns all actions.
import Link from "next/link";
import { useEffect, useRef, type ReactNode } from "react";

import { Icon } from "@/components/marks";
import { colorOf, initials } from "@/lib/colors";
import "./account.css";

export function TopRowView({ onMenu, organization, path, onCrumb, people, moment, children, onDismiss }: {
  onMenu?: () => void;
  organization?: ReactNode;
  path?: { title: string; level: number | null }[];
  onCrumb?: (level: number) => void;
  people?: ReactNode;
  moment?: ReactNode;
  children: ReactNode;
  onDismiss?: () => void;
}) {
  return (
    <>
      <div className="mx-top">
        {onMenu && <button type="button" className="mx-burger" aria-label="The organization's tree" onClick={onMenu}>
          <Icon.menu />
        </button>}
        <span className="mx-logo"><span className="mx-logo-mark">M</span><span className="mx-logo-name">Maxitor</span></span>
        {organization && <span className="mx-org">{organization}</span>}
        {path && (organization || path.length > 0) && <nav className="mx-path" aria-label="Path">
          {path.map(({ title, level }, index) => (
            <span key={`${index}-${title}`} style={{ display: "contents" }}>
              <span className="mx-path-sep">›</span>
              {level === null || !onCrumb ? (
                <span title={title} className="mx-path-step">{title}</span>
              ) : (
                <button type="button" className="mx-path-step mx-path-link" onClick={() => onCrumb(level)} title={`${title} — Step the panel out to this level`}>
                  {title}
                </button>
              )}
            </span>
          ))}
        </nav>}
        {people != null && <span className="mx-slot mx-people" data-slot="presence">{people}</span>}
        {(organization || moment != null) && <span className="mx-slot mx-slot-moment" data-slot="moment">{moment}</span>}
        {children}
      </div>
      {onDismiss && <div className="mx-veil" onClick={onDismiss} />}
    </>
  );
}

type Organization = { code: string; name: string };
type Account = { account_id: string; name: string; email: string; organizations: Organization[] };
type Sample = { onSelect: (code: string) => void; onRegister: () => void; onCatalog: () => void };
type Actions = { switchTo: (code: string) => string; onMethods: () => void; onSignOut: () => void; events: boolean };

export function OrganizationItems({ organizations, current, switchTo, onClose, sample }: {
  organizations: Organization[];
  current?: string;
  onClose: () => void;
} & ({ switchTo: Actions["switchTo"]; sample?: never } | { switchTo?: never; sample: Sample })) {
  return organizations.map(({ code, name }) => {
    const label = <>
      <span className="mx-menu-mark" style={{ background: colorOf(code) }}>{name[0]}</span>
      {name}
      {!sample && (current === code ? <span className="mx-tick"><Icon.check /></span> : <span className="mx-code">/w/{code}</span>)}
    </>;
    return sample ? (
      <button type="button" key={code} className="mx-menu-item" onClick={() => { onClose(); sample.onSelect(code); }}>{label}</button>
    ) : (
      <Link key={code} className="mx-menu-item" href={switchTo(code)} onClick={onClose}>{label}</Link>
    );
  });
}

export function AccountMenu({ account, open, onOpenChange, current, invite, mirror, actions, sample }: {
  account: Account;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  current?: string;
  invite?: { name: string; onClick?: () => void };
  mirror?: { name: string | null };
} & ({ actions: Actions; sample?: never } | { actions?: never; sample: Sample })) {
  const avatar = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open || mirror) return;
    function escape(event: Event) {
      if (event instanceof KeyboardEvent && (event.key !== "Escape" || event.defaultPrevented)) return;
      if (document.querySelector('[role="dialog"], dialog[open], [aria-haspopup][aria-expanded="true"]')) return;
      onOpenChange(false);
      avatar.current?.focus();
    }
    window.addEventListener("keydown", escape);
    window.addEventListener("maxitor:panel-escape", escape);
    return () => {
      window.removeEventListener("keydown", escape);
      window.removeEventListener("maxitor:panel-escape", escape);
    };
  }, [open, mirror, onOpenChange]);

  const close = () => onOpenChange(false);
  return (
    <>
      <button ref={avatar} type="button" className={`mx-avatar${open ? " on" : ""}`}
        style={{ background: colorOf(account.account_id) }} title={`${account.name}\n${account.email}`}
        aria-label={`${account.name}, ${account.email}`} aria-expanded={open} onClick={() => onOpenChange(!open)}>
        {initials(account.name)}
      </button>
      {open && <div className="mx-menu mx-account-menu" inert={!!mirror || undefined}>
        <div className="mx-menu-who"><b>{mirror ? mirror.name : account.name}</b>{!mirror && account.email}</div>
        {account.organizations.length > 0 && <>
          <div className="mx-menu-group">Organizations</div>
          <div className="mx-account-organizations">
            {sample
              ? <OrganizationItems organizations={account.organizations} sample={sample} onClose={close} />
              : <OrganizationItems organizations={account.organizations} current={current} switchTo={actions.switchTo} onClose={close} />}
          </div>
        </>}
        {sample
          ? <button type="button" className="mx-menu-item" onClick={() => { close(); sample.onRegister(); }}><Icon.plus />Register an organization</button>
          : <a className="mx-menu-item" href="/new"><Icon.plus />Register an organization</a>}
        {invite && <button type="button" className="mx-menu-item" disabled={!invite.onClick} onClick={invite.onClick}><Icon.mail />Invite to {invite.name}</button>}
        <hr />
        {sample
          ? <button type="button" className="mx-menu-item" onClick={() => { close(); sample.onCatalog(); }}><Icon.page />Design system</button>
          : <a className="mx-menu-item" href="/design-system" referrerPolicy="no-referrer"><Icon.page />Design system</a>}
        {actions?.events && !mirror && <a className="mx-menu-item" href="/events"><Icon.info />Event delivery</a>}
        <button type="button" className="mx-menu-item" disabled={!actions} onClick={actions?.onMethods}><Icon.key />Sign-in methods</button>
        <button type="button" className="mx-menu-item" disabled={!actions} onClick={actions?.onSignOut}><Icon.out />Sign out</button>
      </div>}
    </>
  );
}
