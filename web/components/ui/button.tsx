import { ButtonHTMLAttributes } from "react";

export const primaryButtonClass =
  "border border-paper bg-paper px-4 py-2 text-xs font-semibold tracking-[0.14em] text-ink uppercase shadow-[3px_3px_0_var(--signal)] hover:bg-white active:translate-x-[3px] active:translate-y-[3px] active:shadow-none disabled:opacity-60 disabled:active:translate-none";

const text =
  "text-xs tracking-[0.14em] text-brass uppercase hover:text-signal disabled:opacity-60";

export function Button({ className = "", ...props }: ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button className={`${primaryButtonClass} ${className}`} {...props} />;
}

export function TextButton({ className = "", ...props }: ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button className={`${text} ${className}`} {...props} />;
}
