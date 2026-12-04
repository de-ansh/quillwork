import { useMemo, useState } from "react"
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { CalendarPlus, ChevronLeft, ChevronRight, Globe } from "lucide-react"
import ConfirmButton from "@/components/ConfirmButton"
import Notice from "@/components/Notice"
import PageHeader from "@/components/PageHeader"
import { PanelMessage, PanelSkeleton } from "@/components/Panel"
import PlannerCard from "@/components/PlannerCard"
import PostCard from "@/components/PostCard"
import StatusChip from "@/components/StatusChip"
import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Field, Input, Textarea } from "@/components/ui/input"
import { api, DAYS, errorMessage, formatSlot, type Calendar as CalendarData, type Post } from "@/lib/api"
import { useMe, usePosts, useProfile } from "@/lib/queries"
import { cn } from "@/lib/utils"

function postOptionLabel(p: Post, tz: string): string {
    const snippet = (p.text || p.idea || p.topic || `Post #${p.id}`).replace(/\s+/g, " ").trim().slice(0, 55)
    return `[${p.status}] ${formatSlot(p.slot, tz)} — ${snippet}`
}

const shortDate = (date: string) => new Date(date + "T00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short" })

export default function Calendar() {
    const qc = useQueryClient()
    const [view, setView] = useState<"week" | "month">("week")
    const [selected, setSelected] = useState<Set<number>>(new Set())
    const [dropDate, setDropDate] = useState<string | null>(null)
    const [plannerMsg, setPlannerMsg] = useState<{ tone: "ok" | "error"; text: string } | null>(null)
    const [bulkBusy, setBulkBusy] = useState(false)
    const [offset, setOffset] = useState(0)
    const [openId, setOpenId] = useState<number | null>(null)
    const weeks = view === "week" ? 1 : 5
    const { data, isLoading, error } = useQuery({
        queryKey: ["calendar", weeks, offset],
        queryFn: async () => (await api.get<CalendarData>("/calendar", { params: { weeks, offset } })).data,
        placeholderData: keepPreviousData,
    })
    const { data: me } = useMe()
    const openPost = useQuery({
        queryKey: ["posts", "one", openId],
        queryFn: async () => (await api.get<Post>(`/posts/${openId}`)).data,
        enabled: openId !== null,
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

    const goTo = (o: number, v = view) => { setOffset(o); setView(v); setSelected(new Set()) }
    const toggle = (id: number) => setSelected((s) => { const n = new Set(s); if (n.has(id)) n.delete(id); else n.add(id); return n })
    const move = useMutation({
        mutationFn: async ({ id, local_slot }: { id: number; local_slot: string }) =>
            (await api.post<{ message: string }>(`/posts/${id}/reschedule`, { local_slot })).data,
        onSuccess: (r) => { setPlannerMsg({ tone: "ok", text: r.message }); refreshAll() },
        onError: (e) => setPlannerMsg({ tone: "error", text: errorMessage(e) }),
    })
    const drop = (date: string, e: React.DragEvent) => {
        e.preventDefault()
        setDropDate(null)
        const [id, time] = e.dataTransfer.getData("application/x-quillwork-post").split("|")
        if (id && time) move.mutate({ id: Number(id), local_slot: `${date}T${time}` })
    }
    // One request per post, so one refusal (say, an unfilled placeholder) doesn't stop the rest; each one is reported.
    const bulk = async (action: "approve" | "skip") => {
        setBulkBusy(true)
        const failed: string[] = []
        for (const id of selected) {
            try { await api.post(`/posts/${id}/${action}`, {}) } catch (e) { failed.push(`#${id}: ${errorMessage(e)}`) }
        }
        const done = selected.size - failed.length
        setPlannerMsg({ tone: failed.length ? "error" : "ok", text: `${action === "approve" ? "Approved" : "Skipped"} ${done} of ${selected.size}.${failed.length ? " Not done: " + failed.join("; ") : ""}` })
        setSelected(new Set())
        setBulkBusy(false)
        refreshAll()
    }
    const weekDrafts = view === "week" ? (data?.days ?? []).flatMap((d) => d.entries.filter((e) => e.post?.status === "draft").map((e) => e.post!.id)) : []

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
                title="Planner"
                description="Review, edit and approve what goes live. Click an open slot, or + on a date, to fill it."
                actions={
                    data && (
                        <span className="inline-flex items-center gap-1.5 rounded-lg border bg-card px-3 py-1.5 text-xs font-medium text-muted-foreground shadow-subtle">
                            <Globe className="h-3.5 w-3.5" aria-hidden />
                            {data.timezone}
                        </span>
                    )
                }
            />

            <div className="flex flex-wrap items-center gap-2">
                <div className="inline-flex items-center rounded-lg border bg-card shadow-subtle">
                    <Button variant="ghost" size="icon" aria-label="Previous week" disabled={offset <= -52} onClick={() => goTo(offset - 1)}>
                        <ChevronLeft className="h-4 w-4" aria-hidden />
                    </Button>
                    <span className="min-w-[8.5rem] text-center text-sm font-medium" aria-live="polite">
                        {data && `${shortDate(data.days[0].date)} – ${shortDate(data.days[data.days.length - 1].date)}`}
                    </span>
                    <Button variant="ghost" size="icon" aria-label="Next week" disabled={offset >= 52} onClick={() => goTo(offset + 1)}>
                        <ChevronRight className="h-4 w-4" aria-hidden />
                    </Button>
                </div>
                {offset !== 0 && <Button variant="outline" size="sm" onClick={() => goTo(0)}>This week</Button>}
                <div role="group" aria-label="Planner view" className="ml-auto inline-flex rounded-lg border bg-card p-0.5 shadow-subtle">
                    {(["week", "month"] as const).map((v) => (
                        <Button key={v} size="sm" variant={view === v ? "default" : "ghost"} aria-pressed={view === v} className="capitalize" onClick={() => goTo(offset, v)}>{v}</Button>
                    ))}
                </div>
            </div>

            {weekDrafts.length > 0 && (
                <div className="flex flex-wrap items-center gap-2 rounded-xl border bg-card px-4 py-2 text-sm shadow-subtle" aria-label="Bulk actions">
                    <label className="flex items-center gap-2 font-medium">
                        <input type="checkbox" className="h-4 w-4 accent-[hsl(var(--gold))]" aria-label="Select all drafts this week"
                            checked={weekDrafts.every((id) => selected.has(id))} onChange={(e) => setSelected(new Set(e.target.checked ? weekDrafts : []))} />
                        {selected.size ? `${selected.size} selected` : `Select drafts (${weekDrafts.length})`}
                    </label>
                    <span className="ml-auto text-xs text-muted-foreground">Drag a card to another day to move it.</span>
                    <Button size="sm" disabled={!selected.size || bulkBusy} onClick={() => bulk("approve")}>{bulkBusy ? "Working…" : "Approve selected"}</Button>
                    <ConfirmButton size="sm" variant="outline" disabled={!selected.size || bulkBusy} title={`Skip ${selected.size} posts?`}
                        description="They won't be posted. You can move them back onto a date later." confirmLabel="Skip" onConfirm={() => bulk("skip")}>Skip selected</ConfirmButton>
                </div>
            )}
            {plannerMsg && <Notice tone={plannerMsg.tone}>{plannerMsg.text}</Notice>}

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
                    <div className="hidden grid-cols-7 border-b bg-muted/40 xl:grid">
                        {DAYS.map((d) => (
                            <div key={d} className="px-3 py-2.5 text-center text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                                {d}
                            </div>
                        ))}
                    </div>

                    <div className="grid grid-cols-1 gap-px bg-border xl:grid-cols-7">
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
                                    onDragOver={past ? undefined : (e) => { e.preventDefault(); setDropDate(date) }}
                                    onDragLeave={() => setDropDate((d) => (d === date ? null : d))}
                                    onDrop={past ? undefined : (e) => drop(date, e)}
                                    className={cn(
                                        "group min-h-[7rem] min-w-0 bg-card p-2.5 text-xs transition-colors",
                                        dropDate === date && "bg-gold/10 ring-2 ring-inset ring-gold",
                                        view === "week" && "xl:min-h-[28rem]",
                                        isToday && "bg-gold/[0.04] ring-1 ring-inset ring-gold/60",
                                        past && !isToday && "bg-muted/15 opacity-75",
                                        !entries.length && past && "hidden xl:block",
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
                                            const post = e.post
                                            if (post && view === "week") {
                                                return <PlannerCard key={post.id} post={post} time={e.time} label={e.label} onOpen={() => setOpenId(post.id)}
                                                    {...(post.status === "draft" ? { selected: selected.has(post.id), onToggle: () => toggle(post.id) } : {})} />
                                            }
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
                                            if (post) {
                                                return (
                                                    <button
                                                        key={post.id}
                                                        type="button"
                                                        onClick={() => setOpenId(post.id)}
                                                        className="block w-full rounded-lg border bg-background p-2 text-left transition-colors hover:border-gold/50 hover:bg-accent/50"
                                                    >
                                                        {inner}
                                                    </button>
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

            <Dialog open={openId !== null} onOpenChange={(o) => !o && setOpenId(null)}>
                {/* a stray click outside must not throw away unsaved edits; Escape and the close button still work */}
                <DialogContent
                    onInteractOutside={(e) => e.preventDefault()}
                    className="left-auto right-0 top-0 block h-full max-w-2xl translate-x-0 translate-y-0 overflow-y-auto p-4 pt-12 data-[state=closed]:slide-out-to-right data-[state=open]:slide-in-from-right data-[state=closed]:slide-out-to-top-0 data-[state=open]:slide-in-from-top-0 sm:rounded-none sm:p-6 sm:pt-12"
                >
                    <DialogTitle className="sr-only">Post</DialogTitle>
                    <DialogDescription className="sr-only">Edit, approve, reschedule or publish this post.</DialogDescription>
                    {openPost.isError ? <PanelMessage alert>{errorMessage(openPost.error)}</PanelMessage>
                        : openPost.data && me ? <PostCard key={`${openPost.data.id}:${openPost.data.text}`} post={openPost.data} timeZone={me.timezone} authorName={me.linkedin_name || me.name || undefined} />
                            : <PanelSkeleton rows={6} />}
                </DialogContent>
            </Dialog>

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
