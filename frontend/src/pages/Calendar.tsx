import { useMemo, useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link } from "react-router-dom"
import { CalendarPlus, Globe } from "lucide-react"
import Notice from "@/components/Notice"
import PageHeader from "@/components/PageHeader"
import { PanelMessage, PanelSkeleton } from "@/components/Panel"
import StatusChip from "@/components/StatusChip"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Field, Input, Textarea } from "@/components/ui/input"
import { api, DAYS, errorMessage, formatSlot, type Calendar as CalendarData, type Post } from "@/lib/api"
import { usePosts, useProfile } from "@/lib/queries"
import { cn } from "@/lib/utils"

function postOptionLabel(p: Post, tz: string): string {
    const snippet = (p.text || p.idea || p.topic || `Post #${p.id}`).replace(/\s+/g, " ").trim().slice(0, 55)
    return `[${p.status}] ${formatSlot(p.slot, tz)} — ${snippet}`
}

export default function Calendar() {
    const qc = useQueryClient()
    const { data, isLoading, error } = useQuery({
        queryKey: ["calendar"],
        queryFn: async () => (await api.get<CalendarData>("/calendar")).data,
    })
    const { data: profile } = useProfile()
    const todo = usePosts("todo")
    const history = usePosts("history")

    const schedulablePosts = useMemo(() => {
        const missed = (history.data ?? []).filter((p) => p.status === "missed")
        return [...(todo.data ?? []), ...missed]
    }, [todo.data, history.data])

    const [pick, setPick] = useState<{ date: string; time: string } | null>(null)
    const [tab, setTab] = useState<"existing" | "new">("existing")
    const [selectedPostId, setSelectedPostId] = useState<string>("")
    const [newIdea, setNewIdea] = useState("")
    const [modalErr, setModalErr] = useState("")

    const defaultTime = profile?.times?.[0] || "10:00"

    const openPicker = (date: string, time = defaultTime) => {
        setPick({ date, time })
        setTab(schedulablePosts.length > 0 ? "existing" : "new")
        setSelectedPostId(schedulablePosts[0] ? String(schedulablePosts[0].id) : "")
        setNewIdea("")
        setModalErr("")
    }

    const refreshAll = () => {
        qc.invalidateQueries({ queryKey: ["calendar"] })
        qc.invalidateQueries({ queryKey: ["posts"] })
        qc.invalidateQueries({ queryKey: ["ideas"] })
    }

    const reschedule = useMutation({
        mutationFn: async ({ postId, local_slot }: { postId: number; local_slot: string }) =>
            (await api.post(`/posts/${postId}/reschedule`, { local_slot })).data,
        onSuccess: () => {
            refreshAll()
            setPick(null)
        },
        onError: (e) => setModalErr(errorMessage(e)),
    })

    const draftForDate = useMutation({
        mutationFn: async ({ idea, local_slot }: { idea: string; local_slot: string }) =>
            (await api.post("/ideas/draft", { idea, local_slot })).data,
        onSuccess: () => {
            refreshAll()
            setPick(null)
        },
        onError: (e) => setModalErr(errorMessage(e)),
    })

    const counts = (data?.days ?? []).reduce<Record<string, number>>((acc, day) => {
        for (const e of day.entries) acc[e.status] = (acc[e.status] ?? 0) + 1
        return acc
    }, {})

    const busy = reschedule.isPending || draftForDate.isPending

    const submitModal = (e: React.FormEvent) => {
        e.preventDefault()
        if (!pick) return
        setModalErr("")
        const local_slot = `${pick.date}T${pick.time}`
        if (tab === "existing") {
            if (!selectedPostId) {
                setModalErr("Select a post to schedule")
                return
            }
            reschedule.mutate({ postId: Number(selectedPostId), local_slot })
        } else {
            if (!newIdea.trim()) {
                setModalErr("Enter a post idea")
                return
            }
            draftForDate.mutate({ idea: newIdea.trim(), local_slot })
        }
    }

    return (
        <div className="space-y-6">
            <PageHeader
                eyebrow="Publishing Schedule"
                title="Calendar"
                description="Click any open slot or + Schedule on a date to pick which post goes live on that day and time."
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
                                        "group min-h-[7rem] bg-card p-2.5 text-xs transition-colors",
                                        isToday && "bg-gold/[0.04] ring-1 ring-inset ring-gold/60",
                                        past && !isToday && "bg-muted/15 opacity-75",
                                        !entries.length && past && "hidden md:block",
                                    )}
                                >
                                    <div className="mb-2 flex items-center justify-between gap-1">
                                        <span className={cn("font-medium text-muted-foreground", isToday && "font-semibold text-gold")}>
                                            {label}
                                        </span>
                                        <div className="flex items-center gap-1">
                                            {isToday && (
                                                <span className="rounded bg-gold/15 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-gold">
                                                    Today
                                                </span>
                                            )}
                                            {!past && (
                                                <button
                                                    type="button"
                                                    onClick={() => openPicker(date)}
                                                    title={`Schedule a post on ${label}`}
                                                    aria-label={`Schedule post on ${label}`}
                                                    className="inline-flex h-5 items-center gap-0.5 rounded px-1 text-[10px] font-medium text-muted-foreground opacity-75 transition-opacity hover:bg-accent hover:text-foreground group-hover:opacity-100"
                                                >
                                                    <CalendarPlus className="h-3 w-3" aria-hidden />
                                                </button>
                                            )}
                                        </div>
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
                                            if (e.post_id) {
                                                return (
                                                    <Link
                                                        key={i}
                                                        to={`/#post-${e.post_id}`}
                                                        className="block rounded-lg border bg-background p-2 transition-colors hover:border-gold/50 hover:bg-accent/50"
                                                    >
                                                        {inner}
                                                    </Link>
                                                )
                                            }
                                            return (
                                                <button
                                                    key={i}
                                                    type="button"
                                                    onClick={() => openPicker(date, e.time)}
                                                    className="block w-full rounded-lg border border-dashed bg-muted/20 p-2 text-left transition-colors hover:border-gold/60 hover:bg-accent/40"
                                                >
                                                    {inner}
                                                </button>
                                            )
                                        })}
                                    </div>
                                </div>
                            )
                        })}
                    </div>
                </div>
            )}

            <Dialog open={!!pick} onOpenChange={(o) => !o && setPick(null)}>
                <DialogContent>
                    <DialogHeader>
                        <DialogTitle>Schedule post for {pick?.date}</DialogTitle>
                        <DialogDescription>
                            Override your default schedule by assigning an existing post or drafting a new one for this date ({data?.timezone}).
                        </DialogDescription>
                    </DialogHeader>

                    <form className="space-y-4" onSubmit={submitModal}>
                        <div className="inline-flex rounded-lg border bg-muted/50 p-0.5 text-xs">
                            <button
                                type="button"
                                onClick={() => setTab("existing")}
                                className={cn(
                                    "rounded-md px-3 py-1.5 font-medium transition-colors",
                                    tab === "existing" ? "bg-card text-foreground shadow-subtle" : "text-muted-foreground hover:text-foreground",
                                )}
                            >
                                Pick existing post ({schedulablePosts.length})
                            </button>
                            <button
                                type="button"
                                onClick={() => setTab("new")}
                                className={cn(
                                    "rounded-md px-3 py-1.5 font-medium transition-colors",
                                    tab === "new" ? "bg-card text-foreground shadow-subtle" : "text-muted-foreground hover:text-foreground",
                                )}
                            >
                                Write new draft
                            </button>
                        </div>

                        <div className="grid gap-3 sm:grid-cols-2">
                            <Field id="cal-date" label="Date">
                                <Input
                                    id="cal-date"
                                    type="date"
                                    value={pick?.date ?? ""}
                                    min={data?.today}
                                    onChange={(e) => pick && setPick({ ...pick, date: e.target.value })}
                                    required
                                />
                            </Field>
                            <Field id="cal-time" label="Time">
                                <Input
                                    id="cal-time"
                                    type="time"
                                    value={pick?.time ?? ""}
                                    onChange={(e) => pick && setPick({ ...pick, time: e.target.value })}
                                    required
                                />
                            </Field>
                        </div>

                        {tab === "existing" ? (
                            schedulablePosts.length === 0 ? (
                                <p className="rounded-lg border border-dashed p-3 text-xs text-muted-foreground">
                                    No existing drafts or missed posts to move. Switch to "Write new draft" to create one for this slot.
                                </p>
                            ) : (
                                <Field id="cal-post" label="Which post">
                                    <select
                                        id="cal-post"
                                        value={selectedPostId}
                                        onChange={(e) => setSelectedPostId(e.target.value)}
                                        className="flex h-10 w-full rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                                    >
                                        {schedulablePosts.map((p) => (
                                            <option key={p.id} value={p.id}>
                                                {postOptionLabel(p, data?.timezone ?? "UTC")}
                                            </option>
                                        ))}
                                    </select>
                                </Field>
                            )
                        ) : (
                            <Field id="cal-idea" label="Post idea">
                                <Textarea
                                    id="cal-idea"
                                    rows={3}
                                    value={newIdea}
                                    onChange={(e) => setNewIdea(e.target.value)}
                                    placeholder="Topic, story, or URL to draft for this date"
                                    required
                                />
                            </Field>
                        )}

                        {modalErr && <Notice tone="error">{modalErr}</Notice>}

                        <DialogFooter>
                            <Button type="button" variant="outline" onClick={() => setPick(null)}>Cancel</Button>
                            <Button type="submit" disabled={busy || (tab === "existing" && schedulablePosts.length === 0)}>
                                {busy ? "Saving…" : tab === "existing" ? "Move post here" : "Write & schedule"}
                            </Button>
                        </DialogFooter>
                    </form>
                </DialogContent>
            </Dialog>
        </div>
    )
}
