import type { Metadata, Viewport } from "next";
import { Header } from "@/components/header";
import { AuthProvider } from "@/lib/auth";
import { barlow, barlowCondensed, notoArabic } from "./fonts";
import "./globals.css";

export const metadata: Metadata = {
  metadataBase: new URL(process.env.NEXT_PUBLIC_SITE_URL ?? "https://safeshift-qatar.vercel.app"),
  title: { default: "SafeShift Qatar: when can your crew work outside?", template: "%s | SafeShift Qatar" },
  description:
    "Hour-by-hour heat-stress (WBGT) forecasts for every work site in Qatar, checked against the summer midday ban and the 32.1 °C stop limit.",
};

export const viewport: Viewport = { themeColor: "#0d3540" };

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${barlow.variable} ${barlowCondensed.variable} ${notoArabic.variable} h-full antialiased`}>
      <body className="flex min-h-full flex-col">
        <AuthProvider>
          <Header />
          {children}
        </AuthProvider>
      </body>
    </html>
  );
}
