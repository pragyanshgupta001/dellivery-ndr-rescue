import {
  NavLink,
  Link,
  Outlet,
} from "react-router-dom";

import {
  PackageCheck,
  LayoutDashboard,
  ListFilter,
  LogOut,
} from "lucide-react";

import { useAuth } from "../auth/AuthContext";

const navigation = [
  {
    to: "/ops",
    label: "Overview",
    icon: LayoutDashboard,
    end: true,
  },
  {
    to: "/ops/ndrs",
    label: "NDR queue",
    icon: ListFilter,
  },
  {
    to: "/ops/brands",
    label: "Brand configuration",
    icon: PackageCheck,
  },
];

export default function OpsLayout() {
  const { logout } = useAuth();

  return (
    <div className="ops-shell">
      <aside className="sidebar">
        <Link
          to="/ops"
          className="brand"
        >
          <div className="brand-icon">
            <PackageCheck size={24} />
          </div>

          <div>
            <strong>Dellivery Rescue</strong>
            <span>Operations console</span>
          </div>
        </Link>

        <nav
          className="sidebar-nav"
          aria-label="Operations navigation"
        >
          {navigation.map(
            ({
              to,
              label,
              icon: Icon,
              end,
            }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) =>
                  `nav-item ${
                    isActive
                      ? "nav-active"
                      : ""
                  }`
                }
              >
                <Icon size={19} />
                <span>{label}</span>
              </NavLink>
            )
          )}
        </nav>

        <div className="sidebar-footer">
          <button
            className="nav-item logout-button"
            onClick={logout}
          >
            <LogOut size={19} />
            <span>Sign out</span>
          </button>
        </div>
      </aside>

      <div className="main-shell">
        <header className="topbar">
          <span>Operations workspace</span>

          <span className="operator-label">
            <span className="operator-avatar">
              OP
            </span>
            Operator
          </span>
        </header>

        <main className="page-content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}