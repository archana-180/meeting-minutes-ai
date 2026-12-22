import { createContext, useContext, useEffect, useState } from "react";
import api from "./api.js";

const Ctx = createContext(null);
export const useAuth = () => useContext(Ctx);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(!!localStorage.getItem("token"));

  useEffect(() => {
    if (!localStorage.getItem("token")) return;
    api.get("/api/auth/me").then((r) => setUser(r.data)).catch(() => localStorage.removeItem("token")).finally(() => setLoading(false));
  }, []);

  async function login(email, password) {
    const body = new URLSearchParams({ username: email, password });
    const { data } = await api.post("/api/auth/login", body);
    localStorage.setItem("token", data.access_token);
    const me = await api.get("/api/auth/me");
    setUser(me.data);
  }

  async function register(email, full_name, password) {
    await api.post("/api/auth/register", { email, full_name, password });
    await login(email, password);
  }

  function logout() {
    localStorage.removeItem("token");
    setUser(null);
  }

  return <Ctx.Provider value={{ user, loading, login, register, logout }}>{children}</Ctx.Provider>;
}
