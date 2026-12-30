"use client";

import { useEffect } from "react";
import { InvitationChoice } from "@/components/InvitationChoice";
import { InviteDialog } from "@/components/InviteDialog";
import { SignInMethods } from "@/components/SignInMethods";
import { OrganizationItems } from "@/components/frame/TopRowView";

const organizations = [{ code: "orchard", name: "Orchard" }, { code: "payments", name: "Payments" }];
const invitation = {
  id: "sample-invitation", organization: { code: "northwind", name: "Northwind" },
  invited_by_name: "Mina Park", is_admin: false,
  sent_at: "2026-04-14T12:00:00Z", expires_at: "2026-04-21T12:00:00Z",
};
const methods = {
  sign_ins: [{ id: "sample-email", provider: "email", email: "anna@example.com",
    added_at: "2026-04-14T12:00:00Z", added_country: "GB" }],
  offer: ["google", "github", "yandex"],
};

export function AccountExamples({ entry, onClose, onSelect = () => undefined }: {
  entry: string;
  onClose: () => void;
  onSelect?: (code: string) => void;
}) {
  useEffect(() => {
    if (entry !== "core.organization" && entry !== "core.sign-in-methods") return;
    function dismiss(event: KeyboardEvent) {
      if (event.key === "Escape" && !event.defaultPrevented) onClose();
    }
    window.addEventListener("keydown", dismiss);
    return () => window.removeEventListener("keydown", dismiss);
  }, [entry, onClose]);

  switch (entry) {
    case "core.invitation-choice":
      return <>
        <div className="dsec">Invitations</div>
        <InvitationChoice invitation={invitation} sample={onClose} />
        <div className="dsec">Your organizations</div>
      </>;
    case "core.invite":
      return <InviteDialog sample organization="Orchard" onClose={onClose} />;
    case "core.sign-in-methods":
      return <SignInMethods account={{ name: "Anna Meyer" }} sample={methods} onClose={onClose} />;
    case "core.organization":
      return <>
        <div className="mx-menu left">
          <div className="mx-menu-group">Your organizations</div>
          <OrganizationItems organizations={organizations} onClose={onClose}
            sample={{ onSelect, onRegister: onClose, onCatalog: onClose }} />
        </div>
        <div className="mx-veil" onClick={onClose} />
      </>;
    default:
      return null;
  }
}
