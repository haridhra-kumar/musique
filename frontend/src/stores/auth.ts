import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { UserRole } from "../types/education";

export interface User {
  id: string;
  email: string;
  name: string;
  credits: number;
  plan_type?: string;
  role: UserRole;
  is_email_verified?: boolean;
  email_verified_at?: string | null;
  organisation_id?: string | null;
  organisation_name?: string | null;
  created_at?: string;
}

interface AuthState {
  token: string | null;
  user: User | null;
  setAuth: (token: string, user: User) => void;
  setUser: (user: User) => void;
  logout: () => void;
  isAuthenticated: () => boolean;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => ({
      token: null,
      user: null,
      setAuth: (token: string, user: User) => set({ token, user }),
      setUser: (user: User) => set({ user }),
      logout: () => set({ token: null, user: null }),
      isAuthenticated: () => !!get().token,
    }),
    {
      name: "auth-storage",
    }
  )
);
