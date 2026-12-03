import type { ReactNode } from "react"

/** Consistent enterprise page opener with optional eyebrow, title, description, and primary actions. */
export default function PageHeader({
    eyebrow,
    title,
    description,
    actions,
}: {
    eyebrow?: string
    title: string
    description?: ReactNode
    actions?: ReactNode
}) {
    return (
        <header className="flex flex-wrap items-end justify-between gap-4 border-b border-border/70 pb-5">
            <div className="min-w-0 space-y-1">
                {eyebrow && (
                    <p className="text-[11px] font-semibold uppercase tracking-wider text-gold">{eyebrow}</p>
                )}
                <h1 className="text-2xl font-semibold tracking-tight text-foreground">{title}</h1>
                {description && <p className="max-w-3xl text-sm text-muted-foreground">{description}</p>}
            </div>
            {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
    )
}
