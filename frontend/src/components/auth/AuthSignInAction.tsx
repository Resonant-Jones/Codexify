import type { ReactNode } from "react";
import { ArrowRight } from "lucide-react";
import styles from "./AuthSignInAction.module.css";

export const authSignInSurface = styles.surface;

export function AuthSignInAction({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <a href="/login" className={className ? `${styles.action} ${className}` : styles.action}>
      {children}
      <ArrowRight aria-hidden="true" size={18} className={styles.arrow} />
    </a>
  );
}
