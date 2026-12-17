import { notFound } from "next/navigation";
import { operatorStatus } from "@/app/plugins";
import { EventStatus } from "@/components/EventStatus";

export default async function EventsPage() {
  const initial = await operatorStatus();
  if (!initial.ok) notFound();
  return <main className="page marketplace-page">
    <div className="inner">
      <a href="/w">My organizations</a>
      <h1>Event delivery</h1>
      <p>Installation diagnostics · Read only</p>
      <EventStatus initial={initial.data} />
    </div>
  </main>;
}
