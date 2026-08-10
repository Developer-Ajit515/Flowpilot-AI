import { Zap } from "lucide-react";
import Link from "next/link";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-background p-4">
      <Link href="/" className="mb-8 flex items-center gap-2">
        <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-primary text-primary-foreground">
          <Zap className="h-5 w-5" />
        </div>
        <span className="text-lg font-semibold tracking-tight">FlowPilot AI</span>
      </Link>
      <div className="w-full max-w-sm">{children}</div>
    </div>
  );
}
