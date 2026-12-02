import { useMutation, useQueryClient } from "@tanstack/react-query"
import IdeaComposer from "@/components/IdeaComposer"
import PageHeader from "@/components/PageHeader"
import Panel, { PanelMessage, PanelSkeleton } from "@/components/Panel"
import { Button } from "@/components/ui/button"
import { api } from "@/lib/api"
import { useIdeas } from "@/lib/queries"

export default function Ideas() {
    const qc = useQueryClient()
    const { data, isLoading } = useIdeas()
    const remove = useMutation({ mutationFn: (id: number) => api.delete(`/ideas/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["ideas"] }) })
    return (
        <div className="space-y-4">
            <PageHeader title="Ideas" description="Each scheduled draft uses the oldest saved idea. With none saved, it picks the topic you posted about least recently." />
            <Panel id="add" title="Add or get ideas"><IdeaComposer /></Panel>
            <Panel id="queue" title={`Up next${data ? ` (${data.length})` : ""}`}>
                {isLoading ? <PanelSkeleton rows={3} /> : !data?.length ? <PanelMessage>No saved ideas. Upcoming drafts will rotate through your topics.</PanelMessage> : (
                    <ol className="divide-y px-4 pb-2">
                        {data.map((i, n) => (
                            <li key={i.id} className="flex items-center gap-3 py-2 text-sm">
                                <span className="w-5 text-right tabular-nums text-muted-foreground">{n + 1}</span>
                                <span className="flex-1">{i.text}</span>
                                <Button size="sm" variant="ghost" disabled={remove.isPending} onClick={() => remove.mutate(i.id)} aria-label={`Remove idea: ${i.text}`}>Remove</Button>
                            </li>
                        ))}
                    </ol>
                )}
            </Panel>
        </div>
    )
}
