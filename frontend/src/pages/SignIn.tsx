import { Link, Navigate, useSearchParams } from "react-router-dom"
import { ArrowRight, Clock, ShieldCheck, Sparkles } from "lucide-react"
import Logo from "@/components/Logo"
import Notice from "@/components/Notice"
import ThemeToggle from "@/components/ThemeToggle"
import { Button } from "@/components/ui/button"
import { signInUrl } from "@/lib/api"
import { useMe } from "@/lib/queries"

const HIGHLIGHTS = [
    {
        icon: ShieldCheck,
        title: "Strict approval gate",
        body: "Nothing goes live without explicit approval. Placeholders like [X ms] automatically block publishing.",
    },
    {
        icon: Sparkles,
        title: "Voice-trained drafting",
        body: "Learns from your published edits and regeneration feedback using your own encrypted Gemini API key.",
    },
    {
        icon: Clock,
        title: "Timezone & Slack workflow",
        body: "Local wall-clock scheduling across DST changes, with optional Slack DM approvals and thread rewrites.",
    },
]

export default function SignIn() {
    const [params] = useSearchParams()
    const next = params.get("next") || "/"
    const error = params.get("error")
    const { data: me } = useMe()
    if (me) return <Navigate to={next} replace />

    return (
        <main className="grid min-h-screen bg-background lg:grid-cols-2">
            <section className="relative hidden flex-col justify-between overflow-hidden border-r bg-[#131e36] p-12 text-white lg:flex">
                <div className="enterprise-grid-bg pointer-events-none absolute inset-0" aria-hidden />
                <div className="relative z-10 flex items-center gap-3">
                    <Logo className="h-9 w-9" />
                    <div className="flex items-center gap-2">
                        <span className="text-lg font-semibold tracking-tight">Quillwork</span>
                        <span className="rounded border border-[#f4b740]/40 bg-[#f4b740]/15 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-[#f4b740]">
                            Studio
                        </span>
                    </div>
                </div>

                <div className="relative z-10 max-w-lg space-y-8">
                    <div className="space-y-3">
                        <p className="text-xs font-semibold uppercase tracking-widest text-[#f4b740]">
                            LinkedIn Editorial Automation
                        </p>
                        <h1 className="text-3xl font-semibold leading-tight tracking-tight">
                            Publish consistently, in your real voice, with zero guesswork.
                        </h1>
                        <p className="text-sm leading-relaxed text-slate-300">
                            Queue ideas, review AI drafts ahead of every slot, preview how they read, and approve before anything touches LinkedIn.
                        </p>
                    </div>

                    <div className="space-y-3">
                        {HIGHLIGHTS.map(({ icon: Icon, title, body }) => (
                            <div key={title} className="flex items-start gap-3 rounded-xl border border-white/10 bg-white/[0.04] p-4 backdrop-blur-xs">
                                <div className="mt-0.5 rounded-lg bg-[#f4b740]/15 p-2 text-[#f4b740]">
                                    <Icon className="h-4 w-4" aria-hidden />
                                </div>
                                <div className="space-y-0.5">
                                    <h2 className="text-sm font-semibold text-white">{title}</h2>
                                    <p className="text-xs leading-relaxed text-slate-300">{body}</p>
                                </div>
                            </div>
                        ))}
                    </div>
                </div>

                <p className="relative z-10 text-xs text-slate-400">
                    Fernet-encrypted credentials · Per-user isolation · Explicit publishing control
                </p>
            </section>

            <section className="relative flex flex-col justify-between p-6 sm:p-10">
                <div className="flex items-center justify-between lg:justify-end">
                    <div className="flex items-center gap-2.5 lg:hidden">
                        <Logo className="h-8 w-8" />
                        <span className="text-base font-semibold tracking-tight">Quillwork</span>
                    </div>
                    <ThemeToggle />
                </div>

                <div className="mx-auto w-full max-w-sm space-y-6 py-10">
                    <div className="space-y-2">
                        <h2 className="text-2xl font-semibold tracking-tight text-foreground">Sign in to your workspace</h2>
                        <p className="text-sm text-muted-foreground">
                            Use LinkedIn to enable publishing immediately, or sign in with Google and connect LinkedIn next.
                        </p>
                    </div>

                    {error && <Notice tone="error">{error}</Notice>}

                    <div className="space-y-2.5">
                        <Button asChild size="lg" className="w-full justify-between">
                            <a href={signInUrl("linkedin", next)}>
                                <span>Continue with LinkedIn</span>
                                <ArrowRight className="h-4 w-4" aria-hidden />
                            </a>
                        </Button>
                        <Button asChild size="lg" variant="outline" className="w-full justify-between">
                            <a href={signInUrl("google", next)}>
                                <span>Continue with Google</span>
                                <ArrowRight className="h-4 w-4 text-muted-foreground" aria-hidden />
                            </a>
                        </Button>
                    </div>

                    <div className="rounded-lg border bg-muted/40 p-3.5 text-xs leading-relaxed text-muted-foreground">
                        LinkedIn sign-in connects posting permissions for your account. Quillwork never publishes any draft until you approve it.{" "}
                        By continuing you agree to the{" "}
                        <Link className="font-medium text-foreground underline underline-offset-4" to="/terms">Terms</Link> and{" "}
                        <Link className="font-medium text-foreground underline underline-offset-4" to="/privacy">Privacy Policy</Link>.
                    </div>
                </div>

                <div className="text-center text-xs text-muted-foreground lg:text-left">
                    Quillwork Editorial Studio
                </div>
            </section>
        </main>
    )
}
