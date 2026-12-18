import { PanelPage } from "@maxitor/panel";
import { ItemTitle } from "./ItemTitle";

export default async function Page({ params }: { params: Promise<{ org: string; item_id: string }> }) {
  const { org, item_id } = await params;
  return <PanelPage title="Dashboard"><ItemTitle organization={org} initialKey={item_id} /></PanelPage>;
}
