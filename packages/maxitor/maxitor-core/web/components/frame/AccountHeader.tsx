"use client";

import { useState } from "react";

import { signOut } from "@/app/actions";
import { SignInMethods } from "@/components/SignInMethods";
import type { Me } from "@/lib/core";
import { AccountMenu, TopRowView } from "./TopRowView";
import "./frame.css";

// The account is known before it has a current organization. No workspace or presence binding is needed.
export function AccountHeader({ account, back }: { account: Me; back: "/w" | "/new" }) {
  const [open, show] = useState<"menu" | "methods" | null>(null);
  const close = () => show(null);
  return (
    <>
      <TopRowView onDismiss={open === "menu" ? close : undefined}>
        <AccountMenu account={account} open={open === "menu"} onOpenChange={visible => show(visible ? "menu" : null)}
          actions={{ switchTo: code => "/w/" + code, events: account.event_operator,
            onMethods: () => show("methods"), onSignOut: () => void signOut() }} />
      </TopRowView>
      {open === "methods" && <SignInMethods account={account} back={back} notice={null} onClose={close} />}
    </>
  );
}
