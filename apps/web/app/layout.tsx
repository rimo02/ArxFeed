import "./style.css";
import "katex/dist/katex.min.css";
export const metadata = {
  title: "ArxFeed — Discover research",
  description: "Explore scientific contributions, evidence and methods.",
  icons: { icon: "/mark.svg", apple: "/mark.svg" },
  manifest: "/manifest.webmanifest",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
