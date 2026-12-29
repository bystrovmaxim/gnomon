import { colorOf } from "@/lib/colors";

function initial(title: string): string {
  return (title.trim()[0] ?? "?").toUpperCase();
}

export function Tile({ id, title, large }: { id: string; title: string; large?: boolean }) {
  return <span className={`ptile${large ? " lg" : ""}`} style={{ background: colorOf(id) }}>{initial(title)}</span>;
}
