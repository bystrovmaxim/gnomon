import { ReferenceEditor } from "./ReferenceEditor";

export default function Page() {
  return <ReferenceEditor plugin="reference_tasks" title="Tasks" label="Task" initial={{
    key: "42",
    title: "Prepare the launch review",
    text: "Check release criteria and agree on a support plan with the team.",
  }} />;
}
