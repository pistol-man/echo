import type React from "react";
import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Echo: the shopping agent that finds it before you finish",
  description:
    "Anticipatory commerce: predicts filters word by word, searches early, and shows the right product only when it is safe to.",
  icons: {
    icon: [
      { url: "/favicon.ico", sizes: "any" },
      { url: "/Avatar.png", type: "image/png" },
    ],
    apple: "/apple-touch-icon.png",
  },
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className="h-full w-full">
      <body className="antialiased w-full min-h-full bg-white text-stone-900">{children}</body>
    </html>
  );
}
