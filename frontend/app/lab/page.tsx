import Link from "next/link";
import { AnticipatoryShop } from "@/components/AnticipatoryShop";

export const metadata = { title: "Echo Lab: under the hood" };

export default function Lab() {
  return (
    <div className="min-h-screen bg-stone-50">
      <div className="mx-auto max-w-6xl px-4 pt-4 text-sm">
        <Link href="/" className="text-stone-500 hover:text-stone-900">← Back to Echo</Link>
      </div>
      <AnticipatoryShop />
    </div>
  );
}
