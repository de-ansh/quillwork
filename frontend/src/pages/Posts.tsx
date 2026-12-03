import { useEffect, useMemo, useState } from "react"
import { Link, useLocation } from "react-router-dom"
import { AlertTriangle, CalendarDays, CheckCircle2, Clock3, Search, Send } from "lucide-react"
import IdeaComposer from "@/components/IdeaComposer"
import NextDraftCard from "@/components/NextDraftCard"
import PageHeader from "@/components/PageHeader"
import Panel, { PanelMessage, PanelSkeleton } from "@/components/Panel"
import PostCard from "@/components/PostCard"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { errorMessage, type Post } from "@/lib/api"
import { useMe, usePosts } from "@/lib/queries"
import { cn } from "@/lib/utils"

type Tab = "review" | "approved" | "history"

function matchesQuery(p: Post, q: string): boolean {
    if (!q) return true
    const hay = `${p.text ?? ""} ${p.idea ?? ""} ${p.topic ?? ""} ${p.status}`.toLowerCase()
    return hay.includes(q)
}

export default function Posts() {
    const { data: me } = useMe()
    const todo = usePosts("todo")
    const history = usePosts("history")
    const { hash } = useLocation()
    const [selected, setSelected] = useState<{ hash: string; tab: Tab } | null>(null)
    const [query, setQuery] = useState("")

    const reviewPosts = useMemo(() => (todo.data ?? []).filter((p) => p.status !== "approved"), [todo.data])
    const approvedPosts = useMemo(() => (todo.data ?? []).filter((p) => p.status === "approved"), [todo.data])
    const failedCount = useMemo(() => (todo.data ?? []).filter((p) => p.status === "failed").length, [todo.data])
    const publishedCount = useMemo(() => (history.data ?? []).filter((p) => p.status === "published").length, [history.data])

    const hashTab: Tab | null = !hash
        ? null
        : history.data?.some((p) => `#post-${p.id}` === hash)
            ? "history"
            : approvedPosts.some((p) => `#post-${p.id}` === hash)
                ? "approved"
                : reviewPosts.some((p) => `#post-${p.id}` === hash)
                    ? "review"
                    : null
    const tab: Tab = selected && selected.hash === hash ? selected.tab : (hashTab ?? "review")

    useEffect(() => {
        if (!hash) return
        const el = document.getElementById(hash.slice(1))
        if (el) el.scrollIntoView({ behavior: "smooth" })
    }, [hash, tab, todo.data, history.data])

    if (!me) return null

    const q = query.trim().toLowerCase()
    const activeQuery = tab === "history" ? history : todo
    const activeList = (tab === "review" ? reviewPosts : tab === "approved" ? approvedPosts : history.data ?? []).filter((p) =>
        matchesQuery(p, q),
    )

    const metrics = [
        { label: "Needs review", value: reviewPosts.length, icon: Clock3, tone: "text-info" },
        { label: "Approved queue", value: approvedPosts.length, icon: CheckCircle2, tone: "text-success" },
        { label: "Published", value: publishedCount, icon: Send, tone: "text-foreground" },
        { label: "Needs attention", value: failedCount, icon: AlertTriangle, tone: failedCount > 0 ? "text-destructive" : "text-muted-foreground" },
    ]

    const tabs: { key: Tab; label: string; count: number }[] = [
        { key: "review", label: "Review queue", count: reviewPosts.length },
        { key: "approved", label: "Approved", count: approvedPosts.length },
        { key: "history", label: "History", count: history.data?.length ?? 0 },
    ]

    return (
        <div className="space-y-6">
            <PageHeader
                eyebrow="Editorial Pipeline"
                title="Posts"
                description="Review AI-generated drafts, approve slots for automatic publishing, and manage post history."
                actions={
                    <Button asChild variant="outline" size="sm">
                        <Link to="/calendar">
                            <CalendarDays className="h-3.5 w-3.5" aria-hidden /> View schedule
                        </Link>
                    </Button>
                }
            />

            <section aria-label="Pipeline summary" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                {metrics.map(({ label, value, icon: Icon, tone }) => (
                    <div key={label} className="rounded-xl border bg-card px-4 py-3.5 shadow-subtle">
                        <div className="flex items-center justify-between">
                            <span className="text-xs font-medium text-muted-foreground">{label}</span>
                            <Icon className={cn("h-4 w-4", tone)} aria-hidden />
                        </div>
                        <p className="mt-1.5 text-2xl font-semibold tabular-nums tracking-tight text-foreground">{value}</p>
                    </div>
                ))}
            </section>

            <NextDraftCard timeZone={me.timezone} />

            <Panel id="new-idea" title="Quick draft & idea intake" description="Write a draft for your next free slot, queue ideas for upcoming slots, or generate 5 topic-aligned ideas.">
                <IdeaComposer />
            </Panel>

            <section className="space-y-4" aria-label="Post queue">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                    <div role="tablist" aria-label="Post status filter" className="inline-flex rounded-lg border bg-card p-1 shadow-subtle">
                        {tabs.map((t) => (
                            <button
                                key={t.key}
                                type="button"
                                role="tab"
                                aria-selected={tab === t.key}
                                onClick={() => setSelected({ hash, tab: t.key })}
                                className={cn(
                                    "inline-flex items-center gap-2 rounded-md px-3 py-1.5 text-xs font-medium transition-colors",
                                    tab === t.key ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground",
                                )}
                            >
                                <span>{t.label}</span>
                                <span
                                    className={cn(
                                        "rounded-full px-1.5 py-0.5 text-[10px] font-semibold tabular-nums",
                                        tab === t.key ? "bg-primary-foreground/20 text-primary-foreground" : "bg-muted text-foreground",
                                    )}
                                >
                                    {t.count}
                                </span>
                            </button>
                        ))}
                    </div>

                    <div className="relative w-full sm:w-64">
                        <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" aria-hidden />
                        <Input
                            aria-label="Filter posts"
                            placeholder="Search drafts, topics, ideas…"
                            value={query}
                            onChange={(e) => setQuery(e.target.value)}
                            className="h-9 bg-card pl-9 text-xs"
                        />
                    </div>
                </div>

                {activeQuery.isLoading ? (
                    <div className="rounded-xl border bg-card shadow-subtle">
                        <PanelSkeleton rows={4} />
                    </div>
                ) : activeQuery.isError ? (
                    <div className="rounded-xl border bg-card shadow-subtle">
                        <PanelMessage alert>{errorMessage(activeQuery.error)}</PanelMessage>
                    </div>
                ) : activeList.length === 0 ? (
                    <div className="rounded-xl border border-dashed bg-card/50 px-6 py-12 text-center">
                        <p className="text-sm font-medium text-foreground">
                            {q
                                ? "No posts match your filter."
                                : tab === "review"
                                    ? "Nothing awaiting review."
                                    : tab === "approved"
                                        ? "No approved posts waiting in the queue."
                                        : "No post history yet."}
                        </p>
                        <p className="mt-1 text-xs text-muted-foreground">
                            {q
                                ? "Try clearing your search term or switching tabs."
                                : "New drafts appear automatically ahead of each scheduled slot, or write one above."}
                        </p>
                    </div>
                ) : (
                    <div className="space-y-4">
                        {activeList.map((p) => (
                            <PostCard key={`${p.id}:${p.text}`} post={p} timeZone={me.timezone} authorName={me.name || me.email || "Your Profile"} />
                        ))}
                    </div>
                )}
            </section>
        </div>
    )
}
