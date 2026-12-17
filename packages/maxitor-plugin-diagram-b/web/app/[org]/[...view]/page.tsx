"use client";

import { use } from "react";
import { PanelPage } from "@maxitor/panel";
import { notFound } from "next/navigation";
import { scopeAt } from "../../../links";
import { useDiagramContent } from "../DiagramPage";

export default function Page({ params }: { params: Promise<{ org: string; view: string[] }> }) {
  const { org, view } = use(params);
  const path = "/" + view.join("/");
  const page = useDiagramContent(org, path);
  if (!scopeAt(path)) notFound();
  return <PanelPage {...page} />;
}
