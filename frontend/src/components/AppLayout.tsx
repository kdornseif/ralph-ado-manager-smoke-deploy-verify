import { NavLink, Outlet } from "react-router-dom";
import styles from "./AppLayout.module.css";

const NAV_LINKS = [
  { to: "/", label: "Home", end: true },
  { to: "/settings", label: "Settings" },
  { to: "/change-sets/new", label: "New Change Set" },
  { to: "/change-sets", label: "Change Catalog" },
  { to: "/notifications", label: "Notifications" },
  { to: "/subscriptions", label: "Subscriptions" },
];

export default function AppLayout() {
  return (
    <div className={styles["app-layout"]}>
      <header className={styles["top-nav"]}>
        <h1>ADO Manager</h1>
      </header>
      <div className={styles.body}>
        <aside className={styles.sidebar}>
          <nav>
            {NAV_LINKS.map(({ to, label, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) =>
                  isActive ? styles.active : undefined
                }
              >
                {label}
              </NavLink>
            ))}
          </nav>
        </aside>
        <main className={styles["main-content"]}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
