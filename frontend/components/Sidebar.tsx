"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  { href: "/", label: "Home" },
  { href: "/files", label: "Files" },
  { href: "/nodes", label: "Source nodes" },
  { href: "/concepts", label: "Concepts" },
  { href: "/rules", label: "Rules" },
  { href: "/relationships", label: "Relationships" },
  { href: "/gaps", label: "Processing gaps" },
];

export default function Sidebar() {
  const path = usePathname();
  return (
    <nav className="sidebar" aria-label="Main">
      {LINKS.map(l => (
        <Link key={l.href} href={l.href} className={path === l.href ? "active" : ""}>
          {l.label}
        </Link>
      ))}
    </nav>
  );
}
