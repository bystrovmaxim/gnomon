import { EventLogView } from "./EventLogView";

export default async function EventLogPage({ params }: { params: Promise<{ org: string }> }) {
  const { org } = await params;
  return <EventLogView key={org} organization={org} />;
}
