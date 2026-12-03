import { cn } from "@/lib/utils"

const STYLES: Record<string, { badge: string; dot: string }> = {
    draft: { badge: "border-info/30 bg-info/10 text-info", dot: "bg-info" },
    approved: { badge: "border-success/30 bg-success/10 text-success", dot: "bg-success" },
    published: { badge: "border-success/30 bg-success/10 text-success", dot: "bg-success" },
    failed: { badge: "border-destructive/30 bg-destructive/10 text-destructive", dot: "bg-destructive" },
    skipped: { badge: "border-border bg-muted/60 text-muted-foreground", dot: "bg-muted-foreground" },
    missed: { badge: "border-border bg-muted/60 text-muted-foreground", dot: "bg-muted-foreground" },
    open: { badge: "border-gold/40 bg-gold/10 text-gold", dot: "bg-gold" },
}

export default function StatusChip({ status }: { status: string }) {
    const style = STYLES[status] ?? { badge: "border-border bg-muted/50 text-muted-foreground", dot: "bg-muted-foreground" }
    return (
        <span className={cn("inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold capitalize tracking-wide", style.badge)}>
            <span className={cn("h-1.5 w-1.5 rounded-full", style.dot)} aria-hidden />
            {status}
        </span>
    )
}
