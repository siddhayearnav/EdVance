import type { Metadata, Viewport } from "next";
import { Hanken_Grotesk } from "next/font/google";
import { Toaster } from "sonner";
import { AuthProvider } from "@/lib/auth";
import "./globals.css";

const hanken = Hanken_Grotesk({ subsets: ["latin", "latin-ext"], display: "swap", variable: "--font-hanken" });

export const metadata: Metadata = {
  title: { default: "EdVance · Education Loan Quality Assurance", template: "%s · EdVance" },
  description: "AI-assisted education loan processing: document intelligence, quality checks and eligibility assessment for banks.",
};

export const viewport: Viewport = { themeColor: "#12433a", colorScheme: "light", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${hanken.variable} h-full antialiased`}>
      <body className="min-h-full">
        <AuthProvider>{children}</AuthProvider>
        <Toaster position="top-right" theme="light" richColors closeButton />
      </body>
    </html>
  );
}
