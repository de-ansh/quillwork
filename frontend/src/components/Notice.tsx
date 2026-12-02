import type { ReactNode } from "react"
import { cn } from "@/lib/utils"

/** A one-line status: success after an action, or an error the user should read. */
export default function Notice({ tone = "ok", children }: { tone?: "ok" | "error"; children: ReactNode }) {
    return (
        <p role={tone === "error" ? "alert" : "status"}
            className={cn("rounded-md border px-3 py-2 text-sm", tone === "error" ? "border-destructive/40 text-destructive" : "border-success/40 text-success")}>
            {children}
        </p>
    )
}
