import { cn } from "@/lib/utils"

const TONE: Record<string, string> = {
    draft: "text-info border-info/50", approved: "text-success border-success/50", published: "text-success border-success/50",
    failed: "text-destructive border-destructive/50", skipped: "text-muted-foreground", missed: "text-muted-foreground", open: "text-gold border-gold/60",
}

export default function StatusChip({ status }: { status: string }) {
    return <span className={cn("inline-block rounded-full border px-2.5 py-0.5 text-xs font-semibold capitalize", TONE[status])}>{status}</span>
}
