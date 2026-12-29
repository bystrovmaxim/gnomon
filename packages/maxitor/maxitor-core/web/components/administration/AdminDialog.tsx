"use client";
import { Dialog } from "@maxitor/panel";
import type { ReactNode } from "react";
import "./administration.css";
import "./dialog-preview.css";
/** Administrative forms use the platform portal, scrim, Escape and mobile sheet. */
export function AdminDialog({ title, onClose, children, followPrivate }: {
  title: string; onClose: () => void; children: ReactNode; followPrivate?: boolean;
}) {
  return <Dialog title={title} onClose={onClose} heading={false} followPrivate={followPrivate}><div className="mx-administration admin-dialog-content" data-follow-renderer="">{children}</div></Dialog>;
}
