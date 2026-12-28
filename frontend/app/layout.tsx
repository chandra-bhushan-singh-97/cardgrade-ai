import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = {
  title: "CardGrade AI | Card Inspection Workspace",
  description: "Card identification and authenticity screening workspace",
};
export default function RootLayout({ children }: Readonly<{children: React.ReactNode}>) {
  return <html lang="en"><body>{children}</body></html>;
}
