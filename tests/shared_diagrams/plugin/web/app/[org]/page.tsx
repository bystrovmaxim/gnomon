import { DiagramPage } from "./DiagramPage";

export default async function Page({ params }: { params: Promise<{ org: string }> }) {
  const { org } = await params;
  return <DiagramPage key={org} organization={org} />;
}
