import { NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../AuthContext.jsx";

export default function Layout({ children }) {
  const { user, logout } = useAuth();
  const nav = useNavigate();
  return (
    <>
      <header className="topbar">
        <div className="brand">Meeting Minutes</div>
        <nav>
          <NavLink to="/" end>Dashboard</NavLink>
          <NavLink to="/meetings">History</NavLink>
        </nav>
        <div className="who">
          <span>{user.full_name}</span>
          <button className="link" onClick={() => { logout(); nav("/login"); }}>Sign out</button>
        </div>
      </header>
      <main className="page">{children}</main>
    </>
  );
}
