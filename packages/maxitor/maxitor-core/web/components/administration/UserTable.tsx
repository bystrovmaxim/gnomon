import type { ReactNode } from "react";

export function UserTable({ children }: { children: ReactNode }) {
  return <table className="utbl user-directory">{children}</table>;
}
