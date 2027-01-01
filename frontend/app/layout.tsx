import type { Metadata } from "next";
import "./globals.css";
export const metadata: Metadata = {
  title: "CardGrade AI | Intelligence Dashboard",
  description: "Card inspection and marketplace intelligence dashboard",
};
export default function RootLayout({ children }: Readonly<{children: React.ReactNode}>) {
  return <html lang="en"><body>{children}</body></html>;
}
