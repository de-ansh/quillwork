import type { ReactNode } from "react"
import { cn } from "@/lib/utils"

/** Enterprise surface card used across pages for consistent hierarchy. */
export default function Panel({
    id,
    title,
    description,
    action,
    badge,
    children,
    className,
}: {
    id: string
    title: string
    description?: ReactNode
    action?: ReactNode
    badge?: ReactNode
    children: ReactNode
    className?: string
}) {
    return (
        <section aria-labelledby={id} className={cn("rounded-xl border bg-card shadow-subtle", className)}>
            <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border/60 px-5 py-4">
                <div className="min-w-0 space-y-0.5">
                    <div className="flex flex-wrap items-center gap-2">
                        <h2 id={id} className="scroll-mt-24 text-[15px] font-semibold tracking-tight text-foreground">{title}</h2>
                        {badge}
                    </div>
                    {description && <p className="text-xs leading-relaxed text-muted-foreground">{description}</p>}
                </div>
                {action && <div className="flex shrink-0 items-center gap-2">{action}</div>}
            </div>
            {children}
        </section>
    )
}

/** Loading rows that preserve card geometry. */
export function PanelSkeleton({ rows = 3 }: { rows?: number }) {
    return (
        <div className="space-y-2.5 p-5" aria-busy="true" aria-label="Loading">
            {Array.from({ length: rows }).map((_, i) => (
                <div key={i} className="h-9 rounded-lg bg-muted/80 animate-pulse" />
            ))}
        </div>
    )
}

/** Empty or error state inside a Panel. */
export function PanelMessage({ children, alert = false }: { children: ReactNode; alert?: boolean }) {
    return (
        <p role={alert ? "alert" : undefined} className={cn("px-5 py-6 text-sm", alert ? "text-destructive" : "text-muted-foreground")}>
            {children}
        </p>
    )
}
