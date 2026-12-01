import type { Metadata } from "next";
import "./globals.css";
import Providers from "@/components/Providers";
import Sidebar from "@/components/Sidebar";

export const metadata: Metadata = {
  title: {
    default: "ActionLog — Habit Tracker",
    template: "%s · ActionLog",
  },
  description:
    "Track habits, goals and reminders with accurate statistics and clear insights.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        {/* Apply the stored theme before first paint to avoid a flash.
            Midnight is the default; a stored "light" choice is respected. */}
        <script
          dangerouslySetInnerHTML={{
            __html: `try{var t=localStorage.getItem("actionlog-theme");if(!t||t==="dark")document.documentElement.classList.add("dark")}catch(e){}`,
          }}
        />
      </head>
      <body className="min-h-screen">
        <Providers>
          <div className="flex min-h-screen">
            <Sidebar />
            <main className="min-w-0 flex-1">
              <div className="mx-auto w-full max-w-7xl px-4 py-5 sm:px-6 lg:px-8 lg:py-7">
                {children}
              </div>
            </main>
          </div>
        </Providers>
      </body>
    </html>
  );
}
