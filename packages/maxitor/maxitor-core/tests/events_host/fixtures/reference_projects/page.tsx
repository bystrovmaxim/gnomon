import { ReferenceEditor } from "./ReferenceEditor";

export default function Page() {
  return <ReferenceEditor plugin="reference_projects" title="Projects" label="Project" initial={{
    key: "15",
    title: "December launch",
    text: "Coordinate release readiness for the Atlas workspace.",
  }} />;
}
