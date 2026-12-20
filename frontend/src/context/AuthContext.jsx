import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { authApi } from "../services/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try {
      const saved = localStorage.getItem("campussathi_user");
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });
  const [token, setToken] = useState(() => localStorage.getItem("campussathi_token"));
  const [loading, setLoading] = useState(Boolean(localStorage.getItem("campussathi_token")));

  const persistSession = useCallback((nextToken, nextUser) => {
    localStorage.setItem("campussathi_token", nextToken);
    localStorage.setItem("campussathi_user", JSON.stringify(nextUser));
    setToken(nextToken);
    setUser(nextUser);
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem("campussathi_token");
    localStorage.removeItem("campussathi_user");
    setToken(null);
    setUser(null);
  }, []);

  useEffect(() => {
    const handleUnauthorized = () => logout();
    window.addEventListener("campussathi:unauthorized", handleUnauthorized);
    return () => window.removeEventListener("campussathi:unauthorized", handleUnauthorized);
  }, [logout]);

  useEffect(() => {
    let active = true;
    if (!token) {
      setLoading(false);
      return;
    }
    authApi
      .me()
      .then((me) => {
        if (active) {
          setUser(me);
          localStorage.setItem("campussathi_user", JSON.stringify(me));
        }
      })
      .catch(() => {
        if (active) logout();
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [token, logout]);

  const login = async (email, password) => {
    const res = await authApi.login({ email, password });
    persistSession(res.access_token, res.user);
    return res.user;
  };

  const register = async (payload) => {
    const res = await authApi.register(payload);
    persistSession(res.access_token, res.user);
    return res.user;
  };

  return (
    <AuthContext.Provider value={{ user, token, loading, login, register, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
