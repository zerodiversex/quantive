import { ReactNode } from "react";

export function PageFrame({ children }: { children: ReactNode }) {
  return <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col px-3 py-4 sm:px-5">{children}</main>;
}
