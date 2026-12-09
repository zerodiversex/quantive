import { ButtonHTMLAttributes } from "react";

export const primaryButtonClass =
  "inline-flex min-h-11 items-center border border-signal bg-transparent px-3 text-xs tracking-[0.14em] text-signal uppercase hover:bg-signal hover:text-ink disabled:opacity-60";

const text =
  "inline-flex min-h-11 items-center text-xs tracking-[0.14em] text-brass uppercase hover:text-signal disabled:opacity-60";

export function Button({ className = "", ...props }: ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button className={`${primaryButtonClass} ${className}`} {...props} />;
}

export function TextButton({ className = "", ...props }: ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button className={`${text} ${className}`} {...props} />;
}
