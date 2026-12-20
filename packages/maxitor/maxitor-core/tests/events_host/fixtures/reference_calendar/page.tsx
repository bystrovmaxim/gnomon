import { ReferenceEditor } from "./ReferenceEditor";

export default function Page() {
  return <ReferenceEditor plugin="reference_calendar" title="Calendar" label="Meeting" initial={{
    key: "9",
    title: "Launch review",
    text: "Review support coverage and confirm who can approve the release.",
  }} />;
}
