'use client';

import { Loader2 } from 'lucide-react';
import React, { createContext, Suspense, useContext } from 'react';

import type { AuthUser } from '../types';
import { LocalProviderWrapper } from './LocalProviderWrapper';

export interface AuthContextType {
  user: AuthUser | null;
  isAuthenticated: boolean;
  loading: boolean;
  getAccessToken: () => Promise<string>;
  redirectToLogin: () => void;
  logout: () => Promise<void>;
  provider: string;
}

export const AuthContext = createContext<AuthContextType | null>(null);

const LoadingFallback = (
  <div className="flex items-center justify-center min-h-screen">
    <Loader2 className="w-8 h-8 animate-spin" />
  </div>
);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  return (
    <Suspense fallback={LoadingFallback}>
      <LocalProviderWrapper>{children}</LocalProviderWrapper>
    </Suspense>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within AuthProvider');
  }
  return context;
}
