import { Link } from "react-router-dom"
import { AlertCircle, AlertTriangle, CalendarClock, CheckCircle2, Sparkles } from "lucide-react"
import Panel, { PanelSkeleton } from "@/components/Panel"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { formatSlot } from "@/lib/api"
import { useNextDraft } from "@/lib/queries"

function draftWindowLabel(draftAtIso: string | null, timeZone: string): string {
    if (!draftAtIso) return "—"
    if (new Date(draftAtIso).getTime() <= Date.now()) return "On next scheduler tick"
    return formatSlot(draftAtIso, timeZone)
}

export default function NextDraftCard({ timeZone }: { timeZone: string }) {
    const { data, isLoading } = useNextDraft()
    if (isLoading) {
        return (
            <Panel id="next-draft" title="Next scheduled draft">
                <PanelSkeleton rows={2} />
            </Panel>
        )
    }
    if (!data) return null

    const sourceLabel =
        data.source === "idea"
            ? "Queued idea (FIFO)"
            : data.source === "auto_suggest"
              ? "Auto-suggested idea via Gemini"
              : data.source === "topic"
                ? "Least-recently-used topic"
                : "Not configured"

    return (
        <Panel
            id="next-draft"
            title="Next scheduled draft"
            description="What the scheduler will generate next and readiness status."
            badge={
                <Badge variant={data.ready ? "secondary" : "destructive"} className="gap-1">
                    {data.ready ? <CheckCircle2 className="h-3 w-3 text-success" aria-hidden /> : <AlertCircle className="h-3 w-3" aria-hidden />}
                    {data.ready ? "Ready" : "Blocked"}
                </Badge>
            }
            action={
                (!data.ready || data.warnings.length > 0) && (
                    <Button asChild size="sm" variant="outline">
                        <Link to="/settings">Fix in Settings</Link>
                    </Button>
                )
            }
        >
            <div className="space-y-3 p-5 text-sm">
                {data.blockers.length > 0 && (
                    <div role="alert" className="space-y-1 rounded-lg border border-destructive/30 bg-destructive/5 p-3 text-xs text-destructive">
                        {data.blockers.map((b) => (
                            <p key={b} className="flex items-center gap-2 font-medium">
                                <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden /> {b}
                            </p>
                        ))}
                    </div>
                )}

                {data.warnings.length > 0 && (
                    <div className="space-y-1 rounded-lg border border-gold/40 bg-gold/10 p-3 text-xs text-foreground">
                        {data.warnings.map((w) => (
                            <p key={w} className="flex items-center gap-2 font-medium">
                                <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-gold" aria-hidden /> {w}
                            </p>
                        ))}
                    </div>
                )}

                <div className="grid gap-3 sm:grid-cols-2">
                    <div className="rounded-lg border bg-background p-3">
                        <p className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">Next open slot</p>
                        <p className="mt-1 flex items-center gap-1.5 font-semibold text-foreground">
                            <CalendarClock className="h-4 w-4 text-muted-foreground" aria-hidden />
                            {data.next_slot ? formatSlot(data.next_slot, timeZone) : "None in next 30 days"}
                        </p>
                        <p className="mt-0.5 text-xs text-muted-foreground">
                            Drafts at: <span className="font-medium text-foreground">{draftWindowLabel(data.draft_at, timeZone)}</span>
                        </p>
                    </div>

                    <div className="rounded-lg border bg-background p-3">
                        <p className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">Next input source</p>
                        <p className="mt-1 flex items-center gap-1.5 font-semibold text-foreground">
                            <Sparkles className="h-4 w-4 text-gold" aria-hidden />
                            {sourceLabel}
                        </p>
                        <p className="mt-0.5 line-clamp-2 text-xs text-muted-foreground">
                            {data.source === "idea"
                                ? data.preview
                                : data.source === "auto_suggest"
                                  ? `Auto-replenish is ON (fallback topic: ${data.preview ?? "none"})`
                                  : data.source === "topic"
                                    ? `Topic: ${data.preview}`
                                    : "Add a topic or idea to begin drafting"}
                        </p>
                    </div>
                </div>
            </div>
        </Panel>
    )
}
