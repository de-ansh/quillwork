import { useRef, useState } from "react"
import { useMutation } from "@tanstack/react-query"
import { FileUp, Loader2, Sparkles } from "lucide-react"
import Notice from "@/components/Notice"
import { Button } from "@/components/ui/button"
import { Field, Textarea } from "@/components/ui/input"
import { api, errorMessage, type Profile } from "@/lib/api"
import { useSaveProfile } from "@/lib/queries"

const TEXT: { key: keyof Profile; label: string; hint: string; rows: number; placeholder: string }[] = [
    { key: "about", label: "About you", hint: "role, experience, what you've built", rows: 5, placeholder: "Backend engineer, 8 years, built payments at a fintech…" },
    { key: "voice", label: "Voice", hint: "how you sound", rows: 2, placeholder: "Plain, direct, a little dry. Short sentences." },
    { key: "audience", label: "Audience", hint: "who you write for", rows: 2, placeholder: "Engineers and engineering managers" },
    { key: "formatting", label: "Format", hint: "structure and length", rows: 2, placeholder: "Hook line, 3-5 short paragraphs, one question at the end" },
    { key: "hashtags", label: "Hashtags", hint: "how many and which kind", rows: 1, placeholder: "2-3, specific" },
    { key: "avoid", label: "Avoid", hint: "things never to write", rows: 2, placeholder: "Emojis, 'game-changer', humblebrags" },
]

const MAX_RESUME_BYTES = 5 * 1024 * 1024

type ResumeExtract = {
    about: string
    voice: string
    audience: string
    formatting: string
    hashtags: string
    avoid: string
    topics: string[]
}

function fileToBase64(file: File): Promise<string> {
    return new Promise((resolve, reject) => {
        const reader = new FileReader()
        reader.onload = () => {
            const res = typeof reader.result === "string" ? reader.result : ""
            resolve(res.includes(",") ? res.split(",", 2)[1] : res)
        }
        reader.onerror = () => reject(new Error("Could not read file"))
        reader.readAsDataURL(file)
    })
}

/** What the AI knows about the user. Saves the whole profile, keeping the schedule fields as they are. */
export default function ProfileForm({ profile, onSaved, submitLabel = "Save profile" }: { profile: Profile; onSaved?: () => void; submitLabel?: string }) {
    const fileInput = useRef<HTMLInputElement>(null)
    const [p, setP] = useState(profile)
    const [topics, setTopics] = useState(profile.topics.join("\n"))
    const [msg, setMsg] = useState<{ tone: "ok" | "error"; text: string } | null>(null)
    const save = useSaveProfile()

    const importResume = useMutation({
        mutationFn: async (file: File) => {
            if (file.size > MAX_RESUME_BYTES) {
                throw new Error("Resume file must be 5 MB or smaller")
            }
            const content_base64 = await fileToBase64(file)
            return {
                name: file.name,
                data: (await api.post<ResumeExtract>("/profile/from-resume", { filename: file.name, content_base64 })).data,
            }
        },
        onSuccess: ({ name, data }) => {
            setP((prev) => ({
                ...prev,
                about: data.about || prev.about,
                audience: data.audience || prev.audience,
                voice: prev.voice.trim() ? prev.voice : data.voice,
                formatting: prev.formatting.trim() ? prev.formatting : data.formatting,
                hashtags: prev.hashtags.trim() ? prev.hashtags : data.hashtags,
                avoid: prev.avoid.trim() ? prev.avoid : data.avoid,
            }))
            if (data.topics.length > 0) setTopics(data.topics.join("\n"))
            setMsg({ tone: "ok", text: `Imported details from ${name}. Review the fields below and click ${submitLabel}.` })
        },
        onError: (err) => setMsg({ tone: "error", text: err instanceof Error && !("response" in err) ? err.message : errorMessage(err) }),
    })

    const onFilePicked = (e: React.ChangeEvent<HTMLInputElement>) => {
        const file = e.target.files?.[0]
        e.target.value = ""
        if (!file) return
        setMsg(null)
        importResume.mutate(file)
    }

    const submit = (e: React.FormEvent) => {
        e.preventDefault()
        save.mutate({ ...p, topics: topics.split("\n").map((t) => t.trim()).filter(Boolean) }, {
            onSuccess: () => { setMsg({ tone: "ok", text: "Profile saved" }); onSaved?.() },
            onError: (err) => setMsg({ tone: "error", text: errorMessage(err) }),
        })
    }

    return (
        <form className="space-y-4" onSubmit={submit}>
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-dashed bg-muted/30 p-4">
                <div className="min-w-0 space-y-0.5">
                    <p className="flex items-center gap-1.5 text-sm font-medium text-foreground">
                        <Sparkles className="h-4 w-4 text-gold" aria-hidden />
                        Auto-fill from your resume
                    </p>
                    <p className="text-xs text-muted-foreground">
                        Upload a PDF, DOCX, TXT, or Markdown resume (max 5 MB) to pre-fill your bio, audience, and topics. Not stored on disk.
                    </p>
                </div>
                <div>
                    <input
                        ref={fileInput}
                        type="file"
                        accept=".pdf,.docx,.txt,.md"
                        onChange={onFilePicked}
                        className="sr-only"
                        aria-label="Upload resume file"
                    />
                    <Button
                        type="button"
                        variant="outline"
                        disabled={importResume.isPending || save.isPending}
                        onClick={() => fileInput.current?.click()}
                    >
                        {importResume.isPending ? (
                            <><Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden /> Extracting…</>
                        ) : (
                            <><FileUp className="h-3.5 w-3.5" aria-hidden /> Upload resume</>
                        )}
                    </Button>
                </div>
            </div>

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
            <label className="flex items-start gap-3 rounded-lg border bg-muted/25 p-3 text-sm">
                <input type="checkbox" checked={p.link_in_comment} onChange={(e) => setP({ ...p, link_in_comment: e.target.checked })}
                    className="mt-0.5 h-4 w-4 rounded border-input accent-primary" />
                <span className="space-y-0.5">
                    <span className="block font-medium text-foreground">Put links in the first comment</span>
                    <span className="block text-xs text-muted-foreground">
                        Links are taken out of the post and added as your first comment right after it goes live. Many people do this because posts with links tend to reach fewer people.
                    </span>
                </span>
            </label>
            <Button type="submit" disabled={save.isPending || importResume.isPending}>{save.isPending ? "Saving…" : submitLabel}</Button>
            {msg && <Notice tone={msg.tone}>{msg.text}</Notice>}
        </form>
    )
}
