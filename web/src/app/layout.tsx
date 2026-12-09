import type { Metadata } from "next";
import { Header } from "@/components/header";
import { AuthProvider } from "@/lib/auth";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "SafeShift Qatar", template: "%s · SafeShift Qatar" },
  description:
    "Heat-stress (WBGT) forecasts for outdoor work in Qatar: when work is safe, when to take care and when it must stop.",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="flex min-h-full flex-col">
        <AuthProvider>
          <Header />
          {children}
        </AuthProvider>
      </body>
    </html>
  );
}
