import { useState } from "react"
import Notice from "@/components/Notice"
import { Button } from "@/components/ui/button"
import { Field, Textarea } from "@/components/ui/input"
import { errorMessage, type Profile } from "@/lib/api"
import { useSaveProfile } from "@/lib/queries"

const TEXT: { key: keyof Profile; label: string; hint: string; rows: number; placeholder: string }[] = [
    { key: "about", label: "About you", hint: "role, experience, what you've built", rows: 5, placeholder: "Backend engineer, 8 years, built payments at a fintech…" },
    { key: "voice", label: "Voice", hint: "how you sound", rows: 2, placeholder: "Plain, direct, a little dry. Short sentences." },
    { key: "audience", label: "Audience", hint: "who you write for", rows: 2, placeholder: "Engineers and engineering managers" },
    { key: "formatting", label: "Format", hint: "structure and length", rows: 2, placeholder: "Hook line, 3-5 short paragraphs, one question at the end" },
    { key: "hashtags", label: "Hashtags", hint: "how many and which kind", rows: 1, placeholder: "2-3, specific" },
    { key: "avoid", label: "Avoid", hint: "things never to write", rows: 2, placeholder: "Emojis, 'game-changer', humblebrags" },
]

/** What the AI knows about the user. Saves the whole profile, keeping the schedule fields as they are. */
export default function ProfileForm({ profile, onSaved, submitLabel = "Save profile" }: { profile: Profile; onSaved?: () => void; submitLabel?: string }) {
    const [p, setP] = useState(profile)
    const [topics, setTopics] = useState(profile.topics.join("\n"))
    const [msg, setMsg] = useState<{ tone: "ok" | "error"; text: string } | null>(null)
    const save = useSaveProfile()
    const submit = (e: React.FormEvent) => {
        e.preventDefault()
        save.mutate({ ...p, topics: topics.split("\n").map((t) => t.trim()).filter(Boolean) }, {
            onSuccess: () => { setMsg({ tone: "ok", text: "Profile saved" }); onSaved?.() },
            onError: (err) => setMsg({ tone: "error", text: errorMessage(err) }),
        })
    }
    return (
        <form className="space-y-4" onSubmit={submit}>
            {TEXT.map((f) => (
                <Field key={f.key} id={f.key} label={f.label} hint={f.hint}>
                    <Textarea id={f.key} rows={f.rows} placeholder={f.placeholder} value={p[f.key] as string}
                        onChange={(e) => setP({ ...p, [f.key]: e.target.value })} required={f.key === "about"} />
                </Field>
            ))}
            <Field id="topics" label="Topics" hint="one per line; drafts rotate through them">
                <Textarea id="topics" rows={5} value={topics} onChange={(e) => setTopics(e.target.value)} required
                    placeholder={"API design\nOn-call and incidents\nHiring engineers"} />
            </Field>
            <Button type="submit" disabled={save.isPending}>{save.isPending ? "Saving…" : submitLabel}</Button>
            {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
        </form>
    )
}
