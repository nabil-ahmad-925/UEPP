import type { ReactNode } from "react";
import IngestionProvider from "@/components/IngestionProvider";
import Sidebar from "@/components/Sidebar";
import "./globals.css";
export const metadata = { title: "UEPP document ingestion" };
export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <IngestionProvider>
          <div className="shell">
            <Sidebar />
            <main>{children}</main>
          </div>
        </IngestionProvider>
      </body>
    </html>
  );
}
