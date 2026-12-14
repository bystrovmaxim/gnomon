"use client";

import { createContext, useSyncExternalStore } from "react";
import { Icon } from "@/components/marks";
import { colorOf, initials } from "@/lib/colors";
import type { Notifications } from "@/lib/notifications";
import "./notifications.css";

export const PanelNotifications = createContext<Notifications["panel"] | null>(null);

/** Keep the stack outside the panel canvas and any shared forms or menus. */
export function NotificationStack({ notices }: { notices: Notifications }) {
  const items = useSyncExternalStore(notices.subscribe, notices.snapshot, notices.snapshot);
  if (!items.length) return null;
  return (
    <section className="mx-notifications" aria-label="Notifications">
      {[...items].reverse().map(item => {
        const title = item.kind === "panel" ? (item.owner === "core" ? "Maxitor" : item.owner) : item.name;
        const text = item.kind === "panel" ? item.text : item.kind === "follow" ? "started following you" : "took the lead";
        return (
          <div key={item.id} className="mx-notification">
            {item.kind === "panel" ? (
              <span className="mx-notice-source" aria-hidden>{item.owner === "core" ? <Icon.info /> : <Icon.puzzle />}</span>
            ) : (
              <span className="mx-notice-person" aria-hidden style={{background: colorOf(item.person ?? item.name)}}>
                {initials(item.name)}
              </span>
            )}
            <div role="status" aria-atomic="true"><strong dir="auto">{title}</strong>{" "}<span dir="auto">{text}</span></div>
            <button type="button" aria-label={`Dismiss notification: ${title} ${text}`} title="Dismiss"
              onClick={() => notices.dismiss(item.id)}><Icon.x /></button>
          </div>
        );
      })}
    </section>
  );
}
