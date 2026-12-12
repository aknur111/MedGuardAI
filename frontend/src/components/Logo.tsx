import { ShieldPlusIcon } from "./icons";
import styles from "./Logo.module.css";

export default function Logo() {
  return (
    <span className={styles.logo}>
      <span className={styles.mark}>
        <ShieldPlusIcon size={20} />
      </span>
      <span className={styles.word}>MedGuard</span>
    </span>
  );
}
