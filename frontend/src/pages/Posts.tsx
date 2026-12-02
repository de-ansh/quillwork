import { useEffect } from "react"
import { useLocation } from "react-router-dom"
import IdeaComposer from "@/components/IdeaComposer"
import PageHeader from "@/components/PageHeader"
import Panel, { PanelMessage, PanelSkeleton } from "@/components/Panel"
import PostCard from "@/components/PostCard"
import { errorMessage } from "@/lib/api"
import { useMe, usePosts } from "@/lib/queries"

export default function Posts() {
    const { data: me } = useMe()
    const todo = usePosts("todo")
    const history = usePosts("history")
    const { hash } = useLocation()
    useEffect(() => { // calendar links point at #post-<id>
        if (hash && todo.data) document.getElementById(hash.slice(1))?.scrollIntoView({ behavior: "smooth" })
    }, [hash, todo.data, history.data])
    if (!me) return null
    const approved = todo.data?.filter((p) => p.status === "approved").length ?? 0
    return (
        <div className="space-y-4">
            <PageHeader title="Posts" description={todo.data ? `${approved} approved · ${(todo.data.length) - approved} to review` : "Drafts that need you, and what's been published."} />
            <Panel id="new-idea" title="New idea"><IdeaComposer /></Panel>
            <section aria-labelledby="needs-you" className="space-y-3">
                <h2 id="needs-you" className="text-[15px] font-semibold">Needs you</h2>
                {todo.isLoading ? <PanelSkeleton rows={4} /> : todo.isError ? <PanelMessage alert>{errorMessage(todo.error)}</PanelMessage>
                    : todo.data!.length === 0 ? <p className="rounded-xl border border-dashed p-6 text-center text-sm text-muted-foreground">Nothing to review. New drafts appear here before each slot.</p>
                        : todo.data!.map((p) => <PostCard key={`${p.id}:${p.text}`} post={p} timeZone={me.timezone} />)}
            </section>
            <details className="space-y-3" open={!!hash && history.data?.some((p) => `#post-${p.id}` === hash)}>
                <summary className="cursor-pointer text-[15px] font-semibold">History {history.data && `(${history.data.length})`}</summary>
                <div className="space-y-3 pt-3">
                    {history.data?.length === 0 && <p className="text-sm text-muted-foreground">No posts yet.</p>}
                    {history.data?.map((p) => <PostCard key={`${p.id}:${p.text}`} post={p} timeZone={me.timezone} />)}
                </div>
            </details>
        </div>
    )
}
