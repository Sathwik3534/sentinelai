import type { Metadata, Viewport } from "next";
import { Chakra_Petch, Martian_Mono, Tektur } from "next/font/google";
import "./globals.css";
import Helper from "@/components/helper/Helper";
import { AuthProvider } from "@/lib/auth";

// Downloaded when the app is built and served by us, so no visitor ever contacts Google.
const tektur = Tektur({ subsets: ["latin"], variable: "--font-tektur" });
const chakra = Chakra_Petch({ subsets: ["latin"], weight: ["400", "600"], variable: "--font-chakra" });
const martian = Martian_Mono({ subsets: ["latin"], axes: ["wdth"], variable: "--font-martian" });

export const metadata: Metadata = {
  title: { default: "SentinelAI", template: "%s | SentinelAI" },
  description:
    "An AI agent that tests a web app for security holes. It opens pages on its own and sends nothing else without " +
    "your yes.",
};

export const viewport: Viewport = { themeColor: "#000000" };

// Pages are built per request, because each one needs its own nonce (see proxy.ts).
export const dynamic = "force-dynamic";

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${tektur.variable} ${chakra.variable} ${martian.variable}`}>
      <body className="min-h-dvh font-sans antialiased">
        <AuthProvider>
          {children}
          <Helper />
        </AuthProvider>
      </body>
    </html>
  );
}
