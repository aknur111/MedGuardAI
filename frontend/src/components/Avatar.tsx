import { initials } from "@/lib/text";
import styles from "./Avatar.module.css";

export default function Avatar({
  name,
  size = "md",
  tone = "soft",
}: {
  name: string;
  size?: "md" | "lg" | "xl";
  tone?: "soft" | "strong";
}) {
  return (
    <span className={`${styles.avatar} ${styles[size]} ${styles[tone]}`} aria-hidden="true">
      {initials(name)}
    </span>
  );
}
