import type { ReactNode } from "react"
import { AlertCircle, CheckCircle2 } from "lucide-react"
import { cn } from "@/lib/utils"

/** A structured status banner: success after an action, or an error the user should read. */
export default function Notice({ tone = "ok", children }: { tone?: "ok" | "error"; children: ReactNode }) {
    const Icon = tone === "error" ? AlertCircle : CheckCircle2
    return (
        <div
            role={tone === "error" ? "alert" : "status"}
            className={cn(
                "flex items-start gap-2 rounded-lg border px-3 py-2 text-sm",
                tone === "error"
                    ? "border-destructive/30 bg-destructive/5 text-destructive"
                    : "border-success/30 bg-success/5 text-success",
            )}
        >
            <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
            <span className="min-w-0 leading-snug">{children}</span>
        </div>
    )
}
