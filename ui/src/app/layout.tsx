import "./globals.css";

import type { Metadata } from "next";
import { Suspense } from "react";

import AppLayout from "@/components/layout/AppLayout";
import SpinLoader from "@/components/SpinLoader";
import { Toaster } from "@/components/ui/sonner";
import { AppConfigProvider } from "@/context/AppConfigContext";
import { OnboardingProvider } from "@/context/OnboardingContext";
import { UserConfigProvider } from "@/context/UserConfigContext";
import { AuthProvider } from "@/lib/auth";

export const metadata: Metadata = {
  title: "Dograh Clone",
  description: "Voice Assistant Workflow Builder",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script
          dangerouslySetInnerHTML={{
            __html: `
              (function() {
                try {
                  var theme = localStorage.getItem('theme');
                  if (theme === 'dark' || (!theme && window.matchMedia('(prefers-color-scheme: dark)').matches)) {
                    document.documentElement.classList.add('dark');
                  } else {
                    document.documentElement.classList.remove('dark');
                  }
                } catch (e) {}
              })();
            `,
          }}
        />
      </head>
      <body className="antialiased font-sans">
        <AuthProvider>
          <AppConfigProvider>
            <Suspense fallback={<SpinLoader />}>
              <UserConfigProvider>
                <OnboardingProvider>
                  <AppLayout>{children}</AppLayout>
                  <Toaster />
                </OnboardingProvider>
              </UserConfigProvider>
            </Suspense>
          </AppConfigProvider>
        </AuthProvider>
      </body>
    </html>
  );
}
