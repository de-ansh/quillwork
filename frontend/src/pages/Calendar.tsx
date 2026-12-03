import { useQuery } from "@tanstack/react-query"
import { Link } from "react-router-dom"
import { Globe } from "lucide-react"
import PageHeader from "@/components/PageHeader"
import { PanelMessage, PanelSkeleton } from "@/components/Panel"
import StatusChip from "@/components/StatusChip"
import { api, DAYS, errorMessage, type Calendar as CalendarData } from "@/lib/api"
import { cn } from "@/lib/utils"

export default function Calendar() {
    const { data, isLoading, error } = useQuery({
        queryKey: ["calendar"],
        queryFn: async () => (await api.get<CalendarData>("/calendar")).data,
    })

    const counts = (data?.days ?? []).reduce<Record<string, number>>((acc, day) => {
        for (const e of day.entries) acc[e.status] = (acc[e.status] ?? 0) + 1
        return acc
    }, {})

    return (
        <div className="space-y-6">
            <PageHeader
                eyebrow="Publishing Schedule"
                title="Calendar"
                description="Five-week editorial schedule showing open slots, drafts awaiting review, approved posts, and published history."
                actions={
                    data && (
                        <span className="inline-flex items-center gap-1.5 rounded-lg border bg-card px-3 py-1.5 text-xs font-medium text-muted-foreground shadow-subtle">
                            <Globe className="h-3.5 w-3.5" aria-hidden />
                            {data.timezone}
                        </span>
                    )
                }
            />

            {data && (
                <div className="flex flex-wrap items-center gap-2 rounded-xl border bg-card px-4 py-2.5 shadow-subtle">
                    {(["open", "draft", "approved", "published", "failed", "missed"] as const).map((status) => (
                        <div key={status} className="flex items-center gap-1.5 pr-2 text-xs">
                            <StatusChip status={status} />
                            <span className="font-semibold tabular-nums text-foreground">{counts[status] ?? 0}</span>
                        </div>
                    ))}
                </div>
            )}

            {isLoading ? (
                <div className="rounded-xl border bg-card shadow-subtle">
                    <PanelSkeleton rows={6} />
                </div>
            ) : error ? (
                <div className="rounded-xl border bg-card shadow-subtle">
                    <PanelMessage alert>{errorMessage(error)}</PanelMessage>
                </div>
            ) : (
                <div className="overflow-hidden rounded-xl border bg-card shadow-subtle">
                    <div className="hidden grid-cols-7 border-b bg-muted/40 md:grid">
                        {DAYS.map((d) => (
                            <div key={d} className="px-3 py-2.5 text-center text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                                {d}
                            </div>
                        ))}
                    </div>

                    <div className="grid grid-cols-1 gap-px bg-border md:grid-cols-7">
                        {data!.days.map(({ date, entries }) => {
                            const isToday = date === data!.today
                            const past = date < data!.today
                            const label = new Date(date + "T00:00").toLocaleDateString("en-GB", {
                                weekday: "short",
                                day: "numeric",
                                month: "short",
                            })
                            return (
                                <div
                                    key={date}
                                    className={cn(
                                        "min-h-[7rem] bg-card p-2.5 text-xs transition-colors",
                                        isToday && "bg-gold/[0.04] ring-1 ring-inset ring-gold/60",
                                        past && !isToday && "bg-muted/15 opacity-75",
                                        !entries.length && "hidden md:block",
                                    )}
                                >
                                    <div className="mb-2 flex items-center justify-between gap-1">
                                        <span className={cn("font-medium text-muted-foreground", isToday && "font-semibold text-gold")}>
                                            {label}
                                        </span>
                                        {isToday && (
                                            <span className="rounded bg-gold/15 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-gold">
                                                Today
                                            </span>
                                        )}
                                    </div>

                                    <div className="space-y-1.5">
                                        {entries.map((e, i) => {
                                            const inner = (
                                                <>
                                                    <div className="flex flex-wrap items-center justify-between gap-1">
                                                        <StatusChip status={e.status} />
                                                        <span className="font-semibold tabular-nums text-foreground">{e.time}</span>
                                                    </div>
                                                    <p className="mt-1 line-clamp-2 break-words text-[11px] leading-snug text-muted-foreground">
                                                        {e.label}
                                                    </p>
                                                </>
                                            )
                                            return e.post_id ? (
                                                <Link
                                                    key={i}
                                                    to={`/#post-${e.post_id}`}
                                                    className="block rounded-lg border bg-background p-2 transition-colors hover:border-gold/50 hover:bg-accent/50"
                                                >
                                                    {inner}
                                                </Link>
                                            ) : (
                                                <div key={i} className="rounded-lg border border-dashed bg-muted/20 p-2">
                                                    {inner}
                                                </div>
                                            )
                                        })}
                                    </div>
                                </div>
                            )
                        })}
                    </div>
                </div>
            )}
        </div>
    )
}
