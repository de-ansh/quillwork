import PageHeader from "@/components/PageHeader"
import Panel, { PanelMessage } from "@/components/Panel"

// Replaced by the full Posts screen (drafts, approve, edit, regenerate, history) in the next PR.
export default function Posts() {
    return (
        <div className="space-y-4">
            <PageHeader title="Posts" description="Drafts that need you, and what's been published." />
            <Panel id="soon" title="Coming next"><PanelMessage>Your drafts will appear here.</PanelMessage></Panel>
        </div>
    )
}
